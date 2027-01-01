"""Revisão dos golpes contra o PostgreSQL (F09 entrega 3, #322, #332, #334, #336 e #338), com as pessoas sintéticas dos lutadores."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, get_args

import httpx
import pytest
from test_api_dojos import Mundo, _codigo
from test_api_laboratorio import LAB
from test_api_laboratorio_lutadores import LabLutadores, cena, mundo  # noqa: F401 (fixture)

from senpai_backend.laboratorio import curadoria
from senpai_backend.laboratorio.curadoria import (
    Dita,
    Lance,
    Resumo,
    Valor,
    agrupar,
    casar,
    conferir,
    falta_responder,
    na_amostra,
    treina,
)
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.laboratorio.lutadores import Lutadores
from senpai_backend.laboratorio.regras import peso_do_dan
from senpai_backend.models.laboratorio import ANSWERS, LabResposta, LabSugestao

IPPON: dict[str, Any] = {"resposta": "ippon", "lutador": 1, "tecnica": "MEN"}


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
        # As pessoas da cena só mexem uma mão, longe uma da outra: o filtro não as acharia prováveis.
        self.m.sql("UPDATE app.lab_sugestao SET provavel = true")
        lista: list[dict[str, Any]] = r.json()
        return lista

    def fila(self, *extracoes: str) -> dict[str, Any]:
        r = self.admin.post(f"{LAB}/curadoria/fila", {"extracoes": list(extracoes)})
        assert r.status_code == 200, r.text
        corpo: dict[str, Any] = r.json()
        return corpo

    def responder(
        self, lance: dict[str, Any], *golpes: dict[str, Any], ditas: str | list[str] = "nao-golpe", **extra: Any
    ) -> httpx.Response:
        """`ditas`: o que a pessoa disse de cada sugestão, ou de todas."""
        ids = [s["sugestao_id"] for s in lance["sugestoes"]]
        lista = [ditas] * len(ids) if isinstance(ditas, str) else ditas
        dados = {
            "extracao_id": lance["extracao_id"],
            "sugestoes": [{"sugestao_id": i, "resposta": r} for i, r in zip(ids, lista, strict=True)],
            "golpes": list(golpes),
        }
        return self.admin.post(f"{LAB}/curadoria/lances", dados | extra)

    def guardadas(self) -> list[Any]:
        """As respostas que ninguém corrigiu, na ordem do vídeo."""
        return self.m.sql(
            "SELECT r.resposta, r.lutador_sugerido, r.lutador FROM app.lab_resposta r "
            "WHERE NOT EXISTS (SELECT 1 FROM app.lab_resposta n WHERE n.substitui_id = r.id) "
            "ORDER BY r.impacto_ms, r.lutador_sugerido"
        )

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


def _sugestao(n: int, ms: float, lutador: int = 1, provavel: bool | None = True) -> LabSugestao:
    return LabSugestao(id=uuid.UUID(int=n), extracao_id=VIDEO, lutador=lutador, impacto_ms=ms, provavel=provavel)


def _golpe(ms: float, lutador: int = 1) -> dict[str, Any]:
    return {"ms": ms, "resposta": "ippon", "lutador": lutador, "tecnica": "MEN"}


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
    assert set(casar(novas, [resposta])) == {uuid.UUID(int=n) for n in casa}


def test_cada_resposta_vale_para_um_golpe_so() -> None:
    novas = [_sugestao(1, 1000), _sugestao(2, 1100, 2)]
    assert set(casar(novas, [_resposta(50, 1000, 1, 2)])) == {uuid.UUID(int=1)}
    assert set(casar(novas, [_resposta(50, 1000, 1, 1), _resposta(51, 1000, 1, 1)])) == {uuid.UUID(int=1)}


def test_sugestoes_proximas_viram_um_lance() -> None:
    """LX2 a LX4: as prováveis fazem o lance; a pouco provável entra no vizinho ou fica à parte."""
    lances = agrupar(
        [
            _sugestao(1, 1000),
            _sugestao(2, 2500, 2, None),  # no limite, e ainda sem avaliação: conta como provável
            _sugestao(3, 4001),
            _sugestao(4, 5501, 2, False),  # entra no vizinho, sem esticar o lance
            _sugestao(5, 7000, 1, False),
            _sugestao(6, 7200, 2, False),
            _sugestao(7, 200, 2, False),
        ]
    )
    assert [([s.id.int for s in x.sugestoes], x.provavel) for x in lances] == [
        ([7, 1, 2], True),
        ([3, 4], True),
        ([5, 6], False),
    ]
    assert agrupar([]) == []


def test_o_lance_tem_tamanho_maximo() -> None:
    tamanhos = [len(x.sugestoes) for x in agrupar([_sugestao(n, n * 1000) for n in range(1, 11)])]
    assert tamanhos == [7, 3]


def test_o_que_ja_foi_visto_nao_e_perguntado_de_novo() -> None:
    """LX7: conta a resposta e o golpe confirmado perto, de qualquer lutador."""
    a, b, c = _sugestao(1, 1000), _sugestao(2, 2000, 2), _sugestao(3, 2900, 1, False)
    lance = Lance([a, b, c], provavel=True)
    nao = _resposta(50, 1000, 1, None, de=1)
    assert falta_responder(lance, {}, [])
    assert falta_responder(lance, {a.id: nao}, [])
    assert not falta_responder(lance, {a.id: nao}, [_resposta(51, 1500, 1, 1)])
    assert falta_responder(lance, {a.id: nao}, [_resposta(51, 1499, 1, 1)])
    # Num lance provável, a pouco provável não faz perguntar; num guardado, faz.
    assert not falta_responder(lance, {a.id: nao, b.id: nao}, [])
    assert falta_responder(Lance([c], provavel=False), {}, [])


@pytest.mark.parametrize(
    ("dita", "golpes", "esperado"),
    [
        ("nao-golpe", [], True),
        ("nao-golpe", [(3000, 1)], False),  # no limite de 1 s
        ("nao-golpe", [(3001, 1), (2000, 2)], True),  # longe, e do outro lutador
        ("descartar", [], False),
        ("golpe", [], False),  # quem treina é a marca do golpe
    ],
)
def test_sem_golpe_perto_de_um_golpe_nao_treina(dita: Dita, golpes: list[tuple[float, int]], esperado: bool) -> None:
    """LY7."""
    respostas = [_resposta(50 + i, ms, 1, quem) for i, (ms, quem) in enumerate(golpes)]
    assert treina(_sugestao(1, 2000), dita, respostas) is esperado


def test_um_em_cada_cinco_lances_guardados_aparece() -> None:
    assert sum(na_amostra(Lance([_sugestao(n, 0)], provavel=False)) for n in range(100)) == 20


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
def test_um_lance_sem_golpe_sai_da_fila_com_uma_resposta_so(lab: LabCuradoria) -> None:
    extracao, outra = lab.com_golpes((60, 110), (80,)), lab.com_golpes((60,), ())
    fila = lab.fila(extracao, outra, str(uuid.uuid4()))
    assert (fila["faltam"], fila["respondidos"], fila["guardados"], fila["ultimos"], fila["peso"]) == (2, 0, 0, [], 2)
    ids = [x["id"] for x in fila["lances"]]
    assert ids == sorted(ids) and {x["extracao_id"] for x in fila["lances"]} == {extracao, outra}
    assert lab.fila()["lances"] == []

    lab.m.sql("UPDATE app.lab_sugestao SET motivos = '[\"golpes-simultaneos\"]' WHERE lutador = 2")
    [lance] = lab.fila(extracao)["lances"]
    assert [(s["lutador"], s["lado"]) for s in lance["sugestoes"]] == [(1, "aka"), (2, "shiro"), (1, "aka")]
    assert set(lance["sugestoes"][0]) == {"sugestao_id", "impacto_ms", "lutador", "lado", "resposta", "treina"}
    assert (lance["golpes"], lance["respondido"], lance["motivos"]) == ([], False, [])
    r = lab.responder(lance)
    assert r.status_code == 201, r.text
    # Os motivos da dúvida só vêm agora (LS4).
    ditas = [s | {"resposta": "nao-golpe", "treina": True} for s in lance["sugestoes"]]
    assert r.json() == lance | {"sugestoes": ditas, "respondido": True, "motivos": ["golpes-simultaneos"]}
    assert lab.guardadas() == [("nao-golpe", 1, None), ("nao-golpe", 2, None), ("nao-golpe", 1, None)]
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], fila["ultimos"]) == (0, 1, [r.json()])
    # Repetir não cria outra resposta.
    assert lab.responder(lance).status_code == 201
    assert lab.m.sql("SELECT graduacao, revisor_id::text, count(*) FROM app.lab_resposta GROUP BY 1, 2") == [
        ("dan2", str(lab.admin.id), 3)
    ]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.golpe_respondido'") == [(3,)]


@pytest.mark.postgres
def test_um_lance_com_golpes(lab: LabCuradoria) -> None:
    """LY2 a LY7: cada golpe no instante que a pessoa escolheu, e cada sugestão com o que ela disse."""
    extracao = lab.com_golpes((60, 110), (80,))
    [lance] = lab.fila(extracao)["lances"]
    um, dois, tres = (s["impacto_ms"] for s in lance["sugestoes"])
    # O terceiro golpe fica ao lado de uma sugestão que a pessoa disse que não foi: não responde a ela.
    golpes = (_golpe(um + 100), _golpe(dois + 500, 2), _golpe(tres - 200))
    r = lab.responder(lance, *golpes, ditas=["golpe", "golpe", "nao-golpe"])
    assert r.status_code == 201, r.text
    assert [(g["ms"], g["lado"]) for g in r.json()["golpes"]] == [
        (um + 100, "aka"), (dois + 500, "shiro"), (tres - 200, "aka")
    ]  # fmt: skip
    assert [(s["resposta"], s["treina"]) for s in r.json()["sugestoes"]] == [
        ("golpe", False), ("descartar", False), ("nao-golpe", False)
    ]  # fmt: skip
    assert sorted(lab.guardadas(), key=str) == sorted(
        [("ippon", 1, 1), ("ippon", None, 1), ("nao-golpe", 1, None), ("ippon", None, 2), ("descartar", 2, None)], key=str
    )
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["ultimos"]) == (0, [r.json()])
    assert lab.marcas(extracao)[0]["golpes"] == r.json()["golpes"]
    # Um golpe igual a outro, ou fora do vídeo, não guarda nada.
    assert _codigo(lab.responder(lance, _golpe(um + 2000), _golpe(um + 100))) == "golpe-ja-marcado"
    assert _codigo(lab.responder(lance, _golpe(6000))) == "instante-invalido"
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(5,)]


@pytest.mark.postgres
def test_responder_de_novo_corrige_e_guarda_a_antiga(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    [lance] = lab.fila(extracao)["lances"]
    assert lab.responder(lance, ditas="descartar").status_code == 201
    assert lab.guardadas() == [("descartar", 1, None)]
    lab.graduar("dan1")
    assert lab.responder(lance).status_code == 201
    assert lab.fila(extracao)["peso"] is None
    [golpe] = lab.responder(lance, _golpe(lance["sugestoes"][0]["impacto_ms"]), ditas="golpe").json()["golpes"]
    assert lab.guardadas() == [("ippon", 1, 1)]
    assert lab.m.sql("SELECT resposta, graduacao FROM app.lab_resposta ORDER BY criada_em") == [
        ("descartar", "dan2"), ("nao-golpe", "dan1"), ("ippon", "dan1")
    ]  # fmt: skip
    # O golpe confirmado só muda por ele mesmo; apagado, o lance pode ser dito sem golpe.
    assert lab.responder(lance).json()["golpes"] == [golpe]
    assert lab.apagar(golpe["id"]).status_code == 201
    assert lab.responder(lance).json()["golpes"] == []
    assert lab.guardadas() == [("nao-golpe", 1, None)]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.resposta_corrigida'") == [(4,)]


@pytest.mark.postgres
def test_os_lances_com_golpe_da_primeira_versao_voltam(lab: LabCuradoria, monkeypatch: pytest.MonkeyPatch) -> None:
    """LY8: já preenchidos, antes dos outros; salvos, não voltam mais, e a resposta antiga fica."""
    extracao, sem = lab.com_golpes((60, 110), (80,)), lab.com_golpes((60,), ())
    antigo = next(x for x in lab.fila(extracao, sem)["lances"] if x["extracao_id"] == extracao)
    um = antigo["sugestoes"][0]["impacto_ms"]
    lab.responder(antigo, _golpe(um), ditas=["golpe", "nao-golpe", "nao-golpe"])
    lab.responder(lab.fila(sem)["lances"][0])
    novo = lab.com_golpes()
    assert lab.fila(extracao, sem)["faltam"] == 0
    lab.m.relogio.agora += timedelta(seconds=10)
    de, ate = curadoria.PRIMEIRA_VERSAO[0], lab.m.relogio.agora
    monkeypatch.setattr(curadoria, "PRIMEIRA_VERSAO", (de, ate))
    fila = lab.fila(extracao, sem, novo)
    # O que foi dito sem golpe por um clique não volta.
    assert (fila["faltam"], fila["respondidos"]) == (3, 1)
    lance = fila["lances"][0]
    assert (lance["id"], lance["conferir"], lance["respondido"]) == (antigo["id"], True, False)
    assert [s["resposta"] for s in lance["sugestoes"]] == ["golpe", "nao-golpe", "nao-golpe"]
    assert len(lance["golpes"]) == 1
    r = lab.responder(lance, ditas=["golpe", "nao-golpe", "nao-golpe"])
    assert (r.json()["conferir"], r.json()["respondido"]) == (False, True)
    assert (lab.fila(extracao, sem)["faltam"], len(lab.guardadas())) == (0, 4)
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta WHERE criada_em < :ate", ate=ate) == [(4,)]
    assert not curadoria.da_primeira_versao(LabResposta(criada_em=ate))


@pytest.mark.postgres
def test_os_pouco_provaveis_ficam_guardados_e_uma_parte_aparece(
    lab: LabCuradoria, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LX3 e LX4: a tela não distingue o da amostra; a avaliação é feita ao abrir a fila."""
    extracao = lab.com_golpes()
    monkeypatch.setattr(curadoria, "AMOSTRA", 2**200)
    lab.m.sql("UPDATE app.lab_sugestao SET provavel = NULL")
    fila = lab.fila(extracao)
    assert (fila["lances"], fila["faltam"], fila["guardados"]) == ([], 0, 2)
    assert lab.m.sql("SELECT DISTINCT provavel FROM app.lab_sugestao") == [(False,)]
    monkeypatch.setattr(curadoria, "AMOSTRA", 1)
    fila = lab.fila(extracao)
    assert (len(fila["lances"]), fila["guardados"]) == (2, 0)
    assert all("provavel" not in x for x in fila["lances"])


