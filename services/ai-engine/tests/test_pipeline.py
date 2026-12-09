"""Pipeline de luta: equivalência com o legado (AC-01) e modo explícito (#25).

O oráculo é a transcrição dos passos 1 a 5 de ``legacy/streamlit/src/pipeline.py`` com as classes
do legado. Os candidatos de pose vêm do adaptador, que reproduz o ``PoseDetector`` do legado
(``test_legacy_adapter``); a inferência YOLO26 é verificada à parte (``test_pose``).
"""

from __future__ import annotations

import copy
import hashlib
import json
import random
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

import senpai_kendo_rules as kr  # noqa: E402
import senpai_schemas as schemas  # noqa: E402

from senpai_ai_engine import motion  # noqa: E402
from senpai_ai_engine.legacy_adapter import frame_to_legacy  # noqa: E402
from senpai_ai_engine.measured import observed_track  # noqa: E402
from senpai_ai_engine.origin import INTERPOLATED, OBSERVED, PERSISTED  # noqa: E402
from senpai_ai_engine.pipeline import (  # noqa: E402
    PipelineError,
    TrackedVideo,
    analyze_histories_legacy,
    analyze_tracks,
    analyze_video,
    evaluate_event_legacy,
    evaluate_strike_measured,
    match_document,
    track_counts,
    track_video,
)
from senpai_ai_engine.pipeline import match as pm  # noqa: E402
from senpai_ai_engine.sonkyo import DEFAULT_SONKYO_LEARNED_PROFILE, ManualInterval  # noqa: E402
from senpai_ai_engine.strikes import StrikeEvent  # noqa: E402
from senpai_ai_engine.strikes.measured import AKA, SHIRO, ActionCheck, DetectedStrike  # noqa: E402
from senpai_ai_engine.tracking import CombatantTracker, TrackedPose  # noqa: E402

from conftest import LEGACY_ROOT  # noqa: E402
from match_scene import H, LEGACY_FPS, MODEL, W, Scene, Strike, build, random_scene  # noqa: E402

pytestmark = pytest.mark.vision

PROFILES_FILE = LEGACY_ROOT / "config" / "calibration_profiles.json"


@pytest.fixture(scope="module")
def profiles():
    """Perfis reais do legado (somente leitura)."""
    with PROFILES_FILE.open(encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def profile(profiles):
    return kr.ProfileVersion("normal", 1, profiles["normal"], "legado v0.4.2.0", "teste", "2026-12-09")


# --- Oráculo: transcrição do legado -----------------------------------------------------------

@pytest.fixture(scope="module")
def legacy_pipe(tmp_path_factory):
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        import src.analytics.biomechanics as lbio  # type: ignore[import-not-found]
        import src.analytics.camera_invariance as lcam  # type: ignore[import-not-found]
        import src.analytics.event_spotter as lspot  # type: ignore[import-not-found]
        import src.analytics.multimodal_yuko_datotsu as lyk  # type: ignore[import-not-found]
        import src.analytics.sonkyo_detector as lson  # type: ignore[import-not-found]
        import src.engine.calibrator as lcal  # type: ignore[import-not-found]
        import src.vision.combatant_tracker as ltrack  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"legado indisponível: {exc}")
    mp = pytest.MonkeyPatch()
    for mod in (lson, lyk, lcam):  # nada vai para o log do legado
        mp.setattr(mod, "log_event", lambda *a, **k: None)
    folder = tmp_path_factory.mktemp("sonkyo_legado")
    counter = iter(range(10**6))

    def sonkyo_detector():
        path = folder / f"perfil_{next(counter)}.json"  # o aprendizado com correções grava aqui
        path.write_text(json.dumps(DEFAULT_SONKYO_LEARNED_PROFILE), encoding="utf-8")
        return lson.SonkyoDetector(learned_profile_path=str(path))

    def calibrator(config):
        engine = lcal.CalibrationEngine.__new__(lcal.CalibrationEngine)  # sem ler nem gravar arquivo
        engine.drift_detector = None
        engine.profiles = {"p": copy.deepcopy(dict(config))}
        engine.set_profile("p")
        return engine

    yield SimpleNamespace(
        CombatantTracker=ltrack.CombatantTracker, EventSpotter=lspot.EventSpotter,
        BiomechanicsAnalyzer=lbio.BiomechanicsAnalyzer, MultimodalYukoDatotsuEngine=lyk.MultimodalYukoDatotsuEngine,
        CameraInvarianceEngine=lcam.CameraInvarianceEngine, sonkyo_detector=sonkyo_detector, calibrator=calibrator,
    )
    mp.undo()


def legacy_track(L, frames, images):
    """Transcrição de pipeline.py:320-358 (passos 1 e 2)."""
    combatant_tracker = L.CombatantTracker()
    aka_history, shiro_history = [], []
    for pf, frame_in_batch in zip(frames, images):
        candidates = [c.landmarks for c in frame_to_legacy(pf)]
        aka_lm, shiro_lm, discarded = combatant_tracker.associate_and_filter(
            candidates, frame=frame_in_batch, return_persisted=True
        )
        aka_history.append(aka_lm)
        shiro_history.append(shiro_lm)
    return combatant_tracker, aka_history, shiro_history


