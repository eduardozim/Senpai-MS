"""Rastreamento Aka/Shiro e shinai: diferencial contra o legado (tolerância 0) e interface nova."""

from __future__ import annotations

import copy
import random
import sys

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

from senpai_ai_engine import measured  # noqa: E402
from senpai_ai_engine.origin import CARRIED, INTERPOLATED, OBSERVED, PERSISTED, SYNTHESIZED  # noqa: E402
from senpai_ai_engine.tracking import (  # noqa: E402
    CombatantTracker,
    ShinaiTracker,
    TrackedPose,
    interpolate_track,
)

from conftest import LEGACY_ROOT  # noqa: E402

pytestmark = pytest.mark.vision

W, H = 160, 120
POLYGON = [(0.10, 0.30), (0.90, 0.30), (0.95, 0.99), (0.05, 0.99)]

# Posições relativas ao centro (dx em fração da altura, dy em fração da altura a partir do topo).
BODY = {
    "NOSE": (0.00, 0.05), "LEFT_EAR": (-0.04, 0.06), "RIGHT_EAR": (0.04, 0.06),
    "LEFT_SHOULDER": (-0.10, 0.18), "RIGHT_SHOULDER": (0.10, 0.18),
    "LEFT_ELBOW": (-0.12, 0.32), "RIGHT_ELBOW": (0.12, 0.32),
    "LEFT_WRIST": (-0.04, 0.40), "RIGHT_WRIST": (0.04, 0.40),
    "LEFT_HIP": (-0.07, 0.52), "RIGHT_HIP": (0.07, 0.52),
    "LEFT_KNEE": (-0.08, 0.75), "RIGHT_KNEE": (0.08, 0.75),
    "LEFT_ANKLE": (-0.08, 0.98), "RIGHT_ANKLE": (0.08, 0.98),
    "LEFT_FOOT_INDEX": (-0.10, 1.0), "RIGHT_FOOT_INDEX": (0.10, 1.0),
    "LEFT_HEEL": (-0.07, 1.0), "RIGHT_HEEL": (0.07, 1.0),
}
OPTIONAL = ("LEFT_WRIST", "RIGHT_WRIST", "LEFT_ANKLE", "RIGHT_ANKLE", "LEFT_FOOT_INDEX",
            "RIGHT_FOOT_INDEX", "LEFT_HEEL", "RIGHT_HEEL", "LEFT_EAR", "RIGHT_EAR", "NOSE",
            "LEFT_ELBOW", "RIGHT_ELBOW", "RIGHT_KNEE")


def person(rng: random.Random, cx: float, ground: float, height: float, drop: float = 0.15,
           arms_up: bool = False, hands_apart: bool = False) -> dict:
    top = ground - height
    lm = {}
    for name, (dx, dy) in BODY.items():
        if name in OPTIONAL and rng.random() < drop:
            continue
        if arms_up and name.endswith("WRIST"):
            dy = 0.10
        if hands_apart and name.endswith("WRIST"):
            dx = -0.30 if name.startswith("LEFT") else 0.30
        x = min(1.0, max(0.0, cx + dx * height + rng.gauss(0, 0.004)))
        y = min(1.0, max(0.0, top + dy * height + rng.gauss(0, 0.004)))
        lm[name] = {"x": x, "y": y, "z": rng.uniform(-0.1, 0.1), "visibility": rng.uniform(0.3, 1.0),
                    "px": int(x * W), "py": int(y * H)}
    return lm


def scene(rng: random.Random, n_frames: int):
    """Dois lutadores que se aproximam, cruzam e somem, mais árbitros, fundo e primeiro plano."""
    a_x, b_x = rng.uniform(0.25, 0.45), rng.uniform(0.55, 0.75)
    va, vb = rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02)
    for _ in range(n_frames):
        a_x = min(0.85, max(0.15, a_x + va + rng.gauss(0, 0.01)))
        b_x = min(0.85, max(0.15, b_x + vb + rng.gauss(0, 0.01)))
        if rng.random() < 0.08:
            va, vb = -va, -vb
        cands = []
        for cx in (a_x, b_x):
            if rng.random() < 0.85:
                cands.append(person(rng, cx, rng.uniform(0.80, 0.90), rng.uniform(0.38, 0.48),
                                    arms_up=rng.random() < 0.2))
        r = rng.random()
        if r < 0.15:  # árbitro na borda, mãos afastadas
            cands.append(person(rng, rng.choice([0.12, 0.88]), rng.uniform(0.75, 0.9), 0.4, drop=0.0, hands_apart=True))
        elif r < 0.25:  # fundo
            cands.append(person(rng, rng.uniform(0.3, 0.7), rng.uniform(0.45, 0.6), rng.uniform(0.08, 0.2)))
        elif r < 0.32:  # primeiro plano
            cands.append(person(rng, rng.uniform(0.3, 0.7), rng.uniform(0.93, 1.0), rng.uniform(0.6, 0.9)))
        elif r < 0.40:  # terceiro candidato parecido (força a escolha do par)
            cands.append(person(rng, rng.uniform(0.2, 0.8), rng.uniform(0.78, 0.9), rng.uniform(0.3, 0.45)))
        elif r < 0.45:
            cands = []
        rng.shuffle(cands)
        yield cands


