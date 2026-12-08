"""Pilares biomecânicos: unitários e diferencial contra o legado (tolerância 1e-9)."""

from __future__ import annotations

import random

import pytest

from senpai_ai_engine import motion as m

TOL = 1e-9


def pt(x, y, z=0.0):
    return {"x": x, "y": y, "z": z}


UPRIGHT = {"RIGHT_SHOULDER": pt(0.5, 0.3), "RIGHT_HIP": pt(0.5, 0.6)}


# --- Unitários ---------------------------------------------------------------

def test_angle_right_and_degenerate():
    assert m.calculate_angle_3d((1, 0, 0), (0, 0, 0), (0, 1, 0)) == pytest.approx(90.0)
    assert m.calculate_angle_3d((0, 0, 0), (0, 0, 0), (1, 0, 0)) == 180.0


def test_target_no_landmarks_and_no_wrist():
    assert m.evaluate_target_impact("MEN", None) == 0.0
    assert m.evaluate_target_impact("MEN", {"NOSE": pt(0.5, 0.2)}) == 0.5


@pytest.mark.parametrize(
    "strike,lm,expected",
    [
        ("メ MEN", {"RIGHT_WRIST": pt(0.5, 0.2), "NOSE": pt(0.5, 0.2)}, 1.0),
        ("men", {"LEFT_WRIST": pt(0.5, 0.45)}, max(0.0, 1 - 0.2 * 2.5)),        # nariz padrão 0.25
        ("KOTE", {"RIGHT_WRIST": pt(0.5, 0.5)}, 0.70),                          # sem cotovelo/ombro
        ("DO", {"RIGHT_WRIST": pt(0.5, 0.6)}, 1.0),                              # quadril padrão 0.60
        ("DO", {"RIGHT_WRIST": pt(0.5, 0.1), "LEFT_HIP": pt(0.5, 0.9)}, 0.0),
        ("TSUKI", {"RIGHT_WRIST": pt(0.5, 0.4)}, 1.0),                           # ombro padrão 0.40
        ("NUKI", {"RIGHT_WRIST": pt(0.5, 0.3), "RIGHT_SHOULDER": pt(0.5, 0.3)}, 1.0),
    ],
)
def test_target_by_strike(strike, lm, expected):
    assert m.evaluate_target_impact(strike, lm) == pytest.approx(expected)


def test_target_kote_uses_elbow_angle():
    lm = {"RIGHT_WRIST": pt(0.9, 0.5), "RIGHT_ELBOW": pt(0.7, 0.5), "RIGHT_SHOULDER": pt(0.5, 0.5)}
    assert m.evaluate_target_impact("KOTE", lm) == pytest.approx(1 - 25 / 60)  # 180°


def test_fumikomi_out_of_range():
    assert m.evaluate_fumikomi_sync([None] * 10, 3) == (0.5, 0.0)
    assert m.evaluate_fumikomi_sync([None] * 10, 10) == (0.5, 0.0)


def test_fumikomi_feet_at_rest_is_neutral():
    hist = [{"RIGHT_ANKLE": pt(0.5, 0.9)}] * 12
    assert m.evaluate_fumikomi_sync(hist, 6) == (0.75, 0.0)


def test_fumikomi_peak_at_impact_is_perfect():
    hist = [{"RIGHT_ANKLE": pt(0.5, 0.9)} for _ in range(12)]
    hist[6] = {"RIGHT_ANKLE": pt(0.6, 0.9)}
    assert m.evaluate_fumikomi_sync(hist, 6) == (1.0, 0.0)


def test_fumikomi_late_foot_and_gaps():
    hist = [{"RIGHT_ANKLE": pt(0.5, 0.9)} for _ in range(14)]
    hist[9] = {"LEFT_ANKLE": pt(0.7, 0.9)}
    hist[3] = None                      # frame vazio
    hist[4] = {"NOSE": pt(0.1, 0.1)}    # sem pé
    hist[5] = {"RIGHT_ANKLE": {"x": 0.5}}  # pé sem y
    score, offset = m.evaluate_fumikomi_sync(hist, 6)
    assert offset == pytest.approx(3 * 33.3)
    assert score == pytest.approx(1 - 99.9 / 150)


