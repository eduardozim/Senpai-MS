"""Fila de Curadoria contra o PostgreSQL (F09 entrega 3, 3b-1, #322), com as pessoas sintéticas dos lutadores."""

from __future__ import annotations

import uuid
from typing import Any, get_args

import httpx
import pytest
from test_api_dojos import Mundo, _codigo
from test_api_laboratorio import LAB
from test_api_laboratorio_lutadores import LabLutadores, cena, mundo  # noqa: F401 (fixture)

from senpai_backend.laboratorio import curadoria
from senpai_backend.laboratorio.curadoria import Resumo, Valor, casar, conferir, sortear
from senpai_backend.laboratorio.regras import peso_do_dan
from senpai_backend.models.laboratorio import ANSWERS, LabResposta, LabSugestao

IPPON: dict[str, Any] = {"resposta": "ippon", "lutador": 1, "tecnica": "MEN"}
NAO: dict[str, Any] = {"resposta": "nao-golpe", "lutador": None, "tecnica": None}


class LabCuradoria(LabLutadores):
    def com_golpes(self, golpes_1: tuple[int, ...] = (60,), golpes_2: tuple[int, ...] = (130,), **marca: Any) -> str:
        extracao = self.pronta(cena(golpes_1=golpes_1, golpes_2=golpes_2), 180)
        self.marcar(extracao, 0, 0, 0, 1, **marca)
        self.sugerir(extracao)
        return extracao

    def sugerir(self, extracao: str) -> list[dict[str, Any]]:
        self.seguir(extracao)
        r = self.acao(extracao, "sugestoes")
        assert r.status_code == 200, r.text
        lista: list[dict[str, Any]] = r.json()
        return lista

    def fila(self, *extracoes: str) -> dict[str, Any]:
        r = self.admin.post(f"{LAB}/curadoria/fila", {"extracoes": list(extracoes)})
        assert r.status_code == 200, r.text
        corpo: dict[str, Any] = r.json()
        return corpo

    def responder(self, sugestao: str, dados: dict[str, Any]) -> httpx.Response:
        return self.admin.post(f"{LAB}/curadoria/respostas", dados | {"sugestao_id": sugestao})

    def corrigir(self, resposta: str, dados: dict[str, Any]) -> httpx.Response:
        return self.admin.post(f"{LAB}/curadoria/respostas/{resposta}/corrigir", dados)

    def marcas(self, *extracoes: str) -> list[dict[str, Any]]:
        r = self.admin.post(f"{LAB}/curadoria/marcas", {"extracoes": list(extracoes)})
        assert r.status_code == 200, r.text
        corpo: list[dict[str, Any]] = r.json()
        return corpo

    def golpear(self, extracao: str, instante: float, lutador: int = 1, **extra: Any) -> httpx.Response:
        dados = {"ms": instante, "resposta": "ippon", "lutador": lutador, "tecnica": "MEN"} | extra
        return self.admin.post(f"{LAB}/extracoes/{extracao}/marcas", dados)

    def mudar(self, marca: str, ms: float, lutador: int = 1, **extra: Any) -> httpx.Response:
        dados = {"ms": ms, "resposta": "ippon", "lutador": lutador, "tecnica": "MEN"} | extra
        return self.admin.post(f"{LAB}/curadoria/marcas/{marca}/corrigir", dados)

    def apagar(self, marca: str) -> httpx.Response:
        return self.admin.post(f"{LAB}/curadoria/marcas/{marca}/apagar")

    def assistir(self, extracao: str) -> httpx.Response:
        return self.admin.post(f"{LAB}/extracoes/{extracao}/assistido")

    def graduar(self, graduacao: str | None) -> None:
        self.m.sql("UPDATE app.usuario SET graduacao = :g WHERE id = :u", g=graduacao, u=self.admin.id)


@pytest.fixture
def lab(mundo: Mundo) -> LabCuradoria:  # noqa: F811
    lab = LabCuradoria(mundo)
    lab.graduar("dan2")
    return lab


# --- Regras puras ----------------------------------------------------------------------------------------------------

VIDEO = uuid.UUID(int=1)


def _sugestao(n: int, ms: float, lutador: int = 1, motivos: tuple[str, ...] = (), video: uuid.UUID = VIDEO) -> LabSugestao:
    return LabSugestao(id=uuid.UUID(int=n), extracao_id=video, lutador=lutador, impacto_ms=ms, motivos=list(motivos))