@pytest.mark.postgres
def test_sem_as_poses_a_sugestao_aparece_sem_avaliacao(lab: LabCuradoria, monkeypatch: pytest.MonkeyPatch) -> None:
    extracao = lab.com_golpes()
    lab.m.sql("UPDATE app.lab_sugestao SET provavel = NULL")

    def ilegivel(*_: Any) -> Any:
        raise ErroLaboratorio("poses-ilegiveis")

    monkeypatch.setattr(Lutadores, "_ler_quadros", ilegivel)
    assert lab.fila(extracao)["faltam"] == 2
    assert lab.m.sql("SELECT DISTINCT provavel FROM app.lab_sugestao") == [(None,)]


@pytest.mark.postgres
def test_no_maximo_cem_por_vez(lab: LabCuradoria, monkeypatch: pytest.MonkeyPatch) -> None:
    assert curadoria.LANCES_POR_VEZ == 100
    monkeypatch.setattr(curadoria, "LANCES_POR_VEZ", 1)
    fila = lab.fila(lab.com_golpes())
    assert (len(fila["lances"]), fila["faltam"]) == (1, 2)


@pytest.mark.postgres
@pytest.mark.parametrize(
    "extra",
    [
        {"sugestoes": [{"sugestao_id": str(uuid.uuid4()), "resposta": "ippon"}]},
        {"sugestoes": [{"sugestao_id": str(uuid.uuid4())}]},
        {"sugestoes": []},
        {"golpes": [_golpe(1000) | {"lutador": None}]},
        {"golpes": [_golpe(1000) | {"resposta": "nao-golpe"}]},
        {"golpes": [_golpe(1000) | {"tecnica": "GYAKU"}]},
        {"golpes": [_golpe(-1)]},
    ],
)
def test_resposta_incoerente_e_recusada(lab: LabCuradoria, extra: dict[str, Any]) -> None:
    lance = {"extracao_id": str(uuid.uuid4()), "sugestoes": [{"sugestao_id": str(uuid.uuid4())}]}
    assert _codigo(lab.responder(lance, **extra)) == "entrada-invalida"


