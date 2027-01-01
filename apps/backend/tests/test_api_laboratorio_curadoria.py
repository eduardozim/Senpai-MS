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
from senpai_backend.laboratorio.curadoria import Valor, casar, sortear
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


# --- API -------------------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_responder_tira_da_fila_e_mostra_os_motivos_so_depois(lab: LabCuradoria) -> None:
    extracao, outra = lab.com_golpes(), lab.com_golpes((60,), ())
    fila = lab.fila(extracao, outra, str(uuid.uuid4()))
    assert (len(fila["golpes"]), fila["faltam"], fila["respondidos"], fila["ultimas"], fila["peso"]) == (3, 3, 0, [], 2)
    ids = [g["sugestao_id"] for g in fila["golpes"]]
    assert ids == sorted(ids) and {g["extracao_id"] for g in fila["golpes"]} == {extracao, outra}
    assert set(fila["golpes"][0]) == {
        "sugestao_id", "extracao_id", "lutador", "lado", "inicio_ms", "impacto_ms", "fim_ms", "tecnica"
    }  # fmt: skip
    assert lab.fila(outra)["faltam"] == 1
    assert lab.fila()["golpes"] == []

    [golpe] = [g for g in lab.fila(extracao)["golpes"] if g["lutador"] == 1]
    r = lab.responder(golpe["sugestao_id"], {"resposta": "ippon", "lutador": 2, "tecnica": "KOTE"})
    assert r.status_code == 201, r.text
    dada = r.json()
    assert (dada["resposta"], dada["lutador"], dada["lado"], dada["tecnica"]) == ("ippon", 2, "shiro", "KOTE")
    assert (dada["golpe"], golpe["tecnica"], dada["motivos"], dada["treina"]) == (golpe, "MEN", [], True)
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
