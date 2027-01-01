"""Detecção de golpes (etapa 1 do detector do legado e filtro de falsos disparos). Requer numpy."""

from .action import TemporalActionSpotter
from .impact import ImpactPoint, impact_point
from .match import detect_match_strikes
from .measured import (
    ActionCheck,
    DetectedStrike,
    Timing,
    detect_match_strikes_measured,
    detect_strikes_measured,
)
from .spotter import EventSpotter, StrikeEvent

__all__ = [
    "ActionCheck",
    "DetectedStrike",
    "EventSpotter",
    "ImpactPoint",
    "StrikeEvent",
    "TemporalActionSpotter",
    "Timing",
    "detect_match_strikes",
    "detect_match_strikes_measured",
    "detect_strikes_measured",
    "impact_point",
]