def legacy_event(L, ev, aka_history, shiro_history, primary_history, fps, calibrator):
    """Transcrição de pipeline.py:578-680 (um golpe do passo 5), sem estilo individual e sem relatório."""
    biomechanics, multimodal_engine, camera_invariance = (
        L.BiomechanicsAnalyzer(), L.MultimodalYukoDatotsuEngine(), L.CameraInvarianceEngine()
    )
    impact_f = ev.impact_frame
    history_used = aka_history if ev.attacker_id == "KENSHI_AKA" else shiro_history
    opponent_history = shiro_history if ev.attacker_id == "KENSHI_AKA" else aka_history
    landmarks_at_impact = history_used[impact_f] if impact_f < len(history_used) else None
    opponent_lm = opponent_history[impact_f] if impact_f < len(opponent_history) else None

    if not landmarks_at_impact:
        landmarks_at_impact = primary_history[impact_f] if impact_f < len(primary_history) else None

    spatial_invariance = camera_invariance.process_frame_spatial_invariance(
        aka_landmarks=landmarks_at_impact,
        shiro_landmarks=opponent_lm
    )
    camera_angle_deg = spatial_invariance.get("angle_info", {}).get("estimated_angle_deg", 65.0)
    maai_3d = spatial_invariance.get("maai_3d")
    quality_diag = spatial_invariance.get("quality_diagnostic", {})

    mm_eval = multimodal_engine.evaluate_complete_strike(
        strike_type=ev.type,
        attacker_history=history_used,
        defender_history=opponent_history,
        impact_frame=impact_f,
        video_path=None,
        fps=fps
    )

    target_score = mm_eval.get("collision_score", 0.60)
    hasuji_score = mm_eval.get("hasuji_score", 0.75)
    seme_score = mm_eval.get("seme_score", 0.70)
    is_ku_totsu = mm_eval.get("is_ku_totsu", False)
    counter_data = mm_eval.get("counterattack", {})
    action_spot_data = mm_eval.get("action_spotting", {})

    if maai_3d is not None and maai_3d > 0.55:
        is_ku_totsu = True

    is_contact_range = not is_ku_totsu
    kenshi_dist = maai_3d if maai_3d is not None else (mm_eval.get("target_collision", {}).get("maai_distance") or 0.0)

    fumikomi_score, offset_ms = biomechanics.evaluate_fumikomi_sync(history_used, impact_f)
    posture_score = biomechanics.evaluate_posture(landmarks_at_impact, camera_angle_deg=camera_angle_deg)
    zanshin_score = biomechanics.evaluate_zanshin(history_used, impact_f, ev.end_frame)

    evaluation = calibrator.evaluate_strike(
        target_score,
        fumikomi_score,
        posture_score,
        zanshin_score,
        strike_type=ev.type,
        hasuji_score=hasuji_score,
        seme_score=seme_score,
        is_ku_totsu=is_ku_totsu
    )

    if action_spot_data.get("suppress_false_trigger", False):
        evaluation["is_valid"] = False
        evaluation["notes"] = f"Ação suprimida por Action Spotting ({action_spot_data.get('predicted_class')})."

    if not is_contact_range:
        evaluation["is_valid_ippon"] = False
        evaluation["is_valid"] = False
        evaluation["contact_valid"] = False
        evaluation["notes"] = "Fora do Maai (Sem contato com oponente / Ku-totsu)"
    else:
        evaluation["contact_valid"] = True

    ev_dict = ev.to_dict()
    ev_dict["contact_detected"] = is_contact_range
    ev_dict["maai_distance"] = round(kenshi_dist, 3) if kenshi_dist > 0 else None
    ev_dict["hasuji_score"] = round(hasuji_score * 100, 1)
    ev_dict["seme_score"] = round(seme_score * 100, 1)
    ev_dict["action_spotting_class"] = action_spot_data.get("predicted_class")
    ev_dict["is_counterattack"] = counter_data.get("is_counterattack", False)
    ev_dict["camera_angle_deg"] = round(camera_angle_deg, 1)
    ev_dict["maai_3d"] = round(maai_3d, 3) if maai_3d is not None else None
    ev_dict["camera_category"] = spatial_invariance.get("angle_info", {}).get("camera_category", "LATERAL")
    ev_dict["camera_quality_score"] = quality_diag.get("overall_quality_score", 85.0)
    ev_dict["technique_source"] = "regra_fixa"
    return {
        "event_info": ev_dict,
        "evaluation": evaluation,
        "multimodal_details": mm_eval,
        "spatial_invariance": spatial_invariance,
        "fumikomi_offset_ms": offset_ms,
    }


