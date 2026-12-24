"""Fusão entre câmeras (F08-02, #209): diferencial contra o legado (tolerância 0), limites e FU1 a FU6."""

from __future__ import annotations

import copy
import json
import math
import random
import sys

import pytest

np = pytest.importorskip("numpy")

import senpai_kendo_rules as kr
from conftest import LEGACY_ROOT

from senpai_ai_engine.fusion import legacy as fl
from senpai_ai_engine.fusion import measured as fm
from senpai_ai_engine.fusion import reporter
from senpai_ai_engine.strikes.measured import Timing

LEGACY_FPS = 1000 / 33.3
PROFILES_FILE = LEGACY_ROOT / "config" / "calibration_profiles.json"
PROFILE_NAMES = ("permissivo", "normal", "rigido")
TECHNIQUES = ("MEN", "KOTE", "DO", "TSUKI")


# --- Gerador de poses -------------------------------------------------------------------------

def body(cx=0.4, cy=0.6, h=0.35, sw=0.05, hw=0.04, lean=0.0, wrist=(0.10, -0.12), step=0.0):
    """Pose completa; ``wrist`` é o pulso direito relativo ao ombro direito; ``step`` desloca o pé direito."""
    sx, sy = cx + sw + lean, cy - h * 0.55
    wx, wy = sx + wrist[0], sy + wrist[1] + 0.12
    pts = {
        "NOSE": (cx + lean, cy - h * 0.78),
        "RIGHT_EAR": (cx + lean + 0.01, cy - h * 0.76),
        "LEFT_EAR": (cx + lean - 0.01, cy - h * 0.76),
        "RIGHT_SHOULDER": (sx, sy),
        "LEFT_SHOULDER": (cx - sw + lean, sy + 0.002),
        "RIGHT_ELBOW": ((sx + wx) / 2, (sy + wy) / 2 + 0.03),
        "LEFT_ELBOW": ((sx + wx) / 2 - 0.03, (sy + wy) / 2 + 0.04),
        "RIGHT_WRIST": (wx, wy),
        "LEFT_WRIST": (wx - 0.025, wy + 0.01),
        "RIGHT_HIP": (cx + hw, cy),
        "LEFT_HIP": (cx - hw, cy + 0.001),
        "RIGHT_KNEE": (cx + hw, cy + h * 0.4),
        "LEFT_KNEE": (cx - hw, cy + h * 0.4),
        "RIGHT_ANKLE": (cx + hw + step, cy + h * 0.8),
        "LEFT_ANKLE": (cx - hw, cy + h * 0.8),
    }
    return {k: {"x": x, "y": y, "z": 0.0, "visibility": 0.9} for k, (x, y) in pts.items()}


def strike_track(
    n=60, impact=40.0, fps=LEGACY_FPS, amp=0.12, wrist0=(0.10, -0.12), up=-1.0, lean=0.0, foot_ms=0.0, feet=True
):
    """Golpe contínuo no tempo: o pulso acelera por 133 ms até o impacto (pico de velocidade no impacto) e volta
    devagar em 266 ms; o pé direito pisa (salta 0,06) em ``foot_ms`` depois do impacto."""
    t_imp = impact * 33.3
    out = []
    for f in range(n):
        t = f * 1000.0 / fps
        dt = t - t_imp
        k = max(0.0, 1.0 + dt / 133.2) ** 2 if dt <= 0 else max(0.0, 1.0 - dt / 266.4)
        lm = body(lean=lean, wrist=(wrist0[0], wrist0[1] + up * amp * k), step=0.06 if dt >= foot_ms - 1e-6 else 0.0)
        if not feet:
            for key in ("RIGHT_ANKLE", "LEFT_ANKLE"):
                lm.pop(key)
        out.append(lm)
    return out