def make_frame(rng: random.Random, cands) -> "np.ndarray | None":
    if rng.random() < 0.3:
        return None
    img = np.full((H, W, 3), rng.randint(20, 90), dtype=np.uint8)
    for lm in cands:
        sh = lm.get("RIGHT_SHOULDER")
        hp = lm.get("RIGHT_HIP")
        if sh and hp and rng.random() < 0.5:  # tasuki vermelho
            cv2.rectangle(img, (int(sh["x"] * W) - 6, int(sh["y"] * H)), (int(sh["x"] * W) + 6, int(hp["y"] * H)),
                          (30, 30, 220), -1)
        wr = lm.get("RIGHT_WRIST")
        if wr and rng.random() < 0.6:  # shinai cor de bambu
            x0, y0 = int(wr["x"] * W), int(wr["y"] * H)
            cv2.line(img, (x0, y0), (x0 + rng.randint(-40, 40), y0 - rng.randint(10, 45)), (140, 200, 230), 2)
    return img


@pytest.fixture(scope="module")
def legacy_tracking():
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    from src.vision.combatant_tracker import CombatantTracker as LegacyTracker  # type: ignore[import-not-found]
    from src.vision.shinai_tracker import ShinaiTracker as LegacyShinai  # type: ignore[import-not-found]

    return LegacyTracker, LegacyShinai


# --- Diferencial ----------------------------------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(40))
def test_associate_matches_legacy(legacy_tracking, seed):
    LegacyTracker, _ = legacy_tracking
    rng = random.Random(seed)
    kwargs = {
        "invert_assignment": rng.random() < 0.3,
        "shiaijo_polygon": POLYGON if rng.random() < 0.3 else None,
        "lock_tracks": rng.random() < 0.8,
    }
    persisted = rng.random() < 0.7
    old, new = LegacyTracker(**kwargs), CombatantTracker(**kwargs)
    hist_old, hist_new = [], []
    for cands in scene(rng, 120):
        frame = make_frame(rng, cands)
        mine = copy.deepcopy(cands)
        before = copy.deepcopy(mine)
        r_old = old.associate_and_filter(copy.deepcopy(cands), frame=frame, return_persisted=persisted)
        r_new = new.associate_and_filter(mine, frame=frame, return_persisted=persisted)
        assert r_new == r_old
        assert mine == before  # entradas intactas
        hist_old.append(r_old[0])
        hist_new.append(r_new[0])
    assert new.get_summary() == old.get_summary()
    for gap in (3, 10):
        assert CombatantTracker.interpolate_missing_poses(hist_new, gap) == \
            LegacyTracker.interpolate_missing_poses(hist_old, gap)


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(10))
def test_track_matches_legacy_pipeline(legacy_tracking, seed):
    """``track(persist=True)`` dá as mesmas poses que o pipeline do legado (return_persisted=True)."""
    LegacyTracker, _ = legacy_tracking
    rng = random.Random(1000 + seed)
    old, new = LegacyTracker(), CombatantTracker()
    for cands in scene(rng, 120):
        frame = make_frame(rng, cands)
        a, s, disc = old.associate_and_filter(copy.deepcopy(cands), frame=frame, return_persisted=True)
        tf = new.track(cands, frame=frame)
        assert (tf.aka.landmarks if tf.aka else None) == a
        assert (tf.shiro.landmarks if tf.shiro else None) == s
        assert [(d.plane_type, d.scale, d.reason) for d in tf.discarded] == \
            [(d["plane_type"], d["scale"], d["reason"]) for d in disc]
        for d in tf.discarded:
            assert d.person_index is not None and 0 <= d.person_index < len(cands)


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(20))
def test_shinai_matches_legacy(legacy_tracking, seed):
    _, LegacyShinai = legacy_tracking
    rng = random.Random(5000 + seed)
    old, new = LegacyShinai(), ShinaiTracker()
    prev_old = prev_new = None
    for cands in scene(rng, 60):
        frame = make_frame(rng, cands) if rng.random() < 0.8 else np.zeros((H, W, 3), np.uint8)
        if frame is not None and rng.random() < 0.3:  # frame grande: redimensiona a ROI
            frame = cv2.resize(frame, (W * 4, H * 4))
        for lm in cands:
            facing = rng.choice([None, "RIGHT", "LEFT"])
            r_old = old.track_shinai(frame, copy.deepcopy(lm), prev_old, facing)
            r_new = new.track_shinai(frame, copy.deepcopy(lm), prev_new, facing)
            assert r_new == r_old
            prev_old, prev_new = r_old, r_new
            assert new.estimate_shinai_tip(lm) == old.estimate_shinai_tip(copy.deepcopy(lm))
            assert ShinaiTracker.get_target_zones(lm) == LegacyShinai.get_target_zones(copy.deepcopy(lm))


