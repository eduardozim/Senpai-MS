"""Monitoramento de limiares para recalibração futura (issue #13).

Funções puras que resumem evidências já registradas nas avaliações. Não alteram perfis:
uma recalibração vira proposta em ``governance.propose`` e exige aprovação humana.
"""

from __future__ import annotations

import statistics
from typing import Iterable, Optional

from .post_rules import KU_TOTSU_MAAI_3D_THRESHOLD

DEFAULT_MARGIN = 0.05


def summarize_ku_totsu(
    maai_values: Iterable[Optional[float]],
    threshold: float = KU_TOTSU_MAAI_3D_THRESHOLD,
    margin: float = DEFAULT_MARGIN,
) -> dict:
    """Distribuição do Maai 3D em relação ao limiar de Ku-totsu.

    ``near_threshold`` conta medições a até ``margin`` do limiar: são os golpes cuja
    decisão mudaria com uma recalibração pequena e merecem revisão humana.
    """
    values = list(maai_values)
    measured = [float(v) for v in values if v is not None]
    unmeasured = len(values) - len(measured)
    if not measured:
        return {"threshold": threshold, "margin": margin, "n": 0, "unmeasured": unmeasured}
    above = sum(1 for v in measured if v > threshold)
    near = sum(1 for v in measured if abs(v - threshold) <= margin)
    return {
        "threshold": threshold,
        "margin": margin,
        "n": len(measured),
        "unmeasured": unmeasured,
        "above": above,
        "share_above": above / len(measured),
        "near_threshold": near,
        "share_near_threshold": near / len(measured),
        "min": min(measured),
        "median": statistics.median(measured),
        "max": max(measured),
    }
