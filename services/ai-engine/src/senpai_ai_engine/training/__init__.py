"""Análise do modo treino (#25). Requer o extra ``vision``; vídeo inteiro, também o ``video``.

- ``measured``: modo explícito (modalidade informada, repetições sem veredito, pilares medidos).
- ``legacy``: a mesma análise idêntica ao legado, para equivalência (AC-01).
- ``diagnosis``: diagnóstico pedagógico (achados, pontos fortes, exercícios do catálogo, plano e metas).
- ``video``: pose → rastreamento de vários praticantes → análise → ``training-analysis.v1``.
"""

from .diagnosis import (
    Catalog,
    Diagnosis,
    Exercise,
    Finding,
    Goal,
    Moment,
    Strength,
    Unmeasured,
    build_diagnosis,
    catalog_from_document,
    diagnose,
    load_catalog,
)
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
    "Catalog",
    "Diagnosis",
    "Exercise",
    "Finding",
    "Goal",
    "KenshiTraining",
    "Modality",
    "Moment",
    "Pillar",
    "Repetition",
    "Segment",
    "SegmentResult",
    "Strength",
    "Suggestion",
    "TrackedTraining",
    "TrainingAnalysis",
    "Unmeasured",
    "analyze_session_legacy",
    "analyze_training",
    "analyze_training_legacy",
    "analyze_training_video",
    "build_diagnosis",
    "catalog_from_document",
    "diagnose",
    "detect_modality",
    "kenshi_training",
    "load_catalog",
    "segments_from_ms",
    "suggest_modality",
    "track_training",
    "training_document",
    "validate_segments",
]