def _resposta(n: int, ms: float, sugerido: int, lutador: int | None, de: int = 99) -> LabResposta:
    return LabResposta(
        id=uuid.UUID(int=n), sugestao_id=uuid.UUID(int=de), impacto_ms=ms, lutador_sugerido=sugerido, lutador=lutador
    )


def test_o_contrato_e_o_banco_tem_os_mesmos_valores() -> None:
    assert get_args(Valor) == ANSWERS


@pytest.mark.parametrize(
    ("graduacao", "peso"),
    [("dan2", 2), ("dan3", 3), ("dan4", 4), ("dan10", 10), ("dan1", None), ("kyu1", None), ("sem", None), (None, None)],
)
def test_peso_pelo_dan(graduacao: str | None, peso: int | None) -> None:
    assert peso_do_dan(graduacao) == peso


@pytest.mark.parametrize(
    ("resposta", "casa"),
    [
        (_resposta(50, 1000, 1, 1, de=1), {1}),  # a própria sugestão
        (_resposta(50, 1300, 1, None), {1}),  # no limite, sem golpe
        (_resposta(50, 1301, 1, 1), set()),  # longe demais
        (_resposta(50, 1000, 2, 1), {1}),  # os lados foram corrigidos: vale quem golpeou
        (_resposta(50, 1000, 2, 2), set()),  # do outro lutador
        (_resposta(50, 1000, 2, None), set()),  # "não tem golpe" do outro lutador
        (_resposta(50, 4600, 2, 1), {2}),  # primeiro, o lutador sugerido
    ],
)
def test_a_resposta_vale_para_a_sugestao_nova_do_mesmo_golpe(resposta: LabResposta, casa: set[int]) -> None:
    """LS9: a sugestão 99 não existe mais."""
    novas = [_sugestao(1, 1000), _sugestao(2, 4500, 2), _sugestao(3, 4600, 1)]
    assert casar(novas, [resposta]) == {uuid.UUID(int=n) for n in casa}


def test_cada_resposta_vale_para_um_golpe_so() -> None:
    novas = [_sugestao(1, 1000), _sugestao(2, 1100, 2)]
    assert casar(novas, [_resposta(50, 1000, 1, 2)]) == {uuid.UUID(int=1)}
    assert casar(novas, [_resposta(50, 1000, 1, 1), _resposta(51, 1000, 1, 1)]) == {uuid.UUID(int=1)}


def test_a_ordem_mistura_os_videos_e_junta_os_golpes_quase_juntos() -> None:
    """LS2: pelos IDs, que são sorteados; o par vai no lugar do primeiro dele."""
    outro = uuid.UUID(int=2)
    juntos = ("golpes-simultaneos",)
    lista = [
        _sugestao(5, 1000, 1, juntos),
        _sugestao(9, 1200, 2, juntos),
        _sugestao(3, 100, video=outro),
        _sugestao(7, 500, video=outro),
        _sugestao(1, 9000, 1, juntos),
        _sugestao(8, 10_500, 2, juntos),
        _sugestao(4, 10_600, 1),
    ]
    assert [s.id.int for s in sortear(lista)] == [1, 3, 4, 5, 9, 7, 8]


@pytest.mark.parametrize(
    ("golpes", "resumo"),
    [
        ([], Resumo(0, 0, 3)),
        ([(1500, 1)], Resumo(1, 0, 2)),  # no limite de meio segundo
        ([(1501, 1)], Resumo(0, 1, 3)),
        ([(1000, 2)], Resumo(0, 1, 3)),  # do outro lutador
        # Cada sugestão vale para um golpe só, e o par mais próximo vem primeiro.
        ([(1000, 1), (1400, 1)], Resumo(1, 1, 2)),
        ([(4200, 1), (4700, 1)], Resumo(2, 0, 1)),
    ],
)
def test_resumo_do_que_o_sistema_viu(golpes: list[tuple[float, int]], resumo: Resumo) -> None:
    """LW9."""
    sugestoes = [_sugestao(1, 1000), _sugestao(2, 4000), _sugestao(3, 4600)]
    assert conferir(sugestoes, [_resposta(50 + i, ms, 1, quem) for i, (ms, quem) in enumerate(golpes)]) == resumo


