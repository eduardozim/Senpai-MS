"""Avaliação completa de um golpe (decisão + probabilidade + relatório).

Origem: legacy/streamlit/src/engine/calibrator.py:207-267 (CalibrationEngine.evaluate_strike).
Diferença deliberada de forma, não de regra: aqui é uma função pura que recebe o perfil
ativo e os parâmetros de Platt, em vez de ler um arquivo e guardar estado.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .decision import decide_strike
from .platt import PlattParams, platt_for_profile, predict_proba


def evaluate_strike(
    profile: Mapping[str, Any],
    target_score: float,
    fumikomi_score: float,
    posture_score: float,
    zanshin_score: float,
    strike_type: str | None = "MEN",
    hasuji_score: float | None = None,
    seme_score: float | None = None,
    is_ku_totsu: bool = False,
    platt: PlattParams | None = None,
) -> dict[str, Any]:
    """Aplica o perfil, decide a validade e calcula a probabilidade calibrada.

    ``platt`` permite informar parâmetros já ajustados em memória; se omitido,
    são derivados do perfil (mesma regra do legado).
    """
    norm_strike = strike_type.upper().strip() if strike_type else "MEN"
    decision = decide_strike(
        target_score,
        fumikomi_score,
        posture_score,
        zanshin_score,
        config=profile,
        strike_type=norm_strike,
        hasuji_score=hasuji_score,
        is_ku_totsu=is_ku_totsu,
    )
    total_score = decision["total_score"]
    params = platt if platt is not None else platt_for_profile(profile)
    prob = predict_proba(params, total_score)
    prob_pct = round(prob * 100.0, 1)

    sub_scores: dict[str, float] = {
        "target_impact": round(target_score * 100, 1),
        "fumikomi_sync": round(fumikomi_score * 100, 1),
        "posture": round(posture_score * 100, 1),
        "zanshin": round(zanshin_score * 100, 1),
    }
    if hasuji_score is not None:
        sub_scores["hasuji"] = round(hasuji_score * 100, 1)
    if seme_score is not None:
        sub_scores["seme"] = round(seme_score * 100, 1)

    return {
        "is_valid": decision["is_valid"],
        "total_score": round(total_score * 100, 1),
        "min_required": round(decision["min_total"] * 100, 1),
        "probability": round(prob, 4),
        "probability_pct": prob_pct,
        "probability_label": f"{prob_pct}%",
        "strike_type": norm_strike,
        "profile_used": profile.get("name", "Custom"),
        "weights_used": decision["weights"],
        "sub_scores": sub_scores,
        "failed_subcriteria": decision["failed"],
        "hasuji_score": round(hasuji_score, 3) if hasuji_score is not None else None,
        "seme_score": round(seme_score, 3) if seme_score is not None else None,
        "is_ku_totsu": is_ku_totsu,
    }
