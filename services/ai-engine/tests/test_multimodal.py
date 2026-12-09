"""Avaliação multimodal e câmera: diferencial contra o legado (tolerância 0) e regras de 2026-12-09."""

from __future__ import annotations

import copy
import math
import random
import sys

import pytest

np = pytest.importorskip("numpy")

import senpai_kendo_rules as kr  # noqa: E402

from senpai_ai_engine import motion  # noqa: E402
from senpai_ai_engine.multimodal import camera as cam  # noqa: E402
from senpai_ai_engine.multimodal import measured as mm  # noqa: E402
from senpai_ai_engine.multimodal import yuko  # noqa: E402
from senpai_ai_engine.strikes.measured import Timing  # noqa: E402

from conftest import LEGACY_ROOT  # noqa: E402

LEGACY_FPS = 1000 / 33.3
T30 = Timing.for_fps(LEGACY_FPS)


# --- Gerador de poses -------------------------------------------------------------------------

def body(cx, cy=0.6, h=0.35, sw=0.05, hw=0.04, lean=0.0, wrist=(0.10, -0.12), z=True):
    """Pose completa; ``wrist`` é o pulso direito relativo ao ombro direito."""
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
        "RIGHT_ANKLE": (cx + hw, cy + h * 0.8),
        "LEFT_ANKLE": (cx - hw, cy + h * 0.8),
    }
    extra = {"z": 0.0, "visibility": 0.9} if z else {}
    return {k: {"x": x, "y": y, **extra} for k, (x, y) in pts.items()}


def drop(rng, lm, p):
    if lm is None:
        return None
    return {k: v for k, v in lm.items() if rng.random() >= p}


def scene(rng, fps=LEGACY_FPS, duration=2.0, impact_t=1.4, complete=False):
    """Atacante e oponente contínuos no tempo, amostrados em ``fps``."""
    a0 = rng.uniform(0.1, 0.5)
    direction = rng.choice([1, -1])
    sep = rng.choice([rng.uniform(0.08, 0.45), rng.uniform(0.5, 0.7)])
    d0 = a0 + direction * sep
    speed = rng.choice([0.0, 0.01, 0.03, 0.08, -0.03]) * direction      # por segundo
    lean_a = rng.uniform(-0.12, 0.12)
    reach = rng.choice([0.0, 0.05, 0.2])
    h_a, h_d = rng.uniform(0.28, 0.4), rng.uniform(0.28, 0.4)
    def_amp = rng.choice([0.0, 0.02, 0.06])
    def_rate = rng.choice([2.0, 8.0])
    sw = rng.choice([0.03, 0.06, 0.1])
    hole = 0.0 if complete else rng.choice([0.0, 0.1, 0.4])
    att, dfn = [], []
    for f in range(int(duration * fps)):
        t = f / fps
        k = max(0.0, 1.0 - abs(t - impact_t) / 0.2)
        a = body(a0 + speed * t, h=h_a, sw=sw, lean=lean_a,
                 wrist=(direction * (0.08 + reach * k), -0.12 - 0.1 * k))
        d = body(d0, h=h_d, sw=sw, wrist=(-direction * 0.08, -0.12 - def_amp * math.sin(def_rate * t)))
        if not complete and rng.random() < hole / 3:
            a = None
        if not complete and rng.random() < hole / 3:
            d = None
        att.append(drop(rng, a, hole / 4) if not complete else a)
        dfn.append(drop(rng, d, hole / 4) if not complete else d)
    return att, dfn, int(round(impact_t * fps))


STRIKES = ["MEN", "KOTE", "DO", "TSUKI", "メ MEN", "コ KOTE", "ド DO", "ツ TSUKI", "XYZ"]


# --- Oráculo ----------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def legacy_mm():
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        import src.analytics.camera_invariance as lcam  # type: ignore[import-not-found]
        import src.analytics.multimodal_yuko_datotsu as lyk  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"legado indisponível: {exc}")
    return lyk, lcam


def random_pose(rng):
    if rng.random() < 0.08:
        return rng.choice([None, {}])
    lm = body(rng.uniform(0.05, 0.95), cy=rng.uniform(0.4, 0.8), h=rng.uniform(0.15, 0.45),
              sw=rng.uniform(0.0, 0.15), lean=rng.uniform(-0.2, 0.2),
              wrist=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.2)), z=rng.random() < 0.8)
    if rng.random() < 0.2:
        for k in lm:
            lm[k]["z"] = rng.uniform(-0.3, 0.3)
    return drop(rng, lm, rng.choice([0.0, 0.0, 0.2, 0.6]))


# --- Diferencial: cópias do legado ------------------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(4))
def test_collision_matches_legacy(legacy_mm, seed):
    lyk, _ = legacy_mm
    rng = random.Random(seed)
    for _ in range(3000):
        st = rng.choice(STRIKES)
        atk, dfn = random_pose(rng), random_pose(rng)
        shinai = rng.choice([None, {}, {"tip_norm": (rng.random(), rng.random())}, {"tip_norm": None}])
        args = (st, copy.deepcopy(atk), copy.deepcopy(dfn), copy.deepcopy(shinai))
        assert yuko.TargetImpactEvaluator.evaluate_target_collision(*args) == \
            lyk.TargetImpactEvaluator.evaluate_target_collision(*copy.deepcopy(args))


