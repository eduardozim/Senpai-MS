"""Rastreamento de combatentes (Aka/Shiro) e do shinai. Requer o extra ``vision``.

``marked`` segue os dois lutadores que uma pessoa marcou, só no laboratório de IA (F09 entrega 3, #310).
"""

from .combatant import (
    CombatantProfile,
    CombatantTracker,
    Discarded,
    TrackedPose,
    TrackFrame,
    interpolate_track,
)
from .marked import FollowedFrame, MarkedTracker
from .shinai import ShinaiTracker

__all__ = [
    "CombatantProfile",
    "CombatantTracker",
    "Discarded",
    "FollowedFrame",
    "MarkedTracker",
    "ShinaiTracker",
    "TrackFrame",
    "TrackedPose",
    "interpolate_track",
]
