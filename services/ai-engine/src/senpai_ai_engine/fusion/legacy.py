"""Fusão e consenso entre câmeras, como no legado (porte fiel).

Origem: legacy/streamlit/src/analytics/multi_camera_fusion.py (v0.4.2.0), portado sem alteração
de regra (teste diferencial, tolerância 0). As regras aprovadas em 2026-12-23 (FU1 a FU6) estão
em ``fusion.measured``.

Diferenças de forma, não de regra:
- o perfil de calibração ativo entra como parâmetro (``profile``), em vez de ser lido de
  ``config/calibration_profiles.json`` por um ``CalibrationEngine`` com estado;
- não há o setter ``profile_name``: para trocar de perfil, crie outro motor;
- ``evaluate_live_step`` não grava log (o legado registra o resumo com ``log_event``).

Limitações do legado preservadas aqui (achados da F08-02):
- MC1: a técnica da avaliação conjunta é sempre "MEN" (o legado lê ``evidences[0].technique``,
  atributo que não existe);
- MC2: uma câmera em oclusão entra com nota 0 nas médias dos pilares;
- MC3: as câmeras são alinhadas pelo índice do frame, supondo o mesmo fps e o mesmo início;
- MC4: ``is_ippon`` guarda só "pilares válidos", e o texto do diagnóstico chama isso de IPPON;
- MC5: o legado só usa a fusão ao vivo; vídeos gravados nunca passam por ela;
- MC6: o offset do fumikomi, que ``motion`` já devolve em ms, é multiplicado de novo pela duração
  do frame (com 30 fps, 66,6 ms viram 2.220 "ms");
- MC7: ao vivo, com menos de 30 frames no histórico, o frame do impacto é calculado como se a fatia
  recente tivesse 30 frames.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import senpai_kendo_rules as kr

from .. import motion
from ..strikes.spotter import EventSpotter
from . import reporter

Pose = Mapping[str, Any] | None

QUORUM_RATIOS = {"permissivo": 0.50, "normal": 0.60, "rigido": 0.80}
PROFILE_VELOCITY_THRESHOLDS = {"permissivo": 0.018, "normal": 0.025, "rigido": 0.032}
SYNC_WINDOW_FRAMES = 10
COOLDOWN_FRAMES = 20
LIVE_MIN_FRAMES = 15
LIVE_RECENT_FRAMES = 30
ZANSHIN_FRAMES = 15
CLASSIFY_LOOKBACK = 10
TARGET_MATCH_SCORE = 0.50

CONFIRMED_MULTICAM = "CONFIRMED_MULTICAM"
REJECTED_NO_MOTION_OR_INVALID = "REJECTED_NO_MOTION_OR_INVALID"
REJECTED_SINGLE_ANGLE = "REJECTED_SINGLE_ANGLE"
REJECTED_INSUFFICIENT_CONSENSUS = "REJECTED_INSUFFICIENT_CONSENSUS"
OCCLUDED_OR_UNCERTAIN = "OCCLUDED_OR_UNCERTAIN"


def calculate_required_quorum(num_cameras: int, profile_name: str = "normal") -> int:
    """Quórum mínimo: 1 com uma câmera, 2 com duas e ``max(2, min(N, ceil(N × razão)))`` acima."""
    if num_cameras <= 1:
        return 1
    if num_cameras == 2:
        return 2
    ratio = QUORUM_RATIOS.get(profile_name.lower(), 0.60)
    req = math.ceil(num_cameras * ratio)
    return max(2, min(num_cameras, req))


def frame_to_timestamp(frame: int, fps: float) -> str:
    seconds = max(0.0, frame / max(0.1, fps))
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{mins:02d}:{secs:02d}.{millis:03d}"


class CameraFrameEvidence:
    """Evidência de uma câmera na janela de um candidato a golpe."""

    def __init__(
        self,
        camera_id: int,
        camera_label: str,
        impact_frame: int,
        timestamp: str,
        technique_detected: str | None,
        is_confirmed: bool,
        confidence_score: float,
        wrist_velocity: float,
        target_proximity: float,
        posture_stability: float,
        fumikomi_sync: float = 0.0,
        fumikomi_offset_ms: float = 0.0,
        zanshin_score: float = 0.0,
        is_ippon: bool = False,
        failed_subcriteria: list[str] | None = None,
        diagnostic_report: str = "",
        visibility_ok: bool = True,
        notes: str = "",
        snapshot_frame: Any = None,
    ):
        self.camera_id = camera_id
        self.camera_label = camera_label
        self.impact_frame = impact_frame
        self.timestamp = timestamp
        self.technique_detected = technique_detected
        self.is_confirmed = is_confirmed
        self.confidence_score = round(confidence_score, 1)
        self.wrist_velocity = round(wrist_velocity, 4)
        self.target_proximity = round(target_proximity, 1)
        self.posture_stability = round(posture_stability, 1)
        self.fumikomi_sync = round(fumikomi_sync, 1)
        self.fumikomi_offset_ms = round(fumikomi_offset_ms, 1)
        self.zanshin_score = round(zanshin_score, 1)
        self.is_ippon = is_ippon
        self.failed_subcriteria = failed_subcriteria or []
        self.diagnostic_report = diagnostic_report
        self.visibility_ok = visibility_ok
        self.notes = notes
        self.snapshot_frame = snapshot_frame

    def to_dict(self) -> dict[str, Any]:
        return {
            "camera_id": self.camera_id,
            "camera_label": self.camera_label,
            "impact_frame": self.impact_frame,
            "timestamp": self.timestamp,
            "technique_detected": self.technique_detected,
            "is_confirmed": self.is_confirmed,
            "confidence_score": self.confidence_score,
            "wrist_velocity": self.wrist_velocity,
            "target_proximity": self.target_proximity,
            "posture_stability": self.posture_stability,
            "fumikomi_sync": self.fumikomi_sync,
            "fumikomi_offset_ms": self.fumikomi_offset_ms,
            "zanshin_score": self.zanshin_score,
            "is_ippon": self.is_ippon,
            "failed_subcriteria": self.failed_subcriteria,
            "diagnostic_report": self.diagnostic_report,
            "visibility_ok": self.visibility_ok,
            "notes": self.notes,
        }


class MultiCameraStrikeEvaluation:
    """Julgamento conjunto de um golpe pelo conjunto de câmeras."""

    def __init__(
        self,
        technique: str,
        impact_frame_ref: int,
        timestamp_ref: str,
        attacker_id: str,
        attacker_name: str,
        num_active_cameras: int,
        num_confirming_cameras: int,
        required_quorum: int,
        consensus_ratio: float,
        is_strike_confirmed: bool,
        joint_score: float,
        decision_status: str,
        camera_evidences: list[CameraFrameEvidence],
        summary_text: str,
        yuko_datotsu_analysis: dict[str, Any] | None = None,
    ):
        self.technique = technique
        self.impact_frame_ref = impact_frame_ref
        self.timestamp_ref = timestamp_ref
        self.attacker_id = attacker_id
        self.attacker_name = attacker_name
        self.num_active_cameras = num_active_cameras
        self.num_confirming_cameras = num_confirming_cameras
        self.required_quorum = required_quorum
        self.consensus_ratio = round(consensus_ratio, 3)
        self.is_strike_confirmed = is_strike_confirmed
        self.joint_score = round(joint_score, 1)
        self.decision_status = decision_status
        self.camera_evidences = camera_evidences
        self.summary_text = summary_text
        self.yuko_datotsu_analysis = yuko_datotsu_analysis or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "technique": self.technique,
            "impact_frame_ref": self.impact_frame_ref,
            "timestamp_ref": self.timestamp_ref,
            "attacker_id": self.attacker_id,
            "attacker_name": self.attacker_name,
            "num_active_cameras": self.num_active_cameras,
            "num_confirming_cameras": self.num_confirming_cameras,
            "required_quorum": self.required_quorum,
            "consensus_ratio": self.consensus_ratio,
            "consensus_pct": round(self.consensus_ratio * 100, 1),
            "is_strike_confirmed": self.is_strike_confirmed,
            "joint_score": self.joint_score,
            "decision_status": self.decision_status,
            "summary_text": self.summary_text,
            "camera_evidences": [ev.to_dict() for ev in self.camera_evidences],
            "yuko_datotsu_analysis": self.yuko_datotsu_analysis,
        }


class MultiCameraFusionEngine:
    """Consenso entre câmeras ancorado no modelo de calibração (legado)."""

    def __init__(
        self,
        profile: Mapping[str, Any],
        sync_window_frames: int = SYNC_WINDOW_FRAMES,
        profile_name: str = "normal",
        cooldown_frames: int = COOLDOWN_FRAMES,
    ):
        self.profile = profile
        self.sync_window_frames = sync_window_frames
        self.profile_name = profile_name
        self.cooldown_frames = cooldown_frames
        self.last_confirmed_frame = -999
        self.active_velocity_threshold = PROFILE_VELOCITY_THRESHOLDS.get(profile_name.lower(), 0.025)
        self.event_spotter = EventSpotter(velocity_threshold=self.active_velocity_threshold)

    def _evaluate(self, target: float, fumikomi: float, posture: float, zanshin: float, strike_type: str):
        return kr.evaluate_strike(self.profile, target, fumikomi, posture, zanshin, strike_type=strike_type)

    def evaluate_camera_evidence_in_window(
        self,
        pose_history: Sequence[Pose],
        camera_id: int,
        camera_label: str,
        center_frame: int,
        fps: float,
        target_technique: str,
        window_size: int | None = None,
        snapshot_frame: Any = None,
    ) -> CameraFrameEvidence:
        """Avalia uma câmera na janela ``[center_frame - W, center_frame + W]``."""
        w = window_size if window_size is not None else self.sync_window_frames
        total_len = len(pose_history)

        def unavailable(notes: str) -> CameraFrameEvidence:
            return CameraFrameEvidence(
                camera_id=camera_id,
                camera_label=camera_label,
                impact_frame=center_frame,
                timestamp=frame_to_timestamp(center_frame, fps),
                technique_detected=None,
                is_confirmed=False,
                confidence_score=0.0,
                wrist_velocity=0.0,
                target_proximity=0.0,
                posture_stability=0.0,
                visibility_ok=False,
                notes=notes,
                snapshot_frame=snapshot_frame,
            )

        if total_len == 0:
            return unavailable("Sem sinal de vídeo / pose indisponível")

        start_f = max(0, center_frame - w)
        end_f = min(total_len - 1, center_frame + w)
        valid_poses = [pose_history[f] for f in range(start_f, end_f + 1) if pose_history[f] is not None]
        if len(valid_poses) < max(2, (end_f - start_f + 1) // 3):
            return unavailable("Oclusão severa de praticante no ângulo")

        max_vel = 0.0
        best_peak_f = center_frame
        for f in range(start_f + 1, end_f + 1):
            curr_lm = pose_history[f]
            prev_lm = pose_history[f - 1]
            if curr_lm and prev_lm and "RIGHT_WRIST" in curr_lm and "RIGHT_WRIST" in prev_lm:
                c_w = np.array([curr_lm["RIGHT_WRIST"]["x"], curr_lm["RIGHT_WRIST"]["y"]])
                p_w = np.array([prev_lm["RIGHT_WRIST"]["x"], prev_lm["RIGHT_WRIST"]["y"]])
                vel = float(np.linalg.norm(c_w - p_w))
                if vel > max_vel:
                    max_vel = vel
                    best_peak_f = f

        impact_pose = pose_history[best_peak_f] if best_peak_f < total_len else None
        if not impact_pose:
            impact_pose = valid_poses[-1]

        target_score = motion.evaluate_target_impact(target_technique, impact_pose)
        fumikomi_score, fumikomi_offset = motion.evaluate_fumikomi_sync(pose_history, best_peak_f)  # type: ignore[arg-type]
        fumikomi_offset_ms = float(fumikomi_offset * (1000.0 / max(1.0, fps)))  # MC6
        posture_score = motion.evaluate_posture(impact_pose)
        zanshin_score = motion.evaluate_zanshin(
            pose_history,  # type: ignore[arg-type]
            best_peak_f,
            min(total_len - 1, best_peak_f + ZANSHIN_FRAMES),
        )
        detected_tech = self.event_spotter._classify_technique(
            list(pose_history),  # type: ignore[arg-type]
            max(0, best_peak_f - CLASSIFY_LOOKBACK),
            best_peak_f,
        )
        calib_eval = self._evaluate(target_score, fumikomi_score, posture_score, zanshin_score, detected_tech)

        has_motion = max_vel >= self.active_velocity_threshold
        is_biomechanically_valid = calib_eval["is_valid"]
        tech_matches = detected_tech == target_technique or target_score >= TARGET_MATCH_SCORE
        is_confirmed = has_motion and is_biomechanically_valid and tech_matches
        confidence = calib_eval["total_score"] if has_motion else 0.0

        diag_report = reporter.generate_strike_report(
            event_info={
                "type": detected_tech or target_technique,
                "timestamp": frame_to_timestamp(best_peak_f, fps),
                "attacker_name": f"Kenshi (Câmera {camera_id})",
            },
            evaluation=calib_eval,
            fumikomi_offset_ms=fumikomi_offset_ms,
        )

        notes = []
        if is_confirmed:
            notes.append(f"Técnica {detected_tech} validada ({confidence:.1f}%)")
        else:
            if not has_motion:
                notes.append("Sem movimentação detectada (velocidade abaixo do limiar)")
            if not is_biomechanically_valid:
                failed = ", ".join(calib_eval.get("failed_subcriteria", [])) or "Abaixo do score mínimo"
                notes.append(f"Reprovado na calibração ({failed})")
            if not tech_matches:
                notes.append(f"Classificado como {detected_tech} em vez de {target_technique}")

        return CameraFrameEvidence(
            camera_id=camera_id,
            camera_label=camera_label,
            impact_frame=best_peak_f,
            timestamp=frame_to_timestamp(best_peak_f, fps),
            technique_detected=detected_tech if has_motion else None,
            is_confirmed=is_confirmed,
            confidence_score=confidence,
            wrist_velocity=max_vel,
            target_proximity=target_score * 100.0,
            posture_stability=posture_score * 100.0,
            fumikomi_sync=fumikomi_score * 100.0,
            fumikomi_offset_ms=fumikomi_offset_ms,
            zanshin_score=zanshin_score * 100.0,
            is_ippon=is_biomechanically_valid,
            failed_subcriteria=calib_eval.get("failed_subcriteria", []),
            diagnostic_report=diag_report,
            visibility_ok=True,
            notes="; ".join(notes),
            snapshot_frame=snapshot_frame,
        )

    def evaluate_multi_camera_strike(
        self,
        camera_histories: Sequence[Sequence[Pose]],
        camera_labels: Sequence[str],
        reference_cam_idx: int,
        impact_frame: int,
        technique: str,
        fps: float = 30.0,
        attacker_id: str = "KENSHI_AKA",
        attacker_name: str = "Kenshi Aka",
        snapshot_frames: Sequence[Any] | None = None,
    ) -> MultiCameraStrikeEvaluation:
        """Julgamento conjunto do golpe. ``reference_cam_idx`` não é usado (como no legado)."""
        num_cameras = len(camera_histories)
        required_quorum = calculate_required_quorum(num_cameras, self.profile_name)

        evidences: list[CameraFrameEvidence] = []
        for idx in range(num_cameras):
            label = camera_labels[idx] if idx < len(camera_labels) else f"Câmera {idx + 1}"
            snap = snapshot_frames[idx] if (snapshot_frames and idx < len(snapshot_frames)) else None
            evidences.append(
                self.evaluate_camera_evidence_in_window(
                    pose_history=camera_histories[idx],
                    camera_id=idx + 1,
                    camera_label=label,
                    center_frame=impact_frame,
                    fps=fps,
                    target_technique=technique,
                    window_size=self.sync_window_frames,
                    snapshot_frame=snap,
                )
            )

        confirming_cams = [ev for ev in evidences if ev.is_confirmed]
        num_confirming = len(confirming_cams)
        consensus_ratio = num_confirming / max(1, num_cameras)

        if confirming_cams:
            joint_score = float(np.mean([ev.confidence_score for ev in confirming_cams]))
        elif evidences:
            joint_score = float(np.mean([ev.confidence_score for ev in evidences]))
        else:
            joint_score = 0.0

        is_confirmed = num_confirming >= required_quorum and num_confirming > 0

        # MC2: câmeras em oclusão entram com 0 nas médias.
        avg_target = float(np.mean([ev.target_proximity for ev in evidences])) if evidences else 0.0
        avg_fumikomi = float(np.mean([ev.fumikomi_sync for ev in evidences])) if evidences else 0.0
        avg_posture = float(np.mean([ev.posture_stability for ev in evidences])) if evidences else 0.0
        avg_zanshin = float(np.mean([ev.zanshin_score for ev in evidences])) if evidences else 0.0
        avg_offset = float(np.mean([ev.fumikomi_offset_ms for ev in evidences])) if evidences else 0.0

        chosen_tech = "MEN"  # MC1: o legado lê um atributo inexistente e cai sempre em "MEN".
        joint_calib = self._evaluate(
            avg_target / 100.0, avg_fumikomi / 100.0, avg_posture / 100.0, avg_zanshin / 100.0, chosen_tech
        )
        is_overall_ippon = is_confirmed and joint_calib["is_valid"]
        ref_ts = frame_to_timestamp(impact_frame, fps)
        diag_report_text = reporter.generate_strike_report(
            event_info={"type": technique, "timestamp": ref_ts, "attacker_name": attacker_name},
            evaluation=joint_calib,
            fumikomi_offset_ms=avg_offset,
        )
        yuko_datotsu = {
            "is_valid": is_overall_ippon,
            "total_score": joint_calib["total_score"],
            "min_required": joint_calib["min_required"],
            "sub_scores": {
                "target_impact": round(avg_target, 1),
                "fumikomi_sync": round(avg_fumikomi, 1),
                "posture": round(avg_posture, 1),
                "zanshin": round(avg_zanshin, 1),
            },
            "fumikomi_offset_ms": round(avg_offset, 1),
            "failed_subcriteria": joint_calib.get("failed_subcriteria", []),
            "diagnostic_report": diag_report_text,
            "technique": reporter.format_strike_name(technique),
            "attacker_id": attacker_id,
            "attacker_name": attacker_name,
            "timestamp": ref_ts,
        }

        profile_title = self.profile_name.capitalize()
        if is_confirmed:
            decision_status = CONFIRMED_MULTICAM
            if num_cameras == 1:
                summary_text = (
                    f"🎯 GOLPE VALIDADO (CÂMERA ÚNICA): {technique} validado com confiança de {joint_score:.1f}% "
                    f"pelo modelo de treinamento ({profile_title})."
                )
            else:
                summary_text = (
                    f"🎯 GOLPE VALIDADO POR CONSENSO MULTI-CÂMERAS ({num_confirming}/{num_cameras} câmeras "
                    f"confirmaram {technique}, Quórum Requerido: {required_quorum}/{num_cameras}, "
                    f"Confiança Conjunta: {joint_score:.1f}%)."
                )
        elif num_cameras == 1:
            decision_status = REJECTED_NO_MOTION_OR_INVALID
            first_ev = evidences[0]
            note_reason = first_ev.notes if first_ev.notes else "Critérios não atingidos"
            summary_text = (
                f"⚠️ GOLPE REJEITADO (CÂMERA ÚNICA): {note_reason} pelo modelo de calibração ({profile_title})."
            )
        elif num_confirming == 1 and num_cameras > 1:
            decision_status = REJECTED_SINGLE_ANGLE
            summary_text = (
                f"⚠️ GOLPE REJEITADO (VISÃO UNILATERAL): Detectado apenas na Câmera {confirming_cams[0].camera_id}, "
                f"mas não confirmado nas demais {num_cameras - 1} câmeras "
                f"(Quórum exigido: {required_quorum}/{num_cameras})."
            )
        elif num_confirming < required_quorum:
            decision_status = REJECTED_INSUFFICIENT_CONSENSUS
            summary_text = (
                f"⚠️ GOLPE REJEITADO POR FALTA DE CONSENSO: Apenas {num_confirming}/{num_cameras} câmeras "
                f"confirmaram a técnica (Necessário pelo menos {required_quorum}/{num_cameras} para validação oficial)."
            )
        else:  # pragma: no cover - inalcançável: com 0 câmeras o quórum é 1, e 0 < 1 cai no ramo acima
            decision_status = OCCLUDED_OR_UNCERTAIN
            summary_text = "⚠️ GOLPE INCONCLUSIVO: Oclusão generalizada ou baixa visibilidade no conjunto de câmeras."

        return MultiCameraStrikeEvaluation(
            technique=technique,
            impact_frame_ref=impact_frame,
            timestamp_ref=ref_ts,
            attacker_id=attacker_id,
            attacker_name=attacker_name,
            num_active_cameras=num_cameras,
            num_confirming_cameras=num_confirming,
            required_quorum=required_quorum,
            consensus_ratio=consensus_ratio,
            is_strike_confirmed=is_confirmed,
            joint_score=joint_score,
            decision_status=decision_status,
            camera_evidences=evidences,
            summary_text=summary_text,
            yuko_datotsu_analysis=yuko_datotsu,
        )

    def evaluate_live_step(
        self,
        live_pose_histories: Sequence[Sequence[Pose]],
        camera_configs: Sequence[Mapping[str, Any]],
        current_fps: float = 30.0,
        current_frame_idx: int = 0,
        latest_frames: Sequence[Any] | None = None,
    ) -> MultiCameraStrikeEvaluation | None:
        """Passo ao vivo: a primeira câmera com golpe recente dispara a fusão, fora do intervalo."""
        num_cameras = len(live_pose_histories)
        if num_cameras == 0:
            return None
        if current_frame_idx - self.last_confirmed_frame < self.cooldown_frames:
            return None

        camera_labels = [cfg.get("label", f"Câmera {i + 1}") for i, cfg in enumerate(camera_configs)]
        for k in range(num_cameras):
            hist_k = live_pose_histories[k]
            if len(hist_k) < LIVE_MIN_FRAMES:
                continue
            recent_slice = list(hist_k[-LIVE_RECENT_FRAMES:])
            detected_strikes = self.event_spotter.detect_strikes(recent_slice, fps=current_fps)  # type: ignore[arg-type]
            if detected_strikes:
                last_strike = detected_strikes[-1]
                global_impact = len(hist_k) - (LIVE_RECENT_FRAMES - last_strike.impact_frame)
                multicam_eval = self.evaluate_multi_camera_strike(
                    camera_histories=live_pose_histories,
                    camera_labels=camera_labels,
                    reference_cam_idx=k,
                    impact_frame=global_impact,
                    technique=last_strike.type,
                    fps=current_fps,
                    attacker_id=last_strike.attacker_id,
                    attacker_name=last_strike.attacker_name,
                    snapshot_frames=latest_frames,
                )
                # O legado marca o intervalo depois de qualquer avaliação, confirmada ou não.
                self.last_confirmed_frame = current_frame_idx
                return multicam_eval
        return None