# --- API -------------------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_responder_tira_da_fila_e_mostra_os_motivos_so_depois(lab: LabCuradoria) -> None:
    extracao, outra = lab.com_golpes(), lab.com_golpes((60,), ())
    fila = lab.fila(extracao, outra, str(uuid.uuid4()))
    assert (len(fila["golpes"]), fila["faltam"], fila["respondidos"], fila["ultimas"], fila["peso"]) == (3, 3, 0, [], 2)
    ids = [g["sugestao_id"] for g in fila["golpes"]]
    assert ids == sorted(ids) and {g["extracao_id"] for g in fila["golpes"]} == {extracao, outra}
    assert set(fila["golpes"][0]) == {
        "sugestao_id", "extracao_id", "lutador", "lado", "inicio_ms", "impacto_ms", "fim_ms"
    }  # fmt: skip
    assert lab.fila(outra)["faltam"] == 1
    assert lab.fila()["golpes"] == []

    [golpe] = [g for g in lab.fila(extracao)["golpes"] if g["lutador"] == 1]
    r = lab.responder(golpe["sugestao_id"], {"resposta": "ippon", "lutador": 2, "tecnica": "KOTE"})
    assert r.status_code == 201, r.text
    dada = r.json()
    assert (dada["resposta"], dada["lutador"], dada["lado"], dada["tecnica"]) == ("ippon", 2, "shiro", "KOTE")
    assert (dada["golpe"], dada["motivos"], dada["treina"]) == (golpe, [], True)
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], fila["ultimas"]) == (1, 1, [dada])
    assert _codigo(lab.responder(golpe["sugestao_id"], IPPON)) == "golpe-respondido"
    assert lab.m.sql("SELECT graduacao, revisor_id::text FROM app.lab_resposta") == [("dan2", str(lab.admin.id))]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.golpe_respondido'") == [(1,)]


@pytest.mark.postgres
def test_no_maximo_cem_por_vez(lab: LabCuradoria, monkeypatch: pytest.MonkeyPatch) -> None:
    assert curadoria.GOLPES_POR_VEZ == 100
    monkeypatch.setattr(curadoria, "GOLPES_POR_VEZ", 1)
    fila = lab.fila(lab.com_golpes())
    assert (len(fila["golpes"]), fila["faltam"]) == (1, 2)


@pytest.mark.postgres
def test_corrigir_cria_outra_e_guarda_a_antiga(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    [golpe] = lab.fila(extracao)["golpes"]
    primeira = lab.responder(golpe["sugestao_id"], IPPON).json()
    lab.graduar("dan1")
    r = lab.corrigir(primeira["id"], NAO)
    assert r.status_code == 201, r.text
    segunda = r.json()
    assert (segunda["resposta"], segunda["lutador"], segunda["lado"], segunda["treina"]) == ("nao-golpe", None, None, False)
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], fila["ultimas"], fila["peso"]) == (0, 1, [segunda], None)
    assert _codigo(lab.corrigir(primeira["id"], IPPON)) == "resposta-corrigida"
    assert lab.m.sql("SELECT resposta, graduacao FROM app.lab_resposta ORDER BY substitui_id NULLS FIRST") == [
        ("ippon", "dan2"),
        ("nao-golpe", "dan1"),
    ]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.resposta_corrigida'") == [(1,)]
    assert _codigo(lab.corrigir(str(uuid.uuid4()), NAO)) == "nao-encontrado"
    assert _codigo(lab.responder(str(uuid.uuid4()), NAO)) == "nao-encontrado"


@pytest.mark.postgres
def test_descartar_fica_guardado_e_nao_treina(lab: LabCuradoria) -> None:
    [golpe] = lab.fila(lab.com_golpes((60,), ()))["golpes"]
    r = lab.responder(golpe["sugestao_id"], NAO | {"resposta": "descartar"})
    assert (r.status_code, r.json()["treina"]) == (201, False)


@pytest.mark.postgres
@pytest.mark.parametrize(
    "dados",
    [
        IPPON | {"lutador": None, "tecnica": None},
        NAO | {"lutador": 1},
        NAO | {"tecnica": "MEN"},
        NAO | {"resposta": "talvez"},
        IPPON | {"tecnica": "GYAKU"},
        IPPON | {"lutador": 3},
        {"resposta": "ippon", "lutador": 1},
    ],
)
def test_resposta_incoerente_e_recusada(lab: LabCuradoria, dados: dict[str, Any]) -> None:
    assert _codigo(lab.responder(str(uuid.uuid4()), dados)) == "entrada-invalida"