@pytest.mark.legacy
def test_shinai_edge_cases_match_legacy(legacy_tracking):
    _, LegacyShinai = legacy_tracking
    old, new = LegacyShinai(), ShinaiTracker()
    wrist = {"x": 0.5, "y": 0.5}
    cases = [
        None, {}, {"NOSE": {"x": 0.5, "y": 0.2}},
        {"LEFT_WRIST": wrist},
        {"RIGHT_WRIST": wrist, "RIGHT_ELBOW": {"x": 0.505, "y": 0.505}},  # antebraço curto demais
        {"RIGHT_WRIST": wrist, "RIGHT_ELBOW": {"x": 0.3, "y": 0.5}},     # aponta à direita
        {"RIGHT_WRIST": wrist, "RIGHT_ELBOW": {"x": 0.7, "y": 0.5}},     # aponta à esquerda
    ]
    for lm in cases:
        for facing in (None, "RIGHT", "LEFT"):
            assert new.track_shinai(None, copy.deepcopy(lm), None, facing) == \
                old.track_shinai(None, copy.deepcopy(lm), None, facing)
        assert new.estimate_shinai_tip(lm) == old.estimate_shinai_tip(copy.deepcopy(lm))
        assert ShinaiTracker.get_target_zones(lm) == LegacyShinai.get_target_zones(copy.deepcopy(lm))
    tiny = np.zeros((10, 10, 3), np.uint8)  # ROI pequena demais para análise visual
    lm = {"RIGHT_WRIST": wrist}
    assert new.track_shinai(tiny, dict(lm)) == old.track_shinai(tiny, dict(lm))


@pytest.mark.legacy
def test_tracker_edge_cases_match_legacy(legacy_tracking):
    LegacyTracker, _ = legacy_tracking
    rng = random.Random(7)
    frame = np.zeros((H, W, 3), np.uint8)
    far = person(rng, 0.5, 0.40, 0.2)                    # fora da quadra
    ref = person(rng, 0.12, 0.85, 0.4, drop=0.0, hands_apart=True)
    fighter = person(rng, 0.4, 0.85, 0.42, drop=0.0)
    bg_only = person(rng, 0.5, 0.70, 0.10, drop=0.0)
    seqs = [
        [[], [far], [ref], [bg_only], [fighter], [fighter, bg_only], [], [fighter]],
        [[fighter], [fighter], [person(rng, 0.7, 0.85, 0.42)], [fighter, person(rng, 0.7, 0.85, 0.42)]],
        [[{"NOSE": {"x": 0.5, "y": 0.9}}], [{"SHINAI": {}}]],  # bbox mínima e sem pontos
    ]
    for kwargs in ({}, {"invert_assignment": True}, {"shiaijo_polygon": POLYGON}):
        for seq in seqs:
            old, new = LegacyTracker(**kwargs), CombatantTracker(**kwargs)
            for cands in seq:
                for f in (None, frame):
                    r_old = old.associate_and_filter(copy.deepcopy(cands), frame=f, return_persisted=True)
                    r_new = new.associate_and_filter(copy.deepcopy(cands), frame=f, return_persisted=True)
                    assert r_new == r_old
            assert new.get_summary() == old.get_summary()


