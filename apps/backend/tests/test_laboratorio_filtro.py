"""O filtro das sugestões de golpe (F09, #334; LX3), com dois corpos sintéticos."""

from __future__ import annotations

import pytest
from poses_sinteticas import quadro
from senpai_schemas import COCO17_KEYPOINTS, PoseFrame

from senpai_backend.laboratorio.filtro import Corpos

_X = (0, -0.02, 0.02, -0.04, 0.04, -0.1, 0.1, -0.13, 0.13, -0.12, 0.12, -0.07, 0.07, -0.07, 0.07, -0.07, 0.07)
_Y = (0.06, 0.04, 0.04, 0.05, 0.05, 0.2, 0.2, 0.35, 0.35, 0.48, 0.48, 0.52, 0.52, 0.75, 0.75, 0.97, 0.97)
ALTURA, LADO = 0.5, 1000


def _pessoa(x: float, maos: tuple[float, float]) -> dict[str, object]:
    """`maos`: quanto a esquerda e a direita sobem, em alturas."""
    sobe = {9: maos[0], 10: maos[1]}
    return {
        "person_index": 0,
        "score": 0.9,
        "bbox": [x - 0.05, 0.3, x + 0.05, 0.3 + ALTURA],
        "keypoints": [
            {"name": nome, "x": x + _X[i] * ALTURA, "y": 0.3 + (_Y[i] - sobe.get(i, 0)) * ALTURA, "conf": 0.9}
            for i, nome in enumerate(COCO17_KEYPOINTS)
        ],
    }


def _provavel(
    distancia: float,
    sobe: float,
    em_ms: float = 200,
    fps: int = 30,
    maos: tuple[float, float] = (1, 1),
    oponente: bool = True,
    salto: bool = False,
) -> bool:
    """Um golpe em 2 s: as mãos sobem `sobe` alturas em `em_ms`. `distancia`, em alturas."""
    corpos = Corpos()
    for i in range(4 * fps):
        ms = i * 1000 / fps
        quanto = sobe * min(max((ms - 2000 + em_ms) / em_ms, 0), 1)
        if salto:
            quanto = sobe if i == 2 * fps else 0
        pessoas = [_pessoa(0.2, (quanto * maos[0], quanto * maos[1])), _pessoa(0.2 + distancia * ALTURA, (0, 0))]
        lido = PoseFrame.from_dict(quadro(i, largura=LADO, altura=LADO, timestamp_ms=ms, persons=pessoas))
        corpos.somar([lido], [[0, 1 if oponente else None, 0]])
    [provavel] = corpos.provaveis([(2000, 1)])
    return provavel


@pytest.mark.parametrize("fps", [10, 30, 60])
def test_perto_e_com_os_bracos_subindo(fps: int) -> None:
    assert _provavel(0.8, 0.3, 600, fps)
    assert not _provavel(0.9, 0.3, 600, fps)
    assert not _provavel(0.8, 0.2, 600, fps)


def test_perto_e_com_as_duas_maos_rapidas() -> None:
    # Sobem pouco, mas a 1 altura por segundo.
    assert _provavel(0.8, 0.2, 200)
    assert not _provavel(0.8, 0.2, 200, maos=(0, 1))


def test_o_salto_de_um_quadro_nao_conta() -> None:
    assert not _provavel(0.8, 0.5, salto=True)


def test_com_o_oponente_encoberto_a_distancia_nao_descarta() -> None:
    assert _provavel(3, 0.3, 600, oponente=False)


def test_sem_video_nada_e_provavel() -> None:
    assert Corpos().provaveis([(0, 1)]) == [False]