def legacy_process(L, frames, images, fps, config, initial_override=None, final_override=None):
    """Transcrição de pipeline.py:486-680 (passos 2 a 5), sem filtro aprendido nem classificador de técnica
    (o legado só os usa com modelo promovido)."""
    combatant_tracker, aka_raw, shiro_raw = legacy_track(L, frames, images)
    raw = (copy.deepcopy(aka_raw), copy.deepcopy(shiro_raw))
    aka_history = combatant_tracker.interpolate_missing_poses(aka_raw, max_gap=10)
    shiro_history = combatant_tracker.interpolate_missing_poses(shiro_raw, max_gap=10)

    primary_history = aka_history if len([p for p in aka_history if p]) >= len([p for p in shiro_history if p]) else shiro_history
    secondary_history = shiro_history if primary_history is aka_history else aka_history

    sonkyo_analysis = L.sonkyo_detector().detect_match_boundaries(
        primary_history,
        fps=fps,
        secondary_pose_history=secondary_history,
        initial_sonkyo_override=initial_override,
        final_sonkyo_override=final_override
    )

    match_start_f = sonkyo_analysis["match_start_frame"]
    match_end_f = sonkyo_analysis["match_end_frame"]

    event_spotter = L.EventSpotter()
    all_raw_strikes = []
    aka_strikes = event_spotter.detect_strikes(
        aka_history, fps=fps, start_bound_frame=match_start_f, end_bound_frame=match_end_f,
        attacker_id="KENSHI_AKA", attacker_name="Kenshi Aka (Vermelho)", filter_out_of_bounds=True
    )
    all_raw_strikes.extend(aka_strikes)
    if len([p for p in shiro_history if p]) >= 15:
        shiro_strikes = event_spotter.detect_strikes(
            shiro_history, fps=fps, start_bound_frame=match_start_f, end_bound_frame=match_end_f,
            attacker_id="KENSHI_SHIRO", attacker_name="Kenshi Shiro (Branco)", filter_out_of_bounds=True
        )
        for s_ev in shiro_strikes:
            if not any(abs(s_ev.impact_frame - a_ev.impact_frame) < 16 for a_ev in all_raw_strikes):
                all_raw_strikes.append(s_ev)
    all_raw_strikes.sort(key=lambda ev: ev.impact_frame)

    calibrator = L.calibrator(config)
    events = [legacy_event(L, ev, aka_history, shiro_history, primary_history, fps, calibrator) for ev in all_raw_strikes]
    return raw, sonkyo_analysis, events


def _without_audio(mm):
    return {k: v for k, v in mm.items() if k != "audio"}


def _assert_same_events(new_events, old_events):
    assert len(new_events) == len(old_events)
    for new, old in zip(new_events, old_events):
        assert new["event_info"] == old["event_info"]
        assert new["evaluation"] == old["evaluation"]
        assert new["multimodal_details"] == _without_audio(old["multimodal_details"])
        assert new["spatial_invariance"] == old["spatial_invariance"]
        assert new["fumikomi_offset_ms"] == old["fumikomi_offset_ms"]


def track(scene):
    tracker = CombatantTracker()
    aka, shiro = [], []
    for pf, img in zip(scene.frames, scene.images):
        cands = frame_to_legacy(pf)
        tf = tracker.track([c.landmarks for c in cands], frame=img, synthesized=[c.synthesized for c in cands])
        aka.append(tf.aka)
        shiro.append(tf.shiro)
    return TrackedVideo("cena", W, H, MODEL, tuple(range(scene.n)), tuple(f.timestamp_ms for f in scene.frames),
                        tuple(aka), tuple(shiro))


def landmarks(timeline):
    return [tp.landmarks if tp else None for tp in timeline]


# --- AC-01: composição idêntica ao legado -----------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(16))
def test_legacy_composition_equals_legacy_pipeline(legacy_pipe, profiles, seed):
    scene = random_scene(seed, complete=seed % 4 == 0)
    config = profiles[["normal", "permissivo", "rigido"][seed % 3]]
    (aka_raw, shiro_raw), sonkyo, events = legacy_process(legacy_pipe, scene.frames, scene.images, LEGACY_FPS, config)
    tracked = track(scene)
    assert landmarks(tracked.aka) == aka_raw and landmarks(tracked.shiro) == shiro_raw
    new = analyze_histories_legacy(landmarks(tracked.aka), landmarks(tracked.shiro), LEGACY_FPS, config)
    assert new["sonkyo_analysis"] == sonkyo
    _assert_same_events(new["events"], events)


@pytest.mark.legacy
def test_legacy_composition_covers_the_flow(legacy_pipe, profiles):
    """As cenas do diferencial exercitam Sonkyō, golpes dos dois lados, Ku-totsu e notas variadas."""
    seen = {"initial": 0, "final": 0, "aka": 0, "shiro": 0, "types": set(), "failed": set(), "notes": 0}
    for seed in range(16):
        scene = random_scene(seed, complete=seed % 4 == 0)
        new = analyze_histories_legacy(*map(landmarks, (track(scene).aka, track(scene).shiro)), LEGACY_FPS,
                                       profiles["normal"])
        seen["initial"] += new["sonkyo_analysis"]["has_initial_sonkyo"]
        seen["final"] += new["sonkyo_analysis"]["has_final_sonkyo"]
        for ev in new["events"]:
            seen["aka" if ev["event_info"]["attacker_id"] == "KENSHI_AKA" else "shiro"] += 1
            seen["types"].add(ev["event_info"]["type"])
            seen["failed"].update(ev["evaluation"]["failed_subcriteria"])
            seen["notes"] += "notes" in ev["evaluation"]
    assert seen["initial"] and seen["final"] and seen["aka"] and seen["shiro"] and seen["notes"]
    assert seen["types"] == {"MEN", "KOTE", "DO", "TSUKI"}
    assert {"ALVO_FORA", "SEM_FUMIKOMI", "POSTURA_INCLINADA", "HASUJI_INCORRETO"} <= seen["failed"]


@pytest.mark.legacy
def test_legacy_composition_with_manual_sonkyo(legacy_pipe, profiles):
    scene = random_scene(7)
    initial, final = {"start_frame": 5, "end_frame": 30}, {"start_frame": scene.n - 40, "end_frame": scene.n - 10}
    (aka_raw, shiro_raw), sonkyo, events = legacy_process(
        legacy_pipe, scene.frames, scene.images, LEGACY_FPS, profiles["normal"], initial, final
    )
    new = analyze_histories_legacy(aka_raw, shiro_raw, LEGACY_FPS, profiles["normal"],
                                   initial_sonkyo_override=initial, final_sonkyo_override=final)
    assert new["sonkyo_analysis"] == sonkyo
    _assert_same_events(new["events"], events)