def random_track(rng, n=60, impact=40):
    if rng.random() < 0.05:
        return []
    shift = rng.choice([0, 0, 3, -6, 9, 11, -12])
    hist = strike_track(
        n=n,
        impact=impact + shift,
        amp=rng.choice([0.0, 0.05, 0.12, 0.25]),
        wrist0=(rng.choice([0.08, 0.35]), rng.choice([-0.12, 0.0, 0.1, 0.25])),
        up=rng.choice([-1.0, 1.0]),
        lean=rng.uniform(-0.15, 0.15),
        foot_ms=rng.choice([0.0, 33.3, -100.0, 200.0]),
        feet=rng.random() > 0.1,
    )
    hole = rng.choice([0.0, 0.0, 0.2, 0.8])
    out = []
    for lm in hist:
        if rng.random() < hole:
            out.append(None)
        elif hole and rng.random() < 0.2:
            out.append({k: v for k, v in lm.items() if rng.random() > hole / 2})
        else:
            out.append(lm)
    return out


# --- Oráculo ----------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def profiles():
    with PROFILES_FILE.open(encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def legacy_fusion():
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        import src.analytics.multi_camera_fusion as lmf  # type: ignore[import-not-found]
        import src.engine.calibrator as lcal  # type: ignore[import-not-found]
        import src.engine.reporter as lrep  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"legado indisponível: {exc}")
    mp = pytest.MonkeyPatch()
    mp.setattr(lmf, "log_event", lambda *a, **k: None)  # nada vai para o log do legado

    def engine(name, config, **kw):
        cal = lcal.CalibrationEngine.__new__(lcal.CalibrationEngine)  # sem ler nem gravar arquivo
        cal.drift_detector = None
        cal.profiles = {"p": copy.deepcopy(dict(config))}
        cal.set_profile("p")
        return lmf.MultiCameraFusionEngine(profile_name=name, calibrator=cal, **kw)

    yield type("L", (), {"engine": staticmethod(engine), "Reporter": lrep.DiagnosticReporter, "mod": lmf})
    mp.undo()


def both(legacy_fusion, profiles, name, **kw):
    return legacy_fusion.engine(name, profiles[name], **kw), fl.MultiCameraFusionEngine(profiles[name], profile_name=name, **kw)


# --- Porte fiel: diferencial ------------------------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(150))
def test_diferencial_golpe(seed, legacy_fusion, profiles):
    rng = random.Random(seed)
    name = rng.choice(PROFILE_NAMES)
    old, new = both(legacy_fusion, profiles, name)
    n_cams = rng.randint(1, 4)
    histories = [random_track(rng) for _ in range(n_cams)]
    labels = [f"Câmera {i + 1}" for i in range(rng.randint(0, n_cams))]
    snaps = [object() for _ in range(n_cams)] if rng.random() < 0.5 else None
    kw = {
        "camera_labels": labels,
        "reference_cam_idx": 0,
        "impact_frame": rng.choice([40, 40, 55, 70]),
        "technique": rng.choice(TECHNIQUES),
        "fps": rng.choice([30.0, LEGACY_FPS, 25.0, 60.0]),
        "attacker_id": rng.choice(["KENSHI_AKA", "KENSHI_SHIRO"]),
        "attacker_name": "Kenshi",
        "snapshot_frames": snaps,
    }
    expected = old.evaluate_multi_camera_strike(camera_histories=copy.deepcopy(histories), **kw)
    got = new.evaluate_multi_camera_strike(camera_histories=histories, **kw)
    assert got.to_dict() == expected.to_dict()
    for g, e in zip(got.camera_evidences, expected.camera_evidences, strict=True):
        assert g.snapshot_frame is e.snapshot_frame


@pytest.mark.legacy
def test_diferencial_sem_cameras(legacy_fusion, profiles):
    old, new = both(legacy_fusion, profiles, "normal")
    kw = {"camera_labels": [], "reference_cam_idx": 0, "impact_frame": 10, "technique": "MEN"}
    assert new.evaluate_multi_camera_strike([], **kw).to_dict() == old.evaluate_multi_camera_strike([], **kw).to_dict()


