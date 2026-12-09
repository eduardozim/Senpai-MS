"""Rastreamento e re-identificação de praticantes no modo treino. Requer numpy, opencv e scipy."""

from .measured import (
    KenshiSummary,
    MergeSuggestion,
    ReassociationEvent,
    TrainingTracker,
    measured_biometrics,
    measured_snapshot,
)
from .signature import KenshiAppearanceSignature, KenshiAppearanceSnapshot, KenshiReIDExtractor
from .training_tracker import TrainingMultiKenshiTracker, TrainingTrackState

__all__ = [
    "KenshiAppearanceSignature",
    "KenshiAppearanceSnapshot",
    "KenshiReIDExtractor",
    "KenshiSummary",
    "MergeSuggestion",
    "ReassociationEvent",
    "TrainingMultiKenshiTracker",
    "TrainingTrackState",
    "TrainingTracker",
    "measured_biometrics",
    "measured_snapshot",
]