@pytest.mark.legacy
def test_p1_legacy_uses_primary_fighter_pose_when_attacker_is_missing(legacy_pipe, profiles):
    """P1: sem pose do atacante no impacto, o legado avalia a postura com a pose do lutador principal."""
    scene = random_scene(1, complete=True)
    tracked = track(scene)
    aka, shiro = landmarks(tracked.aka), landmarks(tracked.shiro)
    impact = 120
    shiro[impact] = None   # Shiro "golpeia" sem pose; Aka é o lutador principal
    ev = StrikeEvent("MEN", impact - 10, impact, impact + 25, LEGACY_FPS, "KENSHI_SHIRO", "Kenshi Shiro (Branco)")
    old = legacy_event(legacy_pipe, ev, aka, shiro, aka, LEGACY_FPS, legacy_pipe.calibrator(profiles["normal"]))
    new = evaluate_event_legacy(ev, aka, shiro, aka, LEGACY_FPS, profiles["normal"])
    assert new["event_info"] == old["event_info"] and new["evaluation"] == old["evaluation"]
    posture_of_aka = motion.evaluate_posture(aka[impact], camera_angle_deg=new["event_info"]["camera_angle_deg"])
    assert new["evaluation"]["sub_scores"]["posture"] == round(posture_of_aka * 100, 1)
    # Sem lutador principal no frame, não há pose nenhuma: postura neutra do legado.
    empty = [None] * len(aka)
    none = evaluate_event_legacy(ev, empty, shiro, empty, LEGACY_FPS, profiles["normal"])
    assert none["evaluation"]["sub_scores"]["posture"] == round(motion.evaluate_posture(None) * 100, 1)


@pytest.mark.legacy
def test_p6_versioned_profiles_reject_every_strike_through_hasuji(profiles):
    """P6: com os perfis do legado, o Hasuji fixo (0,75) fica abaixo do sub-limiar (0,76) e é eliminatório."""
    invalid = 0
    for seed in (1, 4, 9):
        tracked = track(random_scene(seed, complete=True))
        for name, config in profiles.items():
            assert config["sub_thresholds"]["hasuji"] > 0.75
            for ev in analyze_histories_legacy(landmarks(tracked.aka), landmarks(tracked.shiro), LEGACY_FPS,
                                               config)["events"]:
                assert ev["evaluation"]["is_valid"] is False
                assert "HASUJI_INCORRETO" in ev["evaluation"]["failed_subcriteria"]
                invalid += 1
    assert invalid > 0


# --- Modo explícito contra a composição do legado ---------------------------------------------

@pytest.mark.parametrize("seed", range(12))
def test_measured_matches_legacy_with_complete_poses(profiles, profile, seed):
    """Com pose completa, os dois Sonkyō e fps = 1000/33,3, limites, golpes e pilares coincidem (salvo S7 e M1)."""
    rng = random.Random(seed)
    n = rng.randint(270, 330)
    strikes, t = [], 75
    while t < n - 85:
        strikes.append(Strike(rng.randint(0, 1), t, rng.choice(["MEN", "KOTE", "DO", "TSUKI"]),
                              lean=rng.choice([0.0, 0.1, 0.25])))
        if rng.random() < 0.3:
            strikes.append(Strike(1 - strikes[-1].fighter, t + rng.randint(3, 12), "MEN"))
        t += rng.randint(45, 70)
    scene = build(Scene(n, LEGACY_FPS, [(12, 40), (n - 50, n - 20)], strikes, seed=seed))
    tracked = track(scene)
    assert all(tp.source == OBSERVED for tp in tracked.aka + tracked.shiro)
    old = analyze_histories_legacy(landmarks(tracked.aka), landmarks(tracked.shiro), LEGACY_FPS, profiles["normal"])
    new = analyze_tracks(tracked, LEGACY_FPS, profile)

    son = old["sonkyo_analysis"]
    assert new.bounds.status == "DELIMITADA" and son["has_initial_sonkyo"] and son["has_final_sonkyo"]
    assert (new.bounds.match_start_frame, new.bounds.match_end_frame) == (son["match_start_frame"], son["match_end_frame"])

    # S7: o legado descarta o golpe de Shiro próximo de um de Aka; o modo explícito mantém os dois.
    kept = [s for s in new.strikes if not (s.strike.attacker_id == SHIRO and s.strike.simultaneous)]
    assert not new.undetermined
    assert [(s.strike.attacker_id, s.strike.impact_frame, s.strike.strike_type) for s in kept] == \
        [(e["event_info"]["attacker_id"], e["event_info"]["impact_frame"], e["event_info"]["type"]) for e in old["events"]]
    for item, ev in zip(kept, old["events"]):
        hist = old["aka_history"] if ev["event_info"]["attacker_id"] == "KENSHI_AKA" else old["shiro_history"]
        impact, end = item.strike.impact_frame, item.strike.end_frame
        mm = ev["multimodal_details"]
        assert item.multimodal.collision.score == mm["collision_score"]
        assert item.multimodal.collision.is_ku_totsu == mm["is_ku_totsu"]
        assert item.multimodal.action.suppress == mm["action_spotting"].get("suppress_false_trigger", False)
        angle = ev["spatial_invariance"]["angle_info"]["estimated_angle_deg"]
        assert item.multimodal.camera_angle.angle_deg == angle
        assert item.posture.value == motion.evaluate_posture(hist[impact], camera_angle_deg=angle)
        assert item.zanshin.value == motion.evaluate_zanshin(hist, impact, end)
        if item.fumikomi.measured:
            assert (item.fumikomi.value, item.fumikomi.detail["offset_ms"]) == motion.evaluate_fumikomi_sync(hist, impact)
        else:
            assert item.fumikomi.reason == "pes_parados"
            assert motion.evaluate_fumikomi_sync(hist, impact) == (motion.FUMIKOMI_NEUTRAL_SCORE, 0.0)
        assert item.verdict["contact_valid"] == ev["evaluation"]["contact_valid"]
        # M1: sem Hasuji medido a nota difere; as falhas medidas são as mesmas, menos o Hasuji.
        assert set(item.verdict["failed"]) == set(ev["evaluation"]["failed_subcriteria"]) - {"HASUJI_INCORRETO"}


