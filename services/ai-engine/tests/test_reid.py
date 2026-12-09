"""Modo treino: diferencial contra o legado (tolerância 0) e regras aprovadas em 2026-12-09."""

from __future__ import annotations

import copy
import random
import sys

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")

from senpai_ai_engine.reid import (  # noqa: E402
    KenshiAppearanceSignature,
    KenshiAppearanceSnapshot,
    KenshiReIDExtractor,
    TrainingMultiKenshiTracker,
    TrainingTracker,
    measured_biometrics,
    measured_snapshot,
)
from senpai_ai_engine.reid import measured as rm  # noqa: E402
from senpai_ai_engine.reid import signature as rs  # noqa: E402

from conftest import LEGACY_ROOT  # noqa: E402

pytestmark = pytest.mark.vision

LEGACY_FPS = 1000 / 33.3
W, H = 320, 240
NAVY = (70, 35, 25)


# --- Cena sintética --------------------------------------------------------------------------

def kenshi(cx, cy=0.55, sw=1.0, legs=1.0, view="FRONT", scale=1.0, vis=0.9, drop=(), rng=None, jitter=0.0):
    def p(dx, dy, v=vis):
        j = (rng.gauss(0, jitter), rng.gauss(0, jitter)) if rng and jitter else (0.0, 0.0)
        return {"x": cx + dx * scale + j[0], "y": cy + dy * scale + j[1], "visibility": v}
    half_sh = 0.015 if view.startswith("SIDE") else 0.05 * sw
    lm = {
        "NOSE": p(-0.03 if view == "SIDE_LEFT" else 0.0, -0.35, 0.2 if view == "BACK" else vis),
        "LEFT_EAR": p(-0.02, -0.36), "RIGHT_EAR": p(0.02, -0.36),
        "LEFT_SHOULDER": p(-half_sh, -0.25), "RIGHT_SHOULDER": p(half_sh, -0.25),
        "LEFT_WRIST": p(-0.03, -0.05), "RIGHT_WRIST": p(0.03, -0.05),
        "LEFT_HIP": p(-0.04 * sw, 0.0), "RIGHT_HIP": p(0.04 * sw, 0.0),
        "LEFT_KNEE": p(-0.04, 0.17 * legs), "RIGHT_KNEE": p(0.04, 0.17 * legs),
        "LEFT_ANKLE": p(-0.04, 0.35 * legs), "RIGHT_ANKLE": p(0.04, 0.35 * legs),
    }
    for k in drop:
        lm.pop(k, None)
    return lm


def zekken_patch(seed):
    r = np.random.default_rng(seed)
    z = np.full((24, 20, 3), 235, np.uint8)
    for _ in range(5):
        y, x = r.integers(2, 20), r.integers(2, 17)
        z[y:y + r.integers(2, 6), x:x + 2] = 20
    return z


def render(people, noise_rng=None):
    f = np.full((H, W, 3), 140, np.uint8)
    for cx, cy, seed in people:
        x, y = int(cx * W), int(cy * H)
        f[max(0, y - 80):min(H, y + 80), max(0, x - 18):min(W, x + 18)] = NAVY
        z = zekken_patch(seed)
        y0, x0 = max(0, y), max(0, x - 10)
        zz = z[:max(0, min(24, H - y0)), :max(0, min(20, W - x0))]
        f[y0:y0 + zz.shape[0], x0:x0 + zz.shape[1]] = zz
    if noise_rng is not None:
        f = np.clip(f.astype(int) + noise_rng.integers(-6, 7, f.shape), 0, 255).astype(np.uint8)
    return f