@pytest.mark.legacy
def test_diferencial_janela_explicita(legacy_fusion, profiles):
    old, new = both(legacy_fusion, profiles, "normal")
    hist = strike_track()
    for w in (0, 3, 10):
        kw = {"camera_id": 1, "camera_label": "A", "center_frame": 40, "fps": 30.0, "target_technique": "MEN", "window_size": w}
        assert (
            new.evaluate_camera_evidence_in_window(hist, **kw).to_dict()
            == old.evaluate_camera_evidence_in_window(hist, **kw).to_dict()
        )


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(12))
def test_diferencial_ao_vivo(seed, legacy_fusion, profiles):
    rng = random.Random(1000 + seed)
    name = rng.choice(PROFILE_NAMES)
    old, new = both(legacy_fusion, profiles, name)
    n_cams = rng.randint(1, 3)
    full = [random_track(rng, n=110, impact=rng.choice([30, 60, 85])) for _ in range(n_cams)]
    configs = [{"label": f"Cam {i}"} for i in range(n_cams)] if rng.random() < 0.5 else [{} for _ in range(n_cams)]
    fps = rng.choice([30.0, LEGACY_FPS])
    fired = 0
    for idx in range(110):
        hists = [h[: idx + 1] for h in full]
        expected = old.evaluate_live_step(copy.deepcopy(hists), configs, current_fps=fps, current_frame_idx=idx)
        got = new.evaluate_live_step(hists, configs, current_fps=fps, current_frame_idx=idx)
        assert (got is None) == (expected is None)
        if got is not None:
            fired += 1
            assert got.to_dict() == expected.to_dict()
        assert new.last_confirmed_frame == old.last_confirmed_frame
    assert new.evaluate_live_step([], configs) is None
    assert old.evaluate_live_step([], configs) is None


def test_ao_vivo_dispara_e_respeita_intervalo(profiles):
    engine = fl.MultiCameraFusionEngine(profiles["normal"])
    hist = strike_track(n=40, impact=25)
    assert engine.evaluate_live_step([hist[:14]], [{}], current_frame_idx=13) is None  # menos de 15 frames
    first = engine.evaluate_live_step([hist], [{}], current_frame_idx=100)
    assert first is not None and engine.last_confirmed_frame == 100
    assert engine.evaluate_live_step([hist], [{}], current_frame_idx=119) is None  # 19 < 20
    assert engine.evaluate_live_step([hist], [{}], current_frame_idx=120) is not None  # 20


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(40))
def test_diferencial_relatorio(seed, legacy_fusion):
    rng = random.Random(seed)
    sub = {p: round(rng.uniform(0, 100), 1) for p in ("target_impact", "fumikomi_sync", "posture", "zanshin")}
    for extra in ("hasuji", "seme"):
        if rng.random() < 0.5:
            sub[extra] = round(rng.uniform(0, 100), 1)
    evaluation = {
        "is_valid": rng.random() < 0.5,
        "total_score": 71.2,
        "min_required": 65.0,
        "sub_scores": sub,
        "failed_subcriteria": rng.sample(
            ["KU_TOTSU_VAZIO", "ALVO_FORA", "SEM_FUMIKOMI", "POSTURA_INCLINADA", "SEM_ZANSHIN", "HASUJI_INCORRETO"],
            rng.randint(0, 3),
        ),
    }
    if rng.random() < 0.3:
        del evaluation["failed_subcriteria"]
    info = {"timestamp": "00:01.400"}
    if rng.random() < 0.8:
        info["type"] = rng.choice([*TECHNIQUES, "メ MEN", "men ", "XYZ", "", None])
    if rng.random() < 0.5:
        info["attacker_name"] = "Kenshi Shiro"
    if rng.random() < 0.3:
        info["is_counterattack"] = True
        if rng.random() < 0.5:
            info["counterattack_type"] = "Debana"
    if rng.random() < 0.3:
        info["camera_angle_deg"] = rng.uniform(15, 90)
        if rng.random() < 0.5:
            info["camera_category"] = "FRONTAL"
            info["camera_quality_score"] = 70.0
    if rng.random() < 0.3:
        info["kinesthetic_insights"] = rng.choice([[], ["Ataque rápido"], ["A", "B"]])
    offset = rng.choice([0.0, 66.6, -133.2])
    assert reporter.generate_strike_report(info, evaluation, offset) == legacy_fusion.Reporter.generate_strike_report(
        info, evaluation, offset
    )
    name = info.get("type")
    assert reporter.format_strike_name(name) == legacy_fusion.Reporter.format_strike_name(name)


# --- Porte fiel: limites ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("n", "expected"),
    [(0, (1, 1, 1)), (1, (1, 1, 1)), (2, (2, 2, 2)), (3, (2, 2, 3)), (4, (2, 3, 4)), (5, (3, 3, 4))],
)
def test_quorum(n, expected):
    for name, req in zip(PROFILE_NAMES, expected, strict=True):
        assert fl.calculate_required_quorum(n, name) == req
    assert fl.calculate_required_quorum(4, "desconhecido") == fl.calculate_required_quorum(4, "normal")