def test_measured_covers_verdicts_and_s7():
    seen = {"status": set(), "simultaneous": 0}
    for seed in range(12):
        new = analyze_tracks(track(random_scene(seed, complete=True)), LEGACY_FPS,
                             kr.ProfileVersion("normal", 1, kr.FALLBACK_PROFILES["normal"], "x", "y", "z"))
        seen["status"].update(s.verdict["status"] for s in new.strikes)
        seen["simultaneous"] += sum(s.strike.simultaneous for s in new.strikes)
    assert seen["status"] == {kr.VALIDO, kr.INVALIDO, kr.INCONCLUSIVO} and seen["simultaneous"]


# --- Modo explícito: regras -------------------------------------------------------------------

def _strike(attacker=AKA, impact=120, strike_type="MEN", end=None):
    return DetectedStrike(attacker, impact - 10, impact, end if end is not None else impact + 25, LEGACY_FPS,
                          strike_type, None if strike_type else "sem_cotovelo", 0.05,
                          ActionCheck("ATTACK", 0.05, False), True)


def test_p1_measured_never_uses_another_fighter_pose(profile):
    tracked = track(random_scene(1, complete=True))
    aka = [observed_track(tp) for tp in tracked.aka]
    shiro = [observed_track(tp) for tp in tracked.shiro]
    shiro[120] = None
    item = evaluate_strike_measured(_strike(SHIRO), shiro, aka, LEGACY_FPS, profile)
    assert item.posture.reason == "sem_pose" and "posture" not in item.approximated
    assert item.multimodal.camera_angle.method == "solo"  # ângulo da cena, estimado só pelo oponente
    assert item.verdict["status"] != kr.VALIDO and "posture" in item.verdict["unmeasured"]
    beyond = evaluate_strike_measured(_strike(SHIRO, impact=len(shiro) + 5), shiro, aka, LEGACY_FPS, profile)
    assert beyond.posture.reason == "sem_pose"


def test_measured_strike_rejects_undetermined_type(profile):
    with pytest.raises(ValueError, match="indeterminado"):
        evaluate_strike_measured(_strike(strike_type=None), [None] * 200, [None] * 200, LEGACY_FPS, profile)


def test_approximations_follow_what_was_measured(profile):
    tracked = track(random_scene(4, complete=True))
    aka = [observed_track(tp) for tp in tracked.aka]
    shiro = [observed_track(tp) for tp in tracked.shiro]
    item = evaluate_strike_measured(_strike(SHIRO, impact=82), shiro, aka, LEGACY_FPS, profile)
    assert item.approximated == ("target_impact", "posture", "zanshin", "seme")
    assert item.verdict["approximated"] == ["target_impact", "posture", "zanshin", "seme"]
    # Oponente sem quadris: sem colisão, sem ângulo (postura sem compensação) e sem Seme.
    no_hips = [{k: v for k, v in lm.items() if "HIP" not in k} if lm else lm for lm in aka]
    bare = evaluate_strike_measured(_strike(SHIRO, impact=82, end=10**6), shiro, no_hips, LEGACY_FPS, profile)
    assert bare.posture.measured and not bare.posture.detail["compensated"]
    assert not bare.multimodal.collision.measured and not bare.multimodal.seme.measured and not bare.zanshin.measured
    assert bare.approximated == ()
    assert bare.verdict["status"] == kr.INCONCLUSIVO


def test_analyze_tracks_requires_approved_valid_profile(profile):
    tracked = track(random_scene(2))
    with pytest.raises(TypeError, match="ProfileVersion"):
        analyze_tracks(tracked, LEGACY_FPS, dict(profile.config))  # type: ignore[arg-type]
    broken = replace(profile, config={**profile.config, "min_total_score": 1.5})
    with pytest.raises(kr.ProfileGovernanceError):
        analyze_tracks(tracked, LEGACY_FPS, broken)
    empty = replace(tracked, frame_indices=(), timestamps_ms=(), aka=(), shiro=())
    with pytest.raises(PipelineError) as err:
        analyze_tracks(empty, LEGACY_FPS, profile)
    assert err.value.code == "sem_frames" and str(err.value) == "sem_frames"


def test_manual_sonkyo_reaches_measured_bounds(profile):
    tracked = track(random_scene(3))
    an = analyze_tracks(tracked, LEGACY_FPS, profile, ManualInterval(5, 30), ManualInterval(len(tracked) - 40, len(tracked) - 10))
    assert an.bounds.initial.source == "manual" and an.bounds.final.source == "manual"
    assert all(an.bounds.match_start_frame <= s.strike.impact_frame <= an.bounds.match_end_frame for s in an.strikes)


