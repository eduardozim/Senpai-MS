"""Modo treino de ponta a ponta: vídeo → pose → vários praticantes → análise → documento (#25).

``track_training`` usa o rastreador do modo explícito (``reid.TrainingTracker``): só pontos
observados, sem Re-ID automático e com as religações registradas. A imagem só serve à assinatura
numérica de aparência (sugestões de junção) e não é guardada. Cada posição mantém o índice e o
instante reais do frame.

O documento ``training-analysis.v1`` não tem nome de arquivo, imagens, nomes de pessoas nem veredito.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from senpai_schemas import TRAINING_ANALYSIS_V1, ModelInfo, PoseFrame

from ..legacy_adapter import frame_to_legacy
from ..measured import Measurement, observed
from ..pipeline.match import CancelLike, FrameLike, PipelineError, PoseEstimator
from ..pipeline.result import READ_FIELDS
from ..reid.measured import KenshiSummary, MergeSuggestion, ReassociationEvent, TrainingTracker
from .measured import MANUAL, KenshiTraining, Pillar, TrainingAnalysis, analyze_training, segments_from_ms

PILLAR_RULES = "legado v0.4.2.0"


@dataclass(frozen=True)
class TrackedTraining:
    """Praticantes rastreados, sem imagens. Posição ``p`` = ``p``-ésimo frame entregue."""

    source_id: str
    width: int
    height: int
    model: ModelInfo
    frame_indices: Tuple[int, ...]
    timestamps_ms: Tuple[float, ...]
    histories: Mapping[str, Tuple[Optional[Mapping[str, Any]], ...]]
    summary: Tuple[KenshiSummary, ...]
    reassociations: Tuple[ReassociationEvent, ...]
    merge_suggestions: Tuple[MergeSuggestion, ...]
    unpositioned_candidates: int

    def __len__(self) -> int:
        return len(self.frame_indices)


def track_training(
    batches: Iterable[Sequence[FrameLike]],
    estimator: PoseEstimator,
    source_id: str,
    fps: float,
    cancel: Optional[CancelLike] = None,
    progress: Optional[Callable[[int], None]] = None,
) -> TrackedTraining:
    """Pose, adaptador (só pontos observados) e rastreamento de vários praticantes, lote a lote."""
    tracker = TrainingTracker(fps)
    indices: List[int] = []
    stamps: List[float] = []
    first: Optional[PoseFrame] = None
    for batch in batches:
        if cancel is not None:
            cancel.raise_if_cancelled(len(indices))
        if not batch:
            continue
        poses = estimator.predict(
            [f.image for f in batch], source_id, [f.index for f in batch], [f.timestamp_ms for f in batch]
        )
        if len(poses) != len(batch):
            raise PipelineError("estimador_inconsistente", f"{len(poses)} poses para {len(batch)} frames")
        for frame, pose in zip(batch, poses):
            if pose.frame_index != frame.index:
                raise PipelineError("estimador_inconsistente", f"frame {frame.index} recebeu {pose.frame_index}")
            if first is None:
                first = pose
            candidates = [observed(c.landmarks, c.synthesized) for c in frame_to_legacy(pose)]
            tracker.process_frame([c for c in candidates if c], len(indices), frame=frame.image)
            indices.append(frame.index)
            stamps.append(frame.timestamp_ms)
        if progress is not None:
            progress(len(indices))
    if first is None:
        raise PipelineError("sem_frames")
    n = len(indices)
    histories = {k: tuple(tracker.history(k, n)) for k in tracker.tracks}
    return TrackedTraining(
        source_id, first.width, first.height, first.model, tuple(indices), tuple(stamps), histories,
        tuple(tracker.summary()), tuple(tracker.reassociation_events), tuple(tracker.merge_suggestions()),
        tracker.unpositioned_candidates,
    )


# --- Documento ------------------------------------------------------------------------------------

def _instant(tracked: TrackedTraining, position: int) -> Dict[str, Any]:
    return {"frame": tracked.frame_indices[position], "timestamp_ms": tracked.timestamps_ms[position]}


def _measurement(m: Measurement) -> Dict[str, Any]:
    return {"value": m.value, "reason": m.reason}


def _pillar(p: Pillar) -> Dict[str, Any]:
    return {"score": p.score, "reason": p.reason,
            "submetrics": {name: _measurement(m) for name, m in p.submetrics.items()}}


def _kenshi(tracked: TrackedTraining, k: KenshiTraining) -> Dict[str, Any]:
    return {
        "kenshi_id": k.kenshi_id,
        "observed_frames": k.observed_frames,
        "presence_s": k.presence_s,
        "cadence_cpm": k.cadence_cpm,
        "interval_std_s": k.interval_std_s,
        "overall": k.overall,
        "pillars": {"movimentacao": _pillar(k.movimentacao), "precisao": _pillar(k.precisao),
                    "constancia": _pillar(k.constancia)},
        "repetitions": [{
            **_instant(tracked, r.strike.impact_frame),
            "strike_type": r.strike.strike_type,
            "type_reason": r.strike.type_reason,
            "center": r.center,
            "target": r.target,
            "posture": r.posture,
            "furikaburi": r.furikaburi,
            "kikentai_ms": r.kikentai_ms,
            "kikentai": r.kikentai,
        } for r in k.repetitions],
    }


def _flags(analysis: TrainingAnalysis, read: Any) -> List[str]:
    flags = []
    if read.status == "INCOMPLETO":
        flags.append("leitura_incompleta")
    if read.variable_fps:
        flags.append("fps_variavel")
    if all(s.segment.modality_key is None for s in analysis.segments):
        flags.append("modalidade_nao_informada")
    return flags


def training_document(analysis: TrainingAnalysis, tracked: TrackedTraining, read: Any,
                      video_sha256: Optional[str]) -> Dict[str, Any]:
    """Documento ``training-analysis.v1``. ``read`` é o ``ReadReport`` da leitura do vídeo."""
    segments = analysis.segments
    if analysis.modality_key is not None:
        modality = {"key": analysis.modality_key, "source": MANUAL if len(segments) == 1 else "POR_TRECHO"}
    elif any(s.segment.modality_key for s in segments):
        modality = {"key": None, "source": "POR_TRECHO"}
    else:
        modality = {"key": None, "source": "NAO_INFORMADA"}
    return {
        "schema_version": TRAINING_ANALYSIS_V1,
        "source_id": tracked.source_id,
        "video": {"sha256": video_sha256, "width": tracked.width, "height": tracked.height},
        "read": {name: getattr(read, name) for name in READ_FIELDS},
        "fps": analysis.fps,
        "pose_model": {"name": tracked.model.name, "weights_sha256": tracked.model.weights_sha256},
        "pillar_rules": {"source": PILLAR_RULES, "calibrated": False},
        "flags": _flags(analysis, read),
        "modality": modality,
        "suggestion": {
            "method": "regra_fixa_legado",
            "calibrated": False,
            "has_sonkyo": analysis.suggestion.has_sonkyo,
            "segments": [{"start": _instant(tracked, a), "last": _instant(tracked, b - 1), "modality_key": key}
                         for a, b, key in analysis.suggestion.segments],
        },
        "tracking": {
            "frames": len(tracked),
            "kenshis": [{"kenshi_id": s.kenshi_id, "first": _instant(tracked, s.first_frame),
                         "last": _instant(tracked, s.last_frame), "observed_frames": s.presence_frames,
                         "reassociations": s.reassociations, "left_scene": s.left_scene} for s in tracked.summary],
            "reassociations": [{"kenshi_id": e.kenshi_id, "at": _instant(tracked, e.frame_index),
                                "gap_ms": e.gap_ms, "distance": e.distance} for e in tracked.reassociations],
            "merge_suggestions": [{"earlier_id": m.earlier_id, "later_id": m.later_id, "appearance_score": m.score,
                                   "gap_ms": m.gap_ms, "calibrated": m.calibrated}
                                  for m in tracked.merge_suggestions],
            "unpositioned_candidates": tracked.unpositioned_candidates,
        },
        "kenshis": [_kenshi(tracked, k) for k in analysis.kenshis],
        "segments": [{
            "index": i,
            "start": _instant(tracked, s.segment.start),
            "last": _instant(tracked, s.segment.end - 1),
            "modality_key": s.segment.modality_key,
            "source": s.segment.source,
            "kenshis": [_kenshi(tracked, k) for k in s.kenshis],
        } for i, s in enumerate(segments)],
        "blocks": [{
            "modality_key": b.modality_key,
            "segment_indexes": list(b.segment_indexes),
            "frames": b.frames,
            "kenshis": [_kenshi(tracked, k) for k in b.kenshis],
        } for b in analysis.blocks],
    }


# --- Vídeo inteiro ------------------------------------------------------------------------------

def analyze_training_video(
    path: Any,
    estimator: PoseEstimator,
    *,
    modality_key: Optional[str] = None,
    segments_ms: Optional[Sequence[Tuple[float, float, str]]] = None,
    source_id: Optional[str] = None,
    batch_size: int = 16,
    frame_step: int = 1,
    cancel: Optional[CancelLike] = None,
    progress: Optional[Callable[[int], None]] = None,
    capture_factory: Optional[Callable[..., Any]] = None,
) -> dict:
    """Lê o vídeo, analisa o treino e devolve o documento ``training-analysis.v1``.

    ``segments_ms``: trechos ``(início, fim, modalidade)`` em ms do vídeo. O rastreador usa o fps
    do arquivo dividido pelo passo de leitura (como o legado); a análise usa o fps medido nos frames entregues. Cancelamento
    levanta ``senpai_video_engine.Cancelled``.
    """
    from senpai_video_engine import VideoReader, file_sha256

    sha = file_sha256(path, cancel)  # type: ignore[arg-type]
    kwargs = {"capture_factory": capture_factory} if capture_factory is not None else {}
    with VideoReader(path, batch_size=batch_size, frame_step=frame_step, cancel=cancel, **kwargs) as reader:  # type: ignore[arg-type]
        container_fps = reader.metadata.container_fps
        if container_fps is None:
            raise PipelineError("fps_indisponivel", "o arquivo não informa o fps")
        tracked = track_training(reader.batches(), estimator, source_id or sha, container_fps / frame_step,
                                 cancel=cancel, progress=progress)
    report = reader.report
    assert report is not None and report.fps is not None  # com fps no arquivo, o relatório tem fps
    if cancel is not None:
        cancel.raise_if_cancelled(len(tracked))
    if not tracked.histories:
        raise PipelineError("sem_praticantes", "nenhuma pessoa foi rastreada no vídeo")
    segments = segments_from_ms(tracked.timestamps_ms, segments_ms) if segments_ms else None
    analysis = analyze_training(tracked.histories, report.fps, modality_key, segments)
    return training_document(analysis, tracked, report, sha)
