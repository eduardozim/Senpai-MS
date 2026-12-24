"""Fusão entre câmeras com medição explícita (decisões FU1 a FU6, aprovadas em 2026-12-23, #209).

Diferenças em relação a ``fusion.legacy`` (que reproduz o legado):

- FU1, tempo em vez de frame: cada câmera tem o seu fps e um deslocamento manual em ms (II4).
  O tempo comum de um frame é ``frame × 1000 / fps + offset_ms``. A janela (10 frames de 30 fps,
  333 ms), o intervalo ao vivo (20 frames, 666 ms), a busca do zanshin (15 frames) e as janelas
  do modo ao vivo (15 e 30 frames) são convertidos para o fps de cada câmera, e o limiar de
  velocidade do perfil é convertido pela duração do frame. Com 1000/33,3 fps, os frames são os
  mesmos do legado. Assim também somem MC3 (alinhamento por índice de frame), MC6 (offset do
  fumikomi convertido duas vezes) e MC7 (com menos de 30 frames no histórico, o legado calcula o
  frame do impacto ao vivo como se a fatia recente tivesse 30 frames).
- FU2, só pontos observados: as poses de entrada devem vir de ``measured.observed`` ou
  ``measured.observed_track``. Os pilares vêm de ``senpai_ai_engine.measured``; a oclusão conta
  só frames com pose observada, com o mesmo limite do legado, ``max(2, tamanho // 3)``.
- FU3, veredito por câmera: VALIDO se a câmera confirma o golpe; INVALIDO por falha medida (sem
  movimento acima do limiar, pilares reprovados ou técnica divergente com alvo medido);
  INCONCLUSIVO por oclusão, falta de pulso observado, tipo indeterminado (S2) ou pilar exigido
  não medido.
- FU4, veredito conjunto: VALIDO se as câmeras com VALIDO atingem o quórum (mesma fórmula do
  legado); INVALIDO se nem com todas as inconclusivas o quórum seria atingido; INCONCLUSIVO nos
  demais casos.
- FU5: a técnica é a da maioria das câmeras com VALIDO (empate: sem tipo, com motivo), o que
  corrige MC1; as médias dos pilares usam só as câmeras que os mediram, o que corrige MC2.
- FU6: ``pillars_valid`` em vez de ``is_ippon``. Nada aqui é Ippon: pilares válidos e quórum
  não substituem o julgamento dos árbitros.

Quórum, janela, intervalo e limiares não mudam (II3). Também não há texto de diagnóstico nem
"confiança": ``joint_score`` é a média da nota total das câmeras com VALIDO.
"""

from __future__ import annotations

import itertools
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import senpai_kendo_rules as kr

from ..measured import (
    LEGACY_MS_PER_FRAME,
    Measurement,
    measure_fumikomi,
    measure_posture,
    measure_target,
    measure_zanshin,
)
from ..strikes.measured import AKA, Timing, classify_technique, detect_strikes_measured, wrist_velocities
from .legacy import (
    COOLDOWN_FRAMES,
    LIVE_MIN_FRAMES,
    LIVE_RECENT_FRAMES,
    PROFILE_VELOCITY_THRESHOLDS,
    SYNC_WINDOW_FRAMES,
    TARGET_MATCH_SCORE,
    ZANSHIN_FRAMES,
    calculate_required_quorum,
)

Pose = Mapping[str, Any] | None

WINDOW_MS = SYNC_WINDOW_FRAMES * LEGACY_MS_PER_FRAME  # 333 ms
COOLDOWN_MS = COOLDOWN_FRAMES * LEGACY_MS_PER_FRAME  # 666 ms
PILLARS = ("target_impact", "fumikomi_sync", "posture", "zanshin")

# Motivos (por câmera e do conjunto).
OUT_OF_VIDEO = "fora_do_video"
OCCLUSION = "oclusao"
NO_WRIST = "sem_pulso_observado"
NO_MOTION = "sem_movimento"
UNDETERMINED_TYPE = "tipo_indeterminado"
UNMEASURED_PILLAR = "pilar_nao_medido"
FAILED_PILLARS = "pilares_reprovados"
TECHNIQUE_MISMATCH = "tecnica_divergente"
QUORUM_UNREACHABLE = "quorum_inalcancavel"
QUORUM_PENDING = "quorum_depende_de_inconclusivas"
NO_CONFIRMING_CAMERA = "nenhuma_camera_confirmou"
TECHNIQUE_TIE = "empate_de_tecnica"