def test_track_counts():
    obs = TrackedPose({"NOSE": {"x": 0.5, "y": 0.5}}, {"NOSE": OBSERVED}, 0, OBSERVED)
    per = replace(obs, source=PERSISTED, person_index=None)
    timeline = [obs, None, obs, per] + [None] * 12 + [obs]
    assert track_counts(timeline) == {"observed": 3, "persisted": 1, "interpolated": 1, "absent": 12}
    assert INTERPOLATED == "interpolated"


# --- Documentos -------------------------------------------------------------------------------

READ = SimpleNamespace(status="COMPLETO", reason=None, frames_kept=1, frames_consumed=1, container_frame_count=1,
                       frame_step=1, fps=LEGACY_FPS, fps_source="instantes", container_fps=LEGACY_FPS,
                       variable_fps=False, first_timestamp_ms=0.0, last_timestamp_ms=0.0)


@pytest.mark.parametrize("seed", range(10))
def test_match_document_is_valid_and_consistent(profile, seed):
    scene = random_scene(100 + seed)
    tracked = track(scene)
    an = analyze_tracks(tracked, LEGACY_FPS, profile)
    read = replace_ns(READ, frames_kept=scene.n, frames_consumed=scene.n, container_frame_count=scene.n)
    doc = match_document(an, read, "cd" * 32)
    schemas.validate(doc, schemas.MATCH_ANALYSIS_V1)
    json.dumps(doc, allow_nan=False)
    ids = [s["evaluation"]["evaluation_id"] for s in doc["strikes"]]
    assert len(ids) == len(set(ids))
    counts = doc["counts"]
    assert sum(counts.values()) == len(doc["strikes"]) + len(doc["undetermined"]) == len(an.strikes) + len(an.undetermined)
    assert doc["tracking"]["aka"]["observed"] + doc["tracking"]["aka"]["persisted"] + \
        doc["tracking"]["aka"]["interpolated"] + doc["tracking"]["aka"]["absent"] == scene.n
    for s in doc["strikes"]:
        ev = s["evaluation"]
        assert set(ev["unmeasured"]) == {k for k, v in ev["pillars"].items() if v is None}
        assert ev["provenance"] == {"rules_version": kr.__version__, "profile": "normal", "profile_version": 1,
                                    "pose_model_sha256": MODEL.weights_sha256}
        assert (s["context"]["fumikomi_offset_ms"] is None) == (ev["pillars"]["fumikomi_sync"] is None)
    text = json.dumps(doc)
    assert "teste" not in text  # quem aprovou o perfil não vai para o resultado


def replace_ns(ns, **kw):
    return SimpleNamespace(**{**vars(ns), **kw})


def test_match_document_flags_and_undetermined(profile):
    seen = {"undetermined": 0, "flags": set()}
    for seed in range(40):
        scene = random_scene(200 + seed)
        an = analyze_tracks(track(scene), LEGACY_FPS, profile)
        read = replace_ns(READ, status=["COMPLETO", "INCOMPLETO"][seed % 2], variable_fps=seed % 3 == 0,
                          reason="menos_frames_que_o_cabecalho" if seed % 2 else None)
        doc = match_document(an, read, None)
        schemas.validate(doc)
        seen["flags"].update(doc["flags"])
        for u in doc["undetermined"]:
            seen["undetermined"] += 1
            assert u["reason"] in {"sem_cotovelo", "sem_pulso", "sem_ombro", "sem_quadril", "sem_pose_no_impacto"}
        if seen["undetermined"] and len(seen["flags"]) == 4:
            break
    assert seen["undetermined"] > 0
    assert seen["flags"] == {"leitura_incompleta", "fps_variavel", "limites_nao_detectados", "limites_parciais"}


def test_strike_frames_map_to_real_video_indices(profile):
    """Com frame_step, cada golpe e limite sai com o índice e o instante reais do vídeo (S1, V4)."""
    scene = random_scene(5, complete=True)
    tracked = track(scene)
    step = replace(tracked, frame_indices=tuple(3 * i for i in range(len(tracked))),
                   timestamps_ms=tuple(3 * i * 1000 / 90 for i in range(len(tracked))))
    an = analyze_tracks(step, LEGACY_FPS, profile)
    doc = match_document(an, READ, None)
    assert doc["bounds"]["match_start"]["frame"] == 3 * an.bounds.match_start_frame
    for s, item in zip(doc["strikes"], an.strikes):
        assert s["evaluation"]["frames"]["impact"] == 3 * item.strike.impact_frame
        assert s["evaluation"]["timestamps_ms"]["impact"] == pytest.approx(item.strike.impact_frame * 1000 / 30)
        assert s["evaluation"]["evaluation_id"] == f"cena:{'AKA' if item.strike.attacker_id == AKA else 'SHIRO'}:" \
                                                   f"{3 * item.strike.impact_frame}"
    assert doc["strikes"]


# --- Pose e rastreamento lote a lote ----------------------------------------------------------

class FakeEstimator:
    """Devolve as poses da cena pelo índice do frame (o pipeline não depende de GPU para ser testado)."""

    def __init__(self, scene, shift=0, drop_last=False):
        self.scene, self.shift, self.drop_last, self.calls = scene, shift, drop_last, 0

    def predict(self, frames, source_id, frame_indices, timestamps_ms):
        self.calls += 1
        out = [replace(self.scene.frames[i % self.scene.n], source_id=source_id, frame_index=i + self.shift,
                       timestamp_ms=ts) for i, ts in zip(frame_indices, timestamps_ms)]
        return out[:-1] if self.drop_last else out