def random_scene(rng: random.Random, n_frames: int, n_people: int, images: bool, exits: bool = True,
                 occlusion=0.05, partial=0.05, amp_max=0.06):
    people = []
    for i in range(n_people):
        start = 0 if rng.random() < 0.6 else rng.randrange(1, n_frames // 2)
        spans = [(start, n_frames)]
        if exits and rng.random() < 0.5:
            out = rng.randrange(start + 20, n_frames)
            back = out + rng.choice([20, 60, 95, 140])
            spans = [(start, out)] + ([(back, n_frames)] if back < n_frames else [])
        people.append(dict(
            x0=0.12 + 0.76 * i / max(1, n_people - 1) if n_people > 1 else 0.5,
            amp=rng.uniform(0.0, amp_max), w=rng.uniform(0.02, 0.08), ph=rng.uniform(0, 6),
            sw=rng.uniform(0.8, 1.3), legs=rng.uniform(0.85, 1.15), seed=rng.randrange(10_000),
            view=rng.choice(["FRONT", "FRONT", "BACK", "SIDE_LEFT", "SIDE_RIGHT"]),
            spans=spans,
        ))
    noise = np.random.default_rng(rng.randrange(10_000))
    frames = []
    for f in range(n_frames):
        cands, drawn = [], []
        for p in people:
            if not any(a <= f < b for a, b in p["spans"]) or rng.random() < occlusion:
                continue
            cx = p["x0"] + p["amp"] * np.sin(p["w"] * f + p["ph"])
            drop = ()
            r = rng.random()
            if r < partial:
                drop = rng.choice([("LEFT_ANKLE", "RIGHT_ANKLE"), ("NOSE",), ("LEFT_EAR", "RIGHT_EAR"),
                                   ("LEFT_HIP",), ("LEFT_HIP", "RIGHT_HIP", "NOSE")])
            cands.append(kenshi(cx, sw=p["sw"], legs=p["legs"], view=p["view"], drop=drop, rng=rng, jitter=0.003))
            drawn.append((cx, 0.55, p["seed"]))
        rng.shuffle(cands)
        frames.append((cands, render(drawn, noise) if images else None))
    return frames


# --- Oráculo --------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def legacy_reid():
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        import src.vision.kenshi_reid as sig  # type: ignore[import-not-found]
        import src.vision.training_multi_tracker as trk  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"legado indisponível: {exc}")
    return sig, trk


FLOAT_TOL = 1e-6


def same(a, b) -> bool:
    """Igualdade exata, exceto valores em ponto flutuante: tolerância de 1e-6.

    O próprio legado não se repete bit a bit: o descritor de textura varia ~3e-8 entre duas
    execuções com a mesma entrada (média em float32 sensível ao alinhamento da memória).
    """
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        if not (isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and a.dtype == b.dtype and a.shape == b.shape):
            return False
        if np.issubdtype(a.dtype, np.floating):
            return bool(np.allclose(a, b, rtol=0, atol=FLOAT_TOL))
        return bool(np.array_equal(a, b))
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= FLOAT_TOL
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return type(a) is type(b) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


SIG_FIELDS = ("sample_count", "zekken_hist", "zekken_texture", "tenugui_hist", "tenugui_texture",
              "side_tare_hist", "side_tare_texture", "biometric_vector", "best_thumbnail", "best_quality")
SNAP_FIELDS = ("orientation", "zekken_hist", "zekken_texture", "tenugui_hist", "tenugui_texture",
               "side_tare_hist", "side_tare_texture", "biometric_vector", "quality_score", "best_crop")
TRACK_FIELDS = ("kenshi_id", "display_name", "status", "is_confirmed", "hit_streak", "lost_frames_count",
                "first_seen_frame", "last_seen_frame", "history", "presence_mask", "last_center_x",
                "last_center_y", "vx", "vy", "reentry_count", "last_reentry_frame", "reid_match_confidence",
                "presence_intervals", "_current_interval_start")


def same_fields(a, b, fields) -> bool:
    return all(same(getattr(a, f), getattr(b, f)) for f in fields)


def same_track(a, b) -> bool:
    return same_fields(a, b, TRACK_FIELDS) and same_fields(a.signature, b.signature, SIG_FIELDS)


# --- Diferencial: funções auxiliares e assinatura -------------------------------------------