@pytest.mark.postgres
def test_refazer_o_acompanhamento_nao_perde_a_resposta(lab: LabCuradoria) -> None:
    """LS9: vale para a sugestão nova do mesmo golpe; trocados os lados, o lance volta à fila."""
    extracao = lab.com_golpes()
    um, dois = sorted(lab.fila(extracao)["lances"], key=lambda x: x["sugestoes"][0]["lutador"])
    assert lab.responder(um).status_code == 201
    assert lab.acao(extracao, "refazer").status_code == 200
    # Enquanto o acompanhamento não termina, o vídeo sai da fila.
    assert lab.fila(extracao)["lances"] == []
    assert _codigo(lab.responder(dois)) == "acompanhamento-aberto"
    lab.sugerir(extracao)
    assert _codigo(lab.responder(dois)) == "sugestao-substituida"
    fila = lab.fila(extracao)
    [novo], [feito] = fila["lances"], fila["ultimos"]
    assert novo["sugestoes"][0]["lutador"] == 2 and novo["id"] != dois["id"]
    # A resposta antiga também se corrige, pela sugestão nova.
    assert lab.responder(feito, ditas="descartar").status_code == 201
    assert lab.guardadas() == [("descartar", 1, None)]

    lab.lados(extracao, 0, 0, 2)
    lab.sugerir(extracao)
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"]) == (2, 0)
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(2,)]


