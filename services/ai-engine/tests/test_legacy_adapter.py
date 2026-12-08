"""Adaptador pose.v1 → landmarks do legado."""

from __future__ import annotations

import random

import pytest

from conftest import fake_result
from senpai_ai_engine.legacy_adapter import frame_to_legacy, person_to_legacy
from senpai_ai_engine.pose import result_to_pose_frame
from senpai_schemas import COCO17_KEYPOINTS, ModelInfo

INFO = ModelInfo("yolo26n-pose", "0" * 64, "cuda", "fp16", {"conf": 0.25})
W, H = 1280, 720
IDX = {n: i for i, n in enumerate(COCO17_KEYPOINTS)}


def _person(**overrides):
    """Pessoa com todos os pontos visíveis; overrides: NOME=(px, py, conf)."""
    kp = [[100.0 + 10 * i, 100.0 + 20 * i, 0.9] for i in range(17)]
    for name, val in overrides.items():
        kp[IDX[name]] = list(val)
    return kp


def _adapt(kpts, w=W, h=H):
    frame = result_to_pose_frame(fake_result(kpts, w, h), INFO, "s", 0, 0.0)
    return frame_to_legacy(frame)


# --- Unitários ---------------------------------------------------------------

def test_full_person_has_feet_copied_from_ankles():
    (cand,) = _adapt([_person()])
    assert cand.landmarks["RIGHT_FOOT_INDEX"] == cand.landmarks["RIGHT_ANKLE"]
    assert cand.landmarks["LEFT_HEEL"] == cand.landmarks["LEFT_ANKLE"]
    assert set(cand.synthesized) == {"RIGHT_FOOT_INDEX", "RIGHT_HEEL", "LEFT_FOOT_INDEX", "LEFT_HEEL"}


def test_low_conf_and_corner_points_are_dropped():
    (cand,) = _adapt([_person(NOSE=(500, 500, 0.19), LEFT_EYE=(3, 3, 0.99), RIGHT_EYE=(3, 50, 0.99))])
    assert "NOSE" not in cand.landmarks and "LEFT_EYE" not in cand.landmarks
    assert cand.landmarks["RIGHT_EYE"]["px"] == 3


def test_missing_right_ankle_mirrors_left():
    (cand,) = _adapt([_person(RIGHT_ANKLE=(0, 0, 0.0))])
    assert cand.landmarks["RIGHT_ANKLE"] == cand.landmarks["LEFT_ANKLE"]
    assert "RIGHT_ANKLE" in cand.synthesized


def test_missing_left_ankle_mirrors_right():
    (cand,) = _adapt([_person(LEFT_ANKLE=(0, 0, 0.0))])
    assert "LEFT_ANKLE" in cand.synthesized


def test_both_ankles_missing_synthesized_from_hip():
    (cand,) = _adapt([_person(RIGHT_ANKLE=(0, 0, 0), LEFT_ANKLE=(0, 0, 0), RIGHT_HIP=(640, 700, 0.9))])
    ankle = cand.landmarks["RIGHT_ANKLE"]
    assert ankle["y"] == 1.0 and ankle["visibility"] == 0.5 and ankle["py"] == H - 1


def test_wrist_mirroring_both_directions():
    (c1,) = _adapt([_person(LEFT_WRIST=(0, 0, 0))])
    assert c1.landmarks["LEFT_WRIST"]["px"] == c1.landmarks["RIGHT_WRIST"]["px"] - 10
    (c2,) = _adapt([_person(RIGHT_WRIST=(0, 0, 0), LEFT_WRIST=(1275, 300, 0.9))])
    assert c2.landmarks["RIGHT_WRIST"]["px"] == W - 1


def test_person_without_hips_is_discarded_and_order_kept():
    cands = _adapt([_person(LEFT_HIP=(0, 0, 0)), _person(), _person()])
    assert [c.person_index for c in cands] == [1, 2]