@pytest.mark.legacy
def test_helpers_match_legacy(legacy_reid):
    sig, _ = legacy_reid
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (60, 80, 3), dtype=np.uint8)
    for args in [(None, 0, 0, 5, 5), (np.zeros((0, 0, 3), np.uint8), 0, 0, 5, 5), (img, -5, -5, 200, 200),
                 (img, 10, 10, 5, 20), (img, 10, 10, 20, 10), (img, 79, 59, 80, 60), (img, 3, 4, 30, 40)]:
        assert same(sig._crop_safe(*args), rs._crop_safe(*args))
    crops = [None, img[:5, :5], img[:6, :6], img, np.full((10, 10, 3), 7, np.uint8)]
    for c in crops:
        assert same(sig._extract_color_histogram(c), rs._extract_color_histogram(c))
        assert same(sig._extract_texture_edge_profile(c), rs._extract_texture_edge_profile(c))
    hists = [None, np.zeros(256, np.float32), np.ones(256, np.float32), np.arange(256, dtype=np.float32), np.ones(10)]
    for h1 in hists:
        for h2 in hists:
            assert sig._compare_histograms(h1, h2) == rs._compare_histograms(h1, h2)
    vecs = [None, np.array([]), np.zeros(4), np.ones(4), np.array([1.0, -2.0, 0.5, 3.0]), np.full(4, 1e-8)]
    for v1 in vecs:
        for v2 in vecs:
            if v1 is not None and v2 is not None and len(v1) != len(v2):
                continue
            assert sig._compare_feature_vectors(v1, v2) == rs._compare_feature_vectors(v1, v2)


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(10))
def test_extractor_matches_legacy(legacy_reid, seed):
    sig, _ = legacy_reid
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    keys = list(kenshi(0.5))
    for _ in range(150):
        base = kenshi(rng.choice([rng.uniform(0.05, 0.95), rng.uniform(-0.6, 1.6)]), rng.uniform(0.3, 0.7), rng.uniform(0.3, 1.5), rng.uniform(0.5, 1.5),
                      rng.choice(["FRONT", "BACK", "SIDE_LEFT", "SIDE_RIGHT"]), rng.uniform(0.5, 1.5),
                      rng.choice([0.9, 0.42, 0.3]))
        lm = {k: v for k, v in base.items() if rng.random() < 0.8 or k not in keys}
        if rng.random() < 0.1:
            for k in ("NOSE", "LEFT_EAR", "RIGHT_EAR"):
                if k in lm:
                    lm[k].pop("visibility")
        if rng.random() < 0.1 and "LEFT_HIP" in lm and "LEFT_SHOULDER" in lm:
            lm["LEFT_SHOULDER"]["y"] = lm["LEFT_HIP"]["y"]
            if "RIGHT_SHOULDER" in lm and "RIGHT_HIP" in lm:
                lm["RIGHT_SHOULDER"]["y"] = lm["RIGHT_HIP"]["y"]
        frame = rng.choice([None, np.zeros((0, 0, 3), np.uint8), nrng.integers(0, 255, (H, W, 3), dtype=np.uint8),
                            nrng.integers(0, 255, (40, 30, 3), dtype=np.uint8)])
        assert sig.KenshiReIDExtractor.determine_orientation(copy.deepcopy(lm)) == KenshiReIDExtractor.determine_orientation(lm)
        assert same(sig.KenshiReIDExtractor.extract_biometrics(copy.deepcopy(lm)), KenshiReIDExtractor.extract_biometrics(lm))
        a = sig.KenshiReIDExtractor.extract_snapshot(frame, copy.deepcopy(lm))
        b = KenshiReIDExtractor.extract_snapshot(frame, lm)
        assert same_fields(a, b, SNAP_FIELDS)


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(10))
def test_signature_matches_legacy(legacy_reid, seed):
    sig, _ = legacy_reid
    rng = np.random.default_rng(seed)

    def snap(mod, q):
        kw = {}
        for name, size in (("zekken", 256), ("tenugui", 256), ("side_tare", 256)):
            if rng.random() < 0.6:
                kw[f"{name}_hist"] = rng.random(size).astype(np.float32)
                kw[f"{name}_texture"] = rng.random(16).astype(np.float32) if rng.random() < 0.8 else None
        if rng.random() < 0.7:
            kw["biometric_vector"] = rng.random(4).astype(np.float32)
        if rng.random() < 0.5:
            kw["best_crop"] = rng.integers(0, 255, (5, 5, 3), dtype=np.uint8)
        return kw, q

    for _ in range(20):
        old_a, new_a = sig.KenshiAppearanceSignature("A"), KenshiAppearanceSignature("A")
        old_b, new_b = sig.KenshiAppearanceSignature("B"), KenshiAppearanceSignature("B")
        for target_old, target_new in ((old_a, new_a), (old_b, new_b)):
            for _ in range(int(rng.integers(0, 5))):
                kw, q = snap(None, float(rng.choice([0.1, 0.25, 0.4, 0.7, 1.0])))
                target_old.update(sig.KenshiAppearanceSnapshot(quality_score=q, **copy.deepcopy(kw)))
                target_new.update(KenshiAppearanceSnapshot(quality_score=q, **kw))
            assert same_fields(target_old, target_new, SIG_FIELDS)
        assert same(old_a.compute_similarity(old_b), new_a.compute_similarity(new_b))


# --- Diferencial: rastreador do treino ------------------------------------------------------