@pytest.mark.postgres
def test_so_entra_video_pronto_e_com_licenca(lab: LabCuradoria) -> None:
    """LS10 e LS12: sem os lados ditos, sem licença ou retirado, fica fora; as respostas ficam no histórico."""
    extracao = lab.com_golpes((60,), ())
    [lance] = lab.fila(extracao)["lances"]
    lab.m.sql("UPDATE app.lab_acompanhamento SET trechos = jsonb_set(trechos, '{0,lados}', 'null')")
    assert lab.fila(extracao)["faltam"] == 0
    assert _codigo(lab.responder(lance)) == "acompanhamento-aberto"
    lab.lados(extracao, 0, 0, None)
    # "Não dá para ver a fita" é uma resposta: entra, sem o lado.
    [lance] = lab.fila(extracao)["lances"]
    assert lance["sugestoes"][0]["lado"] is None
    assert lab.responder(lance).status_code == 201

    assert lab.admin.post(f"{LAB}/licencas/{lab.id_licenca}/retirar").status_code == 200
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], fila["ultimos"]) == (0, 0, [])
    assert _codigo(lab.responder(lance)) == "extracao-bloqueada"
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta") == [(1,)]
    assert _codigo(lab.responder(lance | {"extracao_id": str(uuid.uuid4())})) == "nao-encontrado"


