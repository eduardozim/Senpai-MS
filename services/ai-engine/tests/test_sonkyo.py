"""Sonkyō: diferencial contra o legado (tolerância 0) e regras aprovadas em 2026-12-09."""

from __future__ import annotations

import copy
import itertools
import json
import math
import random
import sys
import time

import pytest

np = pytest.importorskip("numpy")

from senpai_ai_engine.sonkyo import (  # noqa: E402
    DEFAULT_SONKYO_LEARNED_PROFILE,
    ManualInterval,
    SonkyoDetector,
    SonkyoInterval,
    SonkyoParams,
    StandingBaseline,
    detect_match_bounds,
    frame_scores,
    pose_score,
    relative_score,
    standing_baseline,
)
from senpai_ai_engine.sonkyo import measured as km  # noqa: E402
from senpai_ai_engine.strikes import Timing  # noqa: E402

from conftest import LEGACY_ROOT  # noqa: E402

LEGACY_FPS = 1000 / 33.3

# Pose em pé e em Sonkyō (x, y). Joelhos à frente no Sonkyō.
STAND = {
    "NOSE": (0.50, 0.20), "RIGHT_EAR": (0.52, 0.19), "LEFT_EAR": (0.48, 0.19),
    "RIGHT_SHOULDER": (0.54, 0.30), "LEFT_SHOULDER": (0.46, 0.30),
    "RIGHT_WRIST": (0.53, 0.50), "LEFT_WRIST": (0.47, 0.51),
    "RIGHT_HIP": (0.53, 0.55), "LEFT_HIP": (0.47, 0.55),
    "RIGHT_KNEE": (0.53, 0.72), "LEFT_KNEE": (0.47, 0.72),
    "RIGHT_ANKLE": (0.53, 0.90), "LEFT_ANKLE": (0.47, 0.90),
}
SQUAT = {
    "NOSE": (0.50, 0.45), "RIGHT_EAR": (0.52, 0.44), "LEFT_EAR": (0.48, 0.44),
    "RIGHT_SHOULDER": (0.54, 0.55), "LEFT_SHOULDER": (0.46, 0.55),
    "RIGHT_WRIST": (0.53, 0.68), "LEFT_WRIST": (0.47, 0.69),
    "RIGHT_HIP": (0.53, 0.75), "LEFT_HIP": (0.47, 0.75),
    "RIGHT_KNEE": (0.63, 0.80), "LEFT_KNEE": (0.57, 0.80),
    "RIGHT_ANKLE": (0.53, 0.90), "LEFT_ANKLE": (0.47, 0.90),
}
LEGS = ("RIGHT_KNEE", "LEFT_KNEE", "RIGHT_ANKLE", "LEFT_ANKLE")


def pose(level: float, rng: random.Random | None = None, jitter=0.0, drop=0.0, hide=()):
    lm = {}
    for k, (sx, sy) in STAND.items():
        if k in hide or (rng and rng.random() < drop):
            continue
        qx, qy = SQUAT[k]
        jx = rng.gauss(0, jitter) if rng else 0.0
        jy = rng.gauss(0, jitter) if rng else 0.0
        lm[k] = {"x": sx + (qx - sx) * level + jx, "y": sy + (qy - sy) * level + jy}
    return lm


def level_at(t: float, spans, ramp: float) -> float:
    lv = 0.0
    for a, b in spans:
        if a <= t <= b:
            lv = 1.0
        elif a - ramp < t < a:
            lv = max(lv, (t - (a - ramp)) / ramp)
        elif b < t < b + ramp:
            lv = max(lv, 1.0 - (t - b) / ramp)
    return lv


def history(rng, fps, duration, spans, ramp=0.3, jitter=0.004, missing=0.0, drop=0.0, legs_hidden=0.0, flicker=0.0):
    out = []
    for f in range(int(duration * fps)):
        t = f / fps
        if rng.random() < missing:
            out.append(None)
            continue
        lv = level_at(t, spans, ramp)
        if flicker and rng.random() < flicker:
            lv = 1.0 - lv
        hide = LEGS if rng.random() < legs_hidden else ()
        out.append(pose(lv, rng, jitter, drop, hide))
    return out


