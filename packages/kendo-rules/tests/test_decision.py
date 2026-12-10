"""Regras de decisão: cenários positivos, negativos e de limite (sem depender do legado)."""

from __future__ import annotations

import pytest

import senpai_kendo_rules as kr
from senpai_kendo_rules.decision import default_weights_by_strike_type

PERFECT = {"target_score": 1.0, "fumikomi_score": 1.0, "posture_score": 1.0, "zanshin_score": 1.0}
GLOBAL_ONLY = {"weights": kr.DEFAULT_GLOBAL_WEIGHTS, "min_total_score": 0.65}


# --- Resolução de pesos ------------------------------------------------------

def test_weights_without_strike_type_are_profile_globals():
    cfg = {"weights": {"target_impact": 1.0}}
    assert kr.resolve_weights(cfg, None) is cfg["weights"]
    assert kr.resolve_weights(cfg, "") is cfg["weights"]


def test_weights_default_globals_when_profile_has_none():
    assert kr.resolve_weights({}, None) == kr.DEFAULT_GLOBAL_WEIGHTS


def test_weights_profile_strike_type_wins_and_is_normalized():
    custom = {"target_impact": 0.9, "fumikomi_sync": 0.1, "posture": 0.0, "zanshin": 0.0}
    cfg = {"weights_by_strike_type": {"KOTE": custom}}
    assert kr.resolve_weights(cfg, "  kote ") is custom


def test_weights_fall_back_to_default_by_strike_type():
    assert kr.resolve_weights({}, "do") == kr.DEFAULT_WEIGHTS_BY_STRIKE_TYPE["DO"]


def test_weights_unknown_strike_type_uses_globals():
    cfg = {"weights": {"posture": 1.0}}
    assert kr.resolve_weights(cfg, "NUKI") is cfg["weights"]


def test_default_weights_by_strike_type_sum_to_one_and_copy_is_independent():
    for weights in kr.DEFAULT_WEIGHTS_BY_STRIKE_TYPE.values():
        assert sum(weights.values()) == pytest.approx(1.0)
    copy_ = default_weights_by_strike_type()
    copy_["MEN"]["posture"] = 99
    assert kr.DEFAULT_WEIGHTS_BY_STRIKE_TYPE["MEN"]["posture"] == 0.20


# --- Nota total ----------------------------------------------------------------

def test_total_is_weighted_sum_without_hasuji():
    res = kr.decide_strike(1.0, 0.0, 0.0, 0.0, GLOBAL_ONLY, strike_type=None)
    assert res["total_score"] == pytest.approx(0.40)


def test_total_blends_hasuji_at_15_percent():
    res = kr.decide_strike(**PERFECT, config=GLOBAL_ONLY, strike_type=None, hasuji_score=0.0)
    assert res["total_score"] == pytest.approx(0.85)


def test_missing_weight_key_counts_as_zero():
    cfg = {"weights": {"target_impact": 1.0}, "min_total_score": 0.5}
    res = kr.decide_strike(0.6, 0.0, 0.0, 0.0, cfg, strike_type=None, )
    assert res["total_score"] == pytest.approx(0.6)


def test_default_min_total_is_065():
    assert kr.decide_strike(**PERFECT, config={})["min_total"] == kr.DEFAULT_MIN_TOTAL_SCORE == 0.65


# --- Positivo / negativo / limites ---------------------------------------------

def test_perfect_strike_is_valid():
    res = kr.decide_strike(**PERFECT, config={}, hasuji_score=1.0)
    assert res["is_valid"] is True
    assert res["failed"] == []


def test_total_exactly_at_minimum_is_valid():
    cfg = {"weights": {"target_impact": 1.0}, "min_total_score": 0.5, "pilares_eliminatorios": []}
    assert kr.decide_strike(0.5, 0, 0, 0, cfg, strike_type=None)["is_valid"] is True


