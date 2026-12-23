"""Detecção de golpes com as regras aprovadas em 2026-12-09 (#25).

Mesmo algoritmo de ``spotter.EventSpotter`` e ``match.detect_match_strikes``, com três mudanças:

- **S1, fps real:** limiares de deslocamento e janelas foram definidos em frames de 30 fps
  (33,3 ms). Aqui os deslocamentos são convertidos pela duração real do frame e as janelas são
  convertidas em milissegundos e depois em frames do vídeo. Com fps = 1000/33,3 o resultado é
  idêntico ao do legado.
- **S2, tipo indeterminado:** sem os pontos necessários no impacto, o tipo fica ``None`` e o
  motivo vai em ``type_reason`` (o legado devolve "MEN"; e, sem cotovelo, não consegue chegar a
  "DO", caindo em "KOTE" ou "TSUKI").
- **S7, golpes simultâneos:** golpes de Aka e Shiro a menos de 16 frames (~533 ms) são mantidos
  os dois e marcados como ``simultaneous`` para revisão (o legado descarta sempre o de Shiro).

Pela decisão de 2026-12-08 (S3), o histórico deve conter só pontos observados: use
``measured.observed_track`` em cada frame rastreado. Frame sem pulso direito observado tem
velocidade 0, como no legado.

O filtro de falsos disparos devolve a regra aplicada e a velocidade medida (``action``), sem as
probabilidades fixas do legado (S4). Como no legado, ele nunca suprime um candidato (S10): o
candidato já exige pico acima do piso físico, e o filtro só suprime abaixo de 40% dele. O filtro
fica para quando houver Maai e contra-ataque (S5) ou um modelo treinado (Fase 09).
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from ..measured import LEGACY_MS_PER_FRAME

Pose = Mapping[str, Any] | None

# Constantes do legado, em frames de 30 fps (33,3 ms) ou em deslocamento por frame de 30 fps.
VELOCITY_THRESHOLD = 0.025
MIN_HISTORY = 10
SCAN_START = 5
SCAN_END_MARGIN = 10
TRIGGER_FRACTION = 0.85
PEAK_SEARCH = 15
BEFORE_IMPACT = 10
AFTER_IMPACT = 25
ACTION_HALF_WINDOW = 15
ACTION_MIN_FRAMES = 5
EVENT_GAP = 35
ATTACK_VELOCITY = 0.010
SEME_VELOCITY = 0.005
SHIRO_MIN_POSE_FRAMES = 15
AKA_SHIRO_DEDUP = 16

AKA = "KENSHI_AKA"
SHIRO = "KENSHI_SHIRO"


@dataclass(frozen=True)
class Timing:
    """Constantes do legado convertidas para o fps real."""

    fps: float
    displacement_scale: float  # deslocamento por frame real / deslocamento por frame de 30 fps

    @classmethod
    def for_fps(cls, fps: float) -> Timing:
        if fps <= 0:
            raise ValueError("fps deve ser positivo")
        return cls(fps, (1000.0 / fps) / LEGACY_MS_PER_FRAME)

    def frames(self, legacy_frames: int) -> int:
        """Janela de ``legacy_frames`` frames de 30 fps, em frames do vídeo (mínimo 1)."""
        return max(1, round(legacy_frames * LEGACY_MS_PER_FRAME * self.fps / 1000.0))

    def displacement(self, legacy_value: float) -> float:
        return legacy_value * self.displacement_scale


@dataclass(frozen=True)
class ActionCheck:
    rule: str                 # "ATTACK", "SEME_ADVANCE", "IDLE_KAMAE" ou "INSUFFICIENT_FRAMES"
    max_wrist_velocity: float
    suppress: bool


@dataclass(frozen=True)
class DetectedStrike:
    attacker_id: str
    start_frame: int
    impact_frame: int
    end_frame: int
    fps: float
    strike_type: str | None          # None = indeterminado (S2)
    type_reason: str | None
    peak_velocity: float                # deslocamento do pulso no frame de impacto
    action: ActionCheck
    within_bounds: bool
    simultaneous: bool = False          # S7

    @property
    def impact_ms(self) -> float:
        return self.impact_frame * 1000.0 / self.fps


def _wrist(lm: Pose) -> Mapping[str, Any] | None:
    return lm.get("RIGHT_WRIST") if lm else None


def wrist_velocities(history: Sequence[Pose]) -> list[float]:
    """Deslocamento do pulso direito entre frames consecutivos (0 sem os dois pontos)."""
    out: list[float] = []
    for idx, lm in enumerate(history):
        cur = _wrist(lm)
        prev = _wrist(history[idx - 1]) if idx > 0 else None
        if cur is None or prev is None:
            out.append(0.0)
        else:
            out.append(float(np.linalg.norm(np.array([cur["x"], cur["y"]]) - np.array([prev["x"], prev["y"]]))))
    return out


def classify_technique(lm: Pose) -> tuple[str | None, str | None]:
    """Tipo do golpe pela altura da mão (regra do legado), sem tipo padrão (S2)."""
    if not lm:
        return None, "sem_pose_no_impacto"
    for key, reason in (("RIGHT_WRIST", "sem_pulso"), ("RIGHT_SHOULDER", "sem_ombro"), ("RIGHT_HIP", "sem_quadril")):
        if key not in lm:
            return None, reason
    hand_y = lm["RIGHT_WRIST"]["y"]
    shoulder_y = lm["RIGHT_SHOULDER"]["y"]
    hip_y = lm["RIGHT_HIP"]["y"]
    if hand_y < shoulder_y:
        return "MEN", None
    if hand_y < hip_y:
        elbow = lm.get("RIGHT_ELBOW")
        if not elbow or "x" not in elbow:
            return None, "sem_cotovelo"
        if abs(lm["RIGHT_WRIST"]["x"] - elbow["x"]) > 0.15:
            return "DO", None
        if hand_y > (shoulder_y + hip_y) / 2:
            return "KOTE", None
        return "TSUKI", None
    return "KOTE", None


def check_action(window: Sequence[Pose], timing: Timing) -> ActionCheck:
    """Regra do ``TemporalActionSpotter`` (sem Maai nem contra-ataque, como o pipeline a chama)."""
    if len(window) < ACTION_MIN_FRAMES:
        # O legado devolve IDLE_KAMAE sem a chave de supressão: o candidato é mantido.
        return ActionCheck("INSUFFICIENT_FRAMES", 0.0, False)
    vels = []
    for prev, cur in itertools.pairwise(window):
        if cur and prev:
            cw = cur.get("RIGHT_WRIST") or cur.get("LEFT_WRIST") or {}
            pw = prev.get("RIGHT_WRIST") or prev.get("LEFT_WRIST") or {}
            if "x" in cw and "x" in pw:
                vels.append(float(np.hypot(float(cw["x"]) - float(pw["x"]), float(cw["y"]) - float(pw["y"]))))
    max_vel = float(np.max(vels)) if vels else 0.0
    if max_vel > timing.displacement(ATTACK_VELOCITY):
        return ActionCheck("ATTACK", max_vel, False)
    if max_vel > timing.displacement(SEME_VELOCITY):
        return ActionCheck("SEME_ADVANCE", max_vel, True)
    return ActionCheck("IDLE_KAMAE", max_vel, True)


def detect_strikes_measured(
    history: Sequence[Pose],
    fps: float,
    start_bound: int = 0,
    end_bound: int | None = None,
    attacker_id: str = AKA,
    velocity_threshold: float = VELOCITY_THRESHOLD,
) -> list[DetectedStrike]:
    """Golpes de um combatente dentro dos limites da luta (``EventSpotter.detect_strikes``).

    ``velocity_threshold`` é o piso do legado em deslocamento por frame de 30 fps: 0,025 no
    pipeline; a fusão ao vivo usa o limiar do perfil (0,018, 0,025 ou 0,032), como o legado.
    """
    t = Timing.for_fps(fps)
    n = len(history)
    if n < t.frames(MIN_HISTORY):
        return []
    if end_bound is None:
        end_bound = n - 1
    vel = wrist_velocities(history)
    valid = [v for v in vel if v > 0]
    if not valid:
        return []
    floor = t.displacement(velocity_threshold)
    mean_v, std_v, max_v = float(np.mean(valid)), float(np.std(valid)), float(np.max(valid))
    if max_v < floor:
        return []
    threshold = max(floor, min(mean_v + 1.0 * std_v, max_v * 0.65))

    events: list[DetectedStrike] = []
    i = t.frames(SCAN_START)
    while i < n - t.frames(SCAN_END_MARGIN):
        if vel[i] < threshold * TRIGGER_FRACTION:
            i += 1
            continue
        window_end = min(i + t.frames(PEAK_SEARCH), n - 1)
        peak = i + int(np.argmax(vel[i:window_end]))
        if vel[peak] < floor:
            i += 1
            continue
        half = t.frames(ACTION_HALF_WINDOW)
        action = check_action(list(history[max(0, peak - half):min(n, peak + half)]), t)
        if action.suppress:  # pragma: no cover - S10: inalcançável, a janela contém o pico (>= piso)
            i = peak + half
            continue
        strike_type, reason = classify_technique(history[peak])
        within = start_bound <= peak <= end_bound
        if within:
            events.append(DetectedStrike(
                attacker_id=attacker_id,
                start_frame=max(0, peak - t.frames(BEFORE_IMPACT)),
                impact_frame=peak,
                end_frame=min(n - 1, peak + t.frames(AFTER_IMPACT)),
                fps=fps,
                strike_type=strike_type,
                type_reason=reason,
                peak_velocity=vel[peak],
                action=action,
                within_bounds=True,
            ))
        # A espera depois de um golpe impede duplicatas; por isso a supressão de duplicatas do
        # legado (que nunca age, S6) não foi reproduzida.
        i = peak + t.frames(EVENT_GAP)
    return events


def detect_match_strikes_measured(
    aka_history: Sequence[Pose],
    shiro_history: Sequence[Pose],
    fps: float,
    start_bound: int,
    end_bound: int,
) -> list[DetectedStrike]:
    """Golpes de Aka e Shiro; golpes próximos dos dois são mantidos e marcados (S7)."""
    t = Timing.for_fps(fps)
    aka = detect_strikes_measured(aka_history, fps, start_bound, end_bound, AKA)
    shiro: list[DetectedStrike] = []
    if len([p for p in shiro_history if p]) >= t.frames(SHIRO_MIN_POSE_FRAMES):
        shiro = detect_strikes_measured(shiro_history, fps, start_bound, end_bound, SHIRO)
    gap = t.frames(AKA_SHIRO_DEDUP)
    close_aka = {a.impact_frame for a in aka for s in shiro if abs(s.impact_frame - a.impact_frame) < gap}
    close_shiro = {s.impact_frame for s in shiro for a in aka if abs(s.impact_frame - a.impact_frame) < gap}
    out = [replace(a, simultaneous=a.impact_frame in close_aka) for a in aka]
    out += [replace(s, simultaneous=s.impact_frame in close_shiro) for s in shiro]
    out.sort(key=lambda ev: (ev.impact_frame, ev.attacker_id != AKA))
    return out