@dataclass(frozen=True)
class CameraTrack:
    """Poses observadas de uma câmera, com o seu fps e o deslocamento manual (II4)."""

    camera_id: str
    label: str
    poses: Sequence[Pose]
    fps: float
    offset_ms: float = 0.0

    def __post_init__(self) -> None:
        if not (self.fps > 0 and math.isfinite(self.fps)):
            raise ValueError("fps deve ser positivo")
        if not math.isfinite(self.offset_ms):
            raise ValueError("offset_ms deve ser finito")

    def frame_at(self, time_ms: float) -> int:
        """Frame desta câmera mais próximo de um instante do tempo comum."""
        return round((time_ms - self.offset_ms) * self.fps / 1000.0)

    def time_of(self, frame: int) -> float:
        """Instante de um frame desta câmera no tempo comum."""
        return frame * 1000.0 / self.fps + self.offset_ms


@dataclass(frozen=True)
class CameraVerdict:
    camera_id: str
    label: str
    status: str
    reason: str | None
    window: tuple[int, int] | None          # primeiro e último frame da janela
    observed_frames: int
    impact_frame: int | None
    impact_ms: float | None
    peak_velocity: float
    velocity_threshold: float               # limiar do perfil convertido para o fps da câmera
    technique: str | None
    technique_reason: str | None
    technique_matches: bool | None
    target: Measurement | None
    fumikomi: Measurement | None
    posture: Measurement | None
    zanshin: Measurement | None
    evaluation: Mapping[str, Any] | None    # ``kr.evaluate_measured_strike``
    pillars_valid: bool


@dataclass(frozen=True)
class FusedStrike:
    status: str
    reason: str | None
    impact_ms: float
    reference_technique: str | None         # técnica da câmera que disparou a avaliação
    technique: str | None
    technique_reason: str | None
    attacker_id: str
    profile_name: str
    num_cameras: int
    required_quorum: int
    valid_cameras: int
    inconclusive_cameras: int
    cameras: tuple[CameraVerdict, ...]
    pillars: Mapping[str, float | None]     # média das câmeras que mediram cada pilar
    fumikomi_offset_ms: float | None
    joint_evaluation: Mapping[str, Any] | None
    joint_score: float | None
    pillars_valid: bool


def velocity_threshold(profile_name: str) -> float:
    try:
        return PROFILE_VELOCITY_THRESHOLDS[profile_name]
    except KeyError:
        raise ValueError(f"perfil de fusão desconhecido: {profile_name!r}") from None


def _camera(
    track: CameraTrack,
    status: str,
    reason: str | None,
    threshold: float,
    window: tuple[int, int] | None = None,
    observed_frames: int = 0,
    impact_frame: int | None = None,
    peak_velocity: float = 0.0,
    technique: str | None = None,
    technique_reason: str | None = None,
    technique_matches: bool | None = None,
    pillars: tuple[Measurement | None, ...] = (None, None, None, None),
    evaluation: Mapping[str, Any] | None = None,
) -> CameraVerdict:
    target, fumikomi, posture, zanshin = pillars
    return CameraVerdict(
        camera_id=track.camera_id,
        label=track.label,
        status=status,
        reason=reason,
        window=window,
        observed_frames=observed_frames,
        impact_frame=impact_frame,
        impact_ms=track.time_of(impact_frame) if impact_frame is not None else None,
        peak_velocity=peak_velocity,
        velocity_threshold=threshold,
        technique=technique,
        technique_reason=technique_reason,
        technique_matches=technique_matches,
        target=target,
        fumikomi=fumikomi,
        posture=posture,
        zanshin=zanshin,
        evaluation=evaluation,
        pillars_valid=evaluation is not None and evaluation["status"] == kr.VALIDO,
    )


