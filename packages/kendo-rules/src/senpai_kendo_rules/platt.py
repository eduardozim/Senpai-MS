"""Probabilidade calibrada de Ippon (Platt Scaling) — somente inferência.

Origem: legacy/streamlit/src/engine/mathematical_calibrator.py:65-150 (predict_proba,
from_dict, to_dict) e calibrator.py:135-149 (escolha dos parâmetros por perfil).
O ajuste (``fit``, scipy) é treinamento e não pertence a este pacote.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

DEFAULT_A = 12.0
DEFAULT_B = -8.0
_Z_CLAMP = 35.0


@dataclass(frozen=True)
class PlattParams:
    """P(Yūko-datotsu | s) = sigmoid(a * s + b)."""

    a: float = DEFAULT_A
    b: float = DEFAULT_B
    is_fitted: bool = False

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PlattParams:
        return cls(
            a=float(data.get("a", DEFAULT_A)),
            b=float(data.get("b", DEFAULT_B)),
            is_fitted=bool(data.get("is_fitted", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"a": round(self.a, 4), "b": round(self.b, 4), "is_fitted": self.is_fitted}

    def recentered(self, min_total_score: float) -> PlattParams:
        """Recentraliza ``b`` para 50% de probabilidade em ``min_total_score`` (calibrator.py:191-192)."""
        return PlattParams(a=self.a, b=-self.a * min_total_score, is_fitted=self.is_fitted)


def _sigmoid(z: float) -> float:
    z_clamped = max(-_Z_CLAMP, min(_Z_CLAMP, z))
    return 1.0 / (1.0 + math.exp(-z_clamped))


def predict_proba(params: PlattParams, score: float) -> float:
    """Probabilidade de Ippon para uma nota ponderada em 0..1."""
    return _sigmoid(params.a * float(score) + params.b)


def platt_for_profile(profile: Mapping[str, Any]) -> PlattParams:
    """Parâmetros de Platt de um perfil.

    Usa ``platt_scaling`` quando presente e não vazio; senão a=12 e b=-12*min_total_score
    (com min_total_score padrão 0.65), como no legado.
    """
    platt_data = profile.get("platt_scaling", {})
    if platt_data:
        return PlattParams.from_dict(platt_data)
    min_tot = profile.get("min_total_score", 0.65)
    return PlattParams(a=12.0, b=-12.0 * min_tot)