def run_both(legacy_mod, frames, **kw):
    old = legacy_mod.TrainingMultiKenshiTracker(**kw)
    new = TrainingMultiKenshiTracker(**kw)
    for cands, frame in frames:
        a = old.process_frame(cands, frame=frame)
        b = new.process_frame(cands, frame=frame)
        assert same(a, b)
    old.finish_session(len(frames))
    new.finish_session(len(frames))
    assert old.tracks.keys() == new.tracks.keys()
    for k in old.tracks:
        assert same_track(old.tracks[k], new.tracks[k]), k
    assert len(old.tentative_tracks) == len(new.tentative_tracks)
    for a, b in zip(old.tentative_tracks, new.tentative_tracks):
        assert same_track(a, b)
    assert old.dormant_gallery.keys() == new.dormant_gallery.keys()
    assert (old.next_kenshi_num, old.tentative_counter, old.frame_idx, old.total_reidentifications) == \
        (new.next_kenshi_num, new.tentative_counter, new.frame_idx, new.total_reidentifications)
    assert same(old.reidentification_events, new.reidentification_events)
    assert same(old.get_session_summary(), new.get_session_summary())
    return old, new


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(24))
def test_training_tracker_matches_legacy(legacy_reid, seed):
    _, trk = legacy_reid
    rng = random.Random(seed)
    frames = random_scene(rng, rng.choice([120, 260, 400]), rng.randint(1, 5), images=seed % 2 == 0)
    kw = {} if seed % 3 else dict(max_lost_frames=30, spatial_dist_threshold=0.2, reid_similarity_threshold=0.95, min_hits=2)
    run_both(trk, frames, **kw)


@pytest.mark.legacy
def test_training_tracker_edge_cases_match_legacy(legacy_reid):
    _, trk = legacy_reid
    a, b = kenshi(0.3), kenshi(0.7)
    nowhere = {"LEFT_WRIST": {"x": 0.1, "y": 0.1}}
    cases = [
        [([], None)] * 5,
        [([a], None)] * 20 + [([], None)] * 100 + [([kenshi(0.32)], None)] * 10,      # sai e volta (Re-ID)
        [([a, b], None)] * 20 + [([], None)] * 100 + [([kenshi(0.7), kenshi(0.31)], None)] * 10,
        [([a], None)] * 15 + [([a, kenshi(0.9)], None)] * 2 + [([a], None)] * 10,      # tentativa descartada
        [([a], None)] * 15 + [([a, kenshi(0.70), kenshi(0.71)], None)] * 6,             # duas pessoas coladas
        [([nowhere], None)] * 3 + [([nowhere, a], None)] * 20,
        [([a], None)] * 3 + [([kenshi(0.3, drop=("LEFT_HIP",))], None)] * 5,            # centro pelo nariz
        [([a], None)] * 20 + [([], None)] * 5 + [([kenshi(0.3 + 0.415)], None)] * 5,     # religação perto de 0,42
        [([a], None)] * 20 + [([], None)] * 5 + [([kenshi(0.3 + 0.425)], None)] * 5,
        [([a], None)] * 15 + [([a, kenshi(0.60)], None)] + [([a, kenshi(0.60 + 0.315)], None)] * 3,   # tentativa perto de 0,32
        [([a], None)] * 15 + [([a, kenshi(0.60)], None)] + [([a, kenshi(0.60 + 0.325)], None)] * 3,
    ]
    for frames in cases:
        run_both(trk, frames)


# --- Modo explícito: equivalência onde as regras não mudaram -------------------------------

@pytest.mark.parametrize("seed", range(16))
def test_measured_equals_legacy_without_exits(seed):
    """Sem saídas longas, sem oclusões, com pontos completos e pessoas a mais de 0,32 entre si
    (fora do caso T10), as associações são as do legado."""
    rng = random.Random(300 + seed)
    frames = random_scene(rng, 200, rng.randint(1, 3), images=False, exits=False, occlusion=0.0, partial=0.0,
                          amp_max=0.02)
    old = TrainingMultiKenshiTracker()
    new = TrainingTracker(LEGACY_FPS)
    for i, (cands, _) in enumerate(frames):
        assert old.process_frame(cands) == new.process_frame(cands, i)
    for k, tr in old.tracks.items():
        if tr.first_seen_frame == 1:                       # confirmados no 1º frame: histórico já alinhado
            assert new.history(k, len(frames)) == tr.history


# --- Modo explícito: regras aprovadas -------------------------------------------------------

def test_t1_history_aligned_to_video():
    t = TrainingTracker(30.0)
    old = TrainingMultiKenshiTracker()
    for i in range(100):
        c = [kenshi(0.2)] + ([kenshi(0.7)] if i >= 50 else [])
        t.process_frame(c, i)
        old.process_frame(c)
    assert len(old.tracks["KENSHI_02"].history) == 48                    # legado: começa na confirmação
    h = t.history("KENSHI_02", 100)
    assert len(h) == 100 and h[49] is None and all(x is not None for x in h[50:])
    assert t.presence_intervals("KENSHI_02") == [(50, 99)]
    assert old.tracks["KENSHI_02"].presence_intervals == []              # só fecha no fim da sessão
    s = {k.kenshi_id: k for k in t.summary()}
    assert s["KENSHI_02"].presence_frames == 50 and s["KENSHI_02"].first_frame == 50