def _batches(scene, size=7, step=1):
    frames = [SimpleNamespace(index=i, timestamp_ms=i * 1000 / scene.fps, image=scene.images[i])
              for i in range(0, scene.n, step)]
    return [frames[i:i + size] for i in range(0, len(frames), size)]


def test_track_video_equals_frame_by_frame_tracking():
    scene = random_scene(6)
    done = []
    tracked = track_video(_batches(scene) + [[]], FakeEstimator(scene), "cena", progress=done.append)
    ref = track(scene)
    assert tracked == ref
    assert done[-1] == scene.n and done == sorted(done)


def test_track_video_errors_and_cancel():
    scene = random_scene(6)
    with pytest.raises(PipelineError) as err:
        track_video([], FakeEstimator(scene), "cena")
    assert err.value.code == "sem_frames"
    with pytest.raises(PipelineError, match="poses para"):
        track_video(_batches(scene), FakeEstimator(scene, drop_last=True), "cena")
    with pytest.raises(PipelineError, match="recebeu"):
        track_video(_batches(scene), FakeEstimator(scene, shift=1), "cena")

    class Stop(Exception):
        pass

    class Token:
        def __init__(self, after):
            self.after = after

        def raise_if_cancelled(self, frames_read=0):
            if frames_read >= self.after:
                raise Stop(frames_read)

    est = FakeEstimator(scene)
    with pytest.raises(Stop) as stop:
        track_video(_batches(scene), est, "cena", cancel=Token(14))
    assert stop.value.args == (14,) and est.calls == 2


# --- Vídeo inteiro ----------------------------------------------------------------------------

def _write_video(path, n, fps=30.0):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (W, H))
    for i in range(n):
        writer.write(np.full((H, W, 3), (i * 7) % 255, dtype=np.uint8))
    writer.release()
    return path


@pytest.mark.video
def test_analyze_video_end_to_end(tmp_path, profile):
    pytest.importorskip("senpai_video_engine")
    scene = random_scene(8)
    path = _write_video(tmp_path / "luta.avi", scene.n)
    done = []
    doc = analyze_video(path, FakeEstimator(scene), profile, frame_step=2, batch_size=9, progress=done.append)
    schemas.validate(doc)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert doc["video"] == {"sha256": sha, "width": W, "height": H}
    assert doc["source_id"] == sha and "luta" not in json.dumps(doc)
    assert doc["read"]["status"] == "COMPLETO" and doc["read"]["frame_step"] == 2
    assert doc["read"]["frames_kept"] == doc["tracking"]["frames"] == (scene.n + 1) // 2
    assert doc["fps"] == pytest.approx(15.0)
    assert all(s["evaluation"]["frames"]["impact"] % 2 == 0 for s in doc["strikes"])
    assert done[-1] == (scene.n + 1) // 2
    from senpai_video_engine import CancelToken

    named = analyze_video(path, FakeEstimator(scene), profile, source_id="luta-7", cancel=CancelToken())
    assert named["source_id"] == "luta-7" and named["fps"] == pytest.approx(30.0)


class FakeCapture:
    def __init__(self, n, fps, count, stamps):
        self.n, self.stamps, self.pos = n, stamps, 0
        self.props = {cv2.CAP_PROP_FPS: fps, cv2.CAP_PROP_FRAME_COUNT: count,
                      cv2.CAP_PROP_FRAME_WIDTH: W, cv2.CAP_PROP_FRAME_HEIGHT: H}

    def isOpened(self):
        return True

    def release(self):
        pass

    def getBackendName(self):
        return "FAKE"

    def get(self, prop):
        if prop == cv2.CAP_PROP_POS_MSEC:
            return self.stamps[self.pos - 1]
        return self.props[prop]

    def read(self):
        if self.pos >= self.n:
            return False, None
        self.pos += 1
        return True, np.full((H, W, 3), 60, np.uint8)

    def grab(self):  # pragma: no cover - frame_step 1
        return False


@pytest.mark.video
def test_analyze_video_flags_incomplete_and_variable_fps(tmp_path, profile):
    pytest.importorskip("senpai_video_engine")
    scene = random_scene(9)
    stamps, t = [], 0.0
    for i in range(scene.n):
        stamps.append(t)
        t += 33.3 if i % 5 else 60.0
    path = tmp_path / "v.bin"
    path.write_bytes(b"x")
    doc = analyze_video(path, FakeEstimator(scene), profile,
                        capture_factory=lambda p: FakeCapture(scene.n, 30.0, scene.n + 50, stamps))
    schemas.validate(doc)
    assert {"leitura_incompleta", "fps_variavel"} <= set(doc["flags"])
    assert doc["read"]["status"] == "INCOMPLETO" and doc["read"]["variable_fps"] is True


@pytest.mark.video
def test_analyze_video_without_fps_and_cancelled(tmp_path, profile):
    venv = pytest.importorskip("senpai_video_engine")
    scene = random_scene(9)
    path = tmp_path / "v.bin"
    path.write_bytes(b"x")
    with pytest.raises(PipelineError) as err:
        analyze_video(path, FakeEstimator(scene), profile, capture_factory=lambda p: FakeCapture(1, 0.0, 1, [0.0]))
    assert err.value.code == "fps_indisponivel"
    token = venv.CancelToken()
    token.cancel()
    with pytest.raises(venv.Cancelled):
        analyze_video(path, FakeEstimator(scene), profile, cancel=token,
                      capture_factory=lambda p: FakeCapture(10, 30.0, 10, [i * 33.3 for i in range(10)]))