@pytest.mark.postgres
def test_refazer_o_acompanhamento_nao_perde_a_resposta(lab: LabCuradoria) -> None:
    """LS9: vale para a sugestão nova do mesmo golpe; trocados os lados, o golpe volta à fila."""
    extracao = lab.com_golpes()
    antes = {g["lutador"]: g["sugestao_id"] for g in lab.fila(extracao)["golpes"]}
    dada = lab.responder(antes[1], IPPON).json()
    assert lab.acao(extracao, "refazer").status_code == 200
    # Enquanto o acompanhamento não termina, o vídeo sai da fila; a resposta continua à mão.
    fila = lab.fila(extracao)
    assert (fila["golpes"], fila["ultimas"]) == ([], [dada])
    assert _codigo(lab.responder(antes[2], IPPON)) == "sugestao-substituida"
    novas = {g["lutador"]: g["id"] for g in lab.sugerir(extracao)}
    assert novas[1] != antes[1]
    fila = lab.fila(extracao)
    assert ([g["sugestao_id"] for g in fila["golpes"]], fila["respondidos"]) == ([novas[2]], 1)
    assert _codigo(lab.responder(novas[1], IPPON)) == "golpe-respondido"
    # A resposta de uma sugestão antiga também se corrige, e continua valendo para a nova.
    assert lab.corrigir(dada["id"], NAO).status_code == 201
    assert lab.fila(extracao)["respondidos"] == 1

    lab.lados(extracao, 0, 0, 2)
    lab.sugerir(extracao)
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], len(fila["ultimas"])) == (2, 0, 1)
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(2,)]


@pytest.mark.postgres
def test_so_entra_video_pronto_e_com_licenca(lab: LabCuradoria) -> None:
    """LS10 e LS12: sem os lados ditos, sem licença ou retirado, fica fora; as respostas ficam no histórico."""
    extracao = lab.com_golpes((60,), ())
    [golpe] = lab.fila(extracao)["golpes"]
    lab.m.sql("UPDATE app.lab_acompanhamento SET trechos = jsonb_set(trechos, '{0,lados}', 'null')")
    assert lab.fila(extracao)["faltam"] == 0
    assert _codigo(lab.responder(golpe["sugestao_id"], IPPON)) == "acompanhamento-aberto"
    lab.lados(extracao, 0, 0, None)
    # "Não dá para ver a fita" é uma resposta: entra, sem o lado.
    [golpe] = lab.fila(extracao)["golpes"]
    assert golpe["lado"] is None
    dada = lab.responder(golpe["sugestao_id"], IPPON).json()

    assert lab.admin.post(f"{LAB}/licencas/{lab.id_licenca}/retirar").status_code == 200
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], fila["ultimas"]) == (0, 0, [])
    assert _codigo(lab.responder(golpe["sugestao_id"], IPPON)) == "extracao-bloqueada"
    assert _codigo(lab.corrigir(dada["id"], NAO)) == "extracao-bloqueada"
    assert lab.admin.post(f"{LAB}/videos/{lab.video_id}/retirar").status_code == 200
    assert lab.fila(extracao)["ultimas"] == []
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(1,)]


@pytest.mark.postgres
def test_so_o_administrador(lab: LabCuradoria) -> None:
    [golpe] = lab.fila(lab.com_golpes((60,), ()))["golpes"]
    outra = lab.m.pessoa("gestor")
    assert _codigo(outra.post(f"{LAB}/curadoria/fila", {"extracoes": []})) == "sem-permissao"
    assert _codigo(outra.post(f"{LAB}/curadoria/respostas", NAO | {"sugestao_id": golpe["sugestao_id"]})) == "sem-permissao"
    assert _codigo(outra.post(f"{LAB}/curadoria/respostas/{uuid.uuid4()}/corrigir", NAO)) == "sem-permissao"
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(0,)]