def test_no_ankles_no_hip_means_no_feet():
    cand = person_to_legacy(
        result_to_pose_frame(
            fake_result([_person(RIGHT_ANKLE=(0, 0, 0), LEFT_ANKLE=(0, 0, 0), RIGHT_HIP=(0, 0, 0))], W, H), INFO, "s", 0, 0
        ).persons[0],
        W,
        H,
    )
    assert cand is None  # sem quadril direito a pessoa também é descartada


def test_integer_pixels_survive_normalization_roundtrip():
    (cand,) = _adapt([_person(NOSE=(4.0, 4.0, 0.9))], w=1919, h=1077)
    assert (cand.landmarks["NOSE"]["px"], cand.landmarks["NOSE"]["py"]) == (4, 4)


# --- Diferencial contra o legado -------------------------------------------------

def _random_person(rng):
    kp = []
    for _ in range(17):
        r = rng.random()
        if r < 0.15:
            kp.append([rng.random() * W, rng.random() * H, rng.random() * 0.2])  # conf baixa
        elif r < 0.20:
            kp.append([rng.choice([0, 1, 2, 3]), rng.choice([0, 3, 3.0001]), 0.9])  # canto
        elif r < 0.30:
            kp.append([float(rng.randrange(W)), float(rng.randrange(H)), 0.2])  # inteiros, conf no limite
        else:
            kp.append([rng.random() * W, rng.random() * H, 0.2 + rng.random() * 0.8])
    return kp


def _assert_same(legacy_list, cands):
    assert len(legacy_list) == len(cands)
    for old, cand in zip(legacy_list, cands):
        new = cand.landmarks
        assert set(old) == set(new)
        for name in old:
            o, n = old[name], new[name]
            assert (o["px"], o["py"], o["z"]) == (n["px"], n["py"], n["z"]), name
            assert o["visibility"] == pytest.approx(n["visibility"], abs=1e-12)
            # o legado divide em float32; aqui em float64
            assert o["x"] == pytest.approx(n["x"], abs=1e-6), name
            assert o["y"] == pytest.approx(n["y"], abs=1e-6), name


@pytest.mark.legacy
def test_adapter_matches_legacy_on_random_keypoints(legacy):
    rng = random.Random(42)
    for _ in range(3000):
        kpts = [_random_person(rng) for _ in range(rng.randint(0, 3))]
        res = fake_result(kpts, W, H)
        old = legacy.detector._single_yolo_result_to_landmarks(res, W, H)
        new = frame_to_legacy(result_to_pose_frame(res, INFO, "s", 0, 0.0))
        _assert_same(old, new)


@pytest.mark.legacy
def test_adapter_matches_legacy_on_handcrafted_branches(legacy):
    cases = [
        [_person()],
        [_person(RIGHT_ANKLE=(0, 0, 0))],
        [_person(LEFT_ANKLE=(0, 0, 0))],
        [_person(RIGHT_ANKLE=(0, 0, 0), LEFT_ANKLE=(0, 0, 0), RIGHT_HIP=(640, 700, 0.9))],
        [_person(LEFT_WRIST=(0, 0, 0))],
        [_person(RIGHT_WRIST=(0, 0, 0), LEFT_WRIST=(1275, 300, 0.9))],
        [_person(LEFT_HIP=(0, 0, 0)), _person()],
        [_person(NOSE=(4.0, 4.0, 0.9), LEFT_EYE=(3, 3, 0.99))],
    ]
    for kpts in cases:
        res = fake_result(kpts, W, H)
        _assert_same(
            legacy.detector._single_yolo_result_to_landmarks(res, W, H),
            frame_to_legacy(result_to_pose_frame(res, INFO, "s", 0, 0.0)),
        )


@pytest.mark.legacy
def test_legacy_returns_nothing_without_keypoints(legacy):
    res = fake_result([], W, H, keypoints=False)
    assert legacy.detector._single_yolo_result_to_landmarks(res, W, H) == []
    assert frame_to_legacy(result_to_pose_frame(res, INFO, "s", 0, 0.0)) == []