@pytest.mark.legacy
def test_static_helpers_match_legacy(legacy_tracking):
    LegacyTracker, _ = legacy_tracking
    rng = random.Random(11)
    frame = make_frame(random.Random(3), [])
    samples = [None, {}, {"SHINAI": {}}] + [person(rng, rng.uniform(0.1, 0.9), rng.uniform(0.5, 1.0),
                                                   rng.uniform(0.1, 0.6), drop=0.5) for _ in range(300)]
    for lm in samples:
        assert CombatantTracker.extract_bbox_and_center(lm) == LegacyTracker.extract_bbox_and_center(lm)
        assert CombatantTracker.detect_red_flag_score(frame, lm) == LegacyTracker.detect_red_flag_score(frame, lm)
        if lm:
            assert CombatantTracker.get_skeleton_metrics(lm) == LegacyTracker.get_skeleton_metrics(lm)
            a, b = CombatantTracker(), LegacyTracker()
            assert a.compute_kenshi_feature_score(lm) == b.compute_kenshi_feature_score(lm)
            assert a.classify_shinpan(lm, frame) == b.classify_shinpan(lm, frame)
            assert a.classify_plane(lm, frame) == b.classify_plane(lm, frame)
    assert CombatantTracker().compute_kenshi_feature_score(None) == 0.0
    assert CombatantTracker().classify_shinpan(None) == (False, "NONE", 0.0)
    assert CombatantTracker().classify_plane(None) == ("INVALID", 0.0, "Sem landmarks válidos")


# --- Interface nova: origem dos pontos -----------------------------------------------------

def _pt(x, y):
    return {"x": x, "y": y, "z": 0.0, "visibility": 0.9, "px": int(x * 640), "py": int(y * 480)}


def fighter_at(cx, wrists=True):
    lm = person(random.Random(0), cx, 0.85, 0.42, drop=0.0)
    if not wrists:
        lm.pop("RIGHT_WRIST")
        lm.pop("LEFT_WRIST")
        # Sem pulsos e com orelhas visíveis, o legado classifica o lutador como árbitro (R5).
        lm.pop("RIGHT_EAR")
        lm.pop("LEFT_EAR")
    return lm


@pytest.mark.legacy
def test_r5_fighter_without_wrists_with_ears_is_shinpan(legacy_tracking):
    """Achado R5 do legado, preservado: sem pulsos, as mãos contam como afastadas."""
    LegacyTracker, _ = legacy_tracking
    lm = person(random.Random(0), 0.5, 0.85, 0.42, drop=0.0)
    lm.pop("RIGHT_WRIST")
    lm.pop("LEFT_WRIST")
    assert CombatantTracker().classify_shinpan(lm) == LegacyTracker().classify_shinpan(lm)
    assert CombatantTracker().classify_shinpan(lm)[0] is True


def test_track_origin_observed_synthesized_carried_persisted():
    tr = CombatantTracker()
    a, b = fighter_at(0.35), fighter_at(0.65)
    tf = tr.track([a, b], synthesized=[("LEFT_HEEL",), ()])
    assert tf.aka.source == OBSERVED and tf.shiro.source == OBSERVED
    left = tf.shiro if tf.shiro.person_index == 0 else tf.aka
    assert left.origin["LEFT_HEEL"] == SYNTHESIZED
    assert left.origin["NOSE"] == OBSERVED
    assert "SHINAI" in left.landmarks and "SHINAI" not in left.origin

    # Pulsos somem: o rastreador copia do frame anterior.
    tf = tr.track([fighter_at(0.35, wrists=False), fighter_at(0.65, wrists=False)])
    assert tf.aka.origin["RIGHT_WRIST"] == CARRIED and tf.aka.origin["LEFT_WRIST"] == CARRIED
    obs = tf.aka.observed_landmarks()
    assert "RIGHT_WRIST" not in obs and "NOSE" in obs and "SHINAI" in obs

    # Ninguém detectado: poses projetadas.
    tf = tr.track([])
    assert tf.aka.source == PERSISTED and set(tf.aka.origin.values()) == {PERSISTED}
    assert tf.aka.person_index is None
    assert tr.track([], persist=False).aka is None


def test_track_without_history_and_validation():
    tr = CombatantTracker()
    tf = tr.track([])
    assert tf.aka is None and tf.shiro is None and tf.discarded == ()
    with pytest.raises(ValueError):
        tr.track([fighter_at(0.4)], synthesized=[])


