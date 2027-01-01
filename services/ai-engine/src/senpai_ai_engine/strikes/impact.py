"""Onde o golpe teria acertado o oponente, pela pose dele no quadro do impacto.

Mesma conta de ``impact_point_from_pose`` (``strike_clip_manager.py`` do legado), que desenhava o círculo no corte da
curadoria. É uma estimativa pela posição do corpo: não mede contato nem entra em nenhuma regra de golpe.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

Ponto = tuple[float, float]


@dataclass(frozen=True)
class ImpactPoint:
    """Frações da imagem; o raio, fração da altura, é nulo quando o tronco não foi visto."""

    x: float
    y: float
    radius: float | None


def _ponto(pontos: Mapping[str, Any], nome: str) -> Ponto | None:
    p = pontos.get(nome)
    return (float(p["x"]), float(p["y"])) if p and "x" in p and "y" in p else None


def _meio(pontos: Mapping[str, Any], parte: str) -> Ponto | None:
    vistos = [p for lado in ("LEFT", "RIGHT") if (p := _ponto(pontos, f"{lado}_{parte}"))]
    return (sum(p[0] for p in vistos) / len(vistos), sum(p[1] for p in vistos) / len(vistos)) if vistos else None


def impact_point(strike_type: str | None, defender: Mapping[str, Any] | None) -> ImpactPoint | None:
    """MEN: topo da cabeça; KOTE: pulso; DO: lado do tronco; TSUKI: garganta. Nulo sem a técnica ou sem os pontos."""
    if not defender:
        return None
    nariz, ombros, quadris = _ponto(defender, "NOSE"), _meio(defender, "SHOULDER"), _meio(defender, "HIP")
    tronco = abs(quadris[1] - ombros[1]) if ombros and quadris else None
    alvo: Ponto | None = None
    if strike_type == "MEN" and nariz:
        alvo = (nariz[0], nariz[1] - 0.35 * (tronco or 0.15))
    elif strike_type == "TSUKI" and nariz and ombros:
        alvo = (nariz[0] + 0.45 * (ombros[0] - nariz[0]), nariz[1] + 0.45 * (ombros[1] - nariz[1]))
    elif strike_type == "KOTE":
        alvo = _ponto(defender, "RIGHT_WRIST") or _ponto(defender, "LEFT_WRIST")
    elif strike_type == "DO" and ombros and quadris:
        ombro = _ponto(defender, "RIGHT_SHOULDER") or ombros
        quadril = _ponto(defender, "RIGHT_HIP") or quadris
        alvo = (ombro[0] + 0.65 * (quadril[0] - ombro[0]), ombros[1] + 0.65 * (quadris[1] - ombros[1]))
    if alvo is None or not (0.0 <= alvo[0] <= 1.0 and 0.0 <= alvo[1] <= 1.0):
        return None
    return ImpactPoint(round(alvo[0], 4), round(alvo[1], 4), round(0.22 * tronco, 4) if tronco else None)