# --- A luta inteira (3b-4, #332) -------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_marcar_um_golpe_que_o_sistema_nao_viu(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes()
    assert lab.marcas(extracao, str(uuid.uuid4())) == [
        {"extracao_id": extracao, "golpes": [], "assistido": False, "resumo": None}
    ]
    r = lab.golpear(extracao, 1000, 2, resposta="invalido", tecnica=None)
    assert r.status_code == 201, r.text
    [marca] = r.json()["golpes"]
    assert marca == {
        "id": marca["id"], "ms": 1000, "resposta": "invalido", "lutador": 2, "lado": "shiro", "tecnica": None
    }  # fmt: skip
    assert lab.marcas(extracao) == [r.json()]
    # Sem sugestão por perto, a fila não muda, e a marca não aparece entre as respostas da revisão.
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], fila["ultimas"]) == (2, 0, [])
    assert lab.m.sql("SELECT sugestao_id, lutador_sugerido, graduacao FROM app.lab_resposta") == [(None, None, "dan2")]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.golpe_marcado'") == [(1,)]

    assert _codigo(lab.golpear(extracao, 1300, 2)) == "golpe-ja-marcado"
    assert lab.golpear(extracao, 1300, 1).status_code == 201
    assert lab.golpear(extracao, 1301, 2).status_code == 201
    assert [(g["ms"], g["lutador"]) for g in lab.marcas(extracao)[0]["golpes"]] == [(1000, 2), (1300, 1), (1301, 2)]


@pytest.mark.postgres
def test_marcar_perto_de_uma_sugestao_responde_a_ela(lab: LabCuradoria) -> None:
    """LW5: sem duplicar; e quem tinha dito que não havia golpe muda a resposta."""
    extracao = lab.com_golpes()
    golpes = {g["lutador"]: g for g in lab.fila(extracao)["golpes"]}
    um, dois = golpes[1], golpes[2]
    assert lab.golpear(extracao, um["impacto_ms"] + 300).status_code == 201
    fila = lab.fila(extracao)
    assert ([g["sugestao_id"] for g in fila["golpes"]], fila["respondidos"]) == ([dois["sugestao_id"]], 1)
    assert _codigo(lab.responder(um["sugestao_id"], NAO)) == "golpe-respondido"

    nao = lab.responder(dois["sugestao_id"], NAO).json()
    assert len(lab.marcas(extracao)[0]["golpes"]) == 1
    assert lab.golpear(extracao, dois["impacto_ms"] - 50, 2).status_code == 201
    assert lab.m.sql("SELECT substitui_id::text FROM app.lab_resposta WHERE lutador = 2") == [(nao["id"],)]
    assert (lab.fila(extracao)["respondidos"], len(lab.marcas(extracao)[0]["golpes"])) == (2, 2)