def random_scene(rng, fps, duration=None):
    duration = duration or rng.uniform(2.0, 12.0)
    spans = []
    if rng.random() < 0.8:
        a = rng.choice([0.0, rng.uniform(0.0, 1.0)])
        spans.append((a, a + rng.uniform(0.1, 1.5)))
    if rng.random() < 0.3:
        m = rng.uniform(0.3, 0.7) * duration
        spans.append((m, m + rng.uniform(0.1, 0.8)))
    if rng.random() < 0.8:
        b = duration - rng.choice([0.0, rng.uniform(0.0, 1.0)])
        spans.append((b - rng.uniform(0.1, 1.5), b))
    kw = dict(
        jitter=rng.choice([0.0, 0.004, 0.02]),
        missing=rng.choice([0.0, 0.05, 0.3]),
        drop=rng.choice([0.0, 0.1, 0.4]),
        legs_hidden=rng.choice([0.0, 0.5, 1.0]),
        flicker=rng.choice([0.0, 0.0, 0.1]),
        ramp=rng.choice([0.05, 0.3]),
    )
    return history(rng, fps, duration, spans, **kw)


# --- Oráculo --------------------------------------------------------------------------------

@pytest.fixture
def legacy_sonkyo(monkeypatch, tmp_path):
    """Módulo legado com log desligado e perfil num arquivo temporário (nada vai para config/)."""
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        import src.analytics.sonkyo_detector as legacy  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"legado indisponível: {exc}")
    monkeypatch.setattr(legacy, "log_event", lambda *a, **k: None)
    monkeypatch.setattr(time, "strftime", lambda *a, **k: "2026-12-09 00:00:00")
    counter = itertools.count()

    def make(profile=None):
        base = copy.deepcopy(DEFAULT_SONKYO_LEARNED_PROFILE)
        base.update(copy.deepcopy(profile or {}))
        path = tmp_path / f"perfil_{next(counter)}.json"
        path.write_text(json.dumps(base), encoding="utf-8")
        return legacy.SonkyoDetector(learned_profile_path=str(path)), SonkyoDetector(learned_profile=profile)

    return legacy, make


def _both(make, profile, *args, **kwargs):
    old, new = make(profile)
    a = old.detect_match_boundaries(*copy.deepcopy(args), **copy.deepcopy(kwargs))
    b = new.detect_match_boundaries(*copy.deepcopy(args), **copy.deepcopy(kwargs))
    assert a == b
    assert old.learned_profile == new.learned_profile
    return a


# --- Diferencial ----------------------------------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(80))
def test_boundaries_match_legacy(legacy_sonkyo, seed):
    _, make = legacy_sonkyo
    rng = random.Random(seed)
    fps = rng.choice([25.0, 30.0, 60.0])
    aka = random_scene(rng, fps)
    shiro = None if seed % 4 == 0 else history(rng, fps, len(aka) / fps, [], jitter=0.01, missing=0.1)
    if shiro is not None:
        shiro = (shiro + [None] * len(aka))[:len(aka)]
        if seed % 3 == 0:
            shiro = random_scene(rng, fps, len(aka) / fps)[:len(aka)]
    _both(make, None, aka, fps=fps, secondary_pose_history=shiro)


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(30))
def test_overrides_and_learning_match_legacy(legacy_sonkyo, seed):
    _, make = legacy_sonkyo
    rng = random.Random(1000 + seed)
    aka = random_scene(rng, 30.0, rng.uniform(4.0, 10.0))
    n = len(aka)

    def override():
        kind = rng.randrange(4)
        a, b = sorted(rng.randrange(-5, n + 5) for _ in range(2))
        if kind == 0:
            return {"start_frame": a, "end_frame": b}
        if kind == 1:
            return {"start_timestamp": f"00:{a / 30:06.3f}", "end_timestamp": f"{b / 30:.2f}s"}
        if kind == 2:
            return {"start_frame": b, "end_timestamp": rng.choice(["", "lixo", "1:2:x", "3"])}
        return {"end_frame": b}

    profile = rng.choice([None, {"samples_count": 3, "learned_rel_height_threshold": 0.9,
                                 "learned_hip_drop_threshold": 0.05, "learned_min_duration_frames": 4,
                                 "exemplars": [{"x": i} for i in range(50)]}])
    _both(make, profile, aka, fps=30.0,
          initial_sonkyo_override=override() if seed % 3 != 1 else None,
          final_sonkyo_override=override() if seed % 3 != 2 else None)


