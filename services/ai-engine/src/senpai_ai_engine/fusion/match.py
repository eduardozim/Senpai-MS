"""Análise fundida de uma luta gravada por 2 a 4 câmeras (F08-05a, #219; decisões F1 a F7, aprovadas em 2026-12-24).

O legado só funde ao vivo (``evaluate_live_step``). Para os vídeos gravados, a orquestração aprovada (F4) é:

- cada câmera já tem a sua análise (``MatchAnalysis``), com Aka e Shiro do rastreamento e, se houver, da correção;
- os golpes detectados em cada câmera, inclusive os de tipo indeterminado, viram candidatos, com o instante no tempo
  comum da sessão (``CameraTrack.time_of``: posição do quadro, fps medido e deslocamento manual da câmera);
- os candidatos são percorridos em ordem de tempo; o primeiro dispara ``fusion.measured.fuse`` com as trilhas do
  mesmo lado em todas as câmeras;
- um candidato a menos de 666 ms (``COOLDOWN_MS``) da última fusão é absorvido por ela, qualquer que seja o lado:
  é o intervalo do modo ao vivo do legado. Dois golpes de lados diferentes nesse intervalo (aiuchi) dão um golpe
  fundido só, como no legado ao vivo.

Quórum, janela, intervalo e limiares não mudam (II3); o perfil da fusão é a chave do perfil aprovado (F7). Nada aqui
é Ippon (FU6).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import senpai_kendo_rules as kr

from ..measured import Measurement, observed_track
from ..pipeline.match import MatchAnalysis
from ..strikes.measured import AKA, SHIRO
from .measured import COOLDOWN_MS, PILLARS, WINDOW_MS, CameraTrack, CameraVerdict, FusedStrike, fuse, velocity_threshold

FUSED_MATCH_ANALYSIS_V1 = "fused-match-analysis.v1"
ATTACKERS = {AKA: "AKA", SHIRO: "SHIRO"}
MIN_CAMERAS = 2
MAX_CAMERAS = 4


@dataclass(frozen=True)
class FusionSource:
    """Uma câmera da luta: a análise dela e o que identifica o vídeo, a análise e o ajuste usado."""

    camera_id: str                 # o id do vídeo
    label: str                     # o número do ângulo na grade
    analysis: MatchAnalysis
    offset_ms: float = 0.0
    analysis_id: str | None = None
    video_sha256: str | None = None
    sides_swapped: bool = False


@dataclass(frozen=True)
class Candidate:
    camera_id: str
    attacker_id: str
    strike_type: str | None
    frame: int                     # posição do quadro de impacto na câmera
    time_ms: float                 # instante no tempo comum
    within_bounds: bool


@dataclass(frozen=True)
class FusedMatchStrike:
    trigger: Candidate
    absorbed: tuple[Candidate, ...]
    result: FusedStrike


@dataclass(frozen=True)
class FusedMatch:
    sources: tuple[FusionSource, ...]
    profile: kr.ProfileVersion
    profile_name: str
    strikes: tuple[FusedMatchStrike, ...]


def _tracks(sources: Sequence[FusionSource]) -> dict[str, list[CameraTrack]]:
    tracks: dict[str, list[CameraTrack]] = {AKA: [], SHIRO: []}
    for source in sources:
        tracked = source.analysis.tracked
        for side, timeline in ((AKA, tracked.aka), (SHIRO, tracked.shiro)):
            poses = [observed_track(tp) for tp in timeline]
            tracks[side].append(CameraTrack(source.camera_id, source.label, poses, source.analysis.fps, source.offset_ms))
    return tracks


def candidates(sources: Sequence[FusionSource]) -> list[Candidate]:
    """Os golpes detectados em cada câmera, no tempo comum, em ordem (empate: a ordem das câmeras)."""
    found: list[tuple[float, int, Candidate]] = []
    for order, source in enumerate(sources):
        track = CameraTrack(source.camera_id, source.label, (), source.analysis.fps, source.offset_ms)
        detected = [s.strike for s in source.analysis.strikes] + list(source.analysis.undetermined)
        for strike in detected:
            time_ms = track.time_of(strike.impact_frame)
            found.append((time_ms, order, Candidate(
                source.camera_id, strike.attacker_id, strike.strike_type, strike.impact_frame, time_ms,
                strike.within_bounds,
            )))
    found.sort(key=lambda item: (item[0], item[1]))
    return [candidate for _, _, candidate in found]


def fuse_match(sources: Sequence[FusionSource], profile: kr.ProfileVersion) -> FusedMatch:
    """Golpes fundidos da luta (F4), com o perfil aprovado (F7)."""
    if not MIN_CAMERAS <= len(sources) <= MAX_CAMERAS:
        raise ValueError(f"a análise fundida exige de {MIN_CAMERAS} a {MAX_CAMERAS} câmeras")
    if len({s.camera_id for s in sources}) != len(sources):
        raise ValueError("câmera repetida")
    if not isinstance(profile, kr.ProfileVersion):
        raise TypeError("profile deve ser um ProfileVersion aprovado (#17)")
    profile_name = profile.key
    velocity_threshold(profile_name)  # perfil sem quórum de fusão é recusado
    tracks = _tracks(sources)
    strikes: list[FusedMatchStrike] = []
    trigger: Candidate | None = None
    absorbed: list[Candidate] = []
    result: FusedStrike | None = None
    for candidate in candidates(sources):
        if trigger is not None and candidate.time_ms - trigger.time_ms < COOLDOWN_MS:
            absorbed.append(candidate)
            continue
        if trigger is not None and result is not None:
            strikes.append(FusedMatchStrike(trigger, tuple(absorbed), result))
        trigger, absorbed = candidate, []
        result = fuse(
            tracks[candidate.attacker_id], candidate.time_ms, candidate.strike_type, profile, profile_name,
            candidate.attacker_id,
        )
    if trigger is not None and result is not None:
        strikes.append(FusedMatchStrike(trigger, tuple(absorbed), result))
    return FusedMatch(tuple(sources), profile, profile_name, tuple(strikes))


# --- Documento fused-match-analysis.v1 --------------------------------------------------------------------------

def _number(value: float | None) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value):
        raise ValueError("valor não finito no documento")
    return float(value)


def _measurement(measurement: Measurement | None) -> dict[str, Any] | None:
    if measurement is None:
        return None
    return {
        "value": _number(measurement.value),
        "reason": measurement.reason,
        "approximation": measurement.approximation,
    }


def _evaluation(evaluation: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if evaluation is None:
        return None
    return {
        "status": evaluation["status"],
        "failed": list(evaluation["failed"]),
        "total_score": _number(evaluation["total_score"]),
        "unmeasured": list(evaluation["unmeasured"]),
        "strike_type": evaluation["strike_type"],
    }


def _camera(verdict: CameraVerdict) -> dict[str, Any]:
    return {
        "camera_id": verdict.camera_id,
        "status": verdict.status,
        "reason": verdict.reason,
        "window": None if verdict.window is None else list(verdict.window),
        "observed_frames": verdict.observed_frames,
        "impact_frame": verdict.impact_frame,
        "impact_ms": _number(verdict.impact_ms),
        "peak_velocity": _number(verdict.peak_velocity),
        "velocity_threshold": _number(verdict.velocity_threshold),
        "technique": verdict.technique,
        "technique_reason": verdict.technique_reason,
        "technique_matches": verdict.technique_matches,
        "pillars": {
            name: _measurement(getattr(verdict, attr))
            for name, attr in zip(PILLARS, ("target", "fumikomi", "posture", "zanshin"), strict=True)
        },
        "evaluation": _evaluation(verdict.evaluation),
        "pillars_valid": verdict.pillars_valid,
    }


def _candidate(candidate: Candidate) -> dict[str, Any]:
    return {
        "camera_id": candidate.camera_id,
        "attacker_id": ATTACKERS[candidate.attacker_id],
        "strike_type": candidate.strike_type,
        "frame": candidate.frame,
        "time_ms": _number(candidate.time_ms),
        "within_bounds": candidate.within_bounds,
    }


def _strike(item: FusedMatchStrike) -> dict[str, Any]:
    r = item.result
    return {
        "status": r.status,
        "reason": r.reason,
        "impact_ms": _number(r.impact_ms),
        "attacker_id": ATTACKERS[r.attacker_id],
        "reference_technique": r.reference_technique,
        "technique": r.technique,
        "technique_reason": r.technique_reason,
        "trigger": _candidate(item.trigger),
        "absorbed": [_candidate(c) for c in item.absorbed],
        "num_cameras": r.num_cameras,
        "required_quorum": r.required_quorum,
        "valid_cameras": r.valid_cameras,
        "inconclusive_cameras": r.inconclusive_cameras,
        "pillars": {name: _number(r.pillars[name]) for name in PILLARS},
        "fumikomi_offset_ms": _number(r.fumikomi_offset_ms),
        "joint_evaluation": _evaluation(r.joint_evaluation),
        "joint_score": _number(r.joint_score),
        "pillars_valid": r.pillars_valid,
        "cameras": [_camera(c) for c in r.cameras],
    }


def fused_match_document(fused: FusedMatch, flags: Sequence[str] = ()) -> dict[str, Any]:
    """Documento ``fused-match-analysis.v1`` (F5): fontes, perfil, parâmetros da fusão e golpes fundidos."""
    strikes = [_strike(item) for item in fused.strikes]
    by_status = Counter(s["status"] for s in strikes)
    return {
        "schema_version": FUSED_MATCH_ANALYSIS_V1,
        "profile": {
            "key": fused.profile.key,
            "version": fused.profile.version,
            "approved_at": fused.profile.approved_at,
        },
        "rules_version": kr.__version__,
        "flags": list(flags),
        "fusion": {
            "profile_name": fused.profile_name,
            "window_ms": WINDOW_MS,
            "cooldown_ms": COOLDOWN_MS,
            "velocity_threshold": velocity_threshold(fused.profile_name),
        },
        "cameras": [
            {
                "camera_id": s.camera_id,
                "label": s.label,
                "analysis_id": s.analysis_id,
                "video_sha256": s.video_sha256,
                "fps": _number(s.analysis.fps),
                "offset_ms": _number(s.offset_ms),
                "frames": len(s.analysis.tracked),
                "sides_swapped": s.sides_swapped,
            }
            for s in fused.sources
        ],
        "strikes": strikes,
        "counts": {
            kr.VALIDO: by_status[kr.VALIDO],
            kr.INVALIDO: by_status[kr.INVALIDO],
            kr.INCONCLUSIVO: by_status[kr.INCONCLUSIVO],
        },
    }
