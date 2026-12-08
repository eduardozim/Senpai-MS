"""Pós-regras do pipeline (Ku-totsu por Maai, valores padrão, supressão e contato).

O legado implementa isto em linha dentro de SenpAIPipeline.process_video
(legacy/streamlit/src/pipeline.py:611-649), sem função isolada para comparação
diferencial. Os casos abaixo transcrevem aquele código ramo a ramo.
"""

from __future__ import annotations

import pytest

import senpai_kendo_rules as kr


def test_defaults_when_multimodal_is_empty_are_flagged():
    pin = kr.resolve_pillar_inputs({}, maai_3d=None)
    assert (pin.target_score, pin.hasuji_score, pin.seme_score) == (0.60, 0.75, 0.70)
    assert pin.is_ku_totsu is False and pin.is_contact_range is True
    assert pin.defaulted == ("collision_score", "hasuji_score", "seme_score")


def test_measured_values_are_used_and_not_flagged():
    mm = {"collision_score": 0.9, "hasuji_score": 0.8, "seme_score": 0.1, "is_ku_totsu": False}
    pin = kr.resolve_pillar_inputs(mm, maai_3d=0.3)
    assert (pin.target_score, pin.hasuji_score, pin.seme_score) == (0.9, 0.8, 0.1)
    assert pin.defaulted == ()


@pytest.mark.parametrize("maai,expected", [(0.55, False), (0.5500001, True), (None, False), (0.0, False)])
def test_maai_3d_threshold_is_strictly_greater_than_055(maai, expected):
    assert kr.resolve_pillar_inputs({}, maai_3d=maai).is_ku_totsu is expected


def test_multimodal_ku_totsu_kept_even_with_short_maai():
    pin = kr.resolve_pillar_inputs({"is_ku_totsu": True}, maai_3d=0.1)
    assert pin.is_ku_totsu is True and pin.is_contact_range is False


def test_contact_marks_contact_valid_and_keeps_decision():
    out = kr.apply_post_rules({"is_valid": True}, {}, is_contact_range=True)
    assert out == {"is_valid": True, "contact_valid": True}


def test_action_spotting_suppresses():
    out = kr.apply_post_rules({"is_valid": True}, {"suppress_false_trigger": True, "predicted_class": "TSUBAZERIAI"}, True)
    assert out["is_valid"] is False
    assert out["notes"] == "Ação suprimida por Action Spotting (TSUBAZERIAI)."
    assert out["contact_valid"] is True


def test_no_contact_overrides_and_wins_note():
    ev = {"is_valid": True}
    out = kr.apply_post_rules(ev, {"suppress_false_trigger": True, "predicted_class": "X"}, is_contact_range=False)
    assert out == {
        "is_valid": False,
        "is_valid_ippon": False,
        "contact_valid": False,
        "notes": "Fora do Maai (Sem contato com oponente / Ku-totsu)",
    }
    assert ev == {"is_valid": True}  # entrada não é alterada
