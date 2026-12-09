"""Golpes de uma luta: combinação dos golpes de Aka e Shiro.

Origem: legacy/streamlit/src/pipeline.py:512-544 (``SenpaiPipeline``, etapa 4), portado sem
alteração de comportamento:

- só golpes entre o Sonkyō inicial e o final (``start_bound``/``end_bound``);
- Shiro só é analisado se tiver ao menos 15 frames com pose;
- um golpe de Shiro a menos de 16 frames de um de Aka é descartado (achado S7: Aka sempre
  prevalece);
- resultado em ordem cronológica de impacto.

A versão com as regras aprovadas em 2026-12-09 é ``strikes.measured.detect_match_strikes_measured``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from .spotter import EventSpotter, StrikeEvent

SHIRO_MIN_POSE_FRAMES = 15
AKA_SHIRO_DEDUP_FRAMES = 16

Pose = Optional[Dict[str, Any]]


def detect_match_strikes(
    aka_history: Sequence[Pose],
    shiro_history: Sequence[Pose],
    fps: float,
    start_bound: int,
    end_bound: int,
    spotter: Optional[EventSpotter] = None,
) -> List[StrikeEvent]:
    spotter = spotter or EventSpotter()
    all_raw: List[StrikeEvent] = list(spotter.detect_strikes(
        list(aka_history), fps=fps, start_bound_frame=start_bound, end_bound_frame=end_bound,
        attacker_id="KENSHI_AKA", attacker_name="Kenshi Aka (Vermelho)", filter_out_of_bounds=True,
    ))
    if len([p for p in shiro_history if p]) >= SHIRO_MIN_POSE_FRAMES:
        shiro = spotter.detect_strikes(
            list(shiro_history), fps=fps, start_bound_frame=start_bound, end_bound_frame=end_bound,
            attacker_id="KENSHI_SHIRO", attacker_name="Kenshi Shiro (Branco)", filter_out_of_bounds=True,
        )
        for s_ev in shiro:
            if not any(abs(s_ev.impact_frame - a_ev.impact_frame) < AKA_SHIRO_DEDUP_FRAMES for a_ev in all_raw):
                all_raw.append(s_ev)
    all_raw.sort(key=lambda ev: ev.impact_frame)
    return all_raw
