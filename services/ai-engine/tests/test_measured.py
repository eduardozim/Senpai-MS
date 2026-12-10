"""Medição explícita (#10, #11, #14, #15, #16)."""

from __future__ import annotations

import random

import pytest
from conftest import fake_result
from senpai_schemas import COCO17_KEYPOINTS, ModelInfo

from senpai_ai_engine import measured as ms
from senpai_ai_engine import motion
from senpai_ai_engine.legacy_adapter import frame_to_legacy
from senpai_ai_engine.pose import result_to_pose_frame

LEGACY_FPS = 1000.0 / 33.3  # fps em que a regra nova coincide com o legado


def pt(x, y):
    return {"x": x, "y": y, "z": 0.0}


def foot_history(n, moves, key="RIGHT_ANKLE"):
    hist = [{key: pt(0.5, 0.9)} for _ in range(n)]
    for f, x in moves.items():
        hist[f] = {key: pt(x, 0.9)}
    return hist


# --- Observados x sintetizados (#11, #14) -----------------------------------------

def test_observed_drops_synthesized_points():
    assert ms.observed(None) is None
    lm = {"RIGHT_ANKLE": pt(0, 0), "RIGHT_HIP": pt(0, 0)}
    assert ms.observed(lm, ["RIGHT_ANKLE"]) == {"RIGHT_HIP": pt(0, 0)}


def test_invented_ankles_make_fumikomi_unmeasured():
    idx = {n: i for i, n in enumerate(COCO17_KEYPOINTS)}
    kp = [[100.0 + 10 * i, 100.0 + 20 * i, 0.9] for i in range(17)]
    kp[idx["LEFT_ANKLE"]] = kp[idx["RIGHT_ANKLE"]] = [0, 0, 0]
    info = ModelInfo("m", "0" * 64, "cuda", "fp16", {})
    (cand,) = frame_to_legacy(result_to_pose_frame(fake_result([kp], 1280, 720), info, "s", 0, 0))
    assert {"RIGHT_ANKLE", "LEFT_ANKLE"} <= set(cand.synthesized)
    hist = [ms.observed(cand.landmarks, cand.synthesized) for _ in range(12)]
    assert ms.measure_fumikomi(hist, 6, 30).reason == "sem_pe_observado"
    # o legado mede sobre o ponto inventado e devolve a nota neutra 0,75
    assert motion.evaluate_fumikomi_sync([cand.landmarks] * 12, 6) == (0.75, 0.0)


def test_mirrored_wrist_is_not_used_for_target():
    lm = {"RIGHT_WRIST": pt(0.5, 0.2), "NOSE": pt(0.5, 0.2)}
    assert ms.measure_target("MEN", ms.observed(lm, ["RIGHT_WRIST"])).reason == "sem_pulso_observado"


# --- Alvo (#15) ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "strike,lm,reason",
    [
        ("MEN", None, "sem_pose"),
        ("MEN", {"NOSE": pt(0.5, 0.2)}, "sem_pulso_observado"),
        ("MEN", {"RIGHT_WRIST": pt(0.5, 0.2)}, "sem_referencia_cabeca"),
        ("KOTE", {"RIGHT_WRIST": pt(0.5, 0.2), "RIGHT_ELBOW": pt(0.5, 0.3)}, "sem_cotovelo_ou_ombro"),
        ("DO", {"RIGHT_WRIST": pt(0.5, 0.2)}, "sem_quadril"),
        ("TSUKI", {"RIGHT_WRIST": pt(0.5, 0.2)}, "sem_ombro"),
    ],
)
def test_target_unmeasured_instead_of_default(strike, lm, reason):
    m = ms.measure_target(strike, lm)
    assert m.value is None and m.reason == reason and not m.measured


def test_target_measured_matches_legacy_formula():
    lm = {"LEFT_WRIST": pt(0.5, 0.3), "LEFT_EAR": pt(0.5, 0.2)}
    m = ms.measure_target("MEN", lm)
    assert m.measured and m.value == motion.evaluate_target_impact("MEN", lm)


# --- Fumikomi com fps real (#10, #15) ---------------------------------------------------

def test_fumikomi_invalid_fps():
    with pytest.raises(ValueError):
        ms.measure_fumikomi([], 0, 0)


def test_fumikomi_out_of_window_and_feet_at_rest():
    assert ms.measure_fumikomi([None] * 10, 3, 30).reason == "fora_da_janela"
    assert ms.measure_fumikomi(foot_history(12, {}), 6, 30).reason == "pes_parados"
    assert ms.measure_fumikomi([None] * 12, 6, 30).reason == "sem_pe_observado"
    assert ms.measure_fumikomi([{"RIGHT_ANKLE": {"x": 0.5}}] * 12, 6, 30).reason == "sem_pe_observado"