@pytest.mark.postgres
def test_so_o_administrador(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    [lance] = lab.fila(extracao)["lances"]
    outra = lab.m.pessoa("gestor")
    dados = {"extracao_id": extracao, "sugestoes": [{"sugestao_id": lance["id"], "resposta": "nao-golpe"}], "golpes": []}
    assert _codigo(outra.post(f"{LAB}/curadoria/fila", {"extracoes": []})) == "sem-permissao"
    assert _codigo(outra.post(f"{LAB}/curadoria/lances", dados)) == "sem-permissao"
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
    # Sem sugestão por perto, a fila não muda.
    fila = lab.fila(extracao)
    assert (fila["faltam"], fila["respondidos"], fila["ultimos"]) == (2, 0, [])
    assert lab.m.sql("SELECT sugestao_id, lutador_sugerido, graduacao FROM app.lab_resposta") == [(None, None, "dan2")]
    assert lab.m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'laboratorio.golpe_marcado'") == [(1,)]

    # No mesmo quadro, só o outro lutador; no quadro seguinte, qualquer um.
    assert _codigo(lab.golpear(extracao, 1005, 2)) == "golpe-ja-marcado"
    assert lab.golpear(extracao, 1005, 1).status_code == 201
    assert lab.golpear(extracao, 1008, 2).status_code == 201
    assert [(g["ms"], g["lutador"]) for g in lab.marcas(extracao)[0]["golpes"]] == [(1000, 2), (1005, 1), (1008, 2)]


@pytest.mark.postgres
def test_ni_waza_sao_dois_golpes(lab: LabCuradoria) -> None:
    """LZ4: um Kote-Men em 0,1 s, na mesma sugestão; e refazer o acompanhamento guarda os dois."""
    extracao = lab.com_golpes((60,), ())
    [lance] = lab.fila(extracao)["lances"]
    ms = lance["sugestoes"][0]["impacto_ms"]
    r = lab.responder(lance, _golpe(ms) | {"tecnica": "KOTE"}, _golpe(ms + 100), ditas="golpe")
    assert r.status_code == 201, r.text
    assert [(g["ms"], g["tecnica"]) for g in r.json()["golpes"]] == [(ms, "KOTE"), (ms + 100, "MEN")]
    assert lab.guardadas() == [("ippon", 1, 1), ("ippon", None, 1)]
    assert lab.acao(extracao, "refazer").status_code == 200
    lab.sugerir(extracao)
    fila = lab.fila(extracao)
    assert (fila["faltam"], [len(x["golpes"]) for x in fila["ultimos"]]) == (0, [2])
    # Corrigir o instante do segundo só não pode levá-lo para o quadro do primeiro.
    segundo = r.json()["golpes"][1]["id"]
    assert _codigo(lab.mudar(segundo, ms)) == "golpe-ja-marcado"
    assert lab.mudar(segundo, ms + 34).status_code == 201


@pytest.mark.postgres
def test_marcar_perto_de_uma_sugestao_responde_a_ela(lab: LabCuradoria) -> None:
    """LW5: sem duplicar; e quem tinha dito que não havia golpe muda a resposta."""
    extracao = lab.com_golpes()
    um, dois = sorted(lab.fila(extracao)["lances"], key=lambda x: x["sugestoes"][0]["lutador"])
    assert lab.golpear(extracao, um["sugestoes"][0]["impacto_ms"] + 300).status_code == 201
    fila = lab.fila(extracao)
    assert (fila["lances"], fila["respondidos"]) == ([dois], 1)

    assert lab.responder(dois).status_code == 201
    assert len(lab.marcas(extracao)[0]["golpes"]) == 1
    assert lab.golpear(extracao, dois["sugestoes"][0]["impacto_ms"] - 50, 2).status_code == 201
    assert lab.guardadas() == [("ippon", 1, 1), ("ippon", 2, 2)]
    assert (lab.fila(extracao)["respondidos"], len(lab.marcas(extracao)[0]["golpes"])) == (2, 2)


@pytest.mark.postgres
def test_sugestao_ja_dada_ao_outro_lutador_nao_recebe_a_marca(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    [sugestao] = lab.fila(extracao)["lances"][0]["sugestoes"]
    [marca] = lab.golpear(extracao, sugestao["impacto_ms"]).json()["golpes"]
    assert lab.mudar(marca["id"], sugestao["impacto_ms"], 2).status_code == 201
    assert lab.golpear(extracao, sugestao["impacto_ms"]).status_code == 201
    assert lab.m.sql("SELECT count(*) FROM app.lab_resposta WHERE sugestao_id IS NULL AND substitui_id IS NULL") == [(1,)]


@pytest.mark.postgres
def test_corrigir_e_apagar_a_marca(lab: LabCuradoria) -> None:
    extracao = lab.com_golpes((60,), ())
    ms = lab.fila(extracao)["lances"][0]["sugestoes"][0]["impacto_ms"]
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
    assert _codigo(lab.mudar(longe["id"], ms)) == "golpe-ja-marcado"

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
    golpes = {s["lutador"]: s for x in lab.fila(extracao)["lances"] for s in x["sugestoes"]}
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
    assert {g["extracao_id"] for g in lab.fila(extracao, outra)["lances"]} == {outra}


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