def test_t1_frame_step():
    """Com frame_step, o índice do frame é o do vídeo e as janelas continuam em tempo real."""
    full, half = TrainingTracker(30.0), TrainingTracker(30.0)
    for i in range(300):
        c = [kenshi(0.3)] if i < 100 or i >= 150 else []
        full.process_frame(c, i)
        if i % 2 == 0:
            half.process_frame(c, i)
    assert list(full.tracks) == list(half.tracks) == ["KENSHI_01"]
    assert len(full.reassociation_events) == len(half.reassociation_events) == 1
    assert half.history("KENSHI_01", 300)[1] is None and half.history("KENSHI_01", 300)[2] is not None


def test_t2_no_automatic_reid_and_suggestions():
    rng = np.random.default_rng(0)
    frames = []
    for i in range(400):
        if i < 100:
            frames.append(([kenshi(0.3)], render([(0.3, 0.55, 7)], rng)))
        elif i < 220:
            frames.append(([], render([], rng)))
        else:
            frames.append(([kenshi(0.32)], render([(0.32, 0.55, 7)], rng)))
    old = TrainingMultiKenshiTracker()
    new = TrainingTracker(30.0)
    for i, (c, f) in enumerate(frames):
        old.process_frame(c, frame=f)
        new.process_frame(c, i, frame=f)
    assert list(old.tracks) == ["KENSHI_01"] and old.total_reidentifications == 1
    assert list(new.tracks) == ["KENSHI_01", "KENSHI_02"]
    (sug,) = new.merge_suggestions()
    assert (sug.earlier_id, sug.later_id, sug.calibrated) == ("KENSHI_01", "KENSHI_02", False)
    assert sug.score > 0.9 and "zekken" in sug.details
    assert sug.gap_ms == pytest.approx((220 - 99) * 1000 / 30)
    assert {s.kenshi_id: s.left_scene for s in new.summary()} == {"KENSHI_01": True, "KENSHI_02": False}


def test_t2_suggestions_without_cues_and_order():
    t = TrainingTracker(30.0)
    for i in range(400):
        c = [kenshi(0.3, drop=("LEFT_ANKLE", "RIGHT_ANKLE"))] if i < 50 or 200 <= i < 250 else []
        if i >= 380:
            c = [kenshi(0.6)]
        t.process_frame(c, i)
    sugs = t.merge_suggestions()
    # sem imagem e sem tornozelos não há pista em comum: nota 0, ordem pelos IDs
    assert [(s.earlier_id, s.later_id, s.score, s.details) for s in sugs] == [
        ("KENSHI_01", "KENSHI_02", 0.0, {}), ("KENSHI_01", "KENSHI_03", 0.0, {}), ("KENSHI_02", "KENSHI_03", 0.0, {})]


def test_t3_reassociation_is_recorded():
    t = TrainingTracker(30.0)
    old = TrainingMultiKenshiTracker()
    for i in range(100):
        c = [kenshi(0.3)] if i < 40 else ([] if i < 70 else [kenshi(0.5, scale=1.5)])
        t.process_frame(c, i)
        old.process_frame(c)
    assert list(old.tracks) == list(t.tracks) == ["KENSHI_01"]             # outra pessoa herda o ID
    (ev,) = t.reassociation_events
    assert (ev.kenshi_id, ev.frame_index, ev.gap_frames) == ("KENSHI_01", 70, 31)
    assert ev.gap_ms == pytest.approx(31 * 1000 / 30) and ev.distance == pytest.approx(0.2, abs=1e-6)
    assert t.summary()[0].reassociations == 1


def test_t4_fps_invariance():
    out = {}
    for fps in (25.0, 30.0, 60.0):
        t = TrainingTracker(fps)
        n = int(12 * fps)
        for i in range(n):
            s = i / fps
            c = [kenshi(0.2 + 0.01 * s)]
            if 2.0 <= s < 2.8:                               # oclusão curta: religa
                c = []
            if 4.0 <= s < 8.0:                               # sai por 4 s: ID novo
                c = []
            if 1.0 <= s:
                c = c + [kenshi(0.7)]
            t.process_frame(c, i)
        out[fps] = (len(t.tracks), len(t.reassociation_events),
                    round(t.reassociation_events[0].gap_ms / 100), [s.left_scene for s in t.summary()])
    assert out[25.0] == out[30.0] == out[60.0]
    assert out[30.0][:2] == (3, 1)


