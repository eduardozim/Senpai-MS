"""Platt, perfis e avaliação completa (sem depender do legado)."""

from __future__ import annotations

import pytest

import senpai_kendo_rules as kr


# --- Platt --------------------------------------------------------------------

def test_platt_midpoint_is_50_percent():
    params = kr.PlattParams(a=10.0, b=-7.0)
    assert kr.predict_proba(params, 0.7) == pytest.approx(0.5)


def test_platt_is_monotonic():
    params = kr.PlattParams(a=12.0, b=-8.0)
    probs = [kr.predict_proba(params, s / 10) for s in range(11)]
    assert probs == sorted(probs)


def test_platt_clamps_extremes_without_overflow():
    params = kr.PlattParams(a=1e6, b=0.0)
    assert kr.predict_proba(params, 1.0) == pytest.approx(1.0)
    assert kr.predict_proba(params, -1.0) == pytest.approx(0.0, abs=1e-15)
    assert kr.predict_proba(params, -1.0) > 0.0


def test_platt_dict_roundtrip_and_defaults():
    assert kr.PlattParams.from_dict({}) == kr.PlattParams(12.0, -8.0, False)
    params = kr.PlattParams.from_dict({"a": 18.123456, "b": -3.42081, "is_fitted": 1})
    assert params.to_dict() == {"a": 18.1235, "b": -3.4208, "is_fitted": True}


def test_platt_for_profile_uses_stored_params():
    assert kr.platt_for_profile({"platt_scaling": {"a": 5, "b": -2}}) == kr.PlattParams(5.0, -2.0, False)


@pytest.mark.parametrize("profile,expected_b", [({}, -12.0 * 0.65), ({"min_total_score": 0.8, "platt_scaling": {}}, -12.0 * 0.8)])
def test_platt_for_profile_without_params_centers_on_minimum(profile, expected_b):
    params = kr.platt_for_profile(profile)
    assert params.a == 12.0
    assert params.b == pytest.approx(expected_b)


def test_recentered_keeps_slope():
    params = kr.PlattParams(a=20.0, b=0.0, is_fitted=True).recentered(0.7)
    assert params == kr.PlattParams(a=20.0, b=-14.0, is_fitted=True)


# --- Perfis -------------------------------------------------------------------

def test_select_known_profile_returns_copy():
    profiles = {"rigido": {"name": "R"}, "normal": {"name": "N"}}
    key, prof = kr.select_profile(profiles, "rigido")
    assert (key, prof) == ("rigido", {"name": "R"})
    prof["name"] = "x"
    assert profiles["rigido"]["name"] == "R"


def test_select_unknown_profile_falls_back_to_normal_or_empty():
    assert kr.select_profile({"normal": {"name": "N"}}, "zzz") == ("normal", {"name": "N"})
    assert kr.select_profile({}, "zzz") == ("normal", {})


def test_normalize_weights_sum_to_one_and_round_minimum():
    prof, params = kr.normalize_custom_weights({}, kr.PlattParams(10.0, 0.0), 0.7249, 1, 1, 1, 0)
    assert sum(prof["weights"].values()) == pytest.approx(1.0)
    assert prof["min_total_score"] == 0.72
    assert params.b == pytest.approx(-7.249)  # recentrado sem arredondar, como no legado


def test_normalize_zero_weights_does_not_divide_by_zero():
    prof, _ = kr.normalize_custom_weights({}, kr.PlattParams(), 0.7, 0, 0, 0, 0)
    assert prof["weights"] == {"target_impact": 0.0, "fumikomi_sync": 0.0, "posture": 0.0, "zanshin": 0.0} | {"target_impact": 1.0}


def test_normalize_by_strike_type_creates_defaults_and_does_not_mutate_input():
    original = {"name": "x"}
    prof, _ = kr.normalize_custom_weights(original, kr.PlattParams(), 0.7, 1, 0, 0, 0, strike_type=" kote")
    assert prof["weights_by_strike_type"]["KOTE"]["target_impact"] == 1.0
    assert prof["weights_by_strike_type"]["MEN"] == kr.DEFAULT_WEIGHTS_BY_STRIKE_TYPE["MEN"]
    assert original == {"name": "x"}


def test_normalize_by_strike_type_keeps_existing_strike_weights():
    original = {"weights_by_strike_type": {"DO": {"posture": 1.0}}}
    prof, _ = kr.normalize_custom_weights(original, kr.PlattParams(), 0.7, 0, 1, 0, 0, strike_type="MEN")
    assert prof["weights_by_strike_type"]["DO"] == {"posture": 1.0}
    assert prof["weights_by_strike_type"]["MEN"]["fumikomi_sync"] == 1.0
    assert "MEN" not in original["weights_by_strike_type"]


def test_fallback_profile_shape():
    normal = kr.FALLBACK_PROFILES["normal"]
    assert normal["min_total_score"] == 0.65
    assert normal["platt_scaling"] == {"a": 12.0, "b": -8.0, "is_fitted": False}


# --- Avaliação completa -----------------------------------------------------------

def test_evaluate_strike_report_fields():
    profile = {"name": "Teste", "min_total_score": 0.5, "platt_scaling": {"a": 10.0, "b": -5.0}}
    res = kr.evaluate_strike(profile, 0.8, 0.7, 0.6, 0.5, strike_type=" kote", hasuji_score=0.9, seme_score=0.4)
    assert res["strike_type"] == "KOTE"
    assert res["profile_used"] == "Teste"
    assert res["min_required"] == 50.0
    assert res["sub_scores"] == {"target_impact": 80.0, "fumikomi_sync": 70.0, "posture": 60.0, "zanshin": 50.0, "hasuji": 90.0, "seme": 40.0}
    assert res["hasuji_score"] == 0.9 and res["seme_score"] == 0.4
    assert res["probability_label"] == f"{res['probability_pct']}%"
    assert res["is_valid"] is True


def test_evaluate_strike_without_optional_scores():
    res = kr.evaluate_strike({}, 0.8, 0.7, 0.6, 0.5, strike_type=None)
    assert res["strike_type"] == "MEN"
    assert res["profile_used"] == "Custom"
    assert "hasuji" not in res["sub_scores"] and "seme" not in res["sub_scores"]
    assert res["hasuji_score"] is None and res["seme_score"] is None


def test_evaluate_strike_accepts_explicit_platt():
    res = kr.evaluate_strike({}, 1, 1, 1, 1, platt=kr.PlattParams(a=0.0, b=0.0))
    assert res["probability"] == 0.5
