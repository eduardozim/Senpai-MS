"""Acompanhamento dos lutadores marcados (F09 entrega 3, #310), com pessoas sintéticas."""

from __future__ import annotations

import pytest
from senpai_schemas import COCO17_KEYPOINTS, Keypoint, ModelInfo, Person, PoseFrame

from senpai_ai_engine.tracking.marked import MAX_GAP_MS, FollowedFrame, MarkedTracker

MODELO = ModelInfo("sintetico", "a" * 64, "cpu", "fp32")
MS = 1000 / 30
# Altura de cada ponto no corpo (0 = topo) e afastamento do eixo, em alturas do corpo.
_Y = (0.06, 0.04, 0.04, 0.05, 0.05, 0.2, 0.2, 0.35, 0.35, 0.48, 0.48, 0.52, 0.52, 0.75, 0.75, 0.97, 0.97)
_X = (0, -0.02, 0.02, -0.04, 0.04, -0.1, 0.1, -0.13, 0.13, -0.12, 0.12, -0.07, 0.07, -0.07, 0.07, -0.07, 0.07)


def pessoa(x: float, y: float = 0.3, altura: float = 0.4, conf: float = 0.9) -> Person:
    pontos = tuple(
        Keypoint(nome, x + _X[i] * altura, y + _Y[i] * altura, conf) for i, nome in enumerate(COCO17_KEYPOINTS)
    )
    return Person(0, 0.9, (x - 0.13 * altura, y, x + 0.13 * altura, y + altura), pontos)


def quadro(i: int, *pessoas: Person) -> PoseFrame:
    return PoseFrame("video", i, i * MS, 1000, 1000, MODELO, pessoas)


def seguir(
    quadros: list[PoseFrame], marcados: tuple[int | None, int | None]
) -> tuple[list[FollowedFrame], MarkedTracker]:
    rastreador = MarkedTracker()
    rastreador.start(quadros[0], marcados)
    return [rastreador.follow(q) for q in quadros[1:]], rastreador


def test_segue_as_duas_pessoas_mesmo_com_a_ordem_trocada_e_gente_em_volta() -> None:
    quadros = []
    for i in range(30):
        a, b, juiz = pessoa(0.3 + i * 0.002), pessoa(0.6 - i * 0.002), pessoa(0.9)
        quadros.append(quadro(i, *((a, b, juiz) if i % 2 == 0 else (juiz, b, a))))
    feitos, rastreador = seguir(quadros, (0, 1))
    assert [f.persons for f in feitos] == [(2, 1) if i % 2 else (0, 1) for i in range(1, 30)]
    assert not any(any(f.doubt) for f in feitos)
    assert rastreador.lost(quadros[-1].timestamp_ms) == (False, False)


def test_lutadores_que_se_cruzam_nao_trocam() -> None:
    """Passam um pelo outro em sentidos opostos; a velocidade diz quem é quem."""
    quadros = [quadro(i, pessoa(0.3 + i * 0.01), pessoa(0.7 - i * 0.01, 0.33)) for i in range(41)]
    feitos, _ = seguir(quadros, (0, 1))
    assert feitos[-1].persons == (0, 1)


def test_a_mesma_pessoa_nunca_vale_pelos_dois() -> None:
    """O adversário some e a que ficou vem em dobro: a segunda detecção não vira o adversário."""
    quadros = [quadro(0, pessoa(0.4), pessoa(0.52))]
    quadros += [quadro(i, pessoa(0.4), pessoa(0.405)) for i in range(1, 5)]
    feitos, _ = seguir(quadros, (0, 1))
    assert all((f.persons[0] is None) != (f.persons[1] is None) for f in feitos)


def test_quem_ja_estava_ali_nao_vira_o_lutador_que_sumiu() -> None:
    quadros = [quadro(0, pessoa(0.4), pessoa(0.7), pessoa(0.47))]
    quadros += [quadro(i, pessoa(0.7), pessoa(0.47)) for i in range(1, 25)]
    feitos, rastreador = seguir(quadros, (0, 1))
    assert {f.persons for f in feitos} == {(None, 0)}
    limite = int(MAX_GAP_MS / MS)
    assert rastreador.lost(quadros[limite].timestamp_ms) == (False, False)
    assert rastreador.lost(quadros[limite + 1].timestamp_ms) == (True, False)


@pytest.mark.parametrize("some", [1, 10])
def test_so_um_a_vista_nao_recebe_os_dois_nomes(some: int) -> None:
    """LR1 (#318): o adversário some e fica uma pessoa só. O nome dela não alterna, e o que sumiu é dado como perdido."""
    quadros = [quadro(i, *[pessoa(0.4), pessoa(0.46)][: 2 if i < some else 1]) for i in range(35)]
    feitos, rastreador = seguir(quadros, (0, 1))
    assert {f.persons for f in feitos[some - 1 :]} == {(0, None)}
    assert rastreador.lost(quadros[-1].timestamp_ms) == (False, True)


@pytest.mark.parametrize(("fora", "duvida"), [(3, False), (10, True)])
def test_volta_depois_de_sumir(fora: int, duvida: bool) -> None:
    """Uma falha curta não deixa marca; a volta demorada sai como dúvida, porque pode ser outra pessoa."""
    a, b = pessoa(0.3), pessoa(0.7)
    quadros = [quadro(0, a, b), *(quadro(i, b) for i in range(1, fora + 1)), quadro(fora + 1, a, b)]
    feitos, rastreador = seguir(quadros, (0, 1))
    assert feitos[-1] == FollowedFrame((0, 1), (duvida, False))
    assert rastreador.lost(quadros[-1].timestamp_ms) == (False, False)