def test_track_reports_discarded_index():
    tr = CombatantTracker()
    far = person(random.Random(1), 0.5, 0.40, 0.2, drop=0.0)
    tf = tr.track([far, fighter_at(0.35), fighter_at(0.65)])
    assert [d.person_index for d in tf.discarded] == [0]
    assert tf.discarded[0].plane_type in ("OUT_OF_BOUNDS", "SHINPAN")
    assert tf.aka.person_index in (1, 2) and tf.shiro.person_index in (1, 2)


def test_inputs_not_mutated_by_track():
    a, b = fighter_at(0.35), fighter_at(0.65, wrists=False)
    before = copy.deepcopy([a, b])
    tr = CombatantTracker()
    tr.track([fighter_at(0.35), fighter_at(0.65)])
    tr.track([a, b])
    assert [a, b] == before


def test_interpolate_track_marks_interpolated():
    p0 = TrackedPose({"NOSE": _pt(0.4, 0.2)}, {"NOSE": OBSERVED}, 0, OBSERVED)
    p3 = TrackedPose({"NOSE": _pt(0.7, 0.2)}, {"NOSE": OBSERVED}, 0, OBSERVED)
    out = interpolate_track([p0, None, None, p3, None])
    assert out[0] is p0 and out[3] is p3 and out[4] is None
    assert out[1].source == INTERPOLATED and out[1].origin == {"NOSE": INTERPOLATED}
    assert out[1].landmarks["NOSE"]["x"] == pytest.approx(0.5)


# --- Medição explícita usa só pontos observados (adendo ao ADR 0001) ----------------------

def test_measured_ignores_non_observed_points():
    pose = {"RIGHT_SHOULDER": _pt(0.5, 0.3), "RIGHT_HIP": _pt(0.5, 0.6), "SHINAI": {"tip_norm": (0.6, 0.2)}}
    origin = {"RIGHT_SHOULDER": OBSERVED, "RIGHT_HIP": CARRIED}
    obs = measured.observed(pose, origin=origin)
    assert obs == {"RIGHT_SHOULDER": pose["RIGHT_SHOULDER"], "SHINAI": pose["SHINAI"]}
    assert measured.measure_posture(obs).reason == "sem_ombro_ou_quadril"
    assert measured.observed(pose, origin={}) == {"SHINAI": pose["SHINAI"]}  # origem desconhecida não conta

    tp = TrackedPose(pose, {"RIGHT_SHOULDER": OBSERVED, "RIGHT_HIP": OBSERVED}, 0, OBSERVED)
    assert measured.measure_posture(measured.observed_track(tp)).measured
    for source in (PERSISTED, INTERPOLATED):
        assert measured.observed_track(TrackedPose(pose, tp.origin, None, source)) is None
    assert measured.observed_track(None) is None
    assert measured.measure_posture(measured.observed_track(None)).reason == "sem_pose"


# --- Casos dirigidos (cobrem ramos raros, sempre comparando com o legado) -----------------

def _both(legacy_tracking, **kwargs):
    LegacyTracker, _ = legacy_tracking
    return LegacyTracker(**kwargs), CombatantTracker(**kwargs)


@pytest.mark.legacy
def test_profile_carry_and_persist_branches(legacy_tracking):
    """Pulso/pé anterior sem px, ponto que não é dicionário, FACING e projeção."""
    old, new = _both(legacy_tracking)
    prev = {
        "RIGHT_WRIST": {"x": 0.5, "y": 0.5},                 # sem px/py
        "LEFT_WRIST": "não é ponto",
        "RIGHT_ANKLE": {"x": 0.5, "y": 0.9},                 # sem px/py
        "LEFT_ANKLE": "não é ponto",
        "NOSE": {"x": 0.5, "y": 0.2, "px": None, "py": None},
        "FACING": "RIGHT",
        "SHINAI": {"tip_norm": (0.6, 0.3)},
    }
    nxt = {"NOSE": {"x": 0.52, "y": 0.21, "px": 83, "py": 25}, "FACING": "LEFT"}
    for prof in (old.aka, new.aka):
        prof.update(copy.deepcopy(prev))
        moved = copy.deepcopy(nxt)
        prof.update(moved)
        prof.update(None)
        prof.update(None)
    assert new.aka.history == old.aka.history
    assert new.aka.get_persisted_landmarks() == old.aka.get_persisted_landmarks()
    assert new.aka.last_carried == ()  # após update(None)
    assert new.aka.get_persisted_landmarks(max_gap=0) is None
    assert new.aka.facing == old.aka.facing == "LEFT"