def test_t4_velocity_is_per_time():
    tr = rm._Track("X", kenshi(0.3), (0.3, 0.55), 0)
    tr.update(kenshi(0.34), (0.34, 0.55), 4, 1.0, None)     # 0,04 em 4 frames: 0,01 por frame
    assert tr.vx == pytest.approx(0.3 * 0.01)
    legacy = TrainingTrackState_after_gap()
    assert legacy == pytest.approx(0.3 * 0.04)               # legado: deslocamento total
    fast = rm._Track("Y", kenshi(0.3), (0.3, 0.55), 0)
    fast.update(kenshi(0.5), (0.5, 0.55), 1, 1.0, None)
    assert fast.vx == pytest.approx(0.3 * 0.08)              # teto do legado: 0,08 por frame de 30 fps

    # quadros pulados: o decaimento da velocidade de quem sumiu é pelo tempo decorrido
    t = TrainingTracker(LEGACY_FPS)
    for i in range(20):
        t.process_frame([kenshi(0.1 + 0.01 * i)], i)
    v0 = t.tracks["KENSHI_01"].vx
    t.process_frame([], 23)
    assert t.tracks["KENSHI_01"].vx == pytest.approx(v0 * 0.7 ** 4)


def TrainingTrackState_after_gap():
    from senpai_ai_engine.reid import TrainingTrackState
    st = TrainingTrackState("X", kenshi(0.3), 0)
    st.update_active(kenshi(0.34), None, 4)
    return st.vx


def test_t5_no_estimates():
    no_ankles = kenshi(0.5, drop=("LEFT_ANKLE", "RIGHT_ANKLE"))
    assert measured_biometrics(no_ankles) is None
    assert KenshiReIDExtractor.extract_biometrics(no_ankles) is not None             # legado estima
    assert measured_biometrics(kenshi(0.5, drop=("LEFT_HIP",))) is None
    flat = kenshi(0.5)
    flat["LEFT_SHOULDER"]["y"] = flat["RIGHT_SHOULDER"]["y"] = flat["LEFT_HIP"]["y"]
    assert measured_biometrics(flat) is None
    one_ankle = measured_biometrics(kenshi(0.5, drop=("LEFT_ANKLE",)))
    full = measured_biometrics(kenshi(0.5))
    assert full.shape == (3,) and np.array_equal(one_ankle, full)
    # sem a altura na imagem: a mesma pessoa mais perto da câmera tem o mesmo vetor
    assert np.allclose(measured_biometrics(kenshi(0.5, scale=1.4)), full, atol=1e-6)
    leg = KenshiReIDExtractor.extract_biometrics
    assert not np.allclose(leg(kenshi(0.5, scale=1.4)), leg(kenshi(0.5)))

    frame = render([(0.5, 0.55, 3)])
    back_no_ears = kenshi(0.5, view="BACK", drop=("LEFT_EAR", "RIGHT_EAR"))
    back_no_ears["NOSE"]["visibility"] = 0.0
    assert KenshiReIDExtractor.determine_orientation(back_no_ears) == "FRONT"
    side_no_ears = kenshi(0.5, view="SIDE_RIGHT", drop=("LEFT_EAR", "RIGHT_EAR"))
    assert KenshiReIDExtractor.extract_snapshot(frame, side_no_ears).tenugui_hist is not None   # legado estima a nuca
    assert measured_snapshot(frame, side_no_ears).tenugui_hist is None
    one_ear = kenshi(0.5, view="BACK", drop=("LEFT_EAR",))
    assert measured_snapshot(frame, one_ear).tenugui_hist is not None

    t = TrainingTracker(30.0)
    nowhere = {"LEFT_WRIST": {"x": 0.1, "y": 0.1}}
    for i in range(20):
        assert t.process_frame([nowhere], i) == {}
    assert t.unpositioned_candidates == 20 and not t.tracks
    assert rm.center(nowhere) is None and rm.center(kenshi(0.4, drop=("LEFT_HIP",)))[0] == pytest.approx(0.4)