def test_total_just_below_minimum_is_invalid():
    cfg = {"weights": {"target_impact": 1.0}, "min_total_score": 0.5, "pilares_eliminatorios": []}
    res = kr.decide_strike(0.5 - 1e-9, 0, 0, 0, cfg, strike_type=None)
    assert res["is_valid"] is False


def test_ku_totsu_invalidates_even_perfect_strike():
    res = kr.decide_strike(**PERFECT, config={}, hasuji_score=1.0, is_ku_totsu=True)
    assert res["is_valid"] is False
    assert res["failed"] == ["KU_TOTSU_VAZIO"]


@pytest.mark.parametrize("pillar,code", list(kr.FAILURE_CODES.items()))
def test_each_pillar_below_default_threshold_eliminates(pillar, code):
    scores = {"target_impact": 1.0, "fumikomi_sync": 1.0, "posture": 1.0, "zanshin": 1.0, "hasuji": 1.0}
    scores[pillar] = kr.DEFAULT_SUB_THRESHOLDS[pillar] - 1e-9
    res = kr.decide_strike(
        scores["target_impact"], scores["fumikomi_sync"], scores["posture"], scores["zanshin"],
        config={"min_total_score": 0.0}, hasuji_score=scores["hasuji"],
    )
    assert res["failed"] == [code]
    assert res["is_valid"] is False


@pytest.mark.parametrize("pillar", list(kr.FAILURE_CODES))
def test_pillar_exactly_at_threshold_passes(pillar):
    scores = {"target_impact": 1.0, "fumikomi_sync": 1.0, "posture": 1.0, "zanshin": 1.0, "hasuji": 1.0}
    scores[pillar] = kr.DEFAULT_SUB_THRESHOLDS[pillar]
    res = kr.decide_strike(
        scores["target_impact"], scores["fumikomi_sync"], scores["posture"], scores["zanshin"],
        config={"min_total_score": 0.0}, hasuji_score=scores["hasuji"],
    )
    assert res["failed"] == []
    assert res["is_valid"] is True


def test_profile_sub_threshold_overrides_default():
    cfg = {"min_total_score": 0.0, "sub_thresholds": {"posture": 0.9}}
    res = kr.decide_strike(1.0, 1.0, 0.85, 1.0, cfg)
    assert res["failed"] == ["POSTURA_INCLINADA"]


def test_non_eliminatory_pillar_is_only_an_observation():
    cfg = {"min_total_score": 0.0, "pilares_eliminatorios": list(kr.LENIENT_ELIMINATORY_PILLARS)}
    res = kr.decide_strike(1.0, 0.0, 1.0, 1.0, cfg)
    assert res["failed"] == ["SEM_FUMIKOMI"]
    assert res["is_valid"] is True


def test_lenient_still_eliminates_target_and_hasuji():
    cfg = {"min_total_score": 0.0, "pilares_eliminatorios": list(kr.LENIENT_ELIMINATORY_PILLARS)}
    assert kr.decide_strike(0.0, 1, 1, 1, cfg)["is_valid"] is False
    assert kr.decide_strike(1, 1, 1, 1, cfg, hasuji_score=0.0)["is_valid"] is False


def test_hasuji_none_is_not_checked():
    res = kr.decide_strike(**PERFECT, config={}, hasuji_score=None)
    assert "HASUJI_INCORRETO" not in res["failed"]


def test_failure_order_is_stable():
    res = kr.decide_strike(0, 0, 0, 0, {}, hasuji_score=0, is_ku_totsu=True)
    assert res["failed"] == [
        "KU_TOTSU_VAZIO", "ALVO_FORA", "SEM_FUMIKOMI", "POSTURA_INCLINADA", "SEM_ZANSHIN", "HASUJI_INCORRETO",
    ]


def test_default_is_fik_strict():
    assert kr.DEFAULT_ELIMINATORY_PILLARS == kr.FIK_STRICT_ELIMINATORY_PILLARS
    assert set(kr.FIK_STRICT_ELIMINATORY_PILLARS) == set(kr.FAILURE_CODES)