@pytest.mark.legacy
def test_diferencial_quorum(legacy_fusion):
    for n in range(8):
        for name in (*PROFILE_NAMES, "desconhecido", "RIGIDO"):
            assert fl.calculate_required_quorum(n, name) == legacy_fusion.mod.MultiCameraFusionEngine.calculate_required_quorum(n, name)


def still_with_jump(n=60, jump_at=50):
    """Pose parada; o pulso muda de lugar só no frame ``jump_at``."""
    return [body(wrist=(0.10, -0.12 - (0.2 if f >= jump_at else 0.0))) for f in range(n)]


@pytest.mark.parametrize(("jump", "inside"), [(40, True), (41, False), (20, True), (19, False)])
def test_limite_da_janela(jump, inside, profiles):
    engine = fl.MultiCameraFusionEngine(profiles["normal"])
    ev = engine.evaluate_camera_evidence_in_window(still_with_jump(jump_at=jump), 1, "A", 30, 30.0, "MEN")
    # Janela de 20 a 40: o salto em f conta se f-1 e f estão na janela (f de 21 a 40).
    assert (ev.wrist_velocity > 0) == (inside and jump != 20)


@pytest.mark.parametrize(("valid", "occluded"), [(7, False), (6, True)])
def test_limite_da_oclusao(valid, occluded, profiles):
    engine = fl.MultiCameraFusionEngine(profiles["normal"])
    hist = [None] * 60
    for f in range(20, 20 + valid):  # janela de 20 a 40 (21 frames): exige max(2, 7) poses
        hist[f] = body()
    ev = engine.evaluate_camera_evidence_in_window(hist, 1, "A", 30, 30.0, "MEN")
    assert (ev.notes == "Oclusão severa de praticante no ângulo") == occluded
    assert ev.visibility_ok is not occluded


def test_achados_do_legado_preservados(profiles):
    engine = fl.MultiCameraFusionEngine(profiles["normal"])
    hist = strike_track(wrist0=(0.08, 0.1), up=1.0, amp=0.12)  # golpe baixo
    res = engine.evaluate_multi_camera_strike([hist, [None] * 60], ["A", "B"], 0, 40, "KOTE", fps=30.0)
    assert res.camera_evidences[0].technique_detected == "KOTE"
    assert res.yuko_datotsu_analysis["technique"] == reporter.format_strike_name("KOTE")
    # MC2: a câmera em oclusão entra com 0 na média do alvo.
    assert res.yuko_datotsu_analysis["sub_scores"]["target_impact"] == round(
        res.camera_evidences[0].target_proximity / 2, 1
    )
    # MC6: o offset em ms é multiplicado de novo pela duração do frame.
    ev = engine.evaluate_camera_evidence_in_window(strike_track(foot_ms=66.6), 1, "A", 40, 30.0, "MEN")
    assert abs(ev.fumikomi_offset_ms) > 1000


# --- Modo explícito ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def profile(profiles):
    return kr.ProfileVersion("normal", 1, profiles["normal"], "legado v0.4.2.0", "teste", "2026-12-23")


def cam(poses, fps=LEGACY_FPS, offset=0.0, cid="1"):
    return fm.CameraTrack(cid, f"Câmera {cid}", poses, fps, offset)


IMPACT_MS = 40 * 33.3


def test_fu1_conversao_com_fps_do_legado_e_igual():
    t = Timing.for_fps(LEGACY_FPS)
    assert t.frames(fl.SYNC_WINDOW_FRAMES) == 10
    assert t.displacement(0.025) == pytest.approx(0.025)
    assert fm.WINDOW_MS == pytest.approx(333.0)
    assert fm.COOLDOWN_MS == pytest.approx(666.0)