# --- GPU: caminho real ------------------------------------------------------------------------

@pytest.mark.gpu
@pytest.mark.video
def test_real_estimator_runs_the_whole_pipeline(tmp_path, estimator, sample_images, profile):
    """Smoke test: YOLO26 real num vídeo montado com bus.jpg. Verifica o caminho, não avalia golpes."""
    pytest.importorskip("senpai_video_engine")
    img = sample_images["bus.jpg"]
    h, w = img.shape[:2]
    path = tmp_path / "bus.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (w, h))
    for _ in range(12):
        writer.write(img)
    writer.release()
    doc = analyze_video(path, estimator, profile, batch_size=4)
    schemas.validate(doc)
    assert doc["tracking"]["frames"] == 12 and doc["read"]["status"] == "COMPLETO"
    assert doc["pose_model"]["weights_sha256"] == estimator.model_info.weights_sha256
    assert (doc["video"]["width"], doc["video"]["height"]) == (w, h)
    assert pm.PipelineError is PipelineError


def _static(cx, ground, facing, n=200):
    from match_scene import fighter_points

    pts = fighter_points(cx, ground, 0.45, facing)
    return [{k: {"x": x, "y": y, "z": 0.0, "visibility": 0.9} for k, (x, y) in pts.items()} for _ in range(n)]


def test_measured_action_suppression_invalidates(profile):
    """Guarda parada perto do oponente: o Action Spotting suprime e o veredito registra o motivo."""
    att, dfn = _static(0.42, 0.88, 1), _static(0.58, 0.87, -1)
    item = evaluate_strike_measured(_strike(), att, dfn, LEGACY_FPS, profile)
    assert item.multimodal.action.suppress
    assert item.verdict["status"] == kr.INVALIDO and not item.verdict["is_valid"]
    assert kr.post_rules.NOTE_ACTION_SPOTTING.format(cls=item.multimodal.action.rule) in item.verdict["notes"]


def test_measured_maai_3d_above_profile_threshold_is_ku_totsu(profile):
    """Quadris a menos de 0,52 na horizontal, mas Maai 3D acima do limiar do perfil (0,55): Ku-totsu (#13)."""
    att, dfn = _static(0.26, 0.98, 1), _static(0.74, 0.70, -1)
    item = evaluate_strike_measured(_strike(), att, dfn, LEGACY_FPS, profile)
    assert item.multimodal.collision.is_ku_totsu is False
    assert item.multimodal.maai_3d.value > kr.ku_totsu_threshold(profile.config)
    assert item.verdict["is_ku_totsu"] and not item.verdict["contact_valid"]
    assert item.verdict["maai_3d"] == item.multimodal.maai_3d.value


def test_measured_ignores_projected_poses(profile):
    """Pose projetada durante oclusão não conta como observada: sem golpes nem Sonkyō de Aka."""
    tracked = track(random_scene(4, complete=True))
    full = analyze_tracks(tracked, LEGACY_FPS, profile)
    assert any(s.strike.attacker_id == AKA for s in full.strikes)
    projected = replace(tracked, aka=tuple(replace(tp, source=PERSISTED, person_index=None) for tp in tracked.aka))
    an = analyze_tracks(projected, LEGACY_FPS, profile)
    assert not [s for s in an.strikes if s.strike.attacker_id == AKA]
    assert all(s.strike.attacker_id == SHIRO for s in an.strikes)


@pytest.mark.legacy
def test_legacy_composition_maai_3d_ku_totsu(legacy_pipe, profiles):
    """Maai 3D acima de 0,55 com Maai 2D abaixo de 0,52: o legado marca Ku-totsu (pipeline.py:618)."""
    att, dfn = _static(0.26, 0.98, 1), _static(0.74, 0.70, -1)
    ev = StrikeEvent("MEN", 110, 120, 145, LEGACY_FPS, "KENSHI_AKA", "Kenshi Aka (Vermelho)")
    old = legacy_event(legacy_pipe, ev, att, dfn, att, LEGACY_FPS, legacy_pipe.calibrator(profiles["normal"]))
    new = evaluate_event_legacy(ev, att, dfn, att, LEGACY_FPS, profiles["normal"])
    assert new["event_info"] == old["event_info"] and new["evaluation"] == old["evaluation"]
    assert new["multimodal_details"]["is_ku_totsu"] is False and new["event_info"]["maai_3d"] > 0.55
    assert new["evaluation"]["contact_valid"] is False and new["event_info"]["contact_detected"] is False


@pytest.mark.legacy
def test_legacy_composition_interpolates_short_gaps(legacy_pipe, profiles):
    """``max_gap=10`` do legado (pipeline.py:487-488) preenche até 9 frames faltando (distância <= 10)."""
    tracked = track(random_scene(2, complete=True))
    aka = landmarks(tracked.aka)
    for gap, filled in ((9, True), (10, False)):
        raw = list(aka)
        raw[100:100 + gap] = [None] * gap
        new = analyze_histories_legacy(raw, landmarks(tracked.shiro), LEGACY_FPS, profiles["normal"])
        old = legacy_pipe.CombatantTracker().interpolate_missing_poses(copy.deepcopy(raw), max_gap=10)
        assert new["aka_history"] == old
        assert (new["aka_history"][100] is not None) == filled