@pytest.mark.postgres
def test_sugestao_ja_dada_ao_outro_lutador_nao_recebe_a_marca(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    [golpe] = lab.fila(extracao)["golpes"]
    assert lab.responder(golpe["sugestao_id"], IPPON | {"lutador": 2}).status_code == 201
    assert lab.golpear(extracao, golpe["impacto_ms"]).status_code == 201
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta WHERE sugestao_id IS NULL AND substitui_id IS NULL") == [(1,)]


@pytest.mark.postgres
def test_corrigir_e_apagar_a_marca(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    [golpe] = lab.fila(extracao)["golpes"]
    ms = golpe["impacto_ms"]
    [marca] = lab.golpear(extracao, ms).json()["golpes"]
    r = lab.mudar(marca["id"], ms + 100, 2, resposta="invalido", tecnica="KOTE")
    assert r.status_code == 201, r.text
    [nova] = r.json()["golpes"]
    assert (nova["ms"], nova["resposta"], nova["lado"], nova["tecnica"]) == (ms + 100, "invalido", "shiro", "KOTE")
    assert lab.fila(extracao)["faltam"] == 0
    assert _codigo(lab.mudar(marca["id"], ms)) == "resposta-corrigida"
    assert _codigo(lab.apagar(marca["id"])) == "resposta-corrigida"
    # Levada para longe, a sugestão volta a esperar resposta.
    [longe] = lab.mudar(nova["id"], ms + 1000).json()["golpes"]
    assert lab.fila(extracao)["faltam"] == 1
    assert lab.golpear(extracao, ms).status_code == 201
    assert _codigo(lab.mudar(longe["id"], ms + 200)) == "golpe-ja-marcado"

    r = lab.apagar(longe["id"])
    assert (r.status_code, [g["ms"] for g in r.json()["golpes"]]) == (201, [ms])
    assert _codigo(lab.apagar(str(uuid.uuid4()))) == "nao-encontrado"
    [descartada] = lab.m.sql("SELECT id::text FROM app.lab_resposta WHERE resposta = 'descartar'")
    assert _codigo(lab.apagar(descartada[0])) == "nao-encontrado"
    # Apagada a que respondia à sugestão, ela não volta à fila; marcar ali de novo vale.
    [resta] = r.json()["golpes"]
    assert lab.apagar(resta["id"]).json()["golpes"] == []
    assert lab.fila(extracao)["faltam"] == 0
    assert len(lab.golpear(extracao, ms).json()["golpes"]) == 1


@pytest.mark.postgres
def test_assistir_ate_o_fim_tira_as_sugestoes_da_fila(lab: LabCuradoria) -> None:
    """LW7 e LW9: as sugestões não viram resposta, e o resumo só aparece agora."""
    extracao, outra = lab.com_golpes(), lab.com_golpes((60,), ())
    golpes = {g["lutador"]: g for g in lab.fila(extracao)["golpes"]}
    lab.golpear(extracao, golpes[1]["impacto_ms"] + 400)
    lab.golpear(extracao, golpes[2]["impacto_ms"] - 2000, 2)
    assert lab.marcas(extracao)[0]["resumo"] is None
    r = lab.assistir(extracao)
    assert r.status_code == 201, r.text
    assert (r.json()["assistido"], r.json()["resumo"]) == (True, {"vistos": 1, "perdidos": 1, "falsos": 1})
    assert lab.assistir(extracao).json() == r.json()
    assert lab.m.sql("SELECT graduacao, revisor_id::text FROM app.lab_assistido") == [("dan2", str(lab.admin.id))]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.video_assistido'") == [(1,)]
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(2,)]
    assert lab.fila(extracao)["faltam"] == 0
    assert {g["extracao_id"] for g in lab.fila(extracao, outra)["golpes"]} == {outra}


@pytest.mark.postgres
def test_marcar_so_em_video_pronto_com_licenca_e_dentro_dele(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    assert _codigo(lab.golpear(extracao, 180 * 1000 / 30)) == "instante-invalido"
    for dados in ({"resposta": "nao-golpe"}, {"lutador": None}, {"ms": -1}):
        assert _codigo(lab.golpear(extracao, 0, **dados)) == "entrada-invalida"
    assert _codigo(lab.golpear(str(uuid.uuid4()), 0)) == "nao-encontrado"
    assert _codigo(lab.assistir(str(uuid.uuid4()))) == "nao-encontrado"
    [marca] = lab.golpear(extracao, 500).json()["golpes"]
    assert lab.acao(extracao, "refazer").status_code == 200
    assert lab.marcas(extracao, lab.pronta(cena(), 30)) == []
    for r in (lab.golpear(extracao, 2000), lab.assistir(extracao), lab.apagar(marca["id"])):
        assert _codigo(r) == "acompanhamento-aberto"
    lab.sugerir(extracao)
    assert lab.marcas(extracao)[0]["golpes"] == [marca]
    assert lab.admin.post(f"{LAB}/licencas/{lab.id_licenca}/retirar").status_code == 200
    assert lab.marcas(extracao) == []
    assert _codigo(lab.golpear(extracao, 2000)) == "extracao-bloqueada"


@pytest.mark.postgres
def test_so_o_administrador_marca(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    [marca] = lab.golpear(extracao, 500).json()["golpes"]
    outra = lab.m.pessoa("gestor")
    dados = {"ms": 900, "resposta": "ippon", "lutador": 1, "tecnica": None}
    for rota, corpo in (
        ("curadoria/marcas", {"extracoes": [extracao]}),
        (f"extracoes/{extracao}/marcas", dados),
        (f"curadoria/marcas/{marca['id']}/corrigir", dados),
        (f"curadoria/marcas/{marca['id']}/apagar", None),
        (f"extracoes/{extracao}/assistido", None),
    ):
        assert _codigo(outra.post(f"{LAB}/{rota}", *([] if corpo is None else [corpo]))) == "sem-permissao"
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(1,)]
    assert lab.m.sql("SELECT count(*) FROM app.lab_assistido") == [(0,)]