@pytest.mark.legacy
def test_edge_cases_match_legacy(legacy_sonkyo):
    _, make = legacy_sonkyo
    stand, sq = pose(0.0), pose(1.0)
    cases = [
        [],
        [stand] * 3,
        [stand] * 5,
        [stand] * 10,
        [None] * 300,
        [{"META": "x"}] * 40,
        [sq] * 40,                                   # Sonkyō do começo ao fim
        [sq] * 10 + [stand] * 100,                   # sem Sonkyō final
        [stand] * 100 + [sq] * 10,                   # sem Sonkyō inicial
        [sq] * 20 + [stand] * 4 + [sq] * 20 + [stand] * 100 + [sq] * 20,   # falha curta e junção
        [stand] * 3 + [sq] * 20 + [stand] * 60 + [sq] * 10 + [stand] * 3,
        [sq] * 8 + [stand] * 9 + [sq] * 8 + [stand] * 80 + [sq] * 8 + [stand] * 16 + [sq] * 8,
    ]
    for case in cases:
        for fps in (30.0, 4.0):
            _both(make, None, case, fps=fps)
    _both(make, None, [sq] * 30 + [stand] * 60 + [sq] * 30, fps=30.0, secondary_pose_history=[])
    # sem inicial detectado, o final precisa começar 15 frames depois do inicial padrão (0-6):
    # um Sonkyō de 6 frames começando no frame 20 de um vídeo de 39 fica de fora
    for lead in (20, 21):
        _both(make, None, [stand] * lead + [sq] * 6 + [stand] * (39 - lead - 6), fps=30.0)
    # perfil aprendido com duração mínima de 1 frame: vídeo de 1 e 2 frames passa da checagem de
    # vídeo curto e não é suavizado
    short = {"samples_count": 1, "learned_min_duration_frames": 1}
    for case in ([sq], [sq, sq], [stand, sq]):
        _both(make, short, case, fps=30.0)


@pytest.mark.legacy
def test_learning_edge_cases_match_legacy(legacy_sonkyo):
    _, make = legacy_sonkyo
    rng = random.Random(7)
    full = history(rng, 30.0, 4.0, [(0.0, 1.0), (3.0, 4.0)])
    for hist, s, e in [([], 0, 5), ([None] * 20, 2, 8), ([pose(1.0)] * 3, 0, 2), (full, 10, 5),
                       ([{"RIGHT_HIP": {"x": 0.5, "y": 0.02}, "NOSE": {"x": 0.5, "y": 0.01}}] * 8, 0, 7),
                       (full, -10, 500)]:
        old, new = make(None)
        for _ in range(3):
            assert old.learn_from_annotation(copy.deepcopy(hist), s, e, 30.0, "FINAL", save_to_disk=False) == \
                new.learn_from_annotation(copy.deepcopy(hist), s, e, 30.0, "FINAL")
            assert old.learned_profile == new.learned_profile


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(20))
def test_evaluate_pose_matches_legacy(legacy_sonkyo, seed):
    _, make = legacy_sonkyo
    old, new = make(None)
    rng = random.Random(seed)
    keys = list(STAND) + ["RIGHT_HEEL", "LEFT_FOOT_INDEX"]
    for _ in range(200):
        lm = {}
        for k in keys:
            if rng.random() < 0.7:
                lm[k] = {"x": rng.uniform(0.3, 0.7), "y": rng.uniform(0.0, 1.0)}
        if rng.random() < 0.1:
            lm["META"] = "x"
        if rng.random() < 0.1 and "RIGHT_HIP" in lm:   # quadril e ombro no mesmo ponto (coluna nula)
            for a, b in (("RIGHT_SHOULDER", "RIGHT_HIP"), ("LEFT_SHOULDER", "LEFT_HIP")):
                if b in lm:
                    lm[a] = dict(lm[b])
                else:
                    lm.pop(a, None)
        if rng.random() < 0.05 and {"RIGHT_HIP", "RIGHT_KNEE"} <= lm.keys():   # segmento de tamanho zero
            lm["RIGHT_KNEE"] = dict(lm["RIGHT_HIP"])
        assert old.evaluate_sonkyo_pose(copy.deepcopy(lm)) == new.evaluate_sonkyo_pose(lm)
    assert old.evaluate_sonkyo_pose(None) == new.evaluate_sonkyo_pose(None)