@pytest.mark.legacy
def test_hasuji_matches_legacy(legacy_mm):
    lyk, _ = legacy_mm
    rng = random.Random(7)
    angles = [None, float("nan"), 0.0, 90.0, 180.0, -45.0, 25.0, 35.0, 120.0]
    for _ in range(5000):
        st = rng.choice(STRIKES)
        blade = rng.choice(angles + [rng.uniform(-200, 200)])
        shinai = rng.choice([None, {}, {"angle_deg": None}, {"angle_deg": rng.uniform(-180, 180)}])
        assert yuko.HasujiEvaluator.evaluate_hasuji(st, blade, shinai) == \
            lyk.HasujiEvaluator.evaluate_hasuji(st, blade, shinai)


def random_history(rng, n):
    return [random_pose(rng) for _ in range(n)]


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(3))
def test_seme_counter_engine_match_legacy(legacy_mm, seed):
    lyk, _ = legacy_mm
    rng = random.Random(100 + seed)
    for i in range(300):
        if i % 2:
            att, dfn, impact = scene(rng)
        else:
            n = rng.randint(0, 40)
            att, dfn = random_history(rng, n), random_history(rng, rng.randint(0, 40))
            impact = rng.randint(0, 45)
        dfn = rng.choice([dfn, dfn, None, []])
        if not att and rng.random() < 0.5:
            att = []
        assert yuko.SemeDetector.evaluate_seme(att, dfn, impact) == lyk.SemeDetector.evaluate_seme(att, dfn, impact)
        assert yuko.CounterattackDetector.detect_counterattack(att, dfn, impact) == \
            lyk.CounterattackDetector.detect_counterattack(att, dfn, impact)
        if att and impact < len(att) + 3:
            st = rng.choice(STRIKES)
            shinai = rng.choice([None, {"tip_norm": (0.5, 0.3), "angle_deg": 30.0}])
            new = yuko.MultimodalYukoDatotsuEngine().evaluate_complete_strike(st, att, dfn, impact, shinai)
            old = lyk.MultimodalYukoDatotsuEngine().evaluate_complete_strike(st, att, dfn, impact, shinai)
            assert old.pop("audio")["audio_present"] is False
            assert new == old


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(3))
def test_camera_matches_legacy(legacy_mm, seed):
    _, lcam = legacy_mm
    rng = random.Random(200 + seed)
    new_engine, old_engine = cam.CameraInvarianceEngine(), lcam.CameraInvarianceEngine()
    for _ in range(3000):
        a, d = random_pose(rng), random_pose(rng)
        assert new_engine.process_frame_spatial_invariance(a, d) == old_engine.process_frame_spatial_invariance(a, d)
        angle = rng.uniform(-20, 110)
        assert cam.CameraQualityDiagnostic.diagnose_camera_angle(angle) == \
            lcam.CameraQualityDiagnostic.diagnose_camera_angle(angle)
    for angle in (0, 29.9, 30, 35, 40, 50, 60, 60.1, 80, 80.1, 90):
        assert cam.CameraQualityDiagnostic.diagnose_camera_angle(angle) == \
            lcam.CameraQualityDiagnostic.diagnose_camera_angle(angle)
    assert cam.MonocularDepthEstimator.reconstruct_3d_landmarks({}) == {}
    assert cam.MonocularDepthEstimator.reconstruct_3d_landmarks({"SHINAI": "x", "NOSE": {"x": 0.1}}) == \
        lcam.MonocularDepthEstimator.reconstruct_3d_landmarks({"SHINAI": "x", "NOSE": {"x": 0.1}}) == {}


# --- Achados confirmados no legado ------------------------------------------------------------

@pytest.mark.legacy
def test_m1_legacy_hasuji_is_never_measured_and_tracker_angle_does_not_fit(legacy_mm):
    lyk, _ = legacy_mm
    rng = random.Random(3)
    for _ in range(30):
        att, dfn, impact = scene(rng, complete=True)
        res = lyk.MultimodalYukoDatotsuEngine().evaluate_complete_strike(rng.choice(STRIKES), att, dfn, impact)
        assert res["hasuji_score"] == 0.75 and res["hasuji"]["is_hasuji_valid"] is True
        assert res["hasuji"]["measured_angle_deg"] == res["hasuji"]["expected_angle_deg"]
    # Shinai quase horizontal no impacto do Men (inclinação na imagem): nota mínima e inválido.
    res = lyk.HasujiEvaluator.evaluate_hasuji("MEN", 10.0)
    assert res["hasuji_score"] == 0.05 and res["is_hasuji_valid"] is False