def evaluate_camera(
    track: CameraTrack,
    impact_ms: float,
    technique: str | None,
    profile: kr.ProfileVersion,
    profile_name: str = "normal",
) -> CameraVerdict:
    """Veredito de uma câmera na janela de 333 ms em torno de ``impact_ms`` (FU1 a FU3)."""
    t = Timing.for_fps(track.fps)
    threshold = t.displacement(velocity_threshold(profile_name))
    poses = track.poses
    n = len(poses)
    center = track.frame_at(impact_ms)
    if n == 0 or not 0 <= center < n:
        return _camera(track, kr.INCONCLUSIVO, OUT_OF_VIDEO, threshold)

    w = t.frames(SYNC_WINDOW_FRAMES)
    start, end = max(0, center - w), min(n - 1, center + w)
    window = (start, end)
    observed = sum(1 for f in range(start, end + 1) if poses[f])
    if observed < max(2, (end - start + 1) // 3):
        return _camera(track, kr.INCONCLUSIVO, OCCLUSION, threshold, window, observed)

    segment = poses[start:end + 1]
    pairs = sum(
        1 for prev, cur in itertools.pairwise(segment)
        if prev and cur and "RIGHT_WRIST" in prev and "RIGHT_WRIST" in cur
    )
    if pairs == 0:
        return _camera(track, kr.INCONCLUSIVO, NO_WRIST, threshold, window, observed)
    vel = wrist_velocities(segment)
    peak_velocity = max(vel)
    peak = start + vel.index(peak_velocity) if peak_velocity > 0 else center  # primeiro pico, como o legado
    if peak_velocity < threshold:
        return _camera(track, kr.INVALIDO, NO_MOTION, threshold, window, observed, peak, peak_velocity)

    pose = poses[peak]
    detected, type_reason = classify_technique(pose)
    if detected is None:
        return _camera(
            track, kr.INCONCLUSIVO, UNDETERMINED_TYPE, threshold, window, observed, peak, peak_velocity,
            technique_reason=type_reason,
        )

    target = measure_target(technique if technique is not None else detected, pose)  # type: ignore[arg-type]
    fumikomi = measure_fumikomi(poses, peak, track.fps)  # type: ignore[arg-type]
    posture = measure_posture(pose)  # type: ignore[arg-type]
    zanshin = measure_zanshin(poses, peak, min(n - 1, peak + t.frames(ZANSHIN_FRAMES)))  # type: ignore[arg-type]
    evaluation = kr.evaluate_measured_strike(
        profile.config,
        target_score=target.value,
        fumikomi_score=fumikomi.value,
        posture_score=posture.value,
        zanshin_score=zanshin.value,
        hasuji_score=None,
        strike_type=detected,
    )
    if technique is None or detected == technique:
        matches: bool | None = True
    elif target.measured:
        matches = target.value >= TARGET_MATCH_SCORE  # type: ignore[operator]
    else:
        matches = None

    if matches is False:  # falha medida: o alvo da técnica de referência foi medido e ficou abaixo de 0,50
        status, reason = kr.INVALIDO, TECHNIQUE_MISMATCH
    elif evaluation["status"] == kr.INVALIDO:
        status, reason = kr.INVALIDO, FAILED_PILLARS
    elif evaluation["status"] == kr.INCONCLUSIVO:
        status, reason = kr.INCONCLUSIVO, UNMEASURED_PILLAR
    else:  # VALIDO exige alvo medido, então ``matches`` é True aqui
        status, reason = kr.VALIDO, None
    return _camera(
        track, status, reason, threshold, window, observed, peak, peak_velocity,
        detected, type_reason, matches, (target, fumikomi, posture, zanshin), evaluation,
    )


def _mean(values: Sequence[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def _fused_technique(cameras: Sequence[CameraVerdict]) -> tuple[str | None, str | None]:
    votes = Counter(c.technique for c in cameras if c.status == kr.VALIDO)
    if not votes:
        return None, NO_CONFIRMING_CAMERA
    ranked = votes.most_common()
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return None, TECHNIQUE_TIE
    return ranked[0][0], None


def fuse(
    tracks: Sequence[CameraTrack],
    impact_ms: float,
    technique: str | None,
    profile: kr.ProfileVersion,
    profile_name: str = "normal",
    attacker_id: str = AKA,
) -> FusedStrike:
    """Julgamento conjunto de um golpe no instante ``impact_ms`` do tempo comum (FU4 e FU5)."""
    if not tracks:
        raise ValueError("a fusão exige ao menos uma câmera")
    if not isinstance(profile, kr.ProfileVersion):
        raise TypeError("profile deve ser um ProfileVersion aprovado (#17)")
    kr.validate_profile(profile.config)
    velocity_threshold(profile_name)

    cameras = tuple(evaluate_camera(track, impact_ms, technique, profile, profile_name) for track in tracks)
    quorum = calculate_required_quorum(len(cameras), profile_name)
    valid = sum(1 for c in cameras if c.status == kr.VALIDO)
    inconclusive = sum(1 for c in cameras if c.status == kr.INCONCLUSIVO)
    if valid >= quorum:
        status, reason = kr.VALIDO, None
    elif valid + inconclusive < quorum:
        status, reason = kr.INVALIDO, QUORUM_UNREACHABLE
    else:
        status, reason = kr.INCONCLUSIVO, QUORUM_PENDING

    fused, fused_reason = _fused_technique(cameras)
    pillars: dict[str, float | None] = {}
    for name, attr in zip(PILLARS, ("target", "fumikomi", "posture", "zanshin"), strict=True):
        measured = [m.value for m in (getattr(c, attr) for c in cameras) if m is not None and m.measured]
        pillars[name] = _mean(measured)  # type: ignore[arg-type]
    offsets = [c.fumikomi.detail["offset_ms"] for c in cameras if c.fumikomi is not None and c.fumikomi.detail]
    joint = None
    if fused is not None:
        joint = kr.evaluate_measured_strike(
            profile.config,
            target_score=pillars["target_impact"],
            fumikomi_score=pillars["fumikomi_sync"],
            posture_score=pillars["posture"],
            zanshin_score=pillars["zanshin"],
            hasuji_score=None,
            strike_type=fused,
        )
    scores = [c.evaluation["total_score"] for c in cameras if c.status == kr.VALIDO and c.evaluation]
    return FusedStrike(
        status=status,
        reason=reason,
        impact_ms=impact_ms,
        reference_technique=technique,
        technique=fused,
        technique_reason=fused_reason,
        attacker_id=attacker_id,
        profile_name=profile_name,
        num_cameras=len(cameras),
        required_quorum=quorum,
        valid_cameras=valid,
        inconclusive_cameras=inconclusive,
        cameras=cameras,
        pillars=pillars,
        fumikomi_offset_ms=_mean(offsets),
        joint_evaluation=joint,
        joint_score=_mean(scores),
        pillars_valid=joint is not None and joint["status"] == kr.VALIDO,
    )


class LiveFusion:
    """Passo ao vivo: a primeira câmera com golpe recente dispara a fusão, fora do intervalo de 666 ms.

    Como no legado, o intervalo começa depois de qualquer avaliação, confirmada ou não.
    """

    def __init__(self, profile: kr.ProfileVersion, profile_name: str = "normal"):
        if not isinstance(profile, kr.ProfileVersion):
            raise TypeError("profile deve ser um ProfileVersion aprovado (#17)")
        self.profile = profile
        self.profile_name = profile_name
        self.threshold = velocity_threshold(profile_name)
        self.last_evaluated_ms = -math.inf

    def step(self, tracks: Sequence[CameraTrack], now_ms: float) -> FusedStrike | None:
        if not tracks or now_ms - self.last_evaluated_ms < COOLDOWN_MS:
            return None
        for track in tracks:
            t = Timing.for_fps(track.fps)
            n = len(track.poses)
            if n < t.frames(LIVE_MIN_FRAMES):
                continue
            recent = track.poses[-t.frames(LIVE_RECENT_FRAMES):]
            strikes = detect_strikes_measured(recent, track.fps, velocity_threshold=self.threshold)
            if strikes:
                last = strikes[-1]
                impact_ms = track.time_of(n - len(recent) + last.impact_frame)  # MC7 corrigido
                result = fuse(tracks, impact_ms, last.strike_type, self.profile, self.profile_name, last.attacker_id)
                self.last_evaluated_ms = now_ms
                return result
        return None