@pytest.mark.legacy
def test_profile_and_timestamps_match_legacy(legacy_sonkyo):
    legacy, make = legacy_sonkyo
    for profile in (None, {"samples_count": 2, "learned_hip_ratio_threshold": 0.4,
                           "learned_knee_angle_threshold": 100.0, "learned_min_duration_frames": 9}):
        old, new = make(profile)
        for attr in ("min_sonkyo_duration_frames", "hip_drop_ratio_threshold", "knee_angle_max_threshold"):
            assert getattr(old, attr) == getattr(new, attr)
        assert old.get_learned_stats() == new.get_learned_stats()
        old.reset_learned_profile()
        new.reset_learned_profile()
        assert old.get_learned_stats()["samples_count"] == new.get_learned_stats()["samples_count"] == 0
        assert (old.min_sonkyo_duration_frames, old.hip_drop_ratio_threshold, old.knee_angle_max_threshold) == \
            (new.min_sonkyo_duration_frames, new.hip_drop_ratio_threshold, new.knee_angle_max_threshold)
    for count in (49, 50):   # limite de 50 exemplares guardados
        old, new = make({"exemplars": [{"i": i} for i in range(count)]})
        old.learn_from_annotation([pose(1.0)] * 8, 0, 7, save_to_disk=False)
        new.learn_from_annotation([pose(1.0)] * 8, 0, 7)
        assert old.learned_profile == new.learned_profile
        assert len(new.learned_profile["exemplars"]) == 50
    for f, fps in [(0, 30.0), (95, 30.0), (12345, 29.97), (-3, 25.0)]:
        assert legacy.SonkyoInterval.frame_to_timestamp(f, fps) == SonkyoInterval.frame_to_timestamp(f, fps)
    for ts in ["", None, "01:02.500", "2.5", "3s", "x", "1:", "-4"]:
        assert legacy.SonkyoInterval.timestamp_to_frame(ts, 30.0) == SonkyoInterval.timestamp_to_frame(ts, 30.0)
    a = legacy.SonkyoInterval(10, 4, 30.0)
    b = SonkyoInterval(10, 4, 30.0)
    assert a.to_dict() == b.to_dict()


def test_port_profile_is_isolated():
    """K9: o legado acrescenta exemplares à lista do perfil padrão do módulo; aqui não."""
    d = SonkyoDetector()
    d.learn_from_annotation([pose(1.0)] * 10, 0, 9)
    assert d.get_learned_stats()["exemplars_count"] == 1
    assert DEFAULT_SONKYO_LEARNED_PROFILE["exemplars"] == []
    assert SonkyoDetector().get_learned_stats()["exemplars_count"] == 0


# --- Modo explícito: equivalência com o legado onde as regras não mudaram -------------------

def _legacy_spans(result):
    """Intervalos do legado com fim inclusivo (K8)."""
    n = None
    out = []
    for it in result["sonkyo_intervals"]:
        out.append((it["start_frame"], it["end_frame"], it["confidence"]))
    return out, n


@pytest.mark.parametrize("seed", range(40))
def test_measured_equals_legacy_with_full_poses(seed):
    rng = random.Random(500 + seed)
    duration = rng.uniform(5.0, 12.0)
    a, b = rng.uniform(0.4, 0.8), duration - rng.uniform(0.4, 0.8)
    spans = [(a, a + rng.uniform(0.4, 1.2)), (b - rng.uniform(0.4, 1.2), b)]
    aka = history(rng, LEGACY_FPS, duration, spans, jitter=rng.choice([0.0, 0.004]))
    shiro = history(rng, LEGACY_FPS, duration, spans if seed % 2 else [], jitter=0.004)[:len(aka)]

    old = SonkyoDetector().detect_match_boundaries(aka, fps=LEGACY_FPS, secondary_pose_history=shiro)
    new = detect_match_bounds(aka, shiro, LEGACY_FPS)
    assert old["initial_sonkyo"]["is_detected"] and old["final_sonkyo"]["is_detected"]
    assert new.status == "DELIMITADA"
    assert (new.match_start_frame, new.match_end_frame) == (old["match_start_frame"], old["match_end_frame"])
    assert [(s.start_frame, s.end_frame + 1, round(s.score, 3)) for s in new.intervals] == \
        [(it["start_frame"], it["end_frame"], it["confidence"]) for it in old["sonkyo_intervals"]]