@pytest.mark.legacy
def test_m2_m4_legacy_collision_without_people(legacy_mm):
    lyk, _ = legacy_mm
    res = lyk.TargetImpactEvaluator.evaluate_target_collision("MEN", None, body(0.6))
    assert res["is_ku_totsu"] is True and res["collision_score"] == 0.0
    # Sem oponente: a nota depende só da altura do pulso na imagem.
    a = body(0.3, wrist=(0.1, -0.12))
    shifted = body(0.3, cy=0.75, wrist=(0.1, -0.12))
    s1 = lyk.TargetImpactEvaluator.evaluate_target_collision("MEN", a, None)["collision_score"]
    s2 = lyk.TargetImpactEvaluator.evaluate_target_collision("MEN", shifted, None)["collision_score"]
    assert s1 != s2


@pytest.mark.legacy
def test_m3_fixed_052_limit_overrides_profile_threshold(legacy_mm):
    lyk, _ = legacy_mm
    a, d = body(0.2), body(0.73)   # quadris direitos a 0,53
    col = lyk.TargetImpactEvaluator.evaluate_target_collision("MEN", a, d)
    assert col["is_ku_totsu"] is True
    pin = kr.resolve_measured_inputs(col, maai_3d=0.53, profile={"ku_totsu_maai_3d": 0.60})
    assert pin.ku_totsu_threshold == 0.60 and pin.is_ku_totsu is True   # o perfil não tem efeito
    new = mm.measure_collision("MEN", a, d)
    assert new.is_ku_totsu is True and new.maai_2d == 0.53 and new.ku_totsu_limit == 0.52


@pytest.mark.legacy
def test_m7_legacy_seme_side_switch_creates_advance(legacy_mm):
    lyk, _ = legacy_mm
    att = []
    for f in range(30):
        lm = body(0.3, hw=0.04)
        lm.pop("RIGHT_HIP" if f < 12 else "LEFT_HIP")   # parado, só troca o lado observado
        att.append(lm)
    dfn = [body(0.6)] * 30
    res = lyk.SemeDetector.evaluate_seme(att, dfn, 28)
    assert res["status"] == "SEME_FORTE" and res["displacement_delta_x"] == pytest.approx(0.08)
    assert mm.measure_seme(att, dfn, 28, T30).reason == "quadris_insuficientes"
    # Sem oponente, o legado supõe que ele está à direita (0,65).
    assert lyk.SemeDetector.evaluate_seme([body(0.3 + 0.002 * f) for f in range(30)], None, 28)["status"] == "SEME_FORTE"


@pytest.mark.legacy
def test_m8_legacy_counter_lowering_hands_counts_as_rising(legacy_mm):
    lyk, _ = legacy_mm
    dfn = [body(0.6, wrist=(-0.08, -0.12 + 0.012 * f)) for f in range(30)]   # mãos descendo
    res = lyk.CounterattackDetector.detect_counterattack([body(0.3)] * 30, dfn, 25)
    assert res["is_counterattack"] is True
    new = mm.measure_counterattack(dfn, 25, T30)
    assert new.is_counterattack is True                                     # regra mantida
    assert lyk.CounterattackDetector.detect_counterattack([], None, 25)["counterattack_type"] == "DIRECT_ATTACK"
    assert mm.measure_counterattack(None, 25, T30).is_counterattack is None


@pytest.mark.legacy
def test_c1_c2_legacy_maai_3d_is_2d_and_defaults(legacy_mm):
    _, lcam = legacy_mm
    a, d = body(0.3), body(0.62, cy=0.7)
    res = lcam.CameraInvarianceEngine().process_frame_spatial_invariance(a, d)
    expected = math.hypot(round(d["RIGHT_HIP"]["x"], 4) - round(a["RIGHT_HIP"]["x"], 4),
                          round(d["RIGHT_HIP"]["y"], 4) - round(a["RIGHT_HIP"]["y"], 4))
    assert res["maai_3d"] == round(expected, 4) == mm.measure_maai_3d(a, d).value
    assert lcam.CameraInvarianceEngine().process_frame_spatial_invariance(a, None)["maai_3d"] == 0.40
    assert lcam.CombatVectorEstimator.estimate_camera_angle(None, None)["estimated_angle_deg"] == 65.0
    assert mm.measure_maai_3d(a, None).value is None
    assert mm.measure_camera_angle(None, None).angle_deg is None