@pytest.mark.parametrize("fps", [LEGACY_FPS, 25.0, 60.0])
def test_fu1_mesmo_golpe_em_fps_diferentes(fps, profile):
    impact_ms = 1200.0  # cai num frame com 25 e 60 fps (entre frames, a pisada atrasa de verdade)
    track = cam(strike_track(n=int(2.5 * fps), impact=impact_ms / 33.3, fps=fps), fps=fps)
    verdict = fm.evaluate_camera(track, impact_ms, "MEN", profile)
    assert verdict.status == kr.VALIDO
    assert verdict.impact_ms == pytest.approx(impact_ms, abs=1000 / fps)
    w = Timing.for_fps(fps).frames(fl.SYNC_WINDOW_FRAMES)
    center = track.frame_at(impact_ms)
    assert verdict.window == (center - w, center + w)
    assert verdict.velocity_threshold == pytest.approx(0.025 * (1000 / fps) / 33.3)


def test_fu1_deslocamento_alinha_as_cameras(profile):
    late = strike_track(n=80, impact=55)  # o golpe aparece 500 ms depois no vídeo desta câmera
    assert fm.evaluate_camera(cam(late), IMPACT_MS, "MEN", profile).reason == fm.NO_MOTION
    aligned = cam(late, offset=-15 * 33.3)
    assert aligned.frame_at(IMPACT_MS) == 55
    assert aligned.time_of(55) == pytest.approx(IMPACT_MS)
    assert fm.evaluate_camera(aligned, IMPACT_MS, "MEN", profile).status == kr.VALIDO


def test_fu1_offset_do_fumikomi_em_ms(profile):
    verdict = fm.evaluate_camera(cam(strike_track(foot_ms=66.6)), IMPACT_MS, "MEN", profile)
    assert verdict.fumikomi.detail["offset_ms"] == pytest.approx(66.6)  # MC6 corrigido


@pytest.mark.parametrize(("valid", "status"), [(7, fm.NO_MOTION), (6, fm.OCCLUSION)])
def test_fu2_oclusao_conta_so_poses_observadas(valid, status, profile):
    poses = [{}] * 60  # frame sem nenhum ponto observado
    poses = list(poses)
    for f in range(30, 30 + valid):  # janela de 30 a 50 (21 frames)
        poses[f] = body()
    verdict = fm.evaluate_camera(cam(poses), IMPACT_MS, "MEN", profile)
    assert verdict.reason == status
    assert verdict.observed_frames == valid


def without(poses, keys, frames=None):
    return [
        ({k: v for k, v in lm.items() if k not in keys} if frames is None or f in frames else lm)
        for f, lm in enumerate(poses)
    ]


def test_fu3_vereditos_por_camera(profile):
    base = strike_track()
    cases = {
        fm.OUT_OF_VIDEO: [],
        fm.NO_WRIST: without(base, {"RIGHT_WRIST"}),
        fm.NO_MOTION: strike_track(amp=0.0),
        fm.UNDETERMINED_TYPE: without(base, {"RIGHT_HIP"}, frames=range(36, 45)),
        fm.UNMEASURED_PILLAR: strike_track(feet=False),
        fm.FAILED_PILLARS: strike_track(lean=0.6),
    }
    expected = {
        fm.OUT_OF_VIDEO: kr.INCONCLUSIVO,
        fm.NO_WRIST: kr.INCONCLUSIVO,
        fm.NO_MOTION: kr.INVALIDO,
        fm.UNDETERMINED_TYPE: kr.INCONCLUSIVO,
        fm.UNMEASURED_PILLAR: kr.INCONCLUSIVO,
        fm.FAILED_PILLARS: kr.INVALIDO,
    }
    for reason, poses in cases.items():
        verdict = fm.evaluate_camera(cam(poses), IMPACT_MS, "MEN", profile)
        assert (verdict.reason, verdict.status) == (reason, expected[reason])
        assert verdict.pillars_valid is False
    assert fm.evaluate_camera(cam(base), 200 * 33.3, "MEN", profile).reason == fm.OUT_OF_VIDEO
    assert fm.evaluate_camera(cam(base), -100.0, "MEN", profile).reason == fm.OUT_OF_VIDEO
    undetermined = fm.evaluate_camera(cam(cases[fm.UNDETERMINED_TYPE]), IMPACT_MS, "MEN", profile)
    assert undetermined.technique_reason == "sem_quadril"
    unmeasured = fm.evaluate_camera(cam(cases[fm.UNMEASURED_PILLAR]), IMPACT_MS, "MEN", profile)
    assert "fumikomi_sync" in unmeasured.evaluation["unmeasured"]

    valid = fm.evaluate_camera(cam(base), IMPACT_MS, "MEN", profile)
    assert (valid.status, valid.reason, valid.technique, valid.technique_matches) == (kr.VALIDO, None, "MEN", True)
    assert valid.pillars_valid is True
    assert fm.evaluate_camera(cam(base), IMPACT_MS, None, profile).status == kr.VALIDO