@pytest.mark.parametrize("seed", range(10))
def test_frame_scores_equal_legacy_with_full_poses(seed):
    rng = random.Random(900 + seed)
    hist = history(rng, 30.0, 4.0, [(0.5, 1.5)], jitter=0.01, missing=0.1)
    legacy = SonkyoDetector().frame_probabilities(hist, len(hist))
    new = np.array([s.score or 0.0 for s in frame_scores(hist)], dtype=np.float32)
    assert np.array_equal(legacy, new)


# --- Modo explícito: regras aprovadas -------------------------------------------------------

def test_k1_k2_nothing_invented_without_sonkyo():
    hist = [pose(0.0)] * 300
    legacy = SonkyoDetector().detect_match_boundaries(hist, fps=30.0)
    assert legacy["has_initial_sonkyo"] and legacy["has_final_sonkyo"]     # K1
    assert legacy["match_start_frame"] > 0                                 # K2
    new = detect_match_bounds(hist, None, 30.0)
    assert (new.initial, new.final, new.status) == (None, None, "NAO_DETECTADO")
    assert (new.match_start_frame, new.match_end_frame) == (0, 299)
    assert new.measured_frames == 300

    empty = detect_match_bounds([None] * 50, [None] * 50, 30.0)
    assert empty.measured_frames == 0 and empty.status == "NAO_DETECTADO"


def test_k3_bounds_inside_video():
    legacy = SonkyoDetector().detect_match_boundaries([pose(0.0)] * 10, fps=30.0)
    assert legacy["match_end_frame"] > 9                                   # K3
    for n in range(1, 40):
        for hist in ([pose(0.0)] * n, [pose(1.0)] * n):
            b = detect_match_bounds(hist, None, 30.0)
            assert 0 <= b.match_start_frame <= b.match_end_frame <= n - 1


def test_partial_status_and_ms():
    b = detect_match_bounds([pose(1.0)] * 20 + [pose(0.0)] * 100, None, 30.0)
    assert b.status == "PARCIAL" and b.has_initial and not b.has_final
    assert b.initial.end_frame == 19 and b.match_start_frame == 22 and b.match_end_frame == 119
    assert b.ms(30) == 1000.0
    c = detect_match_bounds([pose(0.0)] * 100 + [pose(1.0)] * 20, None, 30.0)
    assert c.has_final and not c.has_initial and c.final.start_frame == 100
    assert (c.match_start_frame, c.match_end_frame) == (0, 98)


def test_k6_no_estimates():
    sq = pose(1.0)
    assert pose_score(None) == (None, False, "sem_pose")
    for hide, reason in [(("RIGHT_HIP", "LEFT_HIP"), "sem_quadril"),
                         (("RIGHT_SHOULDER", "LEFT_SHOULDER"), "sem_ombro"),
                         (("NOSE",), "sem_nariz"),
                         (LEGS, "sem_pe"),
                         (("RIGHT_KNEE", "LEFT_KNEE"), "sem_joelho")]:
        lm = pose(1.0, hide=hide)
        assert pose_score(lm)[2] == reason
        # o legado estima o que falta e ainda dá nota
        assert SonkyoDetector().evaluate_sonkyo_pose(lm)[1] >= 0.0
    s, is_s, reason = pose_score(sq)
    assert is_s and reason is None
    assert s == SonkyoDetector().evaluate_sonkyo_pose(sq)[1]
    left_only = pose(1.0, hide=("RIGHT_KNEE",))
    assert pose_score(left_only)[0] == SonkyoDetector().evaluate_sonkyo_pose(left_only)[1]
    straight = pose(0.0)
    straight["RIGHT_SHOULDER"] = dict(straight["RIGHT_HIP"])
    straight["LEFT_SHOULDER"] = dict(straight["LEFT_HIP"])
    assert pose_score(straight)[0] == SonkyoDetector().evaluate_sonkyo_pose(straight)[1]