# --- Equivalência: poses completas a 30 fps ---------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(4))
def test_measured_equals_legacy_with_complete_poses(legacy_mm, seed):
    lyk, lcam = legacy_mm
    rng = random.Random(300 + seed)
    compared = {"seme": 0, "counter": 0, "ku": 0, "tsuba": 0}
    for _ in range(150):
        att, dfn, impact = scene(rng, complete=True)
        st = rng.choice(STRIKES[:8])
        old = lyk.MultimodalYukoDatotsuEngine().evaluate_complete_strike(st, att, dfn, impact)
        spatial = lcam.CameraInvarianceEngine().process_frame_spatial_invariance(att[impact], dfn[impact])
        new = mm.evaluate_multimodal(st, att, dfn, impact, LEGACY_FPS)

        col = old["target_collision"]
        assert new.collision.score == col["collision_score"]
        assert new.collision.is_ku_totsu == col["is_ku_totsu"]
        assert new.collision.maai_2d == col["maai_distance"]
        compared["ku"] += col["is_ku_totsu"]
        if "tip_position" in col:
            assert (round(new.collision.tip[0], 3), round(new.collision.tip[1], 3)) == col["tip_position"]
            assert new.collision.kensen_source == "projetado" and new.collision.approximation

        seme = old["seme"]
        if new.seme.measured:
            compared["seme"] += 1
            assert new.seme.status == seme["status"] and new.seme.score == seme["seme_score"]
            assert round(new.seme.displacement, 4) == pytest.approx(seme["displacement_delta_x"], abs=1e-4)
        else:
            assert new.seme.reason == "sem_coluna_observada"  # pragma: no cover - poses completas

        counter = old["counterattack"]
        assert new.counterattack.is_counterattack == counter["is_counterattack"]
        if counter["is_counterattack"]:
            compared["counter"] += 1
            assert new.counterattack.waza_type == counter["counterattack_type"]

        assert new.action.suppress == old["action_spotting"].get("suppress_false_trigger", False)
        compared["tsuba"] += old["action_spotting"]["predicted_class"] == "TSUBAZERIAI"

        assert new.camera_angle.angle_deg == spatial["angle_info"]["estimated_angle_deg"]
        assert new.camera_angle.category == spatial["angle_info"]["camera_category"]
        assert new.maai_3d.value == spatial["maai_3d"]
        assert new.framing["feedback"] == spatial["quality_diagnostic"]["diagnostic_feedback"]

        posture = mm.measure_posture_with_camera(att[impact], new.camera_angle)
        assert posture.value == motion.evaluate_posture(att[impact], spatial["angle_info"]["estimated_angle_deg"])
        assert posture.detail["compensated"] is True
    assert all(v > 0 for v in compared.values()), compared


# --- Colisão (M2–M5) --------------------------------------------------------------------------

def test_collision_unmeasured_reasons():
    a, d = body(0.3), body(0.6)
    assert mm.measure_collision(None, a, d).reason == "tipo_indeterminado"
    assert mm.measure_collision("XYZ", a, d).reason == "tipo_indeterminado"
    assert mm.measure_collision("MEN", None, d).reason == "sem_pose_atacante"
    assert mm.measure_collision("MEN", a, {}).reason == "sem_oponente"
    no_hip = {k: v for k, v in a.items() if "HIP" not in k}
    assert mm.measure_collision("MEN", no_hip, d).reason == "sem_quadril_observado"
    assert mm.measure_collision("MEN", a, {k: v for k, v in d.items() if "HIP" not in k}).reason == "sem_quadril_observado"
    no_arm = {k: v for k, v in a.items() if "ELBOW" not in k}
    res = mm.measure_collision("MEN", no_arm, d)
    assert res.reason == "sem_antebraco_observado" and res.maai_2d == 0.3 and res.is_ku_totsu is None
    flat = copy.deepcopy(a)
    flat["RIGHT_ELBOW"] = dict(flat["RIGHT_WRIST"])
    assert mm.measure_collision("MEN", flat, d).reason == "antebraco_degenerado"
    assert mm.measure_collision("MEN", a, {k: v for k, v in d.items() if k != "NOSE"}).reason == "sem_nariz_oponente"
    assert mm.measure_collision("TSUKI", a, {k: v for k, v in d.items() if k != "NOSE"}).reason == "sem_nariz_oponente"
    assert mm.measure_collision("KOTE", a, {k: v for k, v in d.items() if "WRIST" not in k}).reason == "sem_pulso_oponente"
    assert not mm.measure_collision("MEN", None, d).measured


def test_collision_uses_same_side_forearm_and_tracker_tip():
    a, d = body(0.3), body(0.5)
    left_only = {k: v for k, v in a.items() if k not in ("RIGHT_WRIST", "RIGHT_ELBOW")}
    res = mm.measure_collision("MEN", left_only, d)
    w, e = a["LEFT_WRIST"], a["LEFT_ELBOW"]
    n = math.hypot(w["x"] - e["x"], w["y"] - e["y"])
    assert res.tip == pytest.approx((w["x"] + (w["x"] - e["x"]) / n * 0.28, w["y"] + (w["y"] - e["y"]) / n * 0.28))
    # Pulso direito com cotovelo esquerdo não é combinado (o legado usaria o ombro esquerdo).
    mixed = {k: v for k, v in a.items() if k not in ("RIGHT_ELBOW", "LEFT_WRIST")}
    assert mm.measure_collision("MEN", mixed, d).reason == "sem_antebraco_observado"
    nose = d["NOSE"]
    hit = mm.measure_collision("MEN", {k: v for k, v in a.items() if "ELBOW" not in k}, d,
                               kensen=(nose["x"], nose["y"] - 0.05))
    assert hit.kensen_source == "shinai" and not hit.approximation and hit.score == 1.0
    assert hit.target_center == (nose["x"], nose["y"])