@pytest.mark.legacy
def test_red_flag_and_shinpan_edge_cases(legacy_tracking):
    LegacyTracker, _ = legacy_tracking
    frame = np.zeros((H, W, 3), np.uint8)
    cv2.rectangle(frame, (60, 30), (100, 100), (30, 30, 220), -1)
    no_torso = {"NOSE": {"x": 0.5, "y": 0.3}, "RIGHT_KNEE": {"x": 0.55, "y": 0.8}}
    tiny = {"RIGHT_SHOULDER": {"x": 0.5, "y": 0.5}, "RIGHT_HIP": {"x": 0.5, "y": 0.51}}
    for lm in (no_torso, tiny, {"RIGHT_HIP": {"x": 0.45, "y": 0.6}}, {"RIGHT_SHOULDER": {"x": 0.45, "y": 0.4}}):
        assert CombatantTracker.detect_red_flag_score(frame, lm) == LegacyTracker.detect_red_flag_score(frame, lm)
    no_channels = np.zeros((H, W, 0), np.uint8)
    torso = {"RIGHT_SHOULDER": {"x": 0.4, "y": 0.3}, "RIGHT_HIP": {"x": 0.6, "y": 0.8}}
    assert CombatantTracker.detect_red_flag_score(no_channels, torso) == \
        LegacyTracker.detect_red_flag_score(no_channels, torso) == 0.0
    # Pulso fora da imagem: ROI da mão vazia.
    out = {"RIGHT_WRIST": {"x": 1.5, "y": 1.5}, "LEFT_WRIST": {"x": 0.2, "y": 0.5}}
    assert CombatantTracker().classify_shinpan(out, frame) == LegacyTracker().classify_shinpan(out, frame)


@pytest.mark.legacy
def test_kenshi_score_and_selection_branches(legacy_tracking):
    rng = random.Random(21)
    old, new = _both(legacy_tracking)
    assert new.state == old.state == "UNINITIALIZED"
    crouched = person(rng, 0.5, 0.85, 0.42, drop=0.0)
    for k in ("RIGHT_KNEE", "RIGHT_ANKLE"):
        crouched[k]["y"] = crouched["RIGHT_HIP"]["y"] + 0.05
    medium = person(rng, 0.95, 0.85, 0.42, drop=0.0)
    medium["LEFT_WRIST"]["x"] = medium["RIGHT_WRIST"]["x"] - 0.13
    wide = person(rng, 0.03, 0.85, 0.42, drop=0.0, hands_apart=True)
    wide_center = person(rng, 0.5, 0.85, 0.42, drop=0.0, hands_apart=True)
    for lm in (crouched, medium, wide, wide_center):
        assert new.compute_kenshi_feature_score(lm) == old.compute_kenshi_feature_score(lm)
    a, b, c = (person(rng, x, g, h, drop=0.0) for x, g, h in ((0.3, 0.85, 0.42), (0.6, 0.70, 0.42), (0.5, 0.85, 0.7)))
    huge = person(rng, 0.9, 0.85, 0.75, drop=0.0)  # grande e na borda: descartado como 1º plano
    for cands in ([], [a], [a, b], [b, a], [a, b, c], [c, a, b], [a, huge, b]):
        assert new.select_best_combatant_pair(copy.deepcopy(cands)) == old.select_best_combatant_pair(copy.deepcopy(cands))
    for poses in ([], [{}]):
        new.calibrate_main_plane(poses)
        old.calibrate_main_plane(poses)
    assert new.get_summary() == old.get_summary()