def test_k6_relative_score_needs_head_feet_and_baseline():
    hist = [pose(0.0)] * 10
    base = standing_baseline(hist)
    assert base.height == pytest.approx(0.71) and base.hip_y == pytest.approx(0.55)
    assert relative_score(None, base) == (None, "sem_pose")
    assert relative_score(pose(1.0), StandingBaseline(None, 0.55)) == (None, "sem_referencia_em_pe")
    assert relative_score(pose(1.0), StandingBaseline(0.04, 0.55)) == (None, "sem_referencia_em_pe")
    assert relative_score(pose(1.0), StandingBaseline(0.7, None)) == (None, "sem_referencia_em_pe")
    assert relative_score(pose(1.0), StandingBaseline(0.7, 0.05)) == (None, "sem_referencia_em_pe")
    assert relative_score(pose(1.0, hide=("NOSE",)), base) == (None, "sem_cabeca_ou_pe")
    assert relative_score(pose(1.0, hide=LEGS + ("RIGHT_HEEL",)), base) == (None, "sem_cabeca_ou_pe")
    assert relative_score(pose(1.0, hide=("RIGHT_HIP", "LEFT_HIP")), base) == (None, "sem_quadril")
    score, reason = relative_score(pose(1.0), base)
    # altura 0,46 (orelha 0,44 a tornozelo 0,90) e quadril 0,20 abaixo da referência
    assert reason is None and score == pytest.approx(0.5 * (0.82 - 0.46 / 0.71) / 0.22 + 0.5 * 1.0)
    # referência só de frames com cabeça e pé: frames sem pés não encolhem a altura de referência
    no_feet = [pose(0.0, hide=LEGS)] * 20
    assert standing_baseline(no_feet + hist[:4]).height is None
    assert standing_baseline(hist[:4]) == StandingBaseline(None, None)


def test_frame_scores_unmeasured_and_floor():
    scores = frame_scores([None, {}, pose(1.0, hide=("NOSE",))] + [pose(0.0)] * 5)
    assert scores[0].score is None and scores[1].score is None
    assert scores[2].score is None and scores[2].pose_reason == "sem_nariz"
    assert scores[2].relative_reason == "sem_cabeca_ou_pe"
    sq = frame_scores([pose(1.0)] + [pose(0.0)] * 5)[0]
    assert sq.is_sonkyo_pose and sq.score >= km.POSE_FLOOR
    # frame com nota de postura baixa mas encolhimento medido usa a maior das duas
    mid = frame_scores([pose(0.6, hide=("RIGHT_KNEE", "LEFT_KNEE"))] + [pose(0.0)] * 5)[0]
    assert mid.pose_score is None and mid.score == mid.relative_score > 0


def test_k7_fps_invariance():
    rng = random.Random(3)
    results = {}
    for fps in (25.0, 30.0, 60.0):
        hist = history(rng, fps, 10.0, [(0.5, 1.5), (8.5, 9.5)], jitter=0.004)
        b = detect_match_bounds(hist, None, fps)
        assert b.status == "DELIMITADA"
        results[fps] = (b.ms(b.match_start_frame), b.ms(b.match_end_frame))
    for fps, (s, e) in results.items():
        assert s == pytest.approx(results[30.0][0], abs=120)
        assert e == pytest.approx(results[30.0][1], abs=120)


def test_k7_legacy_windows_shrink_at_high_fps():
    """No legado, a duração mínima de 6 frames é 200 ms a 30 fps e 100 ms a 60 fps."""
    stand, sq = pose(0.0), pose(1.0)
    hist = [stand] * 120 + [sq] * 8 + [stand] * 240        # Sonkyō de ~133 ms a 60 fps
    legacy = SonkyoDetector().detect_match_boundaries(hist, fps=60.0)
    assert legacy["sonkyo_intervals"]
    assert detect_match_bounds(hist, None, 60.0).intervals == ()


def test_k8_edges_and_inclusive_end():
    sq, stand = pose(1.0), pose(0.0)
    hist = [sq] * 10 + [stand] * 100 + [sq] * 10
    b = detect_match_bounds(hist, None, 30.0)
    assert (b.initial.start_frame, b.initial.end_frame) == (0, 9)
    assert (b.final.start_frame, b.final.end_frame) == (110, 119)
    legacy = SonkyoDetector().detect_match_boundaries(hist, fps=30.0)
    assert legacy["initial_sonkyo"]["end_frame"] == 10      # primeiro frame depois do Sonkyō
    assert legacy["final_sonkyo"]["end_frame"] == 119       # último frame do Sonkyō

    values = np.array([1.0, 1.0, 0.0, 0.0, 1.0], dtype=np.float32)
    assert list(km._smooth(values, 1)) == pytest.approx([1.0, 2 / 3, 1 / 3, 1 / 3, 0.5])
    assert list(km._smooth(values[:2], 1)) == pytest.approx([1.0, 1.0])
    assert list(km._smooth(values[:1], 1)) == pytest.approx([1.0])
    assert list(km._smooth(values[:3], 2)) == pytest.approx([2 / 3, 2 / 3, 2 / 3])
    assert list(km._smooth(values, 2)) == pytest.approx([2 / 3, 0.5, 0.6, 0.5, 1 / 3])