def test_collision_do_uses_one_hip_for_both_axes():
    a = body(0.3)
    d = {k: v for k, v in body(0.5).items() if k != "RIGHT_HIP"}
    hip = d["LEFT_HIP"]
    res = mm.measure_collision("DO", a, d, kensen=(hip["x"], hip["y"]))
    assert res.score == 1.0 and res.target_center == (hip["x"], hip["y"])
    assert mm.measure_collision("DO", a, d, kensen=(hip["x"] + 0.22, hip["y"])).score == 0.0


@pytest.mark.parametrize("st,offset,expected", [
    ("MEN", (0.0, -0.05), 1.0), ("MEN", (0.21, -0.05), 0.0), ("MEN", (0.105, -0.05), 0.5),
    ("TSUKI", (0.0, 0.06), 1.0), ("TSUKI", (0.06, 0.06), 0.5), ("TSUKI", (0.12, 0.06), 0.0),
])
def test_collision_bands(st, offset, expected):
    a, d = body(0.3), body(0.5)
    nose = d["NOSE"]
    res = mm.measure_collision(st, a, d, kensen=(nose["x"] + offset[0], nose["y"] + offset[1]))
    assert res.score == pytest.approx(expected, abs=1e-3)


def test_collision_kote_band_and_ku_totsu_limit():
    a, d = body(0.3), body(0.5)
    w = d["RIGHT_WRIST"]
    assert mm.measure_collision("KOTE", a, d, kensen=(w["x"] + 0.09, w["y"])).score == 0.5
    near = mm.measure_collision("MEN", body(0.2), body(0.72), kensen=(0.5, 0.3))
    assert near.is_ku_totsu is False and near.maai_2d == 0.52
    far = mm.measure_collision("MEN", body(0.2), body(0.7201), kensen=(0.5, 0.3))
    assert far.is_ku_totsu is True and far.score == 0.15 and far.kensen_source is None


def test_maai_rounding_matches_legacy_for_tsubazeriai():
    # 0,1596 bruto vira 0,160: não é Tsubazeriai, como no legado.
    res = mm.measure_collision("MEN", body(0.3), body(0.4596), kensen=(0.4, 0.3))
    assert res.maai_2d == 0.16


# --- Hasuji (M1) ------------------------------------------------------------------------------

def test_hasuji_is_not_measured_and_verdict_does_not_require_it():
    h = mm.measure_hasuji()
    assert h.value is None and h.reason == "sem_medida_do_fio"
    assert set(mm.HASUJI_TABLE) == {"MEN", "DO", "TSUKI", "KOTE"}
    res = kr.evaluate_measured_strike({}, 0.9, 0.9, 0.9, 0.9, h.value)
    assert res["status"] == kr.VALIDO and res["unmeasured"] == ["hasuji"]


# --- Seme (M7) --------------------------------------------------------------------------------

def walk(n, x0, step, **kw):
    return [body(x0 + step * f, **kw) for f in range(n)]


@pytest.mark.parametrize("step,lean,status", [
    (0.002, 0.0, "SEME_FORTE"), (0.002, 0.12, "SEME_MODERADO"), (-0.002, 0.0, "SEM_SEME_RECUO"),
    (0.0, 0.0, "SEME_ESTATICO"),
])
def test_seme_status(step, lean, status):
    att = walk(40, 0.3, step, lean=lean)
    res = mm.measure_seme(att, [body(0.7)] * 40, 30, T30)
    assert res.status == status and res.approximation and res.is_present == (res.score >= 0.6)
    # Oponente à esquerda inverte o sentido.
    mirrored = mm.measure_seme(walk(40, 0.6, -step, lean=lean), [body(0.2)] * 40, 30, T30)
    assert mirrored.status == status


def test_seme_unmeasured_reasons():
    att, dfn = walk(40, 0.3, 0.002), [body(0.7)] * 40
    assert mm.measure_seme(att, dfn, 4, T30).reason == "historico_curto"
    assert mm.measure_seme([], dfn, 30, T30).reason == "historico_curto"
    assert mm.measure_seme(att, None, 30, T30).reason == "sem_quadris_oponente"
    assert mm.measure_seme(att, dfn[:10], 30, T30).reason == "sem_quadris_oponente"
    one_hip = [{k: v for k, v in lm.items() if k != "LEFT_HIP"} for lm in att]
    assert mm.measure_seme(one_hip, dfn, 30, T30).reason == "quadris_insuficientes"
    no_spine = [{k: v for k, v in lm.items() if "SHOULDER" not in k} for lm in att]
    res = mm.measure_seme(no_spine, dfn, 30, T30)
    assert res.reason == "sem_coluna_observada" and res.displacement > 0 and not res.measured
    assert res.is_present is None
    # Sem coluna, recuo e guarda parada continuam medidos (a inclinação não decide).
    back = [{k: v for k, v in lm.items() if "SHOULDER" not in k} for lm in walk(40, 0.3, -0.002)]
    assert mm.measure_seme(back, dfn, 30, T30).status == "SEM_SEME_RECUO"
    left_spine = [{k: v for k, v in lm.items() if k != "RIGHT_SHOULDER"} for lm in att]
    assert mm.measure_seme(left_spine, dfn, 30, T30).status == "SEME_FORTE"


