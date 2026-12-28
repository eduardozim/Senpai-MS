"""Fontes, licenças e vídeos do laboratório contra o PostgreSQL (F09-02, #278; decisões LC1 a LC7).

Nomes, endereços e IDs são fictícios. A API conecta com o papel da aplicação, sujeito ao RLS.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from itertools import count
from typing import Any, get_args

import pytest
from sqlalchemy.exc import DBAPIError
from test_api_dojos import V1, Cenario, Mundo, Pessoa, _codigo, cen, mundo  # noqa: F401

from senpai_backend.api.rotas.laboratorio import Finalidade, TipoFonte
from senpai_backend.laboratorio import regras
from senpai_backend.models.dominio import LEGACY_DOJO_ID
from senpai_backend.models.laboratorio import SOURCE_KINDS, VIDEO_PURPOSES, LabLicenca, LabVideo

LAB = "/admin/laboratorio"
HOJE = date(2026, 12, 27)
_n = count(1)


def _sha() -> str:
    return hashlib.sha256(f"video{next(_n)}".encode()).hexdigest()


def _yt() -> str:
    return f"ficticio{next(_n):03d}"


# --- A regra, sem banco -----------------------------------------------------------------------------------------


def _licenca(**mudancas: object) -> LabLicenca:
    campos: dict[str, object] = {
        "permite_treino": True,
        "permite_comercial": True,
        "vale_de": HOJE,
        "vale_ate": HOJE,
        "sem_menores": True,
        "filmados_autorizaram": True,
    }
    return LabLicenca(**(campos | mudancas))


def test_pode_treinar_com_tudo_em_ordem() -> None:
    """Os dois limites da validade contam: aqui, o primeiro e o último dia são o mesmo."""
    assert regras.motivos(LabVideo(finalidade="treino"), _licenca(), False, HOJE) == []
    assert regras.motivos(LabVideo(finalidade="treino"), _licenca(vale_ate=None), False, HOJE) == []


@pytest.mark.parametrize(
    ("mudanca", "motivo"),
    [
        ({"retirada_em": datetime(2026, 12, 27, tzinfo=UTC)}, "licenca-retirada"),
        ({"vale_de": HOJE + timedelta(days=1), "vale_ate": None}, "licenca-futura"),
        ({"vale_de": date(2026, 1, 1), "vale_ate": HOJE - timedelta(days=1)}, "licenca-vencida"),
        ({"permite_treino": False}, "sem-permissao-de-treino"),
        ({"permite_comercial": False}, "sem-permissao-comercial"),
        ({"sem_menores": False}, "sem-declaracao-de-menores"),
        ({"filmados_autorizaram": False}, "sem-declaracao-dos-filmados"),
    ],
)
def test_cada_falta_da_licenca_bloqueia(mudanca: dict[str, object], motivo: str) -> None:
    assert regras.motivos(LabVideo(finalidade="treino"), _licenca(**mudanca), False, HOJE) == [motivo]


def test_faltas_do_video_bloqueiam_e_se_somam() -> None:
    agora = datetime(2026, 12, 27, tzinfo=UTC)
    assert regras.motivos(LabVideo(finalidade="referencia"), _licenca(), False, HOJE) == ["finalidade-referencia"]
    assert regras.motivos(LabVideo(finalidade="treino"), _licenca(), True, HOJE) == ["bloqueado-no-legado"]
    assert regras.motivos(LabVideo(finalidade="treino", liberado_em=agora), _licenca(), True, HOJE) == []
    assert regras.motivos(LabVideo(finalidade="referencia", retirado_em=agora), None, True, HOJE) == [
        "video-retirado",
        "finalidade-referencia",
        "bloqueado-no-legado",
        "sem-licenca",
    ]


def test_o_dia_e_o_de_sao_paulo() -> None:
    assert regras.dia(datetime(2026, 12, 28, 2, 59, tzinfo=UTC)) == date(2026, 12, 27)
    assert regras.dia(datetime(2026, 12, 28, 3, 0, tzinfo=UTC)) == date(2026, 12, 28)


def test_contrato_e_banco_tem_os_mesmos_valores() -> None:
    assert get_args(TipoFonte) == SOURCE_KINDS
    assert get_args(Finalidade) == VIDEO_PURPOSES


# --- API ----------------------------------------------------------------------------------------------------------


class Lab:
    def __init__(self, m: Mundo, admin: Pessoa) -> None:
        self.m = m
        self.admin = admin
        self.hoje = regras.dia(m.relogio.agora)

    def fonte(self, tipo: str = "youtube", nome: str = "Canal Fictício") -> str:
        r = self.admin.post(f"{LAB}/fontes", {"tipo": tipo, "nome": nome, "endereco": "https://canal.example"})
        assert r.status_code == 201, r.text
        return str(r.json()["id"])

    def corpo_licenca(self, **mudancas: object) -> dict[str, Any]:
        return {
            "permite_treino": True,
            "permite_comercial": True,
            "vale_de": self.hoje.isoformat(),
            "sem_menores": True,
            "filmados_autorizaram": True,
            "referencia": "pasta Licenças, item 3",
        } | mudancas

    def licenca(self, fonte: str, **mudancas: object) -> str:
        r = self.admin.post(f"{LAB}/fontes/{fonte}/licencas", self.corpo_licenca(**mudancas))
        assert r.status_code == 201, r.text
        return str(r.json()["id"])

    def corpo_video(self, fonte: str, licenca: str | None = None, **mudancas: object) -> dict[str, Any]:
        return {
            "fonte_id": fonte,
            "licenca_id": licenca,
            "sha256": _sha(),
            "tamanho_bytes": 1000,
            "youtube_id": _yt(),
            "finalidade": "treino",
        } | mudancas

    def video(self, fonte: str, licenca: str | None = None, **mudancas: object) -> dict[str, Any]:
        r = self.admin.post(f"{LAB}/videos", self.corpo_video(fonte, licenca, **mudancas))
        assert r.status_code == 201, r.text
        corpo: dict[str, Any] = r.json()
        return corpo

    def motivos(self, video: dict[str, Any]) -> list[str]:
        [achado] = [v for v in self.admin.get(f"{LAB}/videos").json() if v["id"] == video["id"]]
        assert achado["pode_treinar"] is (achado["motivos"] == [])
        motivos: list[str] = achado["motivos"]
        return motivos

    def no_legado(self, youtube_id: str) -> None:
        """Um vídeo bloqueado do legado, como a importação grava (#7)."""
        [(lote,)] = self.m.sql(
            "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, situacao) "
            "VALUES ('real', 'abc1234', '{}', 'concluido') RETURNING id"
        )
        [(registro,)] = self.m.sql(
            "INSERT INTO legado.registro_legado (lote_id, dojo_id, arquivo, posicao, sha256, original, origem, "
            "licenca, bloqueado_treino, dado_pessoal) VALUES (:l, :d, 'data/x.json', '0', :s, '{}', 'internet', "
            "'desconhecida', true, false) RETURNING id",
            l=lote,
            d=LEGACY_DOJO_ID,
            s=_sha(),
        )
        self.m.sql(
            "INSERT INTO legado.video_internet (registro_id, id_legado) VALUES (:r, :y)", r=registro, y=youtube_id
        )


@pytest.fixture
def lab(mundo: Mundo) -> Iterator[Lab]:  # noqa: F811
    yield Lab(mundo, mundo.pessoa("admin", admin=True))


def test_fluxo_completo(lab: Lab) -> None:
    r = lab.admin.post(f"{LAB}/fontes", {"tipo": "youtube", "nome": "  Canal Fictício  "})
    assert r.status_code == 201 and r.json()["nome"] == "Canal Fictício" and r.json()["endereco"] is None
    fonte = r.json()["id"]
    assert [f["id"] for f in lab.admin.get(f"{LAB}/fontes").json()] == [fonte]

    video = lab.video(fonte)
    assert (video["pode_treinar"], video["motivos"]) == (False, ["sem-licenca"])

    licenca = lab.licenca(fonte)
    [lida] = lab.admin.get(f"{LAB}/fontes/{fonte}/licencas").json()
    assert (lida["id"], lida["vale_ate"], lida["retirada_em"]) == (licenca, None, None)
    assert lab.motivos(video) == ["sem-licenca"]  # registrar a licença não a aplica

    assert lab.admin.post(f"{LAB}/licencas/{licenca}/aplicar").json() == {"videos": 1}
    assert lab.admin.post(f"{LAB}/licencas/{licenca}/aplicar").json() == {"videos": 0}
    assert lab.motivos(video) == []
    assert lab.video(fonte, licenca)["pode_treinar"] is True

    acoes = lab.m.sql(
        "SELECT acao, dojo_id FROM app.auditoria WHERE acao LIKE 'laboratorio.%' AND ator_id = :u", u=lab.admin.id
    )
    assert sorted(acoes) == [
        ("laboratorio.fonte_criada", None),
        ("laboratorio.licenca_aplicada", None),
        ("laboratorio.licenca_aplicada", None),
        ("laboratorio.licenca_criada", None),
        ("laboratorio.video_registrado", None),
        ("laboratorio.video_registrado", None),
    ]


def test_licenca_retirada_bloqueia_os_videos_dela_na_hora(lab: Lab) -> None:
    fonte = lab.fonte()
    licenca, outra = lab.licenca(fonte), lab.licenca(fonte)
    video, vizinho = lab.video(fonte, licenca), lab.video(fonte, outra)
    r = lab.admin.post(f"{LAB}/licencas/{licenca}/retirar")
    assert r.status_code == 200 and r.json()["retirada_em"] is not None
    assert lab.motivos(video) == ["licenca-retirada"]
    assert lab.motivos(vizinho) == []
    for acao in ("retirar", "aplicar"):
        r = lab.admin.post(f"{LAB}/licencas/{licenca}/{acao}")
        assert (r.status_code, _codigo(r)) == (409, "licenca-retirada")
    r = lab.admin.post(f"{LAB}/videos", lab.corpo_video(fonte, licenca))
    assert (r.status_code, _codigo(r)) == (409, "licenca-retirada")
    # Uma licença nova libera de novo os vídeos que a perderam.
    assert lab.admin.post(f"{LAB}/licencas/{outra}/aplicar").json() == {"videos": 1}
    assert lab.motivos(video) == []


def test_licenca_vence_sozinha(lab: Lab) -> None:
    fonte = lab.fonte()
    video = lab.video(fonte, lab.licenca(fonte, vale_ate=lab.hoje.isoformat()))
    assert video["motivos"] == []
    # Sem passar pela API: a sessão do administrador venceria antes da licença.
    lab.m.sql("UPDATE app.lab_licenca SET vale_de = vale_de - 9, vale_ate = vale_ate - 1")
    assert lab.motivos(video) == ["licenca-vencida"]


def test_video_retirado_nao_volta(lab: Lab) -> None:
    fonte = lab.fonte()
    licenca = lab.licenca(fonte)
    corpo = lab.corpo_video(fonte, licenca)
    video = lab.admin.post(f"{LAB}/videos", corpo).json()
    vizinho = lab.video(fonte, licenca)
    r = lab.admin.post(f"{LAB}/videos/{video['id']}/retirar")
    assert r.status_code == 200 and r.json()["motivos"] == ["video-retirado"]
    assert lab.motivos(vizinho) == []
    for acao in ("retirar", "liberar"):
        r = lab.admin.post(f"{LAB}/videos/{video['id']}/{acao}")
        assert (r.status_code, _codigo(r)) == (409, "video-retirado")
    r = lab.admin.post(f"{LAB}/videos", corpo)
    assert (r.status_code, _codigo(r)) == (409, "video-repetido")
    # A licença nova não alcança o vídeo retirado.
    assert lab.admin.post(f"{LAB}/licencas/{lab.licenca(fonte)}/aplicar").json() == {"videos": 1}


def test_video_repetido_pelo_hash_ou_pelo_id(lab: Lab) -> None:
    fonte = lab.fonte()
    video = lab.video(fonte)
    for igual in ("sha256", "youtube_id"):
        r = lab.admin.post(f"{LAB}/videos", lab.corpo_video(fonte, **{igual: video[igual]}))
        assert (r.status_code, _codigo(r)) == (409, "video-repetido")
    assert len(lab.admin.get(f"{LAB}/videos").json()) == 1


def test_video_bloqueado_do_legado_pede_confirmacao(lab: Lab) -> None:
    """LC6: mesmo com licença, um dos vídeos da #7 só treina depois da confirmação, item a item."""
    youtube_id = _yt()
    lab.no_legado(youtube_id)
    fonte = lab.fonte()
    licenca = lab.licenca(fonte)
    video = lab.video(fonte, licenca, youtube_id=youtube_id)
    assert video["motivos"] == ["bloqueado-no-legado"]
    r = lab.admin.post(f"{LAB}/videos/{video['id']}/liberar")
    assert r.status_code == 200 and r.json()["motivos"] == [] and r.json()["liberado_em"] is not None
    comum = lab.video(fonte, licenca)
    for v in (video, comum):
        r = lab.admin.post(f"{LAB}/videos/{v['id']}/liberar")
        assert (r.status_code, _codigo(r)) == (409, "video-sem-bloqueio")
    # O registro do legado continua bloqueado.
    assert lab.m.sql("SELECT DISTINCT bloqueado_treino FROM legado.registro_legado") == [(True,)]


def test_id_do_youtube_conforme_a_fonte(lab: Lab) -> None:
    canal, propria = lab.fonte(), lab.fonte("propria", "Gravações do dojo")
    assert lab.video(propria, lab.licenca(propria), youtube_id=None)["pode_treinar"] is True
    assert lab.video(propria, youtube_id=None)["youtube_id"] is None  # nulo não conta como repetido
    for fonte, youtube_id in ((canal, None), (propria, _yt())):
        r = lab.admin.post(f"{LAB}/videos", lab.corpo_video(fonte, youtube_id=youtube_id))
        assert (r.status_code, _codigo(r)) == (422, "id-youtube-incompativel")


def test_licenca_de_outra_fonte(lab: Lab) -> None:
    uma, outra = lab.fonte(), lab.fonte(nome="Outro Canal")
    licenca = lab.licenca(outra)
    r = lab.admin.post(f"{LAB}/videos", lab.corpo_video(uma, licenca))
    assert (r.status_code, _codigo(r)) == (409, "licenca-outra-fonte")
    # E o banco recusa mesmo sem passar pela API.
    video = lab.video(uma)
    with pytest.raises(DBAPIError, match="fk_lab_video_licenca_id"):
        lab.m.sql("UPDATE app.lab_video SET licenca_id = :l WHERE id = :v", l=licenca, v=video["id"])


def test_paginacao_e_filtro(lab: Lab) -> None:
    uma, outra = lab.fonte(), lab.fonte(nome="Outro Canal")
    ids = {lab.video(uma)["id"] for _ in range(3)}  # o relógio do teste não anda: o desempate é pelo id
    do_outro = lab.video(outra)["id"]
    primeira = lab.admin.get(f"{LAB}/videos?fonte_id={uma}&limite=2").json()
    ultimo = primeira[-1]
    antes = ultimo["criado_em"].replace("+", "%2B")
    segunda = lab.admin.get(f"{LAB}/videos?fonte_id={uma}&limite=2&antes={antes}&antes_id={ultimo['id']}").json()
    assert (len(primeira), len(segunda)) == (2, 1)
    assert {v["id"] for v in primeira + segunda} == ids
    assert {v["id"] for v in lab.admin.get(f"{LAB}/videos").json()} == ids | {do_outro}


def test_manifesto_sem_nome_nem_endereco(lab: Lab) -> None:
    fonte = lab.fonte(nome="Canal Secreto")
    licenca = lab.licenca(fonte, referencia="gaveta secreta")
    video = lab.video(fonte, licenca)
    lab.video(fonte, licenca, finalidade="referencia")
    r = lab.admin.get(f"{LAB}/manifesto")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["versao"] == "manifesto-laboratorio.v1"
    assert corpo["gerado_em"]
    itens = {v["codigo"]: v for v in corpo["videos"]}
    assert itens[video["id"]] == {
        "codigo": video["id"],
        "sha256": video["sha256"],
        "origem": "youtube",
        "licenca": licenca,
        "finalidade": "treino",
        "pode_treinar": True,
        "motivos": [],
        "descarte": "depois da revisão dos golpes",
    }
    [referencia] = [v for v in corpo["videos"] if v["finalidade"] == "referencia"]
    assert referencia["motivos"] == ["finalidade-referencia"]
    assert referencia["descarte"] == "depois da homologação (F11)"
    texto = json.dumps(corpo, ensure_ascii=False).lower()
    assert not any(t in texto for t in ("secret", "canal", "http", video["youtube_id"]))


def _corrigir(pessoa: Pessoa, fonte: object, nome: str, endereco: str | None) -> Any:
    return pessoa.client.put(f"{V1}{LAB}/fontes/{fonte}", json={"nome": nome, "endereco": endereco})


def test_corrigir_fonte(lab: Lab) -> None:
    """CA1 e CA5: muda o nome e o endereço, com ou sem vídeos, e nunca o tipo."""
    fonte = lab.fonte()
    lab.video(fonte)
    r = _corrigir(lab.admin, fonte, "  Nome Certo ", None)
    assert r.status_code == 200, r.text
    assert (r.json()["tipo"], r.json()["nome"], r.json()["endereco"]) == ("youtube", "Nome Certo", None)
    assert lab.admin.get(f"{LAB}/fontes").json() == [r.json()]
    assert _corrigir(lab.admin, fonte, "Nome Certo", None).status_code == 200  # sem mudança, sem registro novo
    [(detalhes,)] = lab.m.sql(
        "SELECT to_jsonb(a)::text FROM app.auditoria AS a WHERE acao = 'laboratorio.fonte_corrigida'"
    )
    assert fonte in detalhes and "Nome Certo" not in detalhes


def test_apagar_fonte_sem_videos_leva_as_licencas(lab: Lab) -> None:
    """CA2 e CA5: só a fonte pedida sai, com as licenças dela, mesmo as retiradas."""
    outra = lab.fonte(nome="Fica")
    fica = lab.licenca(outra)
    fonte = lab.fonte()
    lab.licenca(fonte)
    assert lab.admin.post(f"{LAB}/licencas/{lab.licenca(fonte)}/retirar").status_code == 200
    r = lab.admin.delete(f"{LAB}/fontes/{fonte}")
    assert (r.status_code, r.content) == (204, b"")
    assert [f["id"] for f in lab.admin.get(f"{LAB}/fontes").json()] == [outra]
    assert [str(i) for (i,) in lab.m.sql("SELECT id FROM app.lab_licenca")] == [fica]
    [(alvo,)] = lab.m.sql("SELECT alvo_id FROM app.auditoria WHERE acao = 'laboratorio.fonte_apagada'")
    assert str(alvo) == fonte
    r = lab.admin.delete(f"{LAB}/fontes/{fonte}")
    assert (r.status_code, _codigo(r)) == (404, "nao-encontrado")


def test_fonte_que_ja_teve_video_nao_se_apaga(lab: Lab) -> None:
    """CA3: nem depois de o vídeo ser retirado."""
    fonte = lab.fonte()
    video = lab.video(fonte, lab.licenca(fonte))
    for _ in range(2):
        r = lab.admin.delete(f"{LAB}/fontes/{fonte}")
        assert (r.status_code, _codigo(r)) == (409, "fonte-com-videos")
        lab.admin.post(f"{LAB}/videos/{video['id']}/retirar")
    assert lab.m.sql("SELECT (SELECT count(*) FROM app.lab_fonte), (SELECT count(*) FROM app.lab_licenca)") == [(1, 1)]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.fonte_apagada'") == [(0,)]


def test_ausentes(lab: Lab) -> None:
    nada = uuid.uuid4()
    respostas = [
        _corrigir(lab.admin, nada, "x", None),
        lab.admin.delete(f"{LAB}/fontes/{nada}"),
        lab.admin.get(f"{LAB}/fontes/{nada}/licencas"),
        lab.admin.post(f"{LAB}/fontes/{nada}/licencas", lab.corpo_licenca()),
        lab.admin.post(f"{LAB}/licencas/{nada}/aplicar"),
        lab.admin.post(f"{LAB}/licencas/{nada}/retirar"),
        lab.admin.post(f"{LAB}/videos", lab.corpo_video(str(nada))),
        lab.admin.post(f"{LAB}/videos", lab.corpo_video(lab.fonte(), str(nada))),
        lab.admin.post(f"{LAB}/videos/{nada}/retirar"),
        lab.admin.post(f"{LAB}/videos/{nada}/liberar"),
    ]
    assert [(r.status_code, _codigo(r)) for r in respostas] == [(404, "nao-encontrado")] * len(respostas)


def test_entradas_invalidas(lab: Lab) -> None:
    fonte = lab.fonte()
    ontem = (lab.hoje - timedelta(days=1)).isoformat()
    sem_declaracao = lab.corpo_licenca()
    del sem_declaracao["sem_menores"]
    respostas = [
        lab.admin.post(f"{LAB}/fontes", {"tipo": "outro", "nome": "x"}),
        lab.admin.post(f"{LAB}/fontes", {"tipo": "propria", "nome": "   "}),
        _corrigir(lab.admin, fonte, "   ", None),
        _corrigir(lab.admin, fonte, "x", ""),
        lab.admin.client.put(f"{V1}{LAB}/fontes/{fonte}", json={"nome": "x"}),
        lab.admin.post(f"{LAB}/fontes/{fonte}/licencas", lab.corpo_licenca(vale_ate=ontem)),
        lab.admin.post(f"{LAB}/fontes/{fonte}/licencas", lab.corpo_licenca(referencia="")),
        lab.admin.post(f"{LAB}/fontes/{fonte}/licencas", sem_declaracao),
        lab.admin.post(f"{LAB}/videos", lab.corpo_video(fonte, sha256="abc")),
        lab.admin.post(f"{LAB}/videos", lab.corpo_video(fonte, tamanho_bytes=0)),
        lab.admin.post(f"{LAB}/videos", lab.corpo_video(fonte, youtube_id="curto")),
        lab.admin.post(f"{LAB}/videos", lab.corpo_video(fonte, finalidade="outra")),
    ]
    assert [(r.status_code, _codigo(r)) for r in respostas] == [(422, "entrada-invalida")] * len(respostas)


def test_so_o_administrador(cen: Cenario) -> None:  # noqa: F811
    pessoas = (cen.a.gestor, cen.a.professor, cen.a.kendoca, cen.fora)
    for pessoa in pessoas:
        for r in (pessoa.get(f"{LAB}/videos"), pessoa.post(f"{LAB}/fontes", {"tipo": "propria", "nome": "x"})):
            assert (r.status_code, _codigo(r)) == (403, "sem-permissao")
    assert cen.mundo.sql("SELECT count(*) FROM app.lab_fonte") == [(0,)]
    assert cen.mundo.sql(
        "SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado' AND alvo_tipo LIKE 'lab_%'"
    ) == [(2 * len(pessoas),)]
