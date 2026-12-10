"""Decisão de ponto (Yūko-datotsu).

Origem: legacy/streamlit/src/engine/calibrator.py:21-92 e
legacy/streamlit/src/engine/mathematical_calibrator.py:36-62.
Portado sem alteração de regra, de ordem de operações ou de valores padrão.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

# --- Pesos -----------------------------------------------------------------

DEFAULT_GLOBAL_WEIGHTS: dict[str, float] = {
    "target_impact": 0.40,
    "fumikomi_sync": 0.25,
    "posture": 0.20,
    "zanshin": 0.15,
}

# Pesos padrão por tipo de golpe (mathematical_calibrator.py:36-62).
DEFAULT_WEIGHTS_BY_STRIKE_TYPE: dict[str, dict[str, float]] = {
    "MEN": {"target_impact": 0.35, "fumikomi_sync": 0.30, "posture": 0.20, "zanshin": 0.15},
    "KOTE": {"target_impact": 0.45, "fumikomi_sync": 0.25, "posture": 0.18, "zanshin": 0.12},
    "DO": {"target_impact": 0.45, "fumikomi_sync": 0.15, "posture": 0.20, "zanshin": 0.20},
    "TSUKI": {"target_impact": 0.50, "fumikomi_sync": 0.20, "posture": 0.15, "zanshin": 0.15},
}

# 5º pilar: total = base * (1 - HASUJI_BLEND) + hasuji * HASUJI_BLEND
HASUJI_BLEND = 0.15

# --- Eliminatórios ------------------------------------------------------------
# Padrão desde 05/11/2026 (decisão do responsável pelo produto, registrada no legado):
# regra FIK estrita — todos os pilares eliminam. A regra antiga continua disponível.
FIK_STRICT_ELIMINATORY_PILLARS: tuple[str, ...] = (
    "target_impact",
    "fumikomi_sync",
    "posture",
    "zanshin",
    "hasuji",
)
LENIENT_ELIMINATORY_PILLARS: tuple[str, ...] = ("target_impact", "hasuji")
DEFAULT_ELIMINATORY_PILLARS = FIK_STRICT_ELIMINATORY_PILLARS

# --- Limiares -----------------------------------------------------------------
DEFAULT_MIN_TOTAL_SCORE = 0.65

# Sub-limiares usados quando o perfil não define o pilar.
DEFAULT_SUB_THRESHOLDS: dict[str, float] = {
    "target_impact": 0.40,
    "fumikomi_sync": 0.30,
    "posture": 0.30,
    "zanshin": 0.20,
    "hasuji": 0.40,
}

KU_TOTSU_CODE = "KU_TOTSU_VAZIO"
FAILURE_CODES: dict[str, str] = {
    "target_impact": "ALVO_FORA",
    "fumikomi_sync": "SEM_FUMIKOMI",
    "posture": "POSTURA_INCLINADA",
    "zanshin": "SEM_ZANSHIN",
    "hasuji": "HASUJI_INCORRETO",
}

# Ordem de verificação dos pilares (determina a ordem dos códigos em "failed").
_CHECK_ORDER: tuple[str, ...] = ("target_impact", "fumikomi_sync", "posture", "zanshin", "hasuji")


def resolve_weights(config: Mapping[str, Any], strike_type: str | None = None) -> dict[str, float]:
    """Pesos de um golpe: os do tipo no perfil, senão o padrão do tipo, senão os globais do perfil.

    Como no legado, devolve o próprio objeto do perfil quando ele existe (sem cópia).
    """
    global_weights = config.get("weights", DEFAULT_GLOBAL_WEIGHTS)
    if not strike_type:
        return global_weights
    st_clean = strike_type.upper().strip()
    by_strike = config.get("weights_by_strike_type", {})
    if st_clean in by_strike:
        return by_strike[st_clean]
    if st_clean in DEFAULT_WEIGHTS_BY_STRIKE_TYPE:
        return DEFAULT_WEIGHTS_BY_STRIKE_TYPE[st_clean]
    return global_weights


def decide_strike(
    target_score: float,
    fumikomi_score: float,
    posture_score: float,
    zanshin_score: float,
    config: Mapping[str, Any],
    strike_type: str | None = "MEN",
    hasuji_score: float | None = None,
    is_ku_totsu: bool = False,
) -> dict[str, Any]:
    """Decide se um golpe é Yūko-datotsu. Notas em 0..1.

    Invalidam o golpe:
    - nota total abaixo de ``min_total_score``;
    - Ku-totsu;
    - pilar listado em ``pilares_eliminatorios`` abaixo do sub-limiar (padrão: todos).

    Pilar fora da lista de eliminatórios, abaixo do limiar, gera apenas o código em ``failed``.
    ``hasuji_score=None`` significa "não medido": não entra na nota nem nas verificações.
    """
    weights = resolve_weights(config, strike_type)
    min_total = config.get("min_total_score", DEFAULT_MIN_TOTAL_SCORE)
    sub_thresholds = config.get("sub_thresholds", {})
    base_score = (
        target_score * weights.get("target_impact", 0.0)
        + fumikomi_score * weights.get("fumikomi_sync", 0.0)
        + posture_score * weights.get("posture", 0.0)
        + zanshin_score * weights.get("zanshin", 0.0)
    )
    if hasuji_score is not None:
        total_score = base_score * (1.0 - HASUJI_BLEND) + float(hasuji_score) * HASUJI_BLEND
    else:
        total_score = base_score

    eliminatory = set(config.get("pilares_eliminatorios", DEFAULT_ELIMINATORY_PILLARS))
    is_valid = total_score >= min_total
    failed: list[str] = []
    if is_ku_totsu:
        is_valid = False
        failed.append(KU_TOTSU_CODE)

    values = {
        "target_impact": target_score,
        "fumikomi_sync": fumikomi_score,
        "posture": posture_score,
        "zanshin": zanshin_score,
        "hasuji": hasuji_score,
    }
    for key in _CHECK_ORDER:
        value = values[key]
        if value is not None and value < sub_thresholds.get(key, DEFAULT_SUB_THRESHOLDS[key]):
            failed.append(FAILURE_CODES[key])
            if key in eliminatory:
                is_valid = False

    return {
        "is_valid": is_valid,
        "total_score": total_score,
        "weights": weights,
        "min_total": min_total,
        "failed": failed,
    }


def default_weights_by_strike_type() -> dict[str, dict[str, float]]:
    """Cópia profunda dos pesos padrão por tipo de golpe (para inicializar perfis)."""
    return copy.deepcopy(DEFAULT_WEIGHTS_BY_STRIKE_TYPE)