def test_seme_threshold_band():
    dfn = [body(0.7)] * 40
    # 23 amostras (frames 5..27 com impacto 30, janela de 25 e folga de 2): deslocamento = 22 * passo.
    assert mm.measure_seme(walk(40, 0.3, 0.0151 / 22), dfn, 30, T30).status == "SEME_FORTE"
    assert mm.measure_seme(walk(40, 0.3, 0.0149 / 22), dfn, 30, T30).status == "SEME_ESTATICO"


@pytest.mark.legacy
def test_seme_uses_real_fps(legacy_mm):
    lyk, _ = legacy_mm
    fps = 2 * LEGACY_FPS
    # Mesmo avanço no tempo (0,0225 em ~0,8 s); a 60 fps o legado vê só metade da janela.
    att = [body(0.3 + 0.0009 * f / 2) for f in range(80)]
    dfn = [body(0.7)] * 80
    assert mm.measure_seme(att, dfn, 60, Timing.for_fps(fps)).status == "SEME_FORTE"
    assert lyk.SemeDetector.evaluate_seme(att, dfn, 60)["status"] == "SEME_ESTATICO"


# --- Contra-ataque (M8) -----------------------------------------------------------------------

def defender_raise(n, rate, start=0):
    return [body(0.6, wrist=(-0.08, -0.12 - rate * max(0, f - start))) for f in range(n)]


def test_counter_debana_and_kaeshi():
    accelerating = [body(0.6, wrist=(-0.08, -0.12 - 0.003 * max(0, f - 19) ** 2)) for f in range(30)]
    debana = mm.measure_counterattack(accelerating, 25, T30)
    assert debana.is_counterattack and debana.waza_type == "DEBANA_WAZA"
    fast_then_still = [body(0.6, wrist=(-0.08, -0.12 - 0.02 * min(f, 15))) for f in range(30)]
    kaeshi = mm.measure_counterattack(fast_then_still, 25, T30)
    assert kaeshi.is_counterattack and kaeshi.waza_type == "KAESHI_OU_NUKI_WAZA"
    direct = mm.measure_counterattack([body(0.6)] * 30, 25, T30)
    assert direct.is_counterattack is False and direct.waza_type == "DIRECT_ATTACK"
    assert direct.opponent_max_velocity == 0.0


def test_counter_bands():
    # Velocidade logo acima/abaixo de 0,010 por frame, subida total > 0,05.
    assert mm.measure_counterattack(defender_raise(30, 0.0101), 25, T30).is_counterattack is True
    assert mm.measure_counterattack(defender_raise(30, 0.0099), 25, T30).is_counterattack is False
    # Subida de exatamente 0,05 não basta.
    slow = [body(0.6, wrist=(-0.08, -0.12 - (0.05 if f == 24 else 0.0))) for f in range(30)]
    assert mm.measure_counterattack(slow, 25, T30).is_counterattack is False


def test_counter_unmeasured_reasons():
    dfn = defender_raise(30, 0.012)
    assert mm.measure_counterattack([], 25, T30).reason == "sem_oponente"
    assert mm.measure_counterattack(dfn, 5, T30).reason == "historico_curto"
    no_right = [{k: v for k, v in lm.items() if k != "RIGHT_WRIST"} for lm in dfn]
    assert mm.measure_counterattack(no_right, 25, T30).reason == "pulso_oponente_insuficiente"
    gaps = [lm if f % 2 else None for f, lm in enumerate(dfn)]
    assert mm.measure_counterattack(gaps, 25, T30).reason == "pulso_oponente_insuficiente"
    assert mm.measure_counterattack(dfn[:12], 25, T30).reason == "pulso_oponente_insuficiente"


@pytest.mark.legacy
def test_counter_uses_real_fps(legacy_mm):
    lyk, _ = legacy_mm
    fps = 2 * LEGACY_FPS
    dfn = defender_raise(60, 0.012 / 2)        # mesma velocidade no tempo, metade por frame
    assert mm.measure_counterattack(dfn, 50, Timing.for_fps(fps)).is_counterattack is True
    assert lyk.CounterattackDetector.detect_counterattack([body(0.3)] * 60, dfn, 50)["is_counterattack"] is False


# --- Action Spotting com Maai (M9) ------------------------------------------------------------

def test_action_tsubazeriai_and_guards():
    still = [body(0.45, wrist=(0.05, -0.12 - 0.015 * (f == 20))) for f in range(40)]
    tsuba = mm.check_action_with_maai(still, 20, T30, 0.10)
    assert tsuba.rule == "TSUBAZERIAI" and tsuba.suppress
    assert mm.check_action_with_maai(still, 20, T30, None).rule == "ATTACK"
    assert mm.check_action_with_maai(still, 20, T30, 0.16).rule == "ATTACK"
    fast = [body(0.45, wrist=(0.05, -0.12 - 0.025 * (f == 20))) for f in range(40)]
    assert mm.check_action_with_maai(fast, 20, T30, 0.10).rule == "ATTACK"
    assert mm.check_action_with_maai(still[:3], 1, T30, 0.10).rule == "INSUFFICIENT_FRAMES"
    blind = [{k: v for k, v in lm.items() if "WRIST" not in k} for lm in still]
    res = mm.check_action_with_maai(blind, 20, T30, 0.10)
    assert res.rule == "SEM_PULSO_OBSERVADO" and not res.suppress
    assert mm.check_action_with_maai([None] * 40, 20, T30, None).rule == "SEM_PULSO_OBSERVADO"


