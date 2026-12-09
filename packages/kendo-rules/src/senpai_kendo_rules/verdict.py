"""Veredito com medição explícita: VÁLIDO, INVÁLIDO ou INCONCLUSIVO.

Regra aprovada em 2026-12-08 (issue #15, B5): um pilar não medido nunca recebe nota padrão.
- Se uma falha MEDIDA já invalida o golpe (Ku-totsu, pilar eliminatório abaixo do
  sub-limiar, supressão por Action Spotting ou falta de contato), o veredito é INVÁLIDO.
- Senão, se algum pilar exigido não foi medido, o veredito é INCONCLUSIVO (nunca válido).
- Com todos os pilares medidos, vale exatamente a decisão do legado (``evaluate_strike``).

Também registra os pilares aproximados (issue #16, B6: zanshin).

Adendo de 2026-12-09 (#25, achado M1): o Hasuji não é pilar exigido. O legado nunca o mede
(dá 0,75 a todo golpe) e o ângulo do rastreador de shinai não é o fio da lâmina. Sem medida,
ele aparece em ``unmeasured`` mas não torna o golpe inconclusivo; com medida, entra na nota
(15%) e na verificação eliminatória exatamente como no legado.
As funções de paridade com o legado (``decide_strike``, ``evaluate_strike``) não mudam.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from .decision import (
    DEFAULT_ELIMINATORY_PILLARS,
    DEFAULT_MIN_TOTAL_SCORE,
    DEFAULT_SUB_THRESHOLDS,
    FAILURE_CODES,
    KU_TOTSU_CODE,
    decide_strike,
    resolve_weights,
)
from .platt import PlattParams, platt_for_profile, predict_proba
from .post_rules import NOTE_ACTION_SPOTTING, NOTE_OUT_OF_MAAI

VALIDO = "VALIDO"
INVALIDO = "INVALIDO"
INCONCLUSIVO = "INCONCLUSIVO"

# Pilares exigidos para um veredito. Seme é apenas informativo (não entra na nota).
REQUIRED_PILLARS: tuple[str, ...] = ("target_impact", "fumikomi_sync", "posture", "zanshin")
# Pilares que entram na decisão quando medidos, mas cuja falta não torna o golpe inconclusivo.
OPTIONAL_PILLARS: tuple[str, ...] = ("hasuji",)
_ALL_PILLARS: tuple[str, ...] = REQUIRED_PILLARS + OPTIONAL_PILLARS
DEFAULT_APPROXIMATED: tuple[str, ...] = ("zanshin",)


def evaluate_measured_strike(
    profile: Mapping[str, Any],
    target_score: Optional[float],
    fumikomi_score: Optional[float],
    posture_score: Optional[float],
    zanshin_score: Optional[float],
    hasuji_score: Optional[float],
    seme_score: Optional[float] = None,
    strike_type: Optional[str] = "MEN",
    is_ku_totsu: bool = False,
    suppressed_by: Optional[str] = None,
    is_contact_range: bool = True,
    platt: Optional[PlattParams] = None,
    approximated: tuple[str, ...] = DEFAULT_APPROXIMATED,
) -> dict[str, Any]:
    """Avalia um golpe em que ``None`` significa "não medido"."""
    values = {
        "target_impact": target_score,
        "fumikomi_sync": fumikomi_score,
        "posture": posture_score,
        "zanshin": zanshin_score,
        "hasuji": hasuji_score,
    }
    norm_strike = strike_type.upper().strip() if strike_type else "MEN"
    unmeasured = [p for p in _ALL_PILLARS if values[p] is None]
    missing_required = [p for p in REQUIRED_PILLARS if values[p] is None]
    eliminatory = set(profile.get("pilares_eliminatorios", DEFAULT_ELIMINATORY_PILLARS))
    sub_thresholds = profile.get("sub_thresholds", {})

    notes: list[str] = []
    if suppressed_by is not None:
        notes.append(NOTE_ACTION_SPOTTING.format(cls=suppressed_by))
    if not is_contact_range:
        notes.append(NOTE_OUT_OF_MAAI)

    base: dict[str, Any] = {
        "strike_type": norm_strike,
        "profile_used": profile.get("name", "Custom"),
        "weights_used": resolve_weights(profile, norm_strike),
        "min_total": profile.get("min_total_score", DEFAULT_MIN_TOTAL_SCORE),
        "is_ku_totsu": is_ku_totsu,
        "contact_valid": is_contact_range,
        "unmeasured": unmeasured,
        "approximated": [p for p in approximated if p not in unmeasured],
        "seme_score": seme_score,
        "notes": notes,
    }

    if not missing_required:
        decision = decide_strike(
            target_score, fumikomi_score, posture_score, zanshin_score,  # type: ignore[arg-type]
            config=profile, strike_type=norm_strike, hasuji_score=hasuji_score, is_ku_totsu=is_ku_totsu,
        )
        params = platt if platt is not None else platt_for_profile(profile)
        valid = decision["is_valid"] and suppressed_by is None and is_contact_range
        return {
            **base,
            "status": VALIDO if valid else INVALIDO,
            "is_valid": valid,
            "failed": decision["failed"],
            "total_score": decision["total_score"],
            "probability": round(predict_proba(params, decision["total_score"]), 4),
        }

    failed: list[str] = [KU_TOTSU_CODE] if is_ku_totsu else []
    decisive = is_ku_totsu or suppressed_by is not None or not is_contact_range
    for pillar in _ALL_PILLARS:
        value = values[pillar]
        if value is not None and value < sub_thresholds.get(pillar, DEFAULT_SUB_THRESHOLDS[pillar]):
            failed.append(FAILURE_CODES[pillar])
            decisive = decisive or pillar in eliminatory

    return {
        **base,
        "status": INVALIDO if decisive else INCONCLUSIVO,
        "is_valid": False,
        "failed": failed,
        "total_score": None,
        "probability": None,
    }