@pytest.mark.legacy
def test_interpolation_edge_cases(legacy_tracking):
    LegacyTracker, _ = legacy_tracking
    p = {"NOSE": {"x": 0.4, "y": 0.2}, "FACING": "LEFT", "ONLY1": {"x": 0.1, "y": 0.1}}
    q = {"NOSE": {"x": 0.6, "y": 0.2}, "FACING": "RIGHT", "ONLY2": {"x": 0.9, "y": 0.9}, "SHINAI": {"a": 1}}
    for tl in ([{}, None, q], [p, None, None, q], [q, None, p], [None, p, None], [p, None, None, None, q]):
        for gap in (2, 10):
            assert CombatantTracker.interpolate_missing_poses(tl, gap) == LegacyTracker.interpolate_missing_poses(tl, gap)


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(300))
def test_locked_assignment_rules(legacy_tracking, seed):
    """Regras de atribuição com identidades travadas: fita, barreira espacial e histerese."""
    rng = random.Random(9000 + seed)
    old, new = _both(legacy_tracking)
    state = {
        "tracking_state": "LOCKED_COMBAT",
        "is_calibrated": rng.random() < 0.5,
    }
    preds = [rng.uniform(0.3, 0.7) for _ in range(4)]
    for tr in (old, new):
        for k, v in state.items():
            setattr(tr, k, v)
        tr.aka.pred_x, tr.aka.pred_y, tr.shiro.pred_x, tr.shiro.pred_y = preds
    x1 = rng.uniform(0.3, 0.6)
    a = person(rng, x1, rng.uniform(0.80, 0.98), rng.uniform(0.25, 0.42), drop=0.0)
    b = person(rng, x1 + rng.uniform(0.02, 0.25), rng.uniform(0.80, 0.98), rng.uniform(0.25, 0.42), drop=0.0)
    frame = make_frame(rng, [a, b]) if rng.random() < 0.5 else None
    assert new.associate_and_filter([a, b], frame=frame) == old.associate_and_filter(copy.deepcopy([a, b]), frame=frame)
    assert new.get_summary() == old.get_summary()