def test_t5_snapshot_matches_legacy_where_unchanged():
    rng = random.Random(5)
    for _ in range(100):
        view = rng.choice(["FRONT", "BACK", "SIDE_LEFT", "SIDE_RIGHT"])
        lm = kenshi(rng.uniform(0.1, 0.9), sw=rng.uniform(0.8, 1.3), view=view)
        frame = render([(lm["LEFT_HIP"]["x"] + 0.04, 0.55, rng.randrange(100))])
        a = KenshiReIDExtractor.extract_snapshot(frame, lm)
        b = measured_snapshot(frame, lm)
        for f in ("orientation", "zekken_hist", "zekken_texture", "tenugui_hist", "tenugui_texture",
                  "side_tare_hist", "side_tare_texture", "quality_score"):
            assert same(getattr(a, f), getattr(b, f)), f
    assert measured_snapshot(None, kenshi(0.5)).quality_score == 0.4
    assert measured_snapshot(np.zeros((0, 0, 3), np.uint8), kenshi(0.5)).quality_score == 0.4
    off = measured_snapshot(render([]), kenshi(-0.6, view="SIDE_RIGHT"))      # recortes fora da imagem
    assert off.zekken_hist is None and off.tenugui_hist is None and off.quality_score == 0.5
    no_torso = kenshi(0.5, drop=("LEFT_HIP",))
    s = measured_snapshot(render([(0.5, 0.55, 1)]), no_torso)
    assert s.zekken_hist is None and s.quality_score == 0.5


def test_t6_no_images_kept():
    frame = render([(0.3, 0.55, 2)])
    assert KenshiReIDExtractor.extract_snapshot(frame, kenshi(0.3)).best_crop is not None   # legado: zekken
    assert measured_snapshot(frame, kenshi(0.3)).best_crop is None
    t = TrainingTracker(30.0)
    for i in range(30):
        t.process_frame([kenshi(0.3)], i, frame=frame)
    assert t.tracks["KENSHI_01"].signature.best_thumbnail is None
    assert t.tracks["KENSHI_01"].signature.zekken_hist is not None


def test_invalid_frame_order():
    t = TrainingTracker(30.0)
    with pytest.raises(ValueError):
        t.process_frame([], -1)
    t.process_frame([], 5)
    for bad in (5, 4):
        with pytest.raises(ValueError):
            t.process_frame([], bad)
    with pytest.raises(ValueError):
        TrainingTracker(0.0)


def test_tentative_takes_one_person_per_frame():
    t = TrainingTracker(30.0)
    for i in range(15):
        t.process_frame([kenshi(0.2)], i)
    t.process_frame([kenshi(0.2), kenshi(0.70)], 15)
    t.process_frame([kenshi(0.2), kenshi(0.70), kenshi(0.71)], 16)
    assert len(t.tentatives) == 2 and list(t.tracks) == ["KENSHI_01"]
    t.process_frame([kenshi(0.2), kenshi(0.70), kenshi(0.71)], 17)
    assert list(t.tracks) == ["KENSHI_01", "KENSHI_02"]


# --- Limiares --------------------------------------------------------------------------------

def _run(fps, frames):
    t = TrainingTracker(fps)
    for i, c in enumerate(frames):
        if c is not None:
            t.process_frame(c, i)
    return t


def test_spatial_radius_band():
    for dx, same_id in [(0.43, True), (0.45, False)]:
        t = _run(30.0, [[kenshi(0.2)]] * 20 + [[kenshi(0.2 + dx)]] * 5)
        assert (list(t.tracks) == ["KENSHI_01"]) is same_id, dx
        assert not t.reassociation_events or not same_id


def test_lost_radius_band():
    for dx, same_id in [(0.41, True), (0.43, False)]:
        t = _run(30.0, [[kenshi(0.2)]] * 20 + [[]] * 5 + [[kenshi(0.2 + dx)]] * 5)
        assert bool(t.reassociation_events) is same_id, dx


def test_lost_window_band():
    for gap, same_id in [(90, True), (91, False)]:
        t = _run(30.0, [[kenshi(0.3)]] * 20 + [[]] * gap + [[kenshi(0.3)]] * 5)
        assert bool(t.reassociation_events) is same_id, gap
        assert t.summary()[0].left_scene is (not same_id)


def test_early_frames_band():
    for start, immediate in [(11, True), (12, False)]:
        t = _run(30.0, [[]] * start + [[kenshi(0.3)]])
        assert bool(t.tracks) is immediate, start