def test_k4_manual_intervals():
    sq, stand = pose(1.0), pose(0.0)
    hist = [sq] * 20 + [stand] * 200 + [sq] * 20
    b = detect_match_bounds(hist, None, 30.0, initial_manual=ManualInterval(5, 30))
    assert b.initial.source == "manual" and b.initial.score is None
    assert b.match_start_frame == 33 and b.final.source == "detected"
    c = detect_match_bounds(hist, None, 30.0, final_manual=ManualInterval(200, 239))
    assert c.final.source == "manual" and c.initial.source == "detected" and c.match_end_frame == 198
    with pytest.raises(ValueError):
        detect_match_bounds(hist, None, 30.0, initial_manual=ManualInterval(10, 5))
    with pytest.raises(ValueError):
        detect_match_bounds(hist, None, 30.0, initial_manual=ManualInterval(0, 240))
    with pytest.raises(ValueError):
        detect_match_bounds(hist, None, 30.0, initial_manual=ManualInterval(-1, 5))
    with pytest.raises(ValueError):
        detect_match_bounds(hist, None, 30.0, initial_manual=ManualInterval(100, 120),
                            final_manual=ManualInterval(110, 130))
    # final manual antes do inicial detectado: o detectado sai
    d = detect_match_bounds(hist, None, 30.0, final_manual=ManualInterval(10, 15))
    assert d.initial is None and d.final.source == "manual"
    assert (d.match_start_frame, d.match_end_frame) == (0, 8)
    e = detect_match_bounds(hist, None, 30.0, final_manual=ManualInterval(0, 3))
    assert (e.match_start_frame, e.match_end_frame) == (0, 0)
    # o manual não muda limiares: a detecção seguinte é a mesma
    assert detect_match_bounds(hist, None, 30.0) == detect_match_bounds(hist, None, 30.0)


def test_invalid_inputs():
    with pytest.raises(ValueError):
        detect_match_bounds([], None, 30.0)
    with pytest.raises(ValueError):
        detect_match_bounds([pose(0.0)] * 10, [pose(0.0)] * 9, 30.0)
    with pytest.raises(ValueError):
        detect_match_bounds([pose(0.0)] * 10, None, 0.0)
    assert detect_match_bounds([pose(0.0)] * 10, [], 30.0).status == "NAO_DETECTADO"


# --- Limiares: cenas concentradas perto de cada um -----------------------------------------

def _scores(monkeypatch, values):
    """Substitui a nota por frame (lutador único) para testar a seleção dos intervalos."""
    monkeypatch.setattr(km, "frame_scores", lambda hist, params: [
        km.FrameScore(v, v, None, False, None, None) for v in values])
    return [{}] * len(values)


def test_threshold_band(monkeypatch):
    # a nota é guardada em float32, como no legado: 0,48 vira 0,47999998 e fica abaixo do limiar
    for v, expected in [(0.481, True), (0.479, False), (0.48, False)]:
        hist = _scores(monkeypatch, [0.0] * 30 + [v] * 30 + [0.0] * 30)
        assert bool(detect_match_bounds(hist, None, 30.0).intervals) is expected


def test_pair_bonus_band(monkeypatch):
    # cada lutador sozinho fica abaixo de 0,48; juntos, com o bônus, acima
    for v, expected in [(0.40, True), (0.3999, False)]:
        vals = [0.0] * 30 + [v] * 30 + [0.0] * 30
        monkeypatch.setattr(km, "frame_scores", lambda hist, params, vals=vals: [
            km.FrameScore(x, x, None, False, None, None) for x in vals])
        b = detect_match_bounds([{}] * 90, [{}] * 90, 30.0)
        assert bool(b.intervals) is expected


