"""Lutadores marcados e golpes sugeridos contra o PostgreSQL e uma pasta de objetos (F09 entrega 3, #310 e #312).

Pessoas sintéticas: dois lutadores e um árbitro parados, com golpes no pulso direito. A API conecta com o papel da
aplicação, sujeito ao RLS.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
import senpai_kendo_rules as kr
from poses_sinteticas import PESOS, ndjson_gzip, quadro
from senpai_ai_engine.legacy_adapter import person_to_legacy
from senpai_ai_engine.measured import observed
from senpai_ai_engine.strikes.measured import detect_match_strikes_measured
from senpai_schemas import COCO17_KEYPOINTS, Person, PoseFrame
from sqlalchemy import Engine, text
from test_api_dojos import V1, Mundo, _codigo
from test_api_laboratorio import LAB
from test_api_laboratorio_extracao import LabPoses

from senpai_backend.api.rotas.lutadores import MotivoDuvida, Tecnica
from senpai_backend.armazenamento.local import chave_extracao
from senpai_backend.laboratorio import lutadores
from senpai_backend.midia.config import ConfigMidia
from senpai_backend.models.laboratorio import SUGGESTION_REASONS, SUGGESTION_TECHNIQUES

_Y = (0.06, 0.04, 0.04, 0.05, 0.05, 0.2, 0.2, 0.35, 0.35, 0.48, 0.48, 0.52, 0.52, 0.75, 0.75, 0.97, 0.97)
_X = (0, -0.02, 0.02, -0.04, 0.04, -0.1, 0.1, -0.13, 0.13, -0.12, 0.12, -0.07, 0.07, -0.07, 0.07, -0.07, 0.07)
PULSO = COCO17_KEYPOINTS.index("RIGHT_WRIST")
AKA_X, SHIRO_X, JUIZ_X = 0.25, 0.5, 0.8


def test_contrato_e_banco_tem_os_mesmos_valores() -> None:
    assert get_args(Tecnica) == SUGGESTION_TECHNIQUES
    assert get_args(MotivoDuvida) == SUGGESTION_REASONS


def pessoa(x: float, golpe: float = 0.0) -> dict[str, Any]:
    """`golpe` sobe a mão direita, em frações da imagem."""
    pontos = [
        {"name": nome, "x": x + _X[i] * 0.4, "y": 0.3 + _Y[i] * 0.4 - (golpe if i == PULSO else 0), "conf": 0.9}
        for i, nome in enumerate(COCO17_KEYPOINTS)
    ]
    return {"person_index": 0, "score": 0.9, "bbox": [x - 0.05, 0.3, x + 0.05, 0.7], "keypoints": pontos}


def subida(i: int, no_quadro: int) -> float:
    """A mão sobe em três quadros e desce devagar: um golpe só."""
    passo = i - no_quadro
    if passo < 0:
        return 0.0
    return 0.05 * min(passo + 1, 3) if passo < 3 else max(0.0, 0.15 - 0.004 * (passo - 2))


Cena = Callable[[int], Sequence[dict[str, Any]]]


def cena(
    golpes_1: Sequence[int] = (), golpes_2: Sequence[int] = (), sem_1: range = range(0), sem_2: range = range(0)
) -> Cena:
    def no_quadro(i: int) -> list[dict[str, Any]]:
        um = pessoa(AKA_X, max((subida(i, g) for g in golpes_1), default=0.0))
        dois = pessoa(SHIRO_X, max((subida(i, g) for g in golpes_2), default=0.0))
        return [*([] if i in sem_1 else [um]), *([] if i in sem_2 else [dois]), pessoa(JUIZ_X)]

    return no_quadro


class LabLutadores(LabPoses):
    def pronta(self, no_quadro: Cena, *pedacos: int) -> str:
        """Uma extração concluída, com um pedaço de cada tamanho; devolve o ID dela."""
        self.video_id = video = self.novo()
        extracao = self.aberta(video)
        inicio = 0
        for numero, tamanho in enumerate(pedacos):
            quadros = [
                quadro(i, source_id=video, timestamp_ms=i * 1000 / 30, persons=[
                    p | {"person_index": n} for n, p in enumerate(no_quadro(i))
                ])
                for i in range(inicio, inicio + tamanho)
            ]
            assert self.enviar(extracao, numero, ndjson_gzip(quadros)).status_code == 200
            inicio += tamanho
        assert self.acao(extracao, "concluir", {"pedacos": len(pedacos)}).status_code == 200
        return extracao

    def marcar(self, extracao: str, pedaco: int, posicao: int, *quem: int | None, **extra: Any) -> httpx.Response:
        corpo = {"pedaco": pedaco, "posicao": posicao, "lutadores": list(quem), "lados": "fita"} | extra
        return self.admin.client.put(f"{V1}{LAB}/extracoes/{extracao}/lutadores", json=corpo)

    def lados(self, extracao: str, pedaco: int, posicao: int, aka: int | None) -> httpx.Response:
        corpo = {"pedaco": pedaco, "posicao": posicao, "aka": aka}
        return self.admin.client.put(f"{V1}{LAB}/extracoes/{extracao}/lados", json=corpo)

    def seguir(self, extracao: str) -> dict[str, Any]:
        for _ in range(20):
            r = self.acao(extracao, "acompanhar")
            assert r.status_code == 200, r.text
            corpo: dict[str, Any] = r.json()
            if corpo["situacao"] != "andando":
                return corpo
        raise AssertionError("não terminou")

    def quadros(self, extracao: str, ms: float = 0) -> dict[str, Any]:
        r = self.admin.get(f"{LAB}/extracoes/{extracao}/quadros?ms={ms}")
        assert r.status_code == 200, r.text
        corpo: dict[str, Any] = r.json()
        return corpo

    def trilha(self, extracao: str) -> list[list[int | None]]:
        saida, ms = [], 0.0
        while True:
            lido = self.quadros(extracao, ms)
            saida += [q["lutadores"] for q in lido["quadros"]]
            if lido["proximo_ms"] is None:
                return saida
            ms = lido["proximo_ms"]


@pytest.fixture
def mundo(legado_engine: Engine, papel_app: tuple[str, str], tmp_path: Path) -> Iterator[Mundo]:
    config = ConfigMidia(objetos_dir=tmp_path / "objetos", pesos=frozenset({PESOS}))
    m = Mundo(legado_engine, papel_app, tmp_path, midia=config)
    try:
        yield m
    finally:
        m.app.state.engine.dispose()


@pytest.fixture
def lab(mundo: Mundo) -> LabLutadores:
    return LabLutadores(mundo)


@pytest.mark.postgres
def test_marcar_acompanhar_e_sugerir(lab: LabLutadores, monkeypatch: pytest.MonkeyPatch) -> None:
    """Do clique às sugestões, com a marca no meio do primeiro pedaço e várias chamadas de acompanhamento."""
    monkeypatch.setattr(lutadores, "QUADROS_POR_CHAMADA", 40)
    extracao = lab.pronta(cena(golpes_1=(60,), golpes_2=(130,)), 50, 50, 80)
    assert lab.admin.get(f"{LAB}/acompanhamentos").json() == []

    lido = lab.quadros(extracao, 1000 / 3)
    assert (lido["pedaco"], len(lido["quadros"]), round(lido["proximo_ms"], 1)) == (0, 50, 1666.7)
    assert lido["quadros"][10]["pessoas"][2] == [0.75, 0.3, 0.85, 0.7]
    assert lido["quadros"][10]["lutadores"] == [None, None]

    r = lab.marcar(extracao, 0, 10, 0, 1)
    assert r.status_code == 200, r.text
    assert (r.json()["situacao"], round(r.json()["ate_ms"], 1)) == ("andando", 333.3)
    assert _codigo(lab.acao(extracao, "sugestoes")) == "acompanhamento-aberto"
    assert lab.acao(extracao, "acompanhar").json()["situacao"] == "andando"
    fim = lab.seguir(extracao)
    assert (fim["situacao"], round(fim["ate_ms"], 1), fim["sugestoes_em"]) == ("concluido", 5966.7, None)
    assert lab.trilha(extracao) == [[None, None]] * 10 + [[0, 1]] * 170

    r = lab.acao(extracao, "sugestoes")
    assert r.status_code == 200, r.text
    golpes = r.json()
    assert [(g["lutador"], g["tecnica"], g["motivos"]) for g in golpes] == [(1, "MEN", []), (2, "MEN", [])]
    assert [abs(g["impacto_ms"] - q * 1000 / 30) <= 100 for g, q in zip(golpes, (61, 131), strict=True)] == [True] * 2
    assert lab.m.sql("SELECT DISTINCT regras FROM app.lab_sugestao") == [(kr.__version__,)]
    # De novo, com a trilha igual: as mesmas, sem criar outras.
    assert lab.acao(extracao, "sugestoes").json() == golpes
    assert lab.admin.get(f"{LAB}/extracoes/{extracao}/sugestoes").json() == golpes
    [estado] = lab.admin.get(f"{LAB}/acompanhamentos").json()
    assert estado["extracao_id"] == extracao and estado["sugestoes_em"] is not None
    acoes = [a for (a,) in lab.m.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :e ORDER BY em, id", e=extracao)]
    assert acoes[-2:] == ["laboratorio.lutadores_marcados", "laboratorio.golpes_sugeridos"]


@pytest.mark.postgres
def test_perdido_para_e_a_pessoa_marca_de_novo(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(sem_1=range(30, 60)), 50, 50)
    lab.marcar(extracao, 0, 0, 0, 1)
    parou = lab.seguir(extracao)
    # Visto pela última vez no quadro 29; mais de 500 ms depois, no 44, é dado como perdido.
    assert (parou["situacao"], parou["perdidos"], round(parou["ate_ms"])) == ("perdido", [True, False], 1467)
    assert lab.trilha(extracao)[28:46] == [[0, 1]] * 2 + [[None, 0]] * 15 + [[None, None]]
    assert _codigo(lab.acao(extracao, "sugestoes")) == "acompanhamento-aberto"
    # Chamar de novo não anda sozinho.
    assert lab.acao(extracao, "acompanhar").json() == parou

    # Só o que aparece, enquanto o outro não volta; depois, os dois.
    assert lab.marcar(extracao, 0, 46, None, 0).json()["situacao"] == "andando"
    lab.marcar(extracao, 1, 10, 0, 1)
    fim = lab.seguir(extracao)
    assert fim["situacao"] == "concluido"
    assert [t["perdidos"] for t in fim["trechos"]] == [[True, False], [False, False], [False, False]]
    assert lab.trilha(extracao)[46:] == [[None, 0]] * 14 + [[0, 1]] * 40


@pytest.mark.postgres
def test_encoberto_que_volta_vira_pergunta(lab: LabLutadores) -> None:
    """LP1 e LP2: o outro segue, e quem aparece perto dele para o trecho; a resposta é uma marca nova."""
    extracao = lab.pronta(cena(sem_1=range(60)), 50, 70)
    r = lab.marcar(extracao, 0, 0, None, 0, cobertos=[True, False])
    assert r.status_code == 200, r.text
    parou = lab.seguir(extracao)
    # Voltou no quadro 60 e foi visto por 200 ms: a pergunta vem no 66, sobre a primeira pessoa do quadro.
    assert (parou["situacao"], round(parou["ate_ms"]), parou["perdidos"]) == ("pergunta", 2200, [False, False])
    assert parou["pergunta"] == {"lutador": 1, "pessoa": 0}
    assert parou["trechos"][0]["cobertos"] == [True, False]
    assert lab.trilha(extracao)[66] == [None, 1]
    assert _codigo(lab.acao(extracao, "sugestoes")) == "acompanhamento-aberto"
    assert lab.acao(extracao, "acompanhar").json() == parou

    # "Não é ele": quem está neste quadro não é perguntado de novo.
    lab.marcar(extracao, 1, 16, None, 1, cobertos=[True, False])
    fim = lab.seguir(extracao)
    assert (fim["situacao"], fim["pergunta"]) == ("concluido", None)
    # "É ele": o mesmo quadro, agora com os dois.
    lab.marcar(extracao, 1, 16, 0, 1)
    fim = lab.seguir(extracao)
    assert [t["situacao"] for t in fim["trechos"]] == ["concluido", "concluido"]
    assert lab.trilha(extracao)[65:] == [[None, 1]] + [[0, 1]] * 54


@pytest.mark.postgres
def test_pergunta_no_meio_e_sem_resposta(lab: LabLutadores) -> None:
    """Refazer um trecho do meio também pergunta; avançar e marcar mais à frente vale como falta do encoberto."""
    extracao = lab.pronta(cena(sem_1=range(20)), 50, 50)
    lab.marcar(extracao, 1, 0, 0, 1)
    lab.marcar(extracao, 0, 0, None, 0, cobertos=[True, False])
    parou = lab.seguir(extracao)
    assert (parou["situacao"], round(parou["ate_ms"])) == ("pergunta", 867)
    assert _codigo(lab.acao(extracao, "sugestoes")) == "acompanhamento-aberto"
    lab.marcar(extracao, 0, 40, 0, 1)
    fim = lab.seguir(extracao)
    assert [(t["situacao"], t["perdidos"]) for t in fim["trechos"]] == [
        ("concluido", [True, False]),
        ("concluido", [False, False]),
        ("concluido", [False, False]),
    ]
    assert (fim["situacao"], fim["pergunta"]) == ("concluido", None)


@pytest.mark.postgres
@pytest.mark.parametrize("deixar", [True, False])
def test_perdido_antes_de_uma_marca_antiga_tambem_para(lab: LabLutadores, deixar: bool) -> None:
    """LQ2 e LQ3 (#314): refazer um trecho do meio não pula para a marca seguinte; dá para deixar sem marcar."""
    extracao = lab.pronta(cena(sem_1=range(30, 60)), 50, 50)
    lab.marcar(extracao, 1, 30, 0, 1)
    lab.marcar(extracao, 0, 0, 0, 1)
    parou = lab.seguir(extracao)
    assert (parou["situacao"], parou["perdidos"], round(parou["ate_ms"])) == ("perdido", [True, False], 1467)
    assert [t["situacao"] for t in parou["trechos"]] == ["perdido", "concluido"]
    assert _codigo(lab.acao(extracao, "sugestoes")) == "acompanhamento-aberto"
    if deixar:
        fim = lab.marcar(extracao, 0, 44, None, None).json()
        esperado = [[None, None]] * 36
    else:
        lab.marcar(extracao, 1, 10, 0, 1)
        fim = lab.seguir(extracao)
        assert fim["trechos"][0]["perdidos"] == [True, False]
        esperado = [[None, None]] * 15 + [[0, 1]] * 20
        esperado.insert(0, [None, 0])
    assert (fim["situacao"], len(fim["trechos"])) == ("concluido", 3)
    assert lab.trilha(extracao)[44:] == esperado + [[0, 1]] * 20
    assert lab.acao(extracao, "sugestoes").status_code == 200


@pytest.mark.postgres
def test_a_chamada_nao_para_com_alguem_por_confirmar(lab: LabLutadores, monkeypatch: pytest.MonkeyPatch) -> None:
    """Parar ali deixaria o encoberto como alguém que já estava no quadro, e a pergunta se perderia."""
    monkeypatch.setattr(lutadores, "QUADROS_POR_CHAMADA", 32)
    extracao = lab.pronta(cena(sem_2=range(30)), 60)
    lab.marcar(extracao, 0, 0, 0, None, cobertos=[False, True])
    parou = lab.acao(extracao, "acompanhar").json()
    assert (parou["situacao"], parou["pergunta"]) == ("pergunta", {"lutador": 2, "pessoa": 1})


@pytest.mark.postgres
def test_lados_das_marcas(lab: LabLutadores) -> None:
    """LP3 a LP5: marcas de antes pedem o lado; se o Aka era o 2, os números trocam só naquele trecho."""
    extracao = lab.pronta(cena(golpes_1=(20, 70)), 50, 50)
    lab.marcar(extracao, 0, 0, 0, 1, lados="sem-fita")
    lab.marcar(extracao, 1, 0, 1, 0)
    lab.seguir(extracao)
    golpes = lab.acao(extracao, "sugestoes").json()
    assert [(g["lutador"], g["lado"]) for g in golpes] == [(1, None), (2, "shiro")]

    # As marcas de antes da #312 não têm os campos novos.
    lab.m.sql(
        "UPDATE app.lab_acompanhamento SET trechos = (SELECT jsonb_agg(t - 'lados' - 'cobertos' - 'candidato' "
        "ORDER BY n) FROM jsonb_array_elements(trechos) WITH ORDINALITY AS x(t, n))"
    )
    [antigo] = lab.admin.get(f"{LAB}/acompanhamentos").json()
    assert [(t["lados"], t["cobertos"]) for t in antigo["trechos"]] == [(None, [False, False])] * 2
    assert [g["lado"] for g in lab.admin.get(f"{LAB}/extracoes/{extracao}/sugestoes").json()] == [None, None]

    # Só dizer que o 1 é o Aka não mexe na trilha: as sugestões continuam valendo.
    r = lab.lados(extracao, 0, 0, 1)
    assert r.status_code == 200, r.text
    assert (r.json()["trechos"][0]["lados"], r.json()["sugestoes_em"]) == ("fita", antigo["sugestoes_em"])
    trocado = lab.lados(extracao, 1, 0, 2).json()
    assert (trocado["situacao"], trocado["sugestoes_em"]) == ("concluido", None)
    assert [(t["lados"], t["lutadores"]) for t in trocado["trechos"]] == [("fita", [0, 1])] * 2
    assert lab.trilha(extracao) == [[0, 1]] * 100
    golpes = lab.acao(extracao, "sugestoes").json()
    assert [(g["lutador"], g["lado"]) for g in golpes] == [(1, "aka"), (1, "aka")]
    assert lab.lados(extracao, 1, 0, None).json()["trechos"][1]["lados"] == "sem-fita"

    for lugar in ((0, 1, 1), (9, 0, 1)):
        assert _codigo(lab.lados(extracao, *lugar)) == "marca-invalida"
    assert _codigo(lab.lados(extracao, 0, 0, 3)) == "entrada-invalida"


def test_trocar_leva_a_duvida_junto() -> None:
    assert [lutadores._trocar([4, None, d]) for d in range(4)] == [[None, 4, d] for d in (0, 2, 1, 3)]


@pytest.mark.postgres
def test_corrigir_no_meio_mantem_as_marcas_de_depois(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(), 30, 30, 30)
    lab.marcar(extracao, 0, 0, 0, 1)
    lab.seguir(extracao)
    lab.marcar(extracao, 2, 5, 1, 0)
    lab.seguir(extracao)
    # A troca de pessoa na segunda marca não parece um golpe.
    assert lab.acao(extracao, "sugestoes").json() == []

    corrigido = lab.marcar(extracao, 0, 20, 2, 1).json()
    assert (corrigido["situacao"], corrigido["sugestoes_em"]) == ("andando", None)
    trilha = lab.trilha(extracao)
    assert (trilha[19:22], trilha[64:67]) == ([[0, 1], [2, 1], [None, None]], [[None, None], [1, 0], [1, 0]])
    fim = lab.seguir(extracao)
    assert [round(t["ate_ms"]) for t in fim["trechos"]] == [667, 2133, 2967]
    assert lab.trilha(extracao) == [[0, 1]] * 20 + [[2, 1]] * 45 + [[1, 0]] * 25

    # Marcar no mesmo quadro troca a marca, e os dois nulos encerram dali até a marca seguinte.
    fim = lab.marcar(extracao, 0, 20, None, None).json()
    assert (fim["situacao"], len(fim["trechos"])) == ("concluido", 3)
    assert lab.trilha(extracao)[20:65] == [[None, None]] * 45


@pytest.mark.postgres
def test_refazer_com_as_mesmas_marcas(lab: LabLutadores) -> None:
    """LR2 (#318): marcas, lados e trilha iguais; as paradas já respondidas não voltam, e os golpes são refeitos."""
    extracao = lab.pronta(cena(golpes_1=(10,), sem_1=range(30, 60)), 50, 50)
    lab.marcar(extracao, 0, 0, 1, 0)
    lab.seguir(extracao)
    lab.marcar(extracao, 1, 10, 0, 1)
    lab.marcar(extracao, 1, 30, None, None)
    lab.marcar(extracao, 1, 40, 0, 1, lados="sem-fita")
    antes = lab.seguir(extracao)
    assert [t["perdidos"] for t in antes["trechos"]] == [[False, True], *[[False, False]] * 3]
    trilha, golpes = lab.trilha(extracao), lab.acao(extracao, "sugestoes").json()
    assert len(golpes) == 1

    for _ in range(2):
        r = lab.acao(extracao, "refazer")
        assert (r.status_code, r.json()["situacao"], r.json()["sugestoes_em"]) == (200, "andando", None)
        assert lab.trilha(extracao)[:61] == [[1, 0], *[[None, None]] * 59, [0, 1]]
        assert lab.admin.get(f"{LAB}/extracoes/{extracao}/sugestoes").json() == []
        assert lab.seguir(extracao)["trechos"] == antes["trechos"]
        assert lab.trilha(extracao) == trilha
        refeitos = lab.acao(extracao, "sugestoes").json()
        assert [g | {"id": ""} for g in refeitos] == [g | {"id": ""} for g in golpes]


@pytest.mark.postgres
def test_marcar_ao_refazer_nao_repete_a_parada_ja_respondida(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(sem_1=range(30, 60)), 90)
    lab.marcar(extracao, 0, 0, 0, 1)
    lab.seguir(extracao)
    lab.marcar(extracao, 0, 70, 0, 1)
    lab.seguir(extracao)
    lab.acao(extracao, "refazer")
    lab.marcar(extracao, 0, 10, 0, 1)
    fim = lab.seguir(extracao)
    assert (fim["situacao"], len(fim["trechos"])) == ("concluido", 3)
    assert fim["trechos"][1]["perdidos"] == [True, False]


@pytest.mark.postgres
def test_costas_dos_lutadores_e_lados_conferidos(lab: LabLutadores) -> None:
    """LR3 e LR5 (#320): onde procurar a fita, e a resposta ao aviso, que continua depois de refazer."""
    extracao = lab.pronta(cena(), 20)
    assert lab.quadros(extracao)["quadros"][0]["troncos"] == [None, None]
    r = lab.marcar(extracao, 0, 0, 1, 0)
    assert r.json()["trechos"][0]["conferido"] is False
    lab.marcar(extracao, 0, 10, 0, None)
    lab.marcar(extracao, 0, 5, 1, 0, conferido=True)
    fim = lab.seguir(extracao)
    assert [t["conferido"] for t in fim["trechos"]] == [False, True, False]
    lidos = lab.quadros(extracao)["quadros"]
    aka, shiro = lidos[5]["troncos"]
    assert aka == pytest.approx([0.44, 0.372, 0.56, 0.508], abs=0.02)
    assert shiro == pytest.approx([0.19, 0.372, 0.31, 0.508], abs=0.02)
    assert lidos[12]["troncos"] == [shiro, None]
    lab.acao(extracao, "refazer")
    assert lab.seguir(extracao)["trechos"] == fim["trechos"]


@pytest.mark.postgres
def test_local_do_golpe_no_oponente(lab: LabLutadores) -> None:
    """LU4 (#324): no pedaço do impacto, pela pose do oponente; sem ele à vista, não há local."""
    extracao = lab.pronta(cena(golpes_1=(60,), golpes_2=(130,), sem_1=range(125, 140)), 100, 80)
    lab.marcar(extracao, 0, 0, 0, 1)
    while lab.seguir(extracao)["situacao"] != "concluido":
        lab.marcar(extracao, 1, 50, 0, 1)
    golpes = {g["lutador"]: g for g in lab.acao(extracao, "sugestoes").json()}
    assert set(golpes) == {1, 2} and golpes[1]["tecnica"] == "MEN"
    [alvo] = lab.quadros(extracao, golpes[1]["impacto_ms"])["alvos"]
    assert alvo["sugestao_id"] == golpes[1]["id"]
    # O nariz do Shiro, um terço do tronco acima; o raio é 0,22 do tronco.
    assert (alvo["x"], alvo["y"], alvo["raio"]) == pytest.approx((SHIRO_X, 0.2792, 0.0282), abs=0.002)
    assert lab.quadros(extracao, golpes[2]["impacto_ms"])["alvos"] == []


def test_tronco_sem_os_pontos_ou_fora_da_imagem() -> None:
    def com(x: float, conf: float = 0.9) -> Person:
        dados = pessoa(x)
        dados["keypoints"][11]["conf"] = conf
        return PoseFrame.from_dict(quadro(0, persons=[dados])).persons[0]

    assert lutadores.tronco(com(0.5, conf=0.2), 1920, 1080) is None
    assert lutadores.tronco(com(-0.5), 1920, 1080) is None
    caixa = lutadores.tronco(com(0.0), 1920, 1080)
    assert caixa is not None and caixa[0] == 0


@pytest.mark.postgres
def test_refazer_mantem_a_pergunta_sem_resposta(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(sem_1=range(20)), 50)
    lab.marcar(extracao, 0, 0, None, 0, cobertos=[True, False])
    parou = lab.seguir(extracao)
    assert parou["situacao"] == "pergunta"
    lab.acao(extracao, "refazer")
    assert lab.seguir(extracao) == parou


@pytest.mark.postgres
def test_marca_nova_substitui_as_sugestoes(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(golpes_1=(30,)), 90)
    lab.marcar(extracao, 0, 0, 0, 1)
    lab.seguir(extracao)
    assert len(lab.acao(extracao, "sugestoes").json()) == 1
    lab.marcar(extracao, 0, 0, None, 1)
    assert lab.admin.get(f"{LAB}/extracoes/{extracao}/sugestoes").json() == []
    lab.seguir(extracao)
    assert lab.acao(extracao, "sugestoes").json() == []
    assert lab.m.sql("SELECT count(*), count(substituida_em) FROM app.lab_sugestao") == [(1, 1)]


@pytest.mark.postgres
def test_motivos_de_duvida(lab: LabLutadores) -> None:
    """Golpes ao mesmo tempo, e o lutador 1 some por três quadros logo depois do golpe dele."""
    extracao = lab.pronta(cena(golpes_1=(40,), golpes_2=(45,), sem_1=range(50, 53)), 90)
    lab.marcar(extracao, 0, 0, 0, 1)
    lab.seguir(extracao)
    motivos = {g["lutador"]: g["motivos"] for g in lab.acao(extracao, "sugestoes").json()}
    assert motivos == {1: ["golpes-simultaneos", "lutador-perdido"], 2: ["golpes-simultaneos"]}


def test_motivos_de_troca_e_tecnica() -> None:
    def no_quadro(i: int) -> dict[str, Any]:
        return {"x": 0.3, "y": 0.5 - subida(i, 30)}

    [golpe] = detect_match_strikes_measured([{"RIGHT_WRIST": no_quadro(i)} for i in range(90)], [None] * 90, 30, 0, 89)
    trilha: list[lutadores.Item] = [[0, 1, 0] for _ in range(90)]
    assert lutadores.motivos(golpe, 1, trilha) == ["tecnica-indefinida"]
    trilha[golpe.impact_frame] = [0, 1, 2]  # a dúvida é do lutador 2
    assert lutadores.motivos(golpe, 1, trilha) == ["tecnica-indefinida"]
    assert lutadores.motivos(replace(golpe, strike_type="MEN"), 2, trilha) == ["troca-possivel"]


@pytest.mark.parametrize("conf", [0.9, 0.1])
def test_so_os_pontos_do_golpe_dao_o_mesmo_resultado(conf: float) -> None:
    """Guardar cinco pontos em vez de todos não muda o que as regras acham."""
    completos, reduzidos = [], []
    for i in range(200):
        dados = quadro(i, persons=[pessoa(AKA_X, max(subida(i, 40), subida(i, 120)))])
        for k in (8, 10):
            dados["persons"][0]["keypoints"][k]["conf"] = 0.9 if i % 7 else conf
        lido = PoseFrame.from_dict(dados)
        legado = person_to_legacy(lido.persons[0], lido.width, lido.height)
        assert legado is not None
        completos.append(observed(legado.landmarks, legado.synthesized))
        reduzidos.append(lutadores._pontos(lido.persons[0], lido.width, lido.height))
    esperado = detect_match_strikes_measured(completos, completos, 30, 0, 199)
    assert len(esperado) == 4
    assert detect_match_strikes_measured(reduzidos, reduzidos, 30, 0, 199) == esperado


@pytest.mark.postgres
def test_marcas_invalidas(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(), 5)
    for lugar in ((1, 0, 0, 1), (0, 5, 0, 1), (0, 0, 0, 3), (0, 0, 1, 1), (0, 0, None, None)):
        r = lab.marcar(extracao, *lugar)
        assert (r.status_code, _codigo(r)) == (422, "marca-invalida"), lugar
    # Encoberto é só quem não aparece, e com o outro à vista.
    for quem, cobertos in (((0, 1), [False, True]), ((0, None), [True, False]), ((None, None), [True, True])):
        assert _codigo(lab.marcar(extracao, 0, 0, *quem, cobertos=cobertos)) == "marca-invalida"
    assert _codigo(lab.lados(extracao, 0, 0, 1)) == "sem-lutadores"
    assert _codigo(lab.marcar(extracao, 0, 0, -1, 1)) == "entrada-invalida"
    assert _codigo(lab.acao(extracao, "acompanhar")) == "sem-lutadores"
    assert _codigo(lab.acao(extracao, "refazer")) == "sem-lutadores"
    assert _codigo(lab.acao(extracao, "sugestoes")) == "sem-lutadores"
    assert lab.m.sql("SELECT count(*) FROM app.lab_acompanhamento") == [(0,)]


@pytest.mark.postgres
def test_extracao_aberta_licenca_perdida_e_poses_ilegiveis(lab: LabLutadores) -> None:
    aberta = lab.aberta(lab.novo())
    extracao = lab.pronta(cena(), 5, 5)
    lab.marcar(extracao, 0, 0, 0, 1)

    def chamadas(e: str) -> list[httpx.Response]:
        return [
            lab.admin.get(f"{LAB}/extracoes/{e}/quadros"),
            lab.marcar(e, 0, 0, 0, 1),
            lab.lados(e, 0, 0, 1),
            lab.acao(e, "acompanhar"),
            lab.acao(e, "refazer"),
            lab.acao(e, "sugestoes"),
        ]

    assert {(r.status_code, _codigo(r)) for r in chamadas(aberta)} == {(409, "extracao-nao-concluida")}
    ausente = "00000000-0000-0000-0000-000000000000"
    assert {(r.status_code, _codigo(r)) for r in chamadas(ausente)} == {(404, "nao-encontrado")}
    assert _codigo(lab.admin.get(f"{LAB}/extracoes/{ausente}/sugestoes")) == "nao-encontrado"

    arquivo = lab.objetos.raiz / chave_extracao(lab.m.sql("SELECT CAST(:e AS uuid)", e=extracao)[0][0], 1)
    arquivo.write_bytes(b"estragado")
    for r in (lab.admin.get(f"{LAB}/extracoes/{extracao}/quadros"), lab.acao(extracao, "acompanhar")):
        assert (r.status_code, _codigo(r)) == (409, "poses-ilegiveis")

    assert lab.admin.post(f"{LAB}/licencas/{lab.id_licenca}/retirar").status_code == 200
    assert {(r.status_code, _codigo(r)) for r in chamadas(extracao)} == {(409, "extracao-bloqueada")}


@pytest.mark.postgres
def test_retirar_o_video_esvazia_a_trilha_e_as_sugestoes(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(golpes_1=(30,)), 90)
    lab.marcar(extracao, 0, 0, 0, 1)
    lab.seguir(extracao)
    assert len(lab.acao(extracao, "sugestoes").json()) == 1
    assert lab.admin.post(f"{LAB}/videos/{lab.video_id}/retirar").status_code == 200
    assert lab.m.sql("SELECT quadros FROM app.lab_trilha") == [([],)]
    assert lab.m.sql("SELECT count(*) FROM app.lab_sugestao WHERE substituida_em IS NULL") == [(0,)]
    assert lab.admin.get(f"{LAB}/acompanhamentos").json() == []
    assert _codigo(lab.acao(extracao, "acompanhar")) == "extracao-nao-concluida"


@pytest.mark.postgres
def test_um_quadro_so_nao_tem_golpe(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(), 1)
    lab.marcar(extracao, 0, 0, 0, 1)
    assert lab.seguir(extracao)["situacao"] == "concluido"
    assert lab.acao(extracao, "sugestoes").json() == []


@pytest.mark.postgres
def test_so_o_administrador(lab: LabLutadores) -> None:
    extracao = lab.pronta(cena(golpes_1=(30,)), 90)
    lab.marcar(extracao, 0, 0, 0, 1)
    lab.seguir(extracao)
    lab.acao(extracao, "sugestoes")
    outra = lab.m.pessoa("gestor")
    for r in (
        outra.get(f"{LAB}/acompanhamentos"),
        outra.get(f"{LAB}/extracoes/{extracao}/quadros"),
        outra.get(f"{LAB}/extracoes/{extracao}/sugestoes"),
        outra.post(f"{LAB}/extracoes/{extracao}/acompanhar"),
        outra.post(f"{LAB}/extracoes/{extracao}/refazer"),
        outra.post(f"{LAB}/extracoes/{extracao}/sugestoes"),
    ):
        assert (r.status_code, _codigo(r)) == (403, "sem-permissao")
    # O RLS repete a regra no banco.
    with lab.m.app.state.engine.begin() as conn:
        for tabela in ("lab_acompanhamento", "lab_trilha", "lab_sugestao"):
            assert conn.execute(text(f"SELECT count(*) FROM app.{tabela}")).scalar_one() == 0
