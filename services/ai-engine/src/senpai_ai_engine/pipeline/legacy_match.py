"""Análise de luta idêntica ao legado, montada só com os módulos portados sem mudança.

Origem: legacy/streamlit/src/pipeline.py:476-700 (``SenpAIPipeline.process_video``, passos 2 a 5),
a partir das poses já associadas a Aka e Shiro (``CombatantTracker.associate_and_filter`` com
``return_persisted=True``, ou ``TrackedPose.landmarks`` de ``track``).

Serve de referência para a equivalência com o legado (AC-01) e para comparar com o modo
explícito (``match.analyze_tracks``). Não é o resultado do produto: reproduz as notas padrão, o
fps fixo de 30 e os demais achados documentados no README.

Fora desta composição, como no legado com a configuração padrão:

- filtro de golpes aprendido (I3) e classificador de técnica (I9): o legado só os usa se um
  modelo tiver sido promovido; sem modelo, valem a regra fixa e todos os candidatos;
- estilo individual do praticante (``kinesthetic``, F09), curadoria ativa, vídeo anotado e
  placar (F07): efeitos colaterais e apresentação, não avaliação.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

import senpai_kendo_rules as kr

from .. import motion
from ..multimodal.camera import CameraInvarianceEngine
from ..multimodal.yuko import MultimodalYukoDatotsuEngine
from ..sonkyo.detector import SonkyoDetector
from ..strikes.match import detect_match_strikes
from ..strikes.spotter import StrikeEvent
from ..tracking.combatant import CombatantTracker

Pose = Optional[Dict[str, Any]]
INTERPOLATION_MAX_GAP = 10


def _count(history: Sequence[Pose]) -> int:
    return len([p for p in history if p])


def evaluate_event_legacy(
    ev: StrikeEvent,
    aka_history: Sequence[Pose],
    shiro_history: Sequence[Pose],
    primary_history: Sequence[Pose],
    fps: float,
    profile: Mapping[str, Any],
    multimodal: Optional[MultimodalYukoDatotsuEngine] = None,
    camera: Optional[CameraInvarianceEngine] = None,
) -> Dict[str, Any]:
    """Passo 5 do legado para um golpe (pipeline.py:578-680)."""
    multimodal = multimodal or MultimodalYukoDatotsuEngine()
    camera = camera or CameraInvarianceEngine()
    impact_f = ev.impact_frame
    history_used = aka_history if ev.attacker_id == "KENSHI_AKA" else shiro_history
    opponent_history = shiro_history if ev.attacker_id == "KENSHI_AKA" else aka_history
    landmarks_at_impact = history_used[impact_f] if impact_f < len(history_used) else None
    opponent_lm = opponent_history[impact_f] if impact_f < len(opponent_history) else None
    if not landmarks_at_impact:
        # P1: usa a pose do lutador que mais aparece, que pode ser o oponente.
        landmarks_at_impact = primary_history[impact_f] if impact_f < len(primary_history) else None

    spatial = camera.process_frame_spatial_invariance(aka_landmarks=landmarks_at_impact, shiro_landmarks=opponent_lm)
    camera_angle_deg = spatial.get("angle_info", {}).get("estimated_angle_deg", 65.0)
    maai_3d = spatial.get("maai_3d")
    quality_diag = spatial.get("quality_diagnostic", {})

    mm_eval = multimodal.evaluate_complete_strike(
        strike_type=ev.type,
        attacker_history=list(history_used),
        defender_history=list(opponent_history),
        impact_frame=impact_f,
    )
    inputs = kr.resolve_pillar_inputs(mm_eval, maai_3d)
    counter_data = mm_eval.get("counterattack", {})
    action_spot_data = mm_eval.get("action_spotting", {})
    kenshi_dist = maai_3d if maai_3d is not None else (mm_eval.get("target_collision", {}).get("maai_distance") or 0.0)

    fumikomi_score, offset_ms = motion.evaluate_fumikomi_sync(history_used, impact_f)
    posture_score = motion.evaluate_posture(landmarks_at_impact, camera_angle_deg=camera_angle_deg)
    zanshin_score = motion.evaluate_zanshin(history_used, impact_f, ev.end_frame)

    evaluation = kr.evaluate_strike(
        profile,
        inputs.target_score,
        fumikomi_score,
        posture_score,
        zanshin_score,
        strike_type=ev.type,
        hasuji_score=inputs.hasuji_score,
        seme_score=inputs.seme_score,
        is_ku_totsu=inputs.is_ku_totsu,
    )
    evaluation = kr.apply_post_rules(evaluation, action_spot_data, inputs.is_contact_range)

    ev_dict = ev.to_dict()
    ev_dict["contact_detected"] = inputs.is_contact_range
    ev_dict["maai_distance"] = round(kenshi_dist, 3) if kenshi_dist > 0 else None
    ev_dict["hasuji_score"] = round(inputs.hasuji_score * 100, 1)
    ev_dict["seme_score"] = round(inputs.seme_score * 100, 1)
    ev_dict["action_spotting_class"] = action_spot_data.get("predicted_class")
    ev_dict["is_counterattack"] = counter_data.get("is_counterattack", False)
    ev_dict["camera_angle_deg"] = round(camera_angle_deg, 1)
    ev_dict["maai_3d"] = round(maai_3d, 3) if maai_3d is not None else None
    ev_dict["camera_category"] = spatial.get("angle_info", {}).get("camera_category", "LATERAL")
    ev_dict["camera_quality_score"] = quality_diag.get("overall_quality_score", 85.0)
    ev_dict["technique_source"] = "regra_fixa"
    return {
        "event_info": ev_dict,
        "evaluation": evaluation,
        "multimodal_details": mm_eval,
        "spatial_invariance": spatial,
        "fumikomi_offset_ms": offset_ms,
    }


def analyze_histories_legacy(
    aka_raw: Sequence[Pose],
    shiro_raw: Sequence[Pose],
    fps: float,
    profile: Mapping[str, Any],
    sonkyo_detector: Optional[SonkyoDetector] = None,
    initial_sonkyo_override: Optional[Dict[str, Any]] = None,
    final_sonkyo_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Passos 2 a 5 do legado (pipeline.py:486-680) sobre as poses associadas, sem interpolar."""
    aka_history = CombatantTracker.interpolate_missing_poses(list(aka_raw), max_gap=INTERPOLATION_MAX_GAP)
    shiro_history = CombatantTracker.interpolate_missing_poses(list(shiro_raw), max_gap=INTERPOLATION_MAX_GAP)

    # P2: conta também poses projetadas e interpoladas.
    primary = aka_history if _count(aka_history) >= _count(shiro_history) else shiro_history
    secondary = shiro_history if primary is aka_history else aka_history
    detector = sonkyo_detector or SonkyoDetector()
    sonkyo = detector.detect_match_boundaries(
        primary,
        fps=fps,
        secondary_pose_history=secondary,
        initial_sonkyo_override=initial_sonkyo_override,
        final_sonkyo_override=final_sonkyo_override,
    )
    strikes = detect_match_strikes(aka_history, shiro_history, fps, sonkyo["match_start_frame"], sonkyo["match_end_frame"])
    multimodal, camera = MultimodalYukoDatotsuEngine(), CameraInvarianceEngine()
    events: List[Dict[str, Any]] = [
        evaluate_event_legacy(ev, aka_history, shiro_history, primary, fps, profile, multimodal, camera)
        for ev in strikes
    ]
    return {
        "aka_history": aka_history,
        "shiro_history": shiro_history,
        "sonkyo_analysis": sonkyo,
        "events": events,
    }
