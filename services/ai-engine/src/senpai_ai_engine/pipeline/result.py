"""Documentos ``strike-evaluation.v2`` e ``match-analysis.v1`` a partir de ``MatchAnalysis``.

Só dados de análise: sem nome de arquivo, imagens, nomes de pessoas ou quem aprovou o perfil.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Optional

import senpai_kendo_rules as kr
from senpai_schemas import MATCH_ANALYSIS_V1, STRIKE_EVALUATION_V2

from ..sonkyo.measured import SonkyoSpan
from ..strikes.measured import DetectedStrike
from .match import MatchAnalysis, StrikeAnalysis, track_counts

ATTACKERS = {"KENSHI_AKA": "AKA", "KENSHI_SHIRO": "SHIRO"}
INDETERMINADO = "INDETERMINADO"

READ_FIELDS = (
    "status", "reason", "frames_kept", "frames_consumed", "container_frame_count", "frame_step", "fps",
    "fps_source", "container_fps", "variable_fps", "first_timestamp_ms", "last_timestamp_ms",
)


def _instant(analysis: MatchAnalysis, position: int) -> Dict[str, Any]:
    return {"frame": analysis.frame(position), "timestamp_ms": analysis.timestamp_ms(position)}


def _spans(analysis: MatchAnalysis, strike: DetectedStrike) -> tuple:
    positions = (strike.start_frame, strike.impact_frame, strike.end_frame)
    keys = ("start", "impact", "end")
    frames = {k: analysis.frame(p) for k, p in zip(keys, positions)}
    stamps = {k: analysis.timestamp_ms(p) for k, p in zip(keys, positions)}
    return frames, stamps


def evaluation_id(source_id: str, strike: DetectedStrike, frame_index: int) -> str:
    return f"{source_id}:{ATTACKERS[strike.attacker_id]}:{frame_index}"


def strike_document(analysis: MatchAnalysis, item: StrikeAnalysis) -> Dict[str, Any]:
    """Documento ``strike-evaluation.v2`` de um golpe avaliado."""
    mm, verdict = item.multimodal, item.verdict
    frames, stamps = _spans(analysis, item.strike)
    measurements = {
        "target_impact": (mm.collision.score, mm.collision.reason),
        "fumikomi_sync": (item.fumikomi.value, item.fumikomi.reason),
        "posture": (item.posture.value, item.posture.reason),
        "zanshin": (item.zanshin.value, item.zanshin.reason),
        "hasuji": (mm.hasuji.value, mm.hasuji.reason),
        "seme": (mm.seme.score, mm.seme.reason),
    }
    return {
        "schema_version": STRIKE_EVALUATION_V2,
        "evaluation_id": evaluation_id(analysis.tracked.source_id, item.strike, frames["impact"]),
        "source_id": analysis.tracked.source_id,
        "strike_type": item.strike.strike_type,
        "attacker_id": ATTACKERS[item.strike.attacker_id],
        "frames": frames,
        "timestamps_ms": stamps,
        "fps": analysis.fps,
        "pillars": {k: v for k, (v, _) in measurements.items()},
        "unmeasured": {k: reason for k, (v, reason) in measurements.items() if v is None},
        "approximated": list(item.approximated),
        "decision": {
            "status": verdict["status"],
            "is_valid": verdict["is_valid"],
            "total_score": verdict["total_score"],
            "min_total": verdict["min_total"],
            "probability": verdict["probability"],
            "failed": list(verdict["failed"]),
            "is_ku_totsu": verdict["is_ku_totsu"],
            "contact_valid": verdict["contact_valid"],
            "notes": list(verdict["notes"]),
        },
        "provenance": {
            "rules_version": kr.__version__,
            "profile": analysis.profile.key,
            "profile_version": analysis.profile.version,
            "pose_model_sha256": analysis.tracked.model.weights_sha256,
        },
        "evidence": {"maai_3d": verdict["maai_3d"], "ku_totsu_threshold": verdict["ku_totsu_threshold"]},
    }


def strike_context(item: StrikeAnalysis) -> Dict[str, Any]:
    """Medidas que não são pilares (S7, M3, M5, M7, contra-ataque, Action Spotting, câmera)."""
    mm = item.multimodal
    return {
        "simultaneous": item.strike.simultaneous,
        "peak_wrist_displacement": item.strike.peak_velocity,
        "maai_2d": mm.collision.maai_2d,
        "ku_totsu_limit_2d": mm.collision.ku_totsu_limit,
        "kensen_source": mm.collision.kensen_source,
        "seme": {
            "status": mm.seme.status,
            "score": mm.seme.score,
            "reason": mm.seme.reason,
            "displacement": mm.seme.displacement,
        },
        "counterattack": {
            "is_counterattack": mm.counterattack.is_counterattack,
            "waza_type": mm.counterattack.waza_type,
            "reason": mm.counterattack.reason,
        },
        "action": {
            "rule": mm.action.rule,
            "max_wrist_velocity": mm.action.max_wrist_velocity,
            "suppress": mm.action.suppress,
        },
        "camera": {
            "angle_deg": mm.camera_angle.angle_deg,
            "category": mm.camera_angle.category,
            "method": mm.camera_angle.method,
            "reason": mm.camera_angle.reason,
            "feedback": list(mm.framing.get("feedback", [])),
        },
        "fumikomi_offset_ms": item.fumikomi.detail["offset_ms"] if item.fumikomi.measured else None,  # type: ignore[index]
    }


def _span(analysis: MatchAnalysis, span: Optional[SonkyoSpan]) -> Optional[Dict[str, Any]]:
    if span is None:
        return None
    return {
        "start": _instant(analysis, span.start_frame),
        "end": _instant(analysis, span.end_frame),
        "score": span.score,
        "source": span.source,
    }


def _flags(analysis: MatchAnalysis, read: Any) -> list:
    flags = []
    if read.status == "INCOMPLETO":
        flags.append("leitura_incompleta")
    if read.variable_fps:
        flags.append("fps_variavel")
    status = analysis.bounds.status
    if status == "NAO_DETECTADO":
        flags.append("limites_nao_detectados")
    elif status == "PARCIAL":
        flags.append("limites_parciais")
    return flags


def match_document(analysis: MatchAnalysis, read: Any, video_sha256: Optional[str]) -> Dict[str, Any]:
    """Documento ``match-analysis.v1``. ``read`` é o ``ReadReport`` da leitura do vídeo."""
    tracked, bounds = analysis.tracked, analysis.bounds
    strikes = [{"evaluation": strike_document(analysis, s), "context": strike_context(s)} for s in analysis.strikes]
    undetermined = []
    for strike in analysis.undetermined:
        frames, stamps = _spans(analysis, strike)
        undetermined.append({
            "attacker_id": ATTACKERS[strike.attacker_id],
            "frames": frames,
            "timestamps_ms": stamps,
            "reason": strike.type_reason,
            "simultaneous": strike.simultaneous,
        })
    by_status = Counter(s["evaluation"]["decision"]["status"] for s in strikes)
    return {
        "schema_version": MATCH_ANALYSIS_V1,
        "source_id": tracked.source_id,
        "video": {"sha256": video_sha256, "width": tracked.width, "height": tracked.height},
        "read": {name: getattr(read, name) for name in READ_FIELDS},
        "fps": analysis.fps,
        "pose_model": {"name": tracked.model.name, "weights_sha256": tracked.model.weights_sha256},
        "profile": {
            "key": analysis.profile.key,
            "version": analysis.profile.version,
            "approved_at": analysis.profile.approved_at,
        },
        "rules_version": kr.__version__,
        "flags": _flags(analysis, read),
        "tracking": {
            "frames": len(tracked),
            "aka": track_counts(tracked.aka),
            "shiro": track_counts(tracked.shiro),
        },
        "bounds": {
            "status": bounds.status,
            "initial": _span(analysis, bounds.initial),
            "final": _span(analysis, bounds.final),
            "match_start": _instant(analysis, bounds.match_start_frame),
            "match_end": _instant(analysis, bounds.match_end_frame),
            "measured_frames": bounds.measured_frames,
        },
        "strikes": strikes,
        "undetermined": undetermined,
        "counts": {
            kr.VALIDO: by_status[kr.VALIDO],
            kr.INVALIDO: by_status[kr.INVALIDO],
            kr.INCONCLUSIVO: by_status[kr.INCONCLUSIVO],
            INDETERMINADO: len(undetermined),
        },
    }


__all__ = ["ATTACKERS", "INDETERMINADO", "evaluation_id", "match_document", "strike_context", "strike_document"]
