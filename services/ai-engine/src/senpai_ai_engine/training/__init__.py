"""Análise do modo treino (#25). Requer o extra ``vision``; vídeo inteiro, também o ``video``.

- ``measured``: modo explícito (modalidade informada, repetições sem veredito, pilares medidos).
- ``legacy``: a mesma análise idêntica ao legado, para equivalência (AC-01).
- ``video``: pose → rastreamento de vários praticantes → análise → ``training-analysis.v1``.
"""

from .legacy import analyze_session_legacy, analyze_training_legacy, detect_modality
from .measured import (
    Block,
    KenshiTraining,
    Pillar,
    Repetition,
    Segment,
    SegmentResult,
    Suggestion,
    TrainingAnalysis,
    analyze_training,
    kenshi_training,
    segments_from_ms,
    suggest_modality,
    validate_segments,
)
from .modalities import FUMIKOMI_MODALITIES, MODALITIES, Modality
from .video import TrackedTraining, analyze_training_video, track_training, training_document

__all__ = [
    "FUMIKOMI_MODALITIES",
    "MODALITIES",
    "Block",
    "KenshiTraining",
    "Modality",
    "Pillar",
    "Repetition",
    "Segment",
    "SegmentResult",
    "Suggestion",
    "TrackedTraining",
    "TrainingAnalysis",
    "analyze_session_legacy",
    "analyze_training",
    "analyze_training_legacy",
    "analyze_training_video",
    "detect_modality",
    "kenshi_training",
    "segments_from_ms",
    "suggest_modality",
    "track_training",
    "training_document",
    "validate_segments",
]