# --- Câmera (C1–C4) ---------------------------------------------------------------------------

def test_camera_angle_pair_and_solo():
    lateral = mm.measure_camera_angle(body(0.3), body(0.7))
    assert lateral.category == "LATERAL" and lateral.method == "par" and lateral.approximation
    frontal = mm.measure_camera_angle(body(0.5, h=0.4), body(0.52, h=0.25))
    assert frontal.category == "FRONTAL"
    same_spot = mm.measure_camera_angle(body(0.5), body(0.5))
    assert same_spot.angle_deg == 0.0
    for sw, deg, cat in ((0.09, 15.0, "FRONTAL"), (0.04, 80.0, "LATERAL"), (0.06, 45.0, "OBLIQUO")):
        solo = mm.measure_camera_angle(body(0.5, sw=sw), None)
        assert (solo.angle_deg, solo.category, solo.method) == (deg, cat, "solo")
        assert mm.measure_camera_angle(None, body(0.5, sw=sw)).angle_deg == deg


def test_camera_angle_bands():
    assert mm._category(29.99) == "FRONTAL" and mm._category(30.0) == "OBLIQUO"
    assert mm._category(60.0) == "OBLIQUO" and mm._category(60.01) == "LATERAL"
    assert mm.measure_camera_angle(body(0.5, sw=0.085), None).angle_deg == 45.0   # largura 0,17
    assert mm.measure_camera_angle(body(0.5, sw=0.0451), None).angle_deg == 45.0  # largura 0,0902


def test_camera_angle_unmeasured():
    a = body(0.3)
    assert mm.measure_camera_angle(None, {}).reason == "sem_pose"
    assert mm.measure_camera_angle({k: v for k, v in a.items() if k != "LEFT_HIP"}, body(0.7)).reason == \
        "sem_ombros_e_quadris_observados"
    assert mm.measure_camera_angle(a, {k: v for k, v in a.items() if k != "LEFT_SHOULDER"}).reason == \
        "sem_ombros_e_quadris_observados"
    flat = body(0.7)
    for k in ("RIGHT_SHOULDER", "LEFT_SHOULDER"):
        flat[k] = {"x": flat[k]["x"], "y": 0.6005}
    assert mm.measure_camera_angle(a, flat).reason == "tronco_degenerado"
    assert mm.measure_camera_angle({k: v for k, v in a.items() if k != "LEFT_SHOULDER"}, None).reason == \
        "sem_ombros_observados"


def test_maai_3d_and_framing_and_posture():
    a, d = body(0.3), body(0.7)
    assert mm.measure_maai_3d(a, d).detail == {"unidade": "fracao_da_imagem_2d"}
    assert mm.measure_maai_3d(None, d).reason == "sem_pose_atacante"
    assert mm.measure_maai_3d(a, {}).reason == "sem_oponente"
    assert mm.measure_maai_3d({"NOSE": a["NOSE"]}, d).reason == "sem_quadril_observado"
    left = {"LEFT_HIP": a["LEFT_HIP"]}
    assert mm.measure_maai_3d(left, d).value == round(math.hypot(
        round(d["RIGHT_HIP"]["x"], 4) - round(a["LEFT_HIP"]["x"], 4),
        round(d["RIGHT_HIP"]["y"], 4) - round(a["LEFT_HIP"]["y"], 4)), 4)

    none = mm.measure_camera_angle(None, None)
    assert mm.camera_framing(none) == {"category": None, "feedback": [], "reason": "sem_pose"}
    framing = mm.camera_framing(mm.measure_camera_angle(body(0.5, sw=0.09), None))
    assert framing["category"] == "FRONTAL" and framing["feedback"] and "%" not in " ".join(framing["feedback"])

    p = mm.measure_posture_with_camera(a, none)
    assert p.detail == {"camera_angle_deg": None, "compensated": False}
    assert p.value == motion.evaluate_posture(a, None)
    assert mm.measure_posture_with_camera(None, none).reason == "sem_pose"


# --- Avaliação completa -----------------------------------------------------------------------

def test_evaluate_multimodal_feeds_kendo_rules():
    rng = random.Random(5)
    att, dfn, impact = scene(rng, complete=True)
    res = mm.evaluate_multimodal("MEN", att, dfn, impact, LEGACY_FPS)
    pin = kr.resolve_measured_inputs(res.pillar_inputs(), maai_3d=res.maai_3d.value)
    assert pin.hasuji_score is None and pin.maai_3d == res.maai_3d.value
    assert res.pillar_inputs()["is_ku_totsu"] == bool(res.collision.is_ku_totsu)

    empty = mm.evaluate_multimodal("MEN", att, None, impact, LEGACY_FPS)
    assert empty.collision.reason == "sem_oponente" and empty.pillar_inputs()["is_ku_totsu"] is False
    assert empty.counterattack.reason == "sem_oponente" and empty.camera_angle.method == "solo"

    beyond = mm.evaluate_multimodal(None, att, dfn, len(att) + 5, LEGACY_FPS)
    assert beyond.collision.reason == "tipo_indeterminado" and beyond.strike_type is None
    with pytest.raises(ValueError):
        mm.evaluate_multimodal("MEN", att, dfn, -1, LEGACY_FPS)
    with pytest.raises(ValueError):
        mm.evaluate_multimodal("MEN", att, dfn, 3, 0.0)