def test_fu3_tecnica_divergente(profile):
    base = strike_track()
    verdict = fm.evaluate_camera(cam(base), IMPACT_MS, "DO", profile)
    assert verdict.technique == "MEN"
    assert verdict.target.value < fl.TARGET_MATCH_SCORE
    assert (verdict.status, verdict.reason, verdict.technique_matches) == (kr.INVALIDO, fm.TECHNIQUE_MISMATCH, False)
    # DO detectado, referência MEN e sem cabeça no impacto: o alvo do MEN não é medido, a divergência fica em aberto.
    do = without(strike_track(wrist0=(0.35, -0.1), up=1.0), {"NOSE", "RIGHT_EAR", "LEFT_EAR"}, frames={40})
    open_case = fm.evaluate_camera(cam(do), IMPACT_MS, "MEN", profile)
    assert (open_case.technique, open_case.technique_matches) == ("DO", None)
    assert (open_case.status, open_case.reason) == (kr.INCONCLUSIVO, fm.UNMEASURED_PILLAR)


def kinds(*codes):
    poses = {"V": strike_track(), "X": strike_track(amp=0.0), "I": [None] * 60}
    return [cam(poses[c], cid=str(i)) for i, c in enumerate(codes)]


@pytest.mark.parametrize(
    ("codes", "status", "reason"),
    [
        ("V", kr.VALIDO, None),
        ("X", kr.INVALIDO, fm.QUORUM_UNREACHABLE),
        ("I", kr.INCONCLUSIVO, fm.QUORUM_PENDING),
        ("VV", kr.VALIDO, None),
        ("VI", kr.INCONCLUSIVO, fm.QUORUM_PENDING),
        ("VX", kr.INVALIDO, fm.QUORUM_UNREACHABLE),
        ("VVI", kr.VALIDO, None),
        ("VIX", kr.INCONCLUSIVO, fm.QUORUM_PENDING),
        ("VXX", kr.INVALIDO, fm.QUORUM_UNREACHABLE),
        ("III", kr.INCONCLUSIVO, fm.QUORUM_PENDING),
        ("XXX", kr.INVALIDO, fm.QUORUM_UNREACHABLE),
        ("VVXX", kr.INVALIDO, fm.QUORUM_UNREACHABLE),
        ("VVIX", kr.INCONCLUSIVO, fm.QUORUM_PENDING),
        ("VVVX", kr.VALIDO, None),
    ],
)
def test_fu4_veredito_conjunto(codes, status, reason, profile):
    res = fm.fuse(kinds(*codes), IMPACT_MS, "MEN", profile)
    assert (res.status, res.reason) == (status, reason)
    assert res.required_quorum == fl.calculate_required_quorum(len(codes), "normal")
    assert res.valid_cameras == codes.count("V")
    assert res.inconclusive_cameras == codes.count("I")


def test_fu4_quorum_do_perfil_rigido(profiles):
    rigid = kr.ProfileVersion("rigido", 1, profiles["rigido"], "legado v0.4.2.0", "teste", "2026-12-23")
    res = fm.fuse(kinds("V", "V", "X"), IMPACT_MS, "MEN", rigid, profile_name="rigido")
    assert (res.required_quorum, res.status) == (3, kr.INVALIDO)