def test_posture_cases():
    assert m.evaluate_posture(None) == 0.0
    assert m.evaluate_posture({"RIGHT_HIP": pt(0.5, 0.6)}) == 0.75
    assert m.evaluate_posture({"RIGHT_SHOULDER": pt(0.5, 0.5), "RIGHT_HIP": pt(0.5, 0.5)}) == 0.0
    assert m.evaluate_posture(UPRIGHT) == 1.0
    leaning = {"LEFT_SHOULDER": pt(0.7, 0.3), "LEFT_HIP": pt(0.5, 0.6)}  # ~33,7°
    assert 0.0 < m.evaluate_posture(leaning) < 1.0
    assert m.evaluate_posture(leaning, camera_angle_deg=20) < m.evaluate_posture(leaning, camera_angle_deg=90)


def test_zanshin_cases():
    assert m.evaluate_zanshin([UPRIGHT] * 5, 2, 5) == 0.5      # end fora do histórico
    assert m.evaluate_zanshin([UPRIGHT] * 5, 3, 3) == 0.5      # impacto >= fim
    assert m.evaluate_zanshin([UPRIGHT, None, None, UPRIGHT], 0, 3) == 0.5  # sem frames válidos
    assert m.evaluate_zanshin([UPRIGHT] * 6, 1, 4) == 1.0


# --- Diferencial contra o legado ------------------------------------------------

NAMES = [
    "NOSE", "RIGHT_EAR", "LEFT_EAR", "RIGHT_SHOULDER", "LEFT_SHOULDER", "RIGHT_ELBOW", "LEFT_ELBOW",
    "RIGHT_WRIST", "LEFT_WRIST", "RIGHT_HIP", "LEFT_HIP", "RIGHT_ANKLE", "LEFT_ANKLE",
    "RIGHT_FOOT_INDEX", "LEFT_FOOT_INDEX",
]


def _random_lm(rng):
    if rng.random() < 0.1:
        return None
    return {n: pt(rng.random(), rng.random(), rng.random() * 0.1) for n in NAMES if rng.random() < 0.8}


def _random_history(rng):
    hist = [_random_lm(rng) for _ in range(rng.randint(1, 30))]
    if rng.random() < 0.3:  # pés parados em parte do histórico
        for lm in hist:
            if lm:
                lm["RIGHT_FOOT_INDEX"] = pt(0.5, 0.9)
    return hist


@pytest.mark.legacy
def test_motion_matches_legacy(legacy):
    rng = random.Random(1234)
    bio = legacy.bio
    for _ in range(4000):
        hist = _random_history(rng)
        impact = rng.randint(0, len(hist) + 2)
        end = rng.randint(0, len(hist) + 2)
        lm = rng.choice(hist)
        strike = rng.choice(["MEN", "KOTE", "DO", "TSUKI", "コ KOTE", "x"])
        angle = rng.choice([None, 10.0, 30.0, 65.0, 120.0])

        old_f = bio.evaluate_fumikomi_sync(hist, impact)
        new_f = m.evaluate_fumikomi_sync(hist, impact)
        assert new_f[0] == pytest.approx(old_f[0], abs=TOL) and new_f[1] == pytest.approx(old_f[1], abs=TOL)
        assert m.evaluate_posture(lm, angle) == pytest.approx(bio.evaluate_posture(lm, angle), abs=TOL)
        assert m.evaluate_zanshin(hist, impact, end) == pytest.approx(bio.evaluate_zanshin(hist, impact, end), abs=TOL)
        assert m.evaluate_target_impact(strike, lm) == pytest.approx(bio.evaluate_target_impact(strike, lm), abs=TOL)