def test_normalize_strike_type():
    assert mm.normalize_strike_type("メ MEN") == "MEN"
    assert mm.normalize_strike_type(" kote ") == "KOTE"
    assert mm.normalize_strike_type(None) is None and mm.normalize_strike_type("") is None


# --- Faixas exatas (testes de mutação) --------------------------------------------------------

def test_seme_minimum_impact_and_samples():
    att, dfn = walk(40, 0.3, 0.002), [body(0.7)] * 40
    res = mm.measure_seme(att, dfn, 5, T30)          # janela 0..2: exatamente 3 amostras
    assert res.measured and res.status == "SEME_ESTATICO"


def wrist_track(ys):
    return [body(0.6, wrist=(-0.08, y)) for y in ys]


def test_counter_window_start_is_exclusive_for_velocity():
    # Salto grande entre os frames 9 e 10 (fora da janela) e subida lenta depois: não é contra-ataque.
    ys = [-0.12 - (0.1 if f >= 10 else 0.0) - 0.005 * max(0, f - 10) for f in range(30)]
    res = mm.measure_counterattack(wrist_track(ys), 25, T30)
    assert res.is_counterattack is False and res.opponent_max_velocity == pytest.approx(0.005)
    # Salto entre 10 e 11 (dentro da janela de 15 frames antes do impacto 25): é.
    ys = [-0.12 - (0.06 if f >= 11 else 0.0) for f in range(30)]
    assert mm.measure_counterattack(wrist_track(ys), 25, T30).is_counterattack is True


def test_counter_minimum_impact_and_elevations():
    track = wrist_track([-0.12 - 0.02 * f for f in range(10)])
    assert mm.measure_counterattack(track, 6, T30).is_counterattack is True
    partial = [{k: v for k, v in lm.items() if k != "RIGHT_WRIST"} if f < 2 else lm for f, lm in enumerate(track)]
    assert mm.measure_counterattack(partial, 6, T30).is_counterattack is True   # 4 elevações


def test_counter_elevation_band_and_debana_tail():
    ys = [-0.12 - (0.0505 if f >= 24 else 0.0) for f in range(30)]
    assert mm.measure_counterattack(wrist_track(ys), 25, T30).is_counterattack is True
    # 14 velocidades (frames 11..24); pico no índice 9 (frame 20) = len - 5: ainda Debana.
    ys = [-0.12 - 0.002 * f - (0.06 if f >= 20 else 0.0) for f in range(30)]
    res = mm.measure_counterattack(wrist_track(ys), 25, T30)
    assert res.waza_type == "DEBANA_WAZA"
    ys = [-0.12 - 0.002 * f - (0.06 if f >= 19 else 0.0) for f in range(30)]
    assert mm.measure_counterattack(wrist_track(ys), 25, T30).waza_type == "KAESHI_OU_NUKI_WAZA"


def test_action_window_edges_and_tsubazeriai_velocity_band():
    jump = [body(0.45, wrist=(0.05, -0.12 - (0.03 if f >= 6 else 0.0))) for f in range(40)]
    assert mm.check_action_with_maai(jump, 20, T30, None).rule == "ATTACK"   # par 5→6 na janela
    later = [body(0.45, wrist=(0.05, -0.12 - (0.03 if f >= 5 else 0.0))) for f in range(40)]
    assert mm.check_action_with_maai(later, 20, T30, None).rule == "IDLE_KAMAE"
    edge = [body(0.45, wrist=(0.05, -0.12 - 0.0205 * (f == 20))) for f in range(40)]
    assert mm.check_action_with_maai(edge, 20, T30, 0.10).rule == "ATTACK"


def test_solo_width_bands():
    assert mm.measure_camera_angle(body(0.5, sw=0.08525), None).angle_deg == 15.0   # 0,1705
    assert mm.measure_camera_angle(body(0.5, sw=0.045025), None).angle_deg == 45.0  # 0,09005


def test_maai_3d_rounds_coordinates_like_legacy():
    a = {"RIGHT_HIP": {"x": 0.30004, "y": 0.6}}
    d = {"RIGHT_HIP": {"x": 0.70006, "y": 0.6}}
    assert mm.measure_maai_3d(a, d).value == 0.4001
    # Caso em que arredondar as coordenadas antes da distância muda o resultado (0,6759 x 0,6760).
    a = {"RIGHT_HIP": {"x": 0.175088, "y": 0.122678}}
    d = {"RIGHT_HIP": {"x": 0.768612, "y": 0.446214}}
    assert mm.measure_maai_3d(a, d).value == 0.6759
