"""Pilares biomecânicos com medição explícita (regras aprovadas em 2026-12-08).

Diferenças em relação a ``motion`` (que reproduz o legado):

- #15 (B5): onde o legado devolve uma nota padrão por falta de dado, aqui o resultado é
  "não medido" (``value=None``) com o motivo.
- #11 (A11) e #14 (B4): pontos sintetizados pelo adaptador (tornozelos inventados, pés
  copiados do tornozelo, pulso espelhado) não são usados; só pontos observados.
- #10 (A10): o fumikomi usa o fps real da fonte. Janela de busca (166,5 ms) e limiar de
  deslocamento são convertidos de 30 fps para o fps real; com 1000/33,3 fps o resultado é
  idêntico ao do legado.
- #16 (B6): zanshin é sempre marcado como aproximação.
- Adendo de 2026-12-08 (#25): pontos copiados do frame anterior, poses projetadas durante
  oclusão e poses interpoladas pelo rastreamento também não são usados (``origin``).

Fórmulas, limiares e pesos não mudam: quando há medida, as funções de ``motion`` são usadas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional, Sequence

from . import motion
from .origin import OBSERVED, is_point

Landmarks = Mapping[str, Mapping[str, Any]]

LEGACY_MS_PER_FRAME = motion.MS_PER_FRAME_ASSUMED  # 33,3
FUMIKOMI_WINDOW_MS = motion.FUMIKOMI_WINDOW * LEGACY_MS_PER_FRAME  # 166,5 ms
_FOOT_KEYS = ("RIGHT_FOOT_INDEX", "RIGHT_ANKLE", "LEFT_FOOT_INDEX", "LEFT_ANKLE")


@dataclass(frozen=True)
class Measurement:
    value: Optional[float]
    reason: Optional[str] = None
    approximation: bool = False
    detail: Optional[Mapping[str, Any]] = None

    @property
    def measured(self) -> bool:
        return self.value is not None


def _unmeasured(reason: str, approximation: bool = False) -> Measurement:
    return Measurement(None, reason, approximation)


def observed(
    landmarks: Optional[Landmarks],
    synthesized: Iterable[str] = (),
    origin: Optional[Mapping[str, str]] = None,
) -> Optional[dict[str, Any]]:
    """Remove os pontos não observados; devolve None para frame sem pose.

    ``synthesized`` lista pontos inventados pelo adaptador. ``origin`` (do rastreamento) dá a
    origem de cada ponto: só os marcados como observados ficam. Chaves que não são pontos
    (``SHINAI``, ``FACING``) são mantidas.
    """
    if not landmarks:
        return None
    skip = set(synthesized)
    return {
        name: pt
        for name, pt in landmarks.items()
        if name not in skip and (origin is None or not is_point(pt) or origin.get(name) == OBSERVED)
    }


def observed_track(tracked: Any) -> Optional[dict[str, Any]]:
    """Pontos observados de uma pose rastreada (``tracking.TrackedPose``).

    Pose projetada ou interpolada não foi observada neste frame: devolve None ("sem pose").
    """
    if tracked is None or tracked.source != OBSERVED:
        return None
    return observed(tracked.landmarks, origin=tracked.origin)


def measure_target(strike_type: str, landmarks: Optional[Landmarks]) -> Measurement:
    """Alvo geométrico sem oponente. Exige pulso e o ponto de referência do golpe."""
    if not landmarks:
        return _unmeasured("sem_pose")
    if not (landmarks.get("RIGHT_WRIST") or landmarks.get("LEFT_WRIST")):
        return _unmeasured("sem_pulso_observado")
    st = motion._normalize_strike_type(strike_type)
    if st == "MEN":
        has_ref = landmarks.get("NOSE") or landmarks.get("RIGHT_EAR") or landmarks.get("LEFT_EAR")
        reason = "sem_referencia_cabeca"
    elif st == "KOTE":
        has_ref = (landmarks.get("RIGHT_ELBOW") or landmarks.get("LEFT_ELBOW")) and (
            landmarks.get("RIGHT_SHOULDER") or landmarks.get("LEFT_SHOULDER")
        )
        reason = "sem_cotovelo_ou_ombro"
    elif st == "DO":
        has_ref = landmarks.get("RIGHT_HIP") or landmarks.get("LEFT_HIP")
        reason = "sem_quadril"
    else:
        has_ref = landmarks.get("RIGHT_SHOULDER") or landmarks.get("LEFT_SHOULDER")
        reason = "sem_ombro"
    if not has_ref:
        return _unmeasured(reason)
    return Measurement(motion.evaluate_target_impact(strike_type, landmarks))


def _foot(lm: Optional[Landmarks]) -> Optional[Mapping[str, Any]]:
    if not lm:
        return None
    for key in _FOOT_KEYS:
        pt = lm.get(key)
        if pt:
            return pt if "x" in pt and "y" in pt else None
    return None


def measure_fumikomi(pose_history: Sequence[Optional[Landmarks]], impact_frame: int, fps: float) -> Measurement:
    """Sincronia pé-mão com o fps real. Devolve offset em ``detail['offset_ms']``."""
    if fps <= 0:
        raise ValueError("fps deve ser positivo")
    ms_per_frame = 1000.0 / fps
    window = max(1, round(FUMIKOMI_WINDOW_MS / ms_per_frame))
    min_displacement = motion.FUMIKOMI_MIN_VELOCITY * ms_per_frame / LEGACY_MS_PER_FRAME
    if impact_frame >= len(pose_history) or impact_frame < window:
        return _unmeasured("fora_da_janela")

    start = impact_frame - window
    velocities: list[float] = []
    pairs = 0
    for f in range(start, min(impact_frame + window + 1, len(pose_history))):
        foot = _foot(pose_history[f])
        prev = _foot(pose_history[f - 1]) if f > start else None
        if foot is None or prev is None:
            velocities.append(0.0)
            continue
        pairs += 1
        velocities.append(motion._norm((foot["x"] - prev["x"], foot["y"] - prev["y"])))

    if pairs == 0:
        return _unmeasured("sem_pe_observado")
    if max(velocities) < min_displacement:
        return _unmeasured("pes_parados")
    peak = velocities.index(max(velocities)) - window
    offset_ms = peak * ms_per_frame
    score = max(0.0, 1.0 - abs(offset_ms) / motion.FUMIKOMI_TOLERANCE_MS)
    return Measurement(score, detail={"offset_ms": offset_ms, "fps": fps, "window_frames": window})


def measure_posture(landmarks: Optional[Landmarks], camera_angle_deg: Optional[float] = None) -> Measurement:
    if not landmarks:
        return _unmeasured("sem_pose")
    shoulder = landmarks.get("RIGHT_SHOULDER") or landmarks.get("LEFT_SHOULDER")
    hip = landmarks.get("RIGHT_HIP") or landmarks.get("LEFT_HIP")
    if not shoulder or not hip:
        return _unmeasured("sem_ombro_ou_quadril")
    if shoulder["x"] == hip["x"] and shoulder["y"] == hip["y"]:
        return _unmeasured("coluna_degenerada")
    return Measurement(motion.evaluate_posture(landmarks, camera_angle_deg))


def measure_zanshin(pose_history: Sequence[Optional[Landmarks]], impact_frame: int, end_frame: int) -> Measurement:
    """Média da postura medida após o impacto. Sempre marcada como aproximação (#16)."""
    if end_frame >= len(pose_history) or impact_frame >= end_frame:
        return _unmeasured("fora_da_janela", approximation=True)
    scores = [m.value for m in (measure_posture(lm) for lm in pose_history[impact_frame + 1:end_frame]) if m.measured]
    if not scores:
        return _unmeasured("sem_postura_medida", approximation=True)
    return Measurement(min(1.0, max(0.0, math.fsum(scores) / len(scores))), approximation=True)  # type: ignore[arg-type]
