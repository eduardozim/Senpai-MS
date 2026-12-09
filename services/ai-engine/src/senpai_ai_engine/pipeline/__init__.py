"""Análise de luta de ponta a ponta (#25). Requer os extras ``vision`` e, para vídeo, ``video``.

- ``match``: modo explícito (pose → rastreamento → Sonkyō → golpes → multimodal → pilares →
  veredito), com as regras aprovadas.
- ``legacy_match``: a mesma composição idêntica ao legado, para equivalência (AC-01).
- ``result``: documentos ``strike-evaluation.v2`` e ``match-analysis.v1``.
"""

from .legacy_match import analyze_histories_legacy, evaluate_event_legacy
from .match import (
    MatchAnalysis,
    PipelineError,
    StrikeAnalysis,
    TrackedVideo,
    analyze_tracks,
    analyze_video,
    evaluate_strike_measured,
    track_counts,
    track_video,
)
from .result import match_document, strike_context, strike_document

__all__ = [
    "MatchAnalysis",
    "PipelineError",
    "StrikeAnalysis",
    "TrackedVideo",
    "analyze_histories_legacy",
    "analyze_tracks",
    "analyze_video",
    "evaluate_event_legacy",
    "evaluate_strike_measured",
    "match_document",
    "strike_context",
    "strike_document",
    "track_counts",
    "track_video",
]