def test_volta_com_outro_tamanho_nao_e_aceita() -> None:
    a, b = pessoa(0.3), pessoa(0.7)
    quadros = [quadro(0, a, b), quadro(1, b), quadro(2, pessoa(0.3, altura=0.2), b)]
    feitos, _ = seguir(quadros, (0, 1))
    assert feitos[-1].persons == (None, 1)


def test_movimento_da_camera_e_descontado() -> None:
    """A câmera corre 6% da imagem por quadro, por três quadros, com o lutador 1 fora deles."""

    def todos(i: int) -> list[Person]:
        return [pessoa(x - 0.06 * i) for x in (0.45, 0.75, 1.05, 1.35)]

    quadros = [quadro(0, *todos(0)), quadro(1, *todos(1)[1:]), quadro(2, *todos(2)[1:]), quadro(3, *todos(3))]
    feitos, _ = seguir(quadros, (0, 1))
    assert feitos[-1].persons == (0, 1)


def test_dois_candidatos_parecidos_marcam_duvida() -> None:
    quadros = [quadro(0, pessoa(0.4), pessoa(0.8)), quadro(1, pessoa(0.375), pessoa(0.43), pessoa(0.8))]
    feitos, _ = seguir(quadros, (0, 1))
    assert feitos[-1].persons == (0, 2)
    assert feitos[-1].doubt == (True, False)


def test_so_um_lutador_marcado() -> None:
    quadros = [quadro(i, pessoa(0.3), pessoa(0.6)) for i in range(20)]
    feitos, rastreador = seguir(quadros, (None, 1))
    assert {f.persons for f in feitos} == {(None, 1)}
    assert rastreador.lost(quadros[-1].timestamp_ms) == (False, False)
    assert rastreador.lost(quadros[-1].timestamp_ms + MAX_GAP_MS + 1) == (False, True)


def test_quadro_vazio_ou_sem_pontos_confiaveis() -> None:
    quadros = [quadro(0, pessoa(0.3), pessoa(0.6)), quadro(1), quadro(2, pessoa(0.3, conf=0.1), pessoa(0.6, conf=0.1))]
    feitos, _ = seguir(quadros, (0, 1))
    assert [f.persons for f in feitos] == [(None, None), (None, None)]


def _encoberto(quadros: list[PoseFrame]) -> tuple[list[int | None], MarkedTracker]:
    """O lutador 1 é a primeira pessoa, e o 2 está encoberto; quem pode ser ele, em cada quadro."""
    rastreador = MarkedTracker()
    rastreador.start(quadros[0], (0, None), (False, True))
    vistos = []
    for q in quadros[1:]:
        rastreador.follow(q)
        vistos.append(rastreador.candidate)
    return vistos, rastreador


def test_encoberto_que_aparece_vira_pergunta() -> None:
    """Só depois de visto por um tempo; o árbitro, que já estava no quadro, não conta."""
    a, juiz, b = pessoa(0.3), pessoa(0.45), pessoa(0.55)
    quadros = [quadro(i, a, juiz, *([b] if i >= 5 else [])) for i in range(15)]
    vistos, rastreador = _encoberto(quadros)
    # Apareceu no quadro 5; 200 ms depois, no 11, é perguntado.
    assert vistos.index(2) + 1 == 11
    assert rastreador.pending
    # O outro lutador continua seguido, e o encoberto não conta como perdido.
    assert rastreador.lost(quadros[-1].timestamp_ms) == (False, False)


@pytest.mark.parametrize(
    "outro",
    [
        pessoa(0.55, y=0.1, altura=0.4),  # pés em outra parte do piso: a plateia
        pessoa(0.55, y=0.5, altura=0.2),  # muito menor
        pessoa(0.3 + 1.2),  # longe
        pessoa(0.305),  # o mesmo lutador, detectado em dobro
    ],
)
def test_quem_nao_pode_ser_o_encoberto(outro: Person) -> None:
    vistos, rastreador = _encoberto([quadro(0, pessoa(0.3)), *(quadro(i, pessoa(0.3), outro) for i in range(1, 20))])
    assert set(vistos) == {None}
    assert not rastreador.pending


@pytest.mark.parametrize(("fora", "pergunta"), [(10, False), (70, True)])
def test_arbitro_que_pisca_continua_conhecido(fora: int, pergunta: bool) -> None:
    """Sumir por pouco tempo e voltar ao mesmo lugar não faz do árbitro alguém novo; depois de muito, faz."""
    a, juiz = pessoa(0.3), pessoa(0.5)
    quadros = [quadro(i, a, *([juiz] if i < 3 or i >= 3 + fora else [])) for i in range(fora + 20)]
    vistos, _ = _encoberto(quadros)
    assert any(v is not None for v in vistos) is pergunta


def test_sem_o_outro_lutador_nao_ha_pergunta() -> None:
    quadros = [quadro(0, pessoa(0.3)), *(quadro(i, pessoa(0.6)) for i in range(1, 12))]
    vistos, rastreador = _encoberto(quadros)
    assert set(vistos) == {None}
    assert rastreador.lost(quadros[-1].timestamp_ms) == (False, False)