def test_min_hits_and_tentative_keep_bands():
    base = [[kenshi(0.2)]] * 15
    t = _run(30.0, base + [[kenshi(0.2), kenshi(0.7)]] * 2)
    assert len(t.tracks) == 1
    t = _run(30.0, base + [[kenshi(0.2), kenshi(0.7)]] * 3)
    assert len(t.tracks) == 2 and t.history("KENSHI_02", 18)[15] is not None
    # T9: um frame sem a pessoa descarta o candidato, como no legado
    for gap_frames, promoted in [(0, True), (1, False)]:
        frames = base + [[kenshi(0.2), kenshi(0.7)]] + [[kenshi(0.2)]] * gap_frames + [[kenshi(0.2), kenshi(0.7)]] * 2
        t = _run(30.0, frames)
        old = TrainingMultiKenshiTracker()
        for c in frames:
            old.process_frame(c)
        assert (len(t.tracks) == 2) is promoted is (len(old.tracks) == 2), gap_frames


def test_tentative_radius_band():
    base = [[kenshi(0.2)]] * 15
    for dx, promoted in [(0.31, True), (0.33, False)]:
        t = _run(30.0, base + [[kenshi(0.2), kenshi(0.6)], [kenshi(0.2), kenshi(0.6 + dx)], [kenshi(0.2), kenshi(0.6 + dx)]])
        assert (len(t.tracks) == 2) is promoted, dx


def test_prediction_uses_velocity():
    # anda 0,01 por frame; depois de 20 frames a previsão está ~0,07 à frente (0,3 x clip ou média)
    frames = [[kenshi(0.1 + 0.01 * i)] for i in range(20)]
    t = _run(LEGACY_FPS, frames)
    tr = t.tracks["KENSHI_01"]
    assert tr.vx == pytest.approx(0.01 * (1 - 0.7 ** 19), rel=1e-3)
    t.process_frame([], 20)
    assert tr.vx == pytest.approx(0.01 * (1 - 0.7 ** 19) * 0.7, rel=1e-3)


def test_snapshot_sampling():
    frame = render([(0.3, 0.55, 2)])
    t = TrainingTracker(30.0)
    for i in range(40):
        t.process_frame([kenshi(0.3)], i, frame=frame)
    sig = t.tracks["KENSHI_01"].signature
    assert sig.sample_count == 15 + 4                # 15 seguidas, depois uma a cada 6 frames
    t2 = TrainingTracker(60.0)
    for i in range(80):
        t2.process_frame([kenshi(0.3)], i, frame=frame)
    # as 15 primeiras são por contagem (0,25 s a 60 fps); depois, uma a cada 12 frames (200 ms)
    assert t2.tracks["KENSHI_01"].signature.sample_count == 15 + 5


def test_t10_no_duplicate_ids():
    """Cena com 4 pessoas: o legado guarda o mesmo praticante sob dois IDs; o modo explícito não."""
    rng = random.Random(306)
    frames = random_scene(rng, 200, rng.randint(1, 4), images=False, exits=False, occlusion=0.0, partial=0.0)
    old, new = TrainingMultiKenshiTracker(), TrainingTracker(LEGACY_FPS)
    for i, (c, _) in enumerate(frames):
        old.process_frame(c)
        new.process_frame(c, i)
    assert len(old.tracks) == 4 and len({id(t) for t in old.tracks.values()}) == 3
    assert len(new.tracks) == 4 and len({id(t) for t in new.tracks.values()}) == 4
    assert sum(s.presence_frames for s in new.summary()) == sum(len(c) for c, _ in frames[1:]) + len(frames[0][0])


@pytest.mark.legacy
def test_extractor_off_frame_matches_legacy(legacy_reid):
    sig, _ = legacy_reid
    frame = render([(0.5, 0.55, 1)])
    for cx in (-0.6, -0.1, 1.1, 1.6):
        for view in ("FRONT", "BACK", "SIDE_LEFT", "SIDE_RIGHT"):
            for drop in ((), ("LEFT_EAR",), ("LEFT_EAR", "RIGHT_EAR")):
                lm = kenshi(cx, view=view, drop=drop)
                a = sig.KenshiReIDExtractor.extract_snapshot(frame, copy.deepcopy(lm))
                assert same_fields(a, KenshiReIDExtractor.extract_snapshot(frame, lm), SNAP_FIELDS)



@pytest.mark.legacy
def test_biometrics_torso_band_matches_legacy(legacy_reid):
    sig, _ = legacy_reid
    for torso in (0.019, 0.021, 0.025, 0.031):
        lm = kenshi(0.5)
        for k in ("LEFT_SHOULDER", "RIGHT_SHOULDER"):
            lm[k]["y"] = lm["LEFT_HIP"]["y"] - torso
        a = sig.KenshiReIDExtractor.extract_biometrics(copy.deepcopy(lm))
        assert same(a, KenshiReIDExtractor.extract_biometrics(lm))
        assert (a is None) is (torso < 0.02)
        assert (measured_biometrics(lm) is None) is (torso < 0.02)