@pytest.mark.legacy
def test_shinai_hough_branches(legacy_tracking, monkeypatch):
    """Segmentos raros devolvidos pelo HoughLinesP: incompletos, curtos e colados à mão."""
    _, LegacyShinai = legacy_tracking
    lm = {"RIGHT_WRIST": {"x": 0.5, "y": 0.5}, "RIGHT_ELBOW": {"x": 0.4, "y": 0.6}}
    frame = np.full((H, W, 3), 60, np.uint8)
    roi_rad = max(60, int(min(W, H) * 0.28))
    base = (W // 2 - max(0, W // 2 - roi_rad), H // 2 - max(0, H // 2 - roi_rad))
    fake = np.array([
        [[1, 2, 3, 0]],                                   # curto
        [[base[0] + 6, base[1], base[0] - 30, base[1]]],  # normal
        [[base[0] - 7, base[1], base[0] + 7, base[1]]],   # ponta a menos de 8 px da mão
    ], dtype=object)
    shapes = [np.array([[[1, 2, 3]]]), fake]
    for lines in shapes:
        monkeypatch.setattr(cv2, "HoughLinesP", lambda *a, _l=lines, **k: _l)
        assert ShinaiTracker().track_shinai(frame, dict(lm), None, "RIGHT") == \
            LegacyShinai().track_shinai(frame, dict(lm), None, "RIGHT")


@pytest.mark.legacy
@pytest.mark.parametrize("aka_left", [True, False])
def test_hysteresis_swap_when_crossing(legacy_tracking, aka_left):
    """Taiatari: lutadores colados e posição prevista favorece trocar Aka e Shiro."""
    rng = random.Random(4)
    upper = person(rng, 0.50, 0.80, 0.40, drop=0.0)   # centro ~ (0,50; 0,60)
    lower = person(rng, 0.56, 0.98, 0.26, drop=0.0)   # centro ~ (0,56; 0,85)
    preds = (0.48, 0.85, 0.52, 0.60) if aka_left else (0.52, 0.60, 0.48, 0.85)
    results = []
    for tr in _both(legacy_tracking):
        tr.tracking_state = "LOCKED_COMBAT"
        tr.aka.pred_x, tr.aka.pred_y, tr.shiro.pred_x, tr.shiro.pred_y = preds
        results.append(tr.associate_and_filter(copy.deepcopy([upper, lower])))
    assert results[1] == results[0]
    aka = results[1][0]
    # Com Aka previsto à esquerda, o candidato da esquerda (upper) está perto de Shiro: troca.
    assert CombatantTracker.extract_bbox_and_center(aka)[0] > 0.53 if aka_left else         CombatantTracker.extract_bbox_and_center(aka)[0] < 0.53


# --- Limiares: amostragem concentrada perto de cada constante -------------------------------

@pytest.mark.legacy
def test_thresholds_near_boundaries(legacy_tracking):
    """Barreira espacial (0,15), histerese (0,18) e fita (0,50) com pares colados e previsões variadas.

    Os testes aleatórios gerais quase nunca caem entre o valor original e um valor alterado;
    aqui a distância entre os lutadores e a vantagem de custo cobrem essas faixas.
    """
    LegacyTracker, _ = legacy_tracking
    rng = random.Random(77)
    bands = {"barreira": 0, "histerese": 0}
    for _ in range(3000):
        x1 = rng.uniform(0.35, 0.50)
        gap = rng.uniform(0.06, 0.20)
        a = person(rng, x1, rng.uniform(0.80, 0.98), rng.uniform(0.25, 0.40), drop=0.0)
        b = person(rng, x1 + gap, rng.uniform(0.80, 0.98), rng.uniform(0.25, 0.40), drop=0.0)
        preds = [rng.uniform(0.3, 0.75), rng.uniform(0.55, 0.9), rng.uniform(0.3, 0.75), rng.uniform(0.55, 0.9)]
        out = []
        for tr in (LegacyTracker(), CombatantTracker()):
            tr.tracking_state = "LOCKED_COMBAT"
            tr.aka.pred_x, tr.aka.pred_y, tr.shiro.pred_x, tr.shiro.pred_y = preds
            out.append(tr.associate_and_filter(copy.deepcopy([a, b]))[:2])
        assert out[1] == out[0]
        pair = abs(CombatantTracker.extract_bbox_and_center(a)[0] - CombatantTracker.extract_bbox_and_center(b)[0])
        bands["barreira" if 0.10 < pair <= 0.15 else "histerese"] += 1
    assert min(bands.values()) > 100


@pytest.mark.legacy
def test_wrist_distance_bands(legacy_tracking):
    """Distância entre pulsos nas faixas 0,16 / 0,26 / 0,40 da altura (kenshi) e 0,09 / 0,28 (árbitro)."""
    LegacyTracker, _ = legacy_tracking
    rng = random.Random(78)
    frame = np.zeros((H, W, 3), np.uint8)
    for _ in range(3000):
        lm = person(rng, rng.uniform(0.1, 0.9), rng.uniform(0.6, 1.0), rng.uniform(0.2, 0.5), drop=0.0)
        h = lm["RIGHT_ANKLE"]["y"] - lm["NOSE"]["y"]
        d = rng.uniform(0.0, 0.5) * h
        lm["LEFT_WRIST"] = dict(lm["RIGHT_WRIST"], x=max(0.0, lm["RIGHT_WRIST"]["x"] - d))
        if rng.random() < 0.5:
            lm.pop("RIGHT_EAR"), lm.pop("LEFT_EAR")
        new, old = CombatantTracker(), LegacyTracker()
        assert new.compute_kenshi_feature_score(lm) == old.compute_kenshi_feature_score(lm)
        assert new.classify_shinpan(lm, frame) == old.classify_shinpan(lm, frame)


@pytest.mark.legacy
def test_red_flag_difference_bands(legacy_tracking):
    """Diferença de fita vermelha perto de 0,50 (troca forçada) com identidades travadas."""
    LegacyTracker, _ = legacy_tracking
    rng = random.Random(79)
    big_w, big_h = 320, 240
    for _ in range(400):
        x1 = rng.uniform(0.30, 0.42)
        a = person(rng, x1, 0.88, 0.40, drop=0.0)
        b = person(rng, x1 + rng.uniform(0.20, 0.30), 0.88, 0.40, drop=0.0)
        frame = np.full((big_h, big_w, 3), 70, np.uint8)
        for lm in (a, b):
            sh, hp = lm["RIGHT_SHOULDER"], lm["LEFT_HIP"]
            x0, x1_ = int(min(sh["x"], hp["x"]) * big_w), int(max(sh["x"], hp["x"]) * big_w)
            y0, y1_ = int(sh["y"] * big_h), int(hp["y"] * big_h)
            rows = int((y1_ - y0) * rng.uniform(0.0, 0.15))
            if rows:
                cv2.rectangle(frame, (x0 - 4, y0), (x1_ + 4, y0 + rows), (30, 30, 220), -1)
        preds = [rng.uniform(0.3, 0.7), 0.7, rng.uniform(0.3, 0.7), 0.7]
        out = []
        for tr in (LegacyTracker(), CombatantTracker()):
            tr.tracking_state = "LOCKED_COMBAT"
            tr.aka.pred_x, tr.aka.pred_y, tr.shiro.pred_x, tr.shiro.pred_y = preds
            out.append(tr.associate_and_filter(copy.deepcopy([a, b]), frame=frame)[:2])
        assert out[1] == out[0]