def test_same_physical_delay_gives_same_offset_at_30_and_60_fps():
    # pé bate 100 ms depois da mão
    m30 = ms.measure_fumikomi(foot_history(20, {13: 0.6}), 10, 30)
    m60 = ms.measure_fumikomi(foot_history(40, {26: 0.6}), 20, 60)
    assert m30.detail["offset_ms"] == pytest.approx(100.0)
    assert m60.detail["offset_ms"] == pytest.approx(100.0)
    assert m30.value == pytest.approx(m60.value)
    # o legado, em 60 fps, tem janela de só ±83 ms: o atraso de 100 ms nem é visto (nota neutra)
    assert motion.evaluate_fumikomi_sync(foot_history(40, {26: 0.6}), 20) == (0.75, 0.0)
    # e um atraso real de 66,7 ms (4 frames a 60 fps) é contado em dobro: 4 x 33,3 = 133,2 ms
    assert motion.evaluate_fumikomi_sync(foot_history(40, {24: 0.6}), 20)[1] == pytest.approx(133.2)
    assert ms.measure_fumikomi(foot_history(40, {24: 0.6}), 20, 60).detail["offset_ms"] == pytest.approx(66.667, abs=1e-3)


def test_slow_feet_threshold_scales_with_fps():
    # deslocamento de 0,003 por frame a 60 fps = 0,006 por frame de 30 fps: é movimento
    assert ms.measure_fumikomi(foot_history(40, {20: 0.503}), 20, 60).measured
    assert ms.measure_fumikomi(foot_history(20, {10: 0.503}), 10, 30).reason == "pes_parados"


# --- Postura e zanshin (#15, #16) ---------------------------------------------------

def test_posture_cases():
    assert ms.measure_posture(None).reason == "sem_pose"
    assert ms.measure_posture({"RIGHT_HIP": pt(0.5, 0.6)}).reason == "sem_ombro_ou_quadril"
    assert ms.measure_posture({"RIGHT_SHOULDER": pt(0.5, 0.5), "RIGHT_HIP": pt(0.5, 0.5)}).reason == "coluna_degenerada"
    assert ms.measure_posture({"RIGHT_SHOULDER": pt(0.5, 0.3), "RIGHT_HIP": pt(0.5, 0.6)}, 45).value == 1.0


def test_zanshin_cases_always_approximation():
    up = {"RIGHT_SHOULDER": pt(0.5, 0.3), "RIGHT_HIP": pt(0.5, 0.6)}
    for m in (
        ms.measure_zanshin([up] * 5, 2, 5),
        ms.measure_zanshin([up, {"NOSE": pt(0, 0)}, None, up], 0, 3),
        ms.measure_zanshin([up] * 6, 1, 4),
    ):
        assert m.approximation is True
    assert ms.measure_zanshin([up] * 5, 2, 5).reason == "fora_da_janela"
    assert ms.measure_zanshin([up, {"NOSE": pt(0, 0)}, None, up], 0, 3).reason == "sem_postura_medida"
    assert ms.measure_zanshin([up] * 6, 1, 4).value == 1.0


# --- Paridade com o legado quando há medida ------------------------------------------

NAMES = ["NOSE", "RIGHT_SHOULDER", "LEFT_SHOULDER", "RIGHT_ELBOW", "RIGHT_WRIST", "LEFT_WRIST",
         "RIGHT_HIP", "LEFT_HIP", "RIGHT_ANKLE", "LEFT_ANKLE", "RIGHT_FOOT_INDEX"]


@pytest.mark.legacy
def test_measured_values_equal_legacy_when_measured(legacy):
    rng = random.Random(7)
    bio = legacy.bio
    seen = 0
    for _ in range(4000):
        hist = [None if rng.random() < 0.1 else {n: pt(rng.random(), rng.random()) for n in NAMES if rng.random() < 0.8}
                for _ in range(rng.randint(1, 25))]
        impact, _end = rng.randint(0, len(hist)), rng.randint(0, len(hist) + 1)
        lm = rng.choice(hist)
        strike = rng.choice(["MEN", "KOTE", "DO", "TSUKI"])
        # As lambdas são chamadas nesta mesma iteração: capturar as variáveis do laço é seguro (B023).
        checks = [
            (ms.measure_fumikomi(hist, impact, LEGACY_FPS), lambda: bio.evaluate_fumikomi_sync(hist, impact)[0]),  # noqa: B023
            (ms.measure_posture(lm, 50.0), lambda: bio.evaluate_posture(lm, 50.0)),  # noqa: B023
            (ms.measure_target(strike, lm), lambda: bio.evaluate_target_impact(strike, lm)),  # noqa: B023
        ]
        for new, old in checks:
            if new.measured:
                assert new.value == pytest.approx(old(), abs=1e-9)
                seen += 1
        fk = ms.measure_fumikomi(hist, impact, LEGACY_FPS)
        if fk.measured:
            assert fk.detail["offset_ms"] == pytest.approx(bio.evaluate_fumikomi_sync(hist, impact)[1], abs=1e-9)
    assert seen > 3000