def test_min_duration_band(monkeypatch):
    for n, expected in [(6, True), (5, False)]:
        # bloco isolado com bordas abruptas: a suavização tira 1 frame de cada lado com nota 1,0
        hist = _scores(monkeypatch, [0.0] * 30 + [1.0] * n + [0.0] * 30)
        spans = detect_match_bounds(hist, None, 30.0).intervals
        assert bool(spans) is expected, n


def test_gap_bridge_band():
    t = Timing.for_fps(30.0)
    for gap, expected in [(8, 1), (9, 2)]:
        sm = np.array([1.0] * 10 + [0.0] * gap + [1.0] * 10)
        spans = km._intervals(sm, t)
        # sem ponte, os dois blocos ainda se juntam pela junção (<= 15): a nota média revela a ponte
        assert len(spans) == 1
        assert (spans[0].score < 1.0) is (expected == 1), gap
    lead = km._intervals(np.array([0.0] * 3 + [1.0] * 10), t)
    assert (lead[0].start_frame, lead[0].end_frame) == (3, 12)


def test_merge_gap_band():
    t = Timing.for_fps(30.0)
    for gap, expected in [(15, 1), (16, 2)]:
        sm = np.array([1.0] * 10 + [0.0] * gap + [1.0] * 10)
        assert len(km._intervals(sm, t)) == expected, gap


def test_final_after_initial_and_margin_bands(monkeypatch):
    # K10: entre intervalos detectados a regra nunca age (a junção de 15 frames já une os
    # próximos); só age com Sonkyō inicial manual. Inicial manual 0-19: final precisa começar >= 35.
    for start, expected in [(35, True), (34, False)]:
        vals = [0.0] * start + [1.0] * 10
        hist = _scores(monkeypatch, vals)
        b = detect_match_bounds(hist, None, 30.0, initial_manual=ManualInterval(0, 19))
        assert b.has_final is expected, start
    hist = _scores(monkeypatch, [1.0] * 20 + [0.0] * 60 + [1.0] * 20)
    b = detect_match_bounds(hist, None, 30.0)
    assert b.initial.end_frame == 19 and b.match_start_frame == 22
    assert b.final.start_frame == 80 and b.match_end_frame == 78


def test_half_video_band(monkeypatch):
    # inicial precisa começar até a metade; final precisa terminar a partir da metade
    vals = [0.0] * 50 + [1.0] * 10 + [0.0] * 40
    hist = _scores(monkeypatch, vals)
    b = detect_match_bounds(hist, None, 30.0)
    assert b.has_initial is True and b.initial.start_frame == 50
    vals = [0.0] * 51 + [1.0] * 10 + [0.0] * 39
    hist = _scores(monkeypatch, vals)
    b = detect_match_bounds(hist, None, 30.0)
    assert not b.has_initial and b.has_final
    vals = [1.0] * 10 + [0.0] * 20 + [1.0] * 10 + [0.0] * 60
    hist = _scores(monkeypatch, vals)
    b = detect_match_bounds(hist, None, 30.0)
    assert b.has_initial and not b.has_final            # o segundo bloco termina antes da metade


def _crouch(knee_deg: float):
    """Quadril baixo (nota de quadril 1), tronco curto (nota 0,2), coluna reta e joelho no ângulo dado."""
    d = 0.04 / math.tan(math.radians(knee_deg / 2))
    return {
        "NOSE": {"x": 0.5, "y": 0.5},
        "RIGHT_SHOULDER": {"x": 0.5, "y": 0.334 / 0.46},
        "RIGHT_HIP": {"x": 0.5, "y": 0.82},
        "RIGHT_KNEE": {"x": 0.5 + d, "y": 0.86},
        "RIGHT_ANKLE": {"x": 0.5, "y": 0.90},
    }


def test_knee_and_floor_bands():
    for deg, expected in [(139.5, True), (140.5, False)]:
        score, is_s, _ = pose_score(_crouch(deg))
        assert score == pytest.approx(0.35 + 0.35 * 0.2 + 0.10)
        assert is_s is expected, deg
        assert SonkyoDetector().evaluate_sonkyo_pose(_crouch(deg))[:2] == (expected, score)
    # sem referência em pé, só a nota de postura conta; postura de Sonkyō sobe para o piso de 0,75
    fs = frame_scores([_crouch(139.5)])[0]
    assert fs.relative_score is None and fs.score == 0.75
    assert frame_scores([_crouch(140.5)])[0].score == pytest.approx(0.52)