def test_fu5_tecnica_e_medias(profile):
    men = strike_track()
    do = strike_track(wrist0=(0.35, -0.1), up=1.0)
    res = fm.fuse([cam(men, cid="a"), cam(men, cid="b"), cam(do, cid="c")], IMPACT_MS, None, profile)
    assert [c.technique for c in res.cameras] == ["MEN", "MEN", "DO"]
    assert all(c.status == kr.VALIDO for c in res.cameras)
    assert (res.technique, res.technique_reason) == ("MEN", None)
    assert res.joint_evaluation["strike_type"] == "MEN"

    tie = fm.fuse([cam(men, cid="a"), cam(do, cid="b")], IMPACT_MS, None, profile)
    assert (tie.status, tie.technique, tie.technique_reason) == (kr.VALIDO, None, fm.TECHNIQUE_TIE)
    assert tie.joint_evaluation is None and tie.pillars_valid is False

    none = fm.fuse(kinds("X"), IMPACT_MS, "MEN", profile)
    assert (none.technique, none.technique_reason, none.joint_score) == (None, fm.NO_CONFIRMING_CAMERA, None)

    alone = fm.fuse([cam(men)], IMPACT_MS, "MEN", profile)
    with_occluded = fm.fuse([cam(men), cam([None] * 60, cid="2")], IMPACT_MS, "MEN", profile)
    assert with_occluded.pillars == alone.pillars  # MC2 corrigido
    assert with_occluded.fumikomi_offset_ms == alone.fumikomi_offset_ms
    assert alone.joint_score == alone.cameras[0].evaluation["total_score"]
    assert alone.pillars_valid is True
    occluded = fm.fuse([cam([None] * 60)], IMPACT_MS, "MEN", profile)
    assert occluded.pillars == dict.fromkeys(fm.PILLARS) and occluded.fumikomi_offset_ms is None


def test_fu6_sem_ippon(profile):
    res = fm.fuse(kinds("V"), IMPACT_MS, "MEN", profile)
    assert not hasattr(res, "is_ippon") and not hasattr(res.cameras[0], "is_ippon")
    assert res.pillars_valid is True and res.cameras[0].pillars_valid is True


def test_entradas_invalidas(profile, profiles):
    with pytest.raises(ValueError, match="ao menos uma"):
        fm.fuse([], IMPACT_MS, "MEN", profile)
    with pytest.raises(TypeError):
        fm.fuse(kinds("V"), IMPACT_MS, "MEN", profiles["normal"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="desconhecido"):
        fm.fuse(kinds("V"), IMPACT_MS, "MEN", profile, profile_name="Normal")
    for fps in (0.0, -30.0, math.nan, math.inf):
        with pytest.raises(ValueError, match="fps"):
            cam([], fps=fps)
    with pytest.raises(ValueError, match="offset"):
        cam([], offset=math.inf)
    with pytest.raises(TypeError):
        fm.LiveFusion(profiles["normal"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="desconhecido"):
        fm.LiveFusion(profile, profile_name="x")


def test_ao_vivo_modo_explicito(profile):
    live = fm.LiveFusion(profile)
    assert live.step([], 0.0) is None
    short = strike_track(n=14, impact=10)
    assert live.step([cam(short)], 0.0) is None  # menos de 15 frames
    assert live.step([cam(strike_track(n=40, amp=0.0))], 0.0) is None  # sem golpe

    hist = strike_track(n=45, impact=30)
    first = live.step([cam(strike_track(n=45, amp=0.0), cid="parada"), cam(hist, cid="2")], 5000.0)
    assert first is not None and first.reference_technique == "MEN"
    assert first.impact_ms == pytest.approx(30 * 33.3)
    assert live.last_evaluated_ms == 5000.0
    assert live.step([cam(hist)], 5000.0 + fm.COOLDOWN_MS - 1) is None
    assert live.step([cam(hist)], 5000.0 + fm.COOLDOWN_MS) is not None


def test_ao_vivo_p7_corrigido(profile, profiles):
    hist = strike_track(n=25, impact=12)  # histórico com menos de 30 frames
    fused = fm.LiveFusion(profile).step([cam(hist)], 0.0)
    assert fused is not None and fused.impact_ms == pytest.approx(12 * 33.3, abs=33.3)
    legacy_engine = fl.MultiCameraFusionEngine(profiles["normal"])
    rel = legacy_engine.event_spotter.detect_strikes(hist, fps=LEGACY_FPS)[-1].impact_frame
    old = legacy_engine.evaluate_live_step([hist], [{}], current_fps=LEGACY_FPS)
    assert old is not None and rel == 12
    assert old.impact_frame_ref == len(hist) - (fl.LIVE_RECENT_FRAMES - rel) == 7  # MC7 no legado
