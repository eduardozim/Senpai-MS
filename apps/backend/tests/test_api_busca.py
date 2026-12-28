"""Busca de vídeos do laboratório contra o PostgreSQL (F09 entrega 2, #299; decisões LH, LI e LJ).

O coletor daqui é um cliente sintético: nada fala com o YouTube. Canais, vídeos e cookies são inventados.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from itertools import count
from typing import Any, get_args

import httpx
import pytest
from test_api_dojos import V1, Mundo, Pessoa, _codigo, mundo  # noqa: F401
from test_api_laboratorio import LAB, Lab, _sha, _yt

from senpai_backend.api.rotas import busca as rotas
from senpai_backend.laboratorio.busca import EXEMPLOS, PADRAO
from senpai_backend.models import busca as modelos

COLETOR = f"{V1}/coletor"
GARANTIAS = ("permite_treino", "permite_comercial", "sem_menores", "filmados_autorizaram")
SEGREDO = "valor-secreto-ficticio"
_n = count(1)


def _uc() -> str:
    return f"UC{next(_n):022d}"


def _achado(canal: str, **mudancas: object) -> dict[str, Any]:
    base = {"youtube_id": _yt(), "titulo": "Luta", "duracao_s": 300, "canal_youtube_id": canal, "canal_nome": "Canal"}
    return base | mudancas


class Coletor:
    """O programa do responsável: só a chave, sem cookie e sem `Origin`."""

    def __init__(self, lab: Lab) -> None:
        self.lab = lab
        self.chave = self.nova_chave()
        self.cliente = lab.m.cliente()
        del self.cliente.headers["Origin"]

    def nova_chave(self) -> str:
        r = self.lab.admin.post(f"{LAB}/coletor/chave")
        assert r.status_code == 201 and r.headers["cache-control"] == "no-store", r.text
        self.chave = str(r.json()["chave"])
        return self.chave

    def pedir(self, metodo: str, caminho: str, corpo: object = None) -> httpx.Response:
        return self.cliente.request(
            metodo, COLETOR + caminho, json=corpo, headers={"Authorization": f"Bearer {self.chave}"}
        )

    def trabalho(self, *, agendada: bool = False) -> dict[str, Any] | None:
        r = self.pedir("POST", "/buscas/proxima", {"agendada": agendada})
        assert r.status_code == 200, r.text
        trabalho: dict[str, Any] | None = r.json()["trabalho"]
        return trabalho

    def buscar(self) -> str:
        assert self.lab.admin.post(f"{LAB}/buscas").status_code == 201
        trabalho = self.trabalho()
        assert trabalho is not None
        return str(trabalho["busca_id"])

    def achados(self, busca: str, *itens: dict[str, Any]) -> dict[str, int]:
        r = self.pedir("POST", f"/buscas/{busca}/achados", {"achados": list(itens)})
        assert r.status_code == 200, r.text
        contagens: dict[str, int] = r.json()
        return contagens

    def downloads(self, busca: str) -> list[dict[str, str]]:
        r = self.pedir("GET", f"/buscas/{busca}/downloads")
        assert r.status_code == 200, r.text
        itens: list[dict[str, str]] = r.json()
        return itens

    def baixar(self, busca: str, candidato: str, sha: str | None = None) -> httpx.Response:
        corpo = {"candidato_id": candidato, "sha256": sha or _sha(), "tamanho_bytes": 1000}
        return self.pedir("POST", f"/buscas/{busca}/downloads", corpo)


@pytest.fixture
def lab(mundo: Mundo) -> Iterator[Lab]:  # noqa: F811
    yield Lab(mundo, mundo.pessoa("admin", admin=True))


@pytest.fixture
def coletor(lab: Lab) -> Coletor:
    return Coletor(lab)


def _canais(lab: Lab) -> dict[str, dict[str, Any]]:
    return {c["youtube_id"] or c["apelido"]: c for c in lab.admin.get(f"{LAB}/canais").json()}


def _autorizar(lab: Lab, canal: str, **mudancas: object) -> httpx.Response:
    corpo = dict.fromkeys(GARANTIAS, True) | {"referencia": "pasta fictícia"} | mudancas
    return lab.admin.post(f"{LAB}/canais/{_canais(lab)[canal]['id']}/autorizar", corpo)


def _acoes(lab: Lab) -> list[str]:
    return [a for (a,) in lab.m.sql("SELECT acao FROM app.auditoria WHERE acao LIKE 'laboratorio.%' ORDER BY em")]


def test_contrato_e_banco_tem_os_mesmos_valores() -> None:
    assert get_args(rotas.SituacaoCanal) == modelos.CHANNEL_STATES
    assert get_args(rotas.SituacaoBusca) == modelos.SEARCH_STATES
    assert get_args(rotas.AvisoBusca) == modelos.SEARCH_WARNINGS
    assert get_args(rotas.SituacaoConta) == modelos.ACCOUNT_STATES
    assert get_args(rotas.Falha) == modelos.CANDIDATE_FAILURES
    assert get_args(rotas.Regulamento) == modelos.REGULATIONS


def test_do_aviso_ao_video_registrado(lab: Lab, coletor: Coletor) -> None:
    """Achar, avisar, autorizar e baixar (LH1, LH2): nada é baixado antes da autorização."""
    canal, busca = _uc(), coletor.buscar()
    video = _achado(canal)
    assert coletor.achados(busca, video) == {"canais_novos": 1, "videos_novos": 1}
    assert coletor.achados(busca, video) == {"canais_novos": 1, "videos_novos": 1}  # repetir não muda nada
    lido = _canais(lab)[canal]
    assert (lido["situacao"], lido["pode_baixar"], lido["novos"], lido["baixados"]) == ("aguardando", False, 1, 0)
    assert lido["exemplos"] == [{"youtube_id": video["youtube_id"], "titulo": "Luta", "duracao_s": 300}]
    assert coletor.downloads(busca) == []

    r = _autorizar(lab, canal)
    assert r.status_code == 200 and (r.json()["situacao"], r.json()["pode_baixar"]) == ("autorizado", True), r.text
    [item] = coletor.downloads(busca)
    assert item["youtube_id"] == video["youtube_id"]
    sha = _sha()
    r = coletor.baixar(busca, item["candidato_id"], sha)
    assert r.status_code == 200, r.text
    assert coletor.baixar(busca, item["candidato_id"], sha).json() == r.json()
    assert _codigo(coletor.baixar(busca, item["candidato_id"])) == "video-repetido"

    [registrado] = lab.admin.get(f"{LAB}/videos").json()
    assert (registrado["id"], registrado["pode_treinar"]) == (r.json()["video_id"], True)
    assert (registrado["sha256"], registrado["fonte_id"]) == (sha, _canais(lab)[canal]["fonte_id"])
    r = coletor.pedir("POST", f"/buscas/{busca}/encerrar", {})
    assert (r.json()["situacao"], r.json()["baixados"], r.json()["aviso"]) == ("concluida", 1, None)
    assert _codigo(coletor.pedir("GET", f"/buscas/{busca}/downloads")) == "busca-encerrada"


def test_autorizar_exige_as_quatro_garantias(lab: Lab, coletor: Coletor) -> None:
    canal = _uc()
    coletor.achados(coletor.buscar(), _achado(canal))
    for garantia in GARANTIAS:
        assert _codigo(_autorizar(lab, canal, **{garantia: False})) == "entrada-invalida"
    ontem = (lab.hoje - timedelta(days=1)).isoformat()
    assert _codigo(_autorizar(lab, canal, vale_ate=ontem)) == "licenca-ja-vencida"
    assert _canais(lab)[canal]["situacao"] == "aguardando"
    assert lab.admin.get(f"{LAB}/fontes").json() == []


def test_rejeitar_retira_a_licenca_e_esquece_os_achados(lab: Lab, coletor: Coletor) -> None:
    canal, busca = _uc(), coletor.buscar()
    coletor.achados(busca, _achado(canal), _achado(canal))
    _autorizar(lab, canal)
    [primeiro, segundo] = coletor.downloads(busca)
    assert coletor.baixar(busca, primeiro["candidato_id"]).status_code == 200

    r = lab.admin.post(f"{LAB}/canais/{_canais(lab)[canal]['id']}/rejeitar")
    assert (r.json()["situacao"], r.json()["novos"], r.json()["baixados"]) == ("rejeitado", 0, 1)
    assert coletor.baixar(busca, segundo["candidato_id"]).status_code == 404
    [video] = lab.admin.get(f"{LAB}/videos").json()
    assert video["motivos"] == ["licenca-retirada"]
    # Encontrado de novo, não avisa nem guarda nada (LI9).
    antes = coletor.achados(busca, _achado(canal))
    assert antes == {"canais_novos": 1, "videos_novos": 2}
    assert _canais(lab)[canal]["novos"] == 0

    # Voltar atrás cria outra licença, que passa a valer também para o vídeo já baixado.
    assert _autorizar(lab, canal).json()["pode_baixar"] is True
    [video] = lab.admin.get(f"{LAB}/videos").json()
    assert video["pode_treinar"] is True


def test_autorizacao_vencida_ou_retirada_para_os_downloads(lab: Lab, coletor: Coletor) -> None:
    canal, busca = _uc(), coletor.buscar()
    coletor.achados(busca, _achado(canal))
    _autorizar(lab, canal, vale_ate=lab.hoje.isoformat())
    [item] = coletor.downloads(busca)
    lab.m.relogio.agora += timedelta(days=1)
    assert coletor.downloads(busca) == []
    assert _codigo(coletor.baixar(busca, item["candidato_id"])) == "canal-nao-autorizado"
    lab.m.relogio.agora -= timedelta(days=1)

    fonte = _canais(lab)[canal]["fonte_id"]
    [licenca] = lab.admin.get(f"{LAB}/fontes/{fonte}/licencas").json()
    lab.admin.post(f"{LAB}/licencas/{licenca['id']}/retirar")
    assert _canais(lab)[canal]["pode_baixar"] is False
    assert _codigo(coletor.baixar(busca, item["candidato_id"])) == "canal-nao-autorizado"


def test_limites_da_rodada(lab: Lab, coletor: Coletor) -> None:
    """Três vídeos por rodada, até 20 minutos cada (LH3); os ajustes mudam os dois."""
    canal, busca = _uc(), coletor.buscar()
    coletor.achados(busca, _achado(canal))
    _autorizar(lab, canal)
    coletor.achados(
        busca,
        _achado(canal, duracao_s=1201),
        _achado(canal, duracao_s=1200),
        _achado(canal, duracao_s=None),
        _achado(canal),
    )
    itens = coletor.downloads(busca)
    assert len(itens) == 3
    r = coletor.pedir("POST", f"/buscas/{busca}/falhas", {"candidato_id": itens[0]["candidato_id"], "falha": "longo"})
    assert r.status_code == 204
    for item in coletor.downloads(busca):
        assert coletor.baixar(busca, item["candidato_id"]).status_code == 200
    assert coletor.downloads(busca) == []
    r = coletor.pedir("POST", f"/buscas/{busca}/falhas", {"candidato_id": itens[1]["candidato_id"], "falha": "outro"})
    assert _codigo(r) == "video-repetido"

    ajustes = lab.admin.get(f"{LAB}/ajustes").json()
    assert ajustes == vars(PADRAO)
    novos = ajustes | {"duracao_maxima_min": 21, "videos_por_rodada": 4}
    for _ in range(2):
        assert lab.admin.client.put(f"{V1}{LAB}/ajustes", json=novos).json() == novos
    assert len(coletor.downloads(busca)) == 1
    r = lab.admin.client.put(f"{V1}{LAB}/ajustes", json=novos | {"reserva_gb": 4})
    assert _codigo(r) == "entrada-invalida"


def test_canal_sem_autorizacao_guarda_so_exemplos(lab: Lab, coletor: Coletor) -> None:
    canal, busca = _uc(), coletor.buscar()
    contagens = coletor.achados(busca, *(_achado(canal) for _ in range(EXEMPLOS + 3)))
    assert contagens == {"canais_novos": 1, "videos_novos": EXEMPLOS}
    assert len(_canais(lab)[canal]["exemplos"]) == EXEMPLOS


def test_video_ja_registrado_nao_e_baixado_de_novo(lab: Lab, coletor: Coletor) -> None:
    youtube_id = _yt()
    lab.video(lab.fonte(), youtube_id=youtube_id)
    canal, busca = _uc(), coletor.buscar()
    assert coletor.achados(busca, _achado(canal, youtube_id=youtube_id)) == {"canais_novos": 1, "videos_novos": 0}


def test_autorizacao_libera_os_videos_do_legado(lab: Lab, coletor: Coletor) -> None:
    """LI8: o que é baixado depois e o que já estava registrado na fonte do canal."""
    canal, busca = _uc(), coletor.buscar()
    novo, antigo = _yt(), _yt()
    lab.no_legado(novo)
    lab.no_legado(antigo)
    coletor.achados(busca, _achado(canal, youtube_id=novo))
    fonte = _autorizar(lab, canal).json()["fonte_id"]
    [item] = coletor.downloads(busca)
    coletor.baixar(busca, item["candidato_id"])
    lab.video(fonte, youtube_id=antigo)
    videos = {v["youtube_id"]: v for v in lab.admin.get(f"{LAB}/videos").json()}
    assert videos[novo]["pode_treinar"] is True
    assert videos[antigo]["motivos"] == ["bloqueado-no-legado", "sem-licenca"]
    _autorizar(lab, canal)
    videos = {v["youtube_id"]: v for v in lab.admin.get(f"{LAB}/videos").json()}
    assert videos[antigo]["pode_treinar"] is True


# --- Canais colados -----------------------------------------------------------------------------------------------


def test_colar_canal(lab: Lab, coletor: Coletor) -> None:
    canal = _uc()
    r = lab.admin.post(f"{LAB}/canais", {"endereco": f"https://www.youtube.com/channel/{canal}/videos"})
    assert r.status_code == 201 and (r.json()["youtube_id"], r.json()["situacao"]) == (canal, "aguardando")
    assert _codigo(lab.admin.post(f"{LAB}/canais", {"endereco": f"youtube.com/channel/{canal}"})) == "canal-repetido"
    # O apelido em japonês chega codificado do navegador.
    r = lab.admin.post(f"{LAB}/canais", {"endereco": "https://youtube.com/@%E5%89%A3%E9%81%93?si=x"})
    assert (r.json()["youtube_id"], r.json()["apelido"]) == (None, "@剣道")
    assert _codigo(_autorizar(lab, "@剣道")) == "canal-nao-identificado"
    for endereco in (
        "https://example.org/@canal",
        "https://youtube.com.example.org/@canal",
        "https://www.youtube.com/watch?v=ficticio001",
        "https://www.youtube.com/channel/curto",
        "@canal",
    ):
        assert _codigo(lab.admin.post(f"{LAB}/canais", {"endereco": endereco})) == "canal-invalido", endereco


def test_identificar_o_canal_colado(lab: Lab, coletor: Coletor) -> None:
    lab.admin.post(f"{LAB}/canais", {"endereco": "https://www.youtube.com/@Novo"})
    lab.admin.post(f"{LAB}/canais", {"endereco": "https://www.youtube.com/@conhecido"})
    lab.admin.post(f"{LAB}/buscas")
    trabalho = coletor.trabalho()
    assert trabalho is not None and trabalho["autorizados"] == []
    ids = {c["apelido"]: c["id"] for c in trabalho["a_identificar"]}
    assert set(ids) == {"@novo", "@conhecido"}
    busca, conhecido, novo = trabalho["busca_id"], _uc(), _uc()
    coletor.achados(busca, _achado(conhecido, canal_nome="Já conhecido"))

    def identificar(apelido: str, youtube_id: str) -> httpx.Response:
        corpo = {"youtube_id": youtube_id, "nome": "Nome real"}
        return coletor.pedir("POST", f"/buscas/{busca}/canais/{ids[apelido]}/identificar", corpo)

    assert identificar("@novo", novo).status_code == 204
    assert _codigo(identificar("@novo", novo)) == "canal-ja-identificado"
    assert identificar("@conhecido", conhecido).status_code == 204
    canais = _canais(lab)
    assert {(c["youtube_id"], c["apelido"], c["nome"]) for c in canais.values()} == {
        (novo, "@novo", "Nome real"),
        (conhecido, "@conhecido", "Já conhecido"),
    }


def test_apagar_a_fonte_devolve_o_canal_a_espera(lab: Lab, coletor: Coletor) -> None:
    autorizado, rejeitado, busca = _uc(), _uc(), coletor.buscar()
    coletor.achados(busca, _achado(autorizado), _achado(rejeitado))
    for canal in (autorizado, rejeitado):
        _autorizar(lab, canal)
    lab.admin.post(f"{LAB}/canais/{_canais(lab)[rejeitado]['id']}/rejeitar")
    for canal in (autorizado, rejeitado):
        assert lab.admin.delete(f"{LAB}/fontes/{_canais(lab)[canal]['fonte_id']}").status_code == 204
    canais = _canais(lab)
    assert (canais[autorizado]["situacao"], canais[autorizado]["fonte_id"]) == ("aguardando", None)
    assert (canais[rejeitado]["situacao"], canais[rejeitado]["fonte_id"]) == ("rejeitado", None)
    assert _autorizar(lab, autorizado).json()["pode_baixar"] is True


# --- Buscas e chave -----------------------------------------------------------------------------------------------


def test_uma_busca_por_vez_e_cancelar(lab: Lab) -> None:
    assert _codigo(lab.admin.post(f"{LAB}/buscas")) == "coletor-sem-chave"
    coletor = Coletor(lab)
    assert coletor.trabalho() is None
    busca = coletor.buscar()
    assert _codigo(lab.admin.post(f"{LAB}/buscas")) == "busca-aberta"
    trabalho = coletor.trabalho()
    assert trabalho is not None and trabalho["busca_id"] == busca  # continua a mesma

    r = lab.admin.post(f"{LAB}/buscas/{busca}/cancelar")
    assert r.json()["situacao"] == "cancelada"
    assert _codigo(lab.admin.post(f"{LAB}/buscas/{busca}/cancelar")) == "busca-encerrada"
    for metodo, caminho, corpo in (
        ("POST", "achados", {"achados": [_achado(_uc())]}),
        ("GET", "downloads", None),
        ("GET", "conta", None),
        ("POST", "encerrar", {}),
    ):
        assert _codigo(coletor.pedir(metodo, f"/buscas/{busca}/{caminho}", corpo)) == "busca-encerrada"

    agendada = coletor.trabalho(agendada=True)
    assert agendada is not None and agendada["ajustes"] == vars(PADRAO) and agendada["tem_conta"] is False
    r = coletor.pedir("POST", f"/buscas/{agendada['busca_id']}/encerrar", {"aviso": "youtube-recusou"})
    assert (r.json()["situacao"], r.json()["aviso"]) == ("interrompida", "youtube-recusou")
    assert [b["situacao"] for b in lab.admin.get(f"{LAB}/buscas").json()].count("interrompida") == 1


def test_chave_do_coletor(lab: Lab) -> None:
    vazio = {"tem_chave": False, "criada_em": None, "usada_em": None}
    assert lab.admin.get(f"{LAB}/coletor").json() == vazio
    assert _codigo(lab.admin.delete(f"{LAB}/coletor/chave")) == "nao-encontrado"
    coletor = Coletor(lab)
    antiga = coletor.chave
    assert lab.admin.get(f"{LAB}/coletor").json()["usada_em"] is None
    assert coletor.trabalho() is None
    assert lab.admin.get(f"{LAB}/coletor").json()["usada_em"] is not None
    # Só o resumo fica no banco.
    guardado = json.dumps(lab.m.sql("SELECT to_jsonb(c) FROM app.lab_coletor AS c"), default=str)
    assert antiga not in guardado

    nova = coletor.nova_chave()
    coletor.chave = antiga
    r = coletor.pedir("POST", "/buscas/proxima", {})
    assert (r.status_code, _codigo(r)) == (401, "chave-invalida")
    coletor.chave = nova
    assert coletor.trabalho() is None
    # Quem deixa de ser administrador, ou é suspenso, perde a chave junto.
    lab.m.sql("DELETE FROM app.administrador_plataforma WHERE usuario_id = :u", u=lab.admin.id)
    assert coletor.pedir("POST", "/buscas/proxima", {}).status_code == 401
    lab.m.sql("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)", u=lab.admin.id)
    assert coletor.trabalho() is None
    lab.m.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=lab.admin.id)
    assert coletor.pedir("POST", "/buscas/proxima", {}).status_code == 401
    lab.m.sql("UPDATE app.usuario SET situacao = 'ativa' WHERE id = :u", u=lab.admin.id)
    assert lab.admin.delete(f"{LAB}/coletor/chave").status_code == 204
    assert coletor.pedir("POST", "/buscas/proxima", {}).status_code == 401


def test_a_chave_so_abre_as_rotas_do_coletor(lab: Lab, coletor: Coletor) -> None:
    cabecalho = {"Authorization": f"Bearer {coletor.chave}"}
    for caminho in ("/me", f"{LAB}/canais", f"{LAB}/conta", f"{LAB}/videos"):
        assert coletor.cliente.get(V1 + caminho, headers=cabecalho).status_code == 401
    # A sessão do administrador não vale aqui, e as duas credenciais juntas são recusadas.
    proxima = f"{COLETOR}/buscas/proxima"
    assert _codigo(lab.admin.client.post(proxima, json={})) == "chave-invalida"
    r = lab.admin.client.post(proxima, json={}, headers=cabecalho)
    assert (r.status_code, _codigo(r)) == (400, "credencial-ambigua")
    for valor in ("Bearer ", "Bearer errada", f"Basic {coletor.chave}"):
        assert coletor.cliente.post(proxima, json={}, headers={"Authorization": valor}).status_code == 401


# --- Conta de download (LJ) ---------------------------------------------------------------------------------------


def _cookies(
    lab: Lab, validade: timedelta = timedelta(days=30), nomes: tuple[str, ...] = ("LOGIN_INFO", "SAPISID")
) -> str:
    fim = int((lab.m.relogio.agora + validade).timestamp())
    linhas = [f"#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t{fim}\t{nome}\t{SEGREDO}" for nome in nomes]
    linhas.append(f".example.org\tTRUE\t/\tTRUE\t{fim}\toutro\tvalor-de-outro-site")
    return "\n".join(["# Netscape HTTP Cookie File", *linhas])


def _guardar(lab: Lab, texto: str, **mudancas: object) -> httpx.Response:
    corpo = {"cookies": texto, "conta_separada": True} | mudancas
    return lab.admin.client.put(f"{V1}{LAB}/conta", json=corpo)


def test_cookies_so_saem_para_o_coletor(lab: Lab, coletor: Coletor, capsys: pytest.CaptureFixture[str]) -> None:
    r = _guardar(lab, _cookies(lab))
    assert r.status_code == 200 and (r.json()["guardada"], r.json()["situacao"]) == (True, "nao-testada"), r.text
    respostas = [r.text, lab.admin.get(f"{LAB}/conta").text]
    # Cifrados no banco, sem o valor em claro.
    [(guardado,)] = lab.m.sql("SELECT cookies FROM app.lab_conta")
    assert SEGREDO.encode() not in bytes(guardado) and b"youtube" not in bytes(guardado)

    canal, busca = _uc(), coletor.buscar()
    coletor.achados(busca, _achado(canal))
    # Sem nenhum canal autorizado, nem o coletor os recebe (LJ1).
    assert _codigo(coletor.pedir("GET", f"/buscas/{busca}/conta")) == "canal-nao-autorizado"
    _autorizar(lab, canal)
    r = coletor.pedir("GET", f"/buscas/{busca}/conta")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert r.json()["cookies"].count(SEGREDO) == 2 and "outro-site" not in r.json()["cookies"]

    assert coletor.pedir("POST", f"/buscas/{busca}/conta/resultado", {"funcionou": False}).status_code == 204
    r = lab.admin.get(f"{LAB}/conta")
    assert r.json()["situacao"] == "recusada" and r.json()["situacao_em"] is not None
    respostas.append(r.text)
    # Trocar volta a "não testada"; apagar some com a linha.
    assert _guardar(lab, _cookies(lab)).json() | {"enviada_em": None} == {
        "guardada": True,
        "enviada_em": None,
        "situacao": "nao-testada",
        "situacao_em": None,
    }
    assert lab.admin.delete(f"{LAB}/conta").status_code == 204
    assert lab.m.sql("SELECT count(*) FROM app.lab_conta") == [(0,)]
    assert lab.admin.get(f"{LAB}/conta").json()["guardada"] is False
    for r in (
        lab.admin.delete(f"{LAB}/conta"),
        coletor.pedir("GET", f"/buscas/{busca}/conta"),
        coletor.pedir("POST", f"/buscas/{busca}/conta/resultado", {"funcionou": True}),
    ):
        assert _codigo(r) == "nao-encontrado"

    assert not any(SEGREDO in texto for texto in respostas)
    assert {"laboratorio.conta_guardada", "laboratorio.conta_entregue", "laboratorio.conta_apagada"} <= set(_acoes(lab))
    auditoria = json.dumps(lab.m.sql("SELECT to_jsonb(a) FROM app.auditoria AS a"), default=str)
    saida = capsys.readouterr()
    for texto in (auditoria, saida.out, saida.err):
        assert SEGREDO not in texto and coletor.chave not in texto


def test_cookies_recusados_nao_aparecem_no_erro(lab: Lab) -> None:
    casos: list[tuple[str, dict[str, object], str]] = [
        (SEGREDO, {}, "cookies-invalidos"),
        (_cookies(lab, nomes=("PREF",)), {}, "cookies-sem-conta"),
        (_cookies(lab, validade=timedelta(days=-1)), {}, "cookies-vencidos"),
        (_cookies(lab), {"conta_separada": False}, "entrada-invalida"),
        (SEGREDO * 40_000, {}, "entrada-invalida"),
    ]
    for texto, mudancas, codigo in casos:
        r = _guardar(lab, texto, **mudancas)
        assert (r.status_code, _codigo(r)) == (422, codigo)
        assert SEGREDO not in r.text
    assert lab.m.sql("SELECT count(*) FROM app.lab_conta") == [(0,)]


# --- Regulamentos e acesso ----------------------------------------------------------------------------------------


def test_regulamento_avisa_quando_muda(lab: Lab, coletor: Coletor) -> None:
    def conferir(sha: str, codigo: str = "fik-regras-2021") -> httpx.Response:
        return coletor.pedir("PUT", f"/regulamentos/{codigo}", {"sha256": sha, "tamanho_bytes": 10})

    sha = _sha()
    assert conferir(sha).json()["mudou_em"] is None
    assert conferir(sha).json()["mudou_em"] is None
    assert conferir(_sha()).json()["mudou_em"] is not None
    assert conferir(sha, "outro").status_code == 422
    [lido] = lab.admin.get(f"{LAB}/regulamentos").json()
    assert lido["codigo"] == "fik-regras-2021" and lido["mudou_em"] is not None


def test_so_o_administrador(lab: Lab, coletor: Coletor) -> None:
    comum: Pessoa = lab.m.pessoa("comum")
    for caminho in ("canais", "buscas", "ajustes", "coletor", "conta", "regulamentos"):
        r = comum.get(f"{LAB}/{caminho}")
        assert (r.status_code, _codigo(r)) == (403, "sem-permissao")
    assert (
        _codigo(comum.client.put(f"{V1}{LAB}/conta", json={"cookies": "x", "conta_separada": True})) == "sem-permissao"
    )
