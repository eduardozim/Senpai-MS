"""Limites da luta pelo Sonkyō, com as regras aprovadas em 2026-12-09 (#25).

Mesmo algoritmo de ``detector.SonkyoDetector`` (nota de postura por frame, suavização, ponte
sobre falhas curtas, intervalos, Sonkyō inicial na primeira metade e final na segunda), com estas
mudanças:

- **K1/K2, nada inventado:** sem Sonkyō detectado, o limite correspondente fica ``None`` e a luta
  vai até a ponta do vídeo. ``has_initial``/``has_final`` dizem a verdade.
- **K3/K8:** limites sempre dentro do vídeo; ``end_frame`` é sempre o último frame do Sonkyō; a
  suavização nas pontas usa a média dos vizinhos que existem, em vez de completar com zero.
- **K4, correção manual só para o vídeo:** ``initial_manual``/``final_manual`` substituem a
  detecção, marcados como ``source="manual"``, e não alteram limiares. Não há aprendizado; os
  limiares vêm de ``SonkyoParams`` (o perfil). Correção fora do vídeo é erro, não é ajustada.
- **K6, sem estimativas:** a nota de postura só existe quando quadril, ombro, nariz, pé e a trinca
  quadril-joelho-tornozelo de um lado foram observados. A comparação com o lutador em pé exige
  cabeça e pé no frame e uma referência medida (5 frames ou mais); sem isso, não é medida. Frame
  sem nenhuma das duas notas conta como não medido (nota 0, como frame sem pose no legado).
- **K7, fps real:** janelas convertidas pela duração real do frame (``strikes.measured.Timing``).
- **K5:** só os limiares que de fato agem estão em ``SonkyoParams``.
- **K10 (mantido):** o Sonkyō final precisa começar 15 frames depois do fim do inicial. Entre
  intervalos detectados isso nunca age, porque a junção (15 frames) já une os próximos; só age
  quando o inicial é manual.

Pela decisão de 2026-12-08, os históricos devem conter só pontos observados
(``measured.observed_track``).

Com fps = 1000/33,3 e poses completas, os intervalos, a nota e os limites são os do legado, exceto
nos pontos corrigidos acima.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..strikes.measured import Timing
from .detector import SonkyoDetector

Pose = Mapping[str, Any] | None

FOOT_POINTS = ("RIGHT_ANKLE", "LEFT_ANKLE", "RIGHT_FOOT_INDEX", "LEFT_FOOT_INDEX", "RIGHT_HEEL", "LEFT_HEEL")

# Constantes do legado, em frames de 30 fps (33,3 ms).
SMOOTH_HALF_WINDOW = 1
GAP_BRIDGE = 8
MIN_DURATION = 6
MERGE_GAP = 15
FINAL_AFTER_INITIAL = 15
MATCH_MARGIN = 2
BASELINE_MIN_SAMPLES = 5
MASK_THRESHOLD = 0.48
PAIR_THRESHOLD = 0.40
PAIR_BONUS = 0.15
POSE_FLOOR = 0.75


@dataclass(frozen=True)
class SonkyoParams:
    """Limiares que agem na detecção (valores do legado)."""

    rel_height_threshold: float = 0.82
    hip_drop_threshold: float = 0.08
    spine_tilt_max: float = 40.0


@dataclass(frozen=True)
class StandingBaseline:
    """Altura e quadril do lutador em pé; ``None`` quando não há frames suficientes."""

    height: float | None
    hip_y: float | None


@dataclass(frozen=True)
class FrameScore:
    score: float | None           # None: frame não medido
    pose_score: float | None
    relative_score: float | None
    is_sonkyo_pose: bool
    pose_reason: str | None       # por que a nota de postura não foi medida
    relative_reason: str | None   # por que a comparação com o lutador em pé não foi medida


@dataclass(frozen=True)
class ManualInterval:
    start_frame: int
    end_frame: int


@dataclass(frozen=True)
class SonkyoSpan:
    start_frame: int
    end_frame: int                   # último frame do Sonkyō (inclusivo)
    score: float | None           # média da nota suavizada; None quando manual
    source: str                      # "detected" ou "manual"


@dataclass(frozen=True)
class MatchBounds:
    fps: float
    total_frames: int
    initial: SonkyoSpan | None
    final: SonkyoSpan | None
    match_start_frame: int
    match_end_frame: int
    intervals: tuple[SonkyoSpan, ...]
    measured_frames: int             # frames com nota medida em pelo menos um lutador

    @property
    def has_initial(self) -> bool:
        return self.initial is not None

    @property
    def has_final(self) -> bool:
        return self.final is not None

    @property
    def status(self) -> str:
        if self.has_initial and self.has_final:
            return "DELIMITADA"
        if self.has_initial or self.has_final:
            return "PARCIAL"
        return "NAO_DETECTADO"

    def ms(self, frame: int) -> float:
        return frame * 1000.0 / self.fps


def _mean(lm: Mapping[str, Any], keys: Sequence[str], axis: str) -> float | None:
    vals = [lm[k][axis] for k in keys if k in lm]
    return float(np.mean(vals)) if vals else None


def _has_head_and_foot(lm: Mapping[str, Any]) -> bool:
    return "NOSE" in lm and any(k in lm for k in FOOT_POINTS)


def _height(lm: Mapping[str, Any]) -> float:
    ys = [pt["y"] for pt in lm.values() if isinstance(pt, Mapping) and "y" in pt]
    return max(ys) - min(ys)


def pose_score(lm: Pose, params: SonkyoParams = SonkyoParams()) -> tuple[float | None, bool, str | None]:
    """Nota de postura do legado (``evaluate_sonkyo_pose``) só com pontos medidos.

    Devolve (nota ou None, é Sonkyō, motivo de não medição).
    """
    if not lm:
        return None, False, "sem_pose"
    hips, shoulders = ("RIGHT_HIP", "LEFT_HIP"), ("RIGHT_SHOULDER", "LEFT_SHOULDER")
    if not any(k in lm for k in hips):
        return None, False, "sem_quadril"
    if not any(k in lm for k in shoulders):
        return None, False, "sem_ombro"
    if "NOSE" not in lm:
        return None, False, "sem_nariz"
    if not any(k in lm for k in FOOT_POINTS):
        return None, False, "sem_pe"
    side = next((s for s in ("RIGHT", "LEFT") if all(f"{s}_{j}" in lm for j in ("HIP", "KNEE", "ANKLE"))), None)
    if side is None:
        return None, False, "sem_joelho"

    hip_y, hip_x = _mean(lm, hips, "y"), _mean(lm, hips, "x")
    shoulder_y, shoulder_x = _mean(lm, shoulders, "y"), _mean(lm, shoulders, "x")
    ankle_y = float(max(lm[k]["y"] for k in FOOT_POINTS if k in lm))
    top_y = lm["NOSE"]["y"]

    # Quadris e ombros já foram exigidos acima: _mean não devolve None aqui.
    hip_ratio = max(0.0, ankle_y - hip_y) / max(0.08, ankle_y - top_y)  # type: ignore[operator]
    torso_ratio = max(0.04, hip_y - shoulder_y) / max(0.08, ankle_y - shoulder_y)  # type: ignore[operator]
    pts = [np.array([lm[f"{side}_{j}"]["x"], lm[f"{side}_{j}"]["y"]]) for j in ("HIP", "KNEE", "ANKLE")]
    knee_angle = SonkyoDetector.calculate_angle_2d(*pts)

    spine_vec = np.array([shoulder_x - hip_x, shoulder_y - hip_y])  # type: ignore[operator]
    norm_spine = np.linalg.norm(spine_vec)
    spine_tilt = 0.0
    if norm_spine > 0:
        spine_tilt = float(np.degrees(np.arccos(np.clip(np.dot(spine_vec, [0.0, -1.0]) / norm_spine, -1.0, 1.0))))

    score_hip = float(np.clip((0.36 - hip_ratio) / 0.16, 0.0, 1.0))
    score_torso = float(np.clip((torso_ratio - 0.50) / 0.20, 0.0, 1.0))
    score_knee = float(np.clip((130.0 - knee_angle) / 50.0, 0.0, 1.0))
    score_spine = float(np.clip(1.0 - spine_tilt / params.spine_tilt_max, 0.0, 1.0))

    score = 0.35 * score_hip + 0.35 * score_torso + 0.20 * score_knee + 0.10 * score_spine
    is_sonkyo = score >= 0.48 and (score_hip > 0.05 or score_torso > 0.05) and knee_angle <= 140.0
    return score, is_sonkyo, None


def standing_baseline(history: Sequence[Pose]) -> StandingBaseline:
    """Referência em pé: altura só de frames com cabeça e pé; quadril de frames com quadril."""
    heights = [_height(p) for p in history if p and _has_head_and_foot(p)]
    hips = [_mean(p, ("RIGHT_HIP", "LEFT_HIP"), "y") for p in history if p and ("RIGHT_HIP" in p or "LEFT_HIP" in p)]
    height = float(np.percentile(heights, 85)) if len(heights) >= BASELINE_MIN_SAMPLES else None
    hip_y = float(np.percentile(hips, 15)) if len(hips) >= BASELINE_MIN_SAMPLES else None  # type: ignore[arg-type]  # o filtro garante quadril: _mean não é None
    return StandingBaseline(height, hip_y)


def relative_score(lm: Pose, baseline: StandingBaseline, params: SonkyoParams = SonkyoParams()) -> tuple[float | None, str | None]:
    """Encolhimento e descida do quadril em relação ao lutador em pé; as duas medidas são exigidas."""
    if not lm:
        return None, "sem_pose"
    if baseline.height is None or baseline.height <= 0.05 or baseline.hip_y is None or baseline.hip_y <= 0.05:
        return None, "sem_referencia_em_pe"
    if not _has_head_and_foot(lm):
        return None, "sem_cabeca_ou_pe"
    hip_y = _mean(lm, ("RIGHT_HIP", "LEFT_HIP"), "y")
    if hip_y is None:
        return None, "sem_quadril"
    rel_height_score = float(np.clip((params.rel_height_threshold - _height(lm) / baseline.height) / 0.22, 0.0, 1.0))
    hip_drop_score = float(np.clip((hip_y - baseline.hip_y) / max(0.04, params.hip_drop_threshold * 1.5), 0.0, 1.0))
    return 0.50 * rel_height_score + 0.50 * hip_drop_score, None


def frame_scores(history: Sequence[Pose], params: SonkyoParams = SonkyoParams()) -> list[FrameScore]:
    baseline = standing_baseline(history)
    out = []
    for lm in history:
        p_score, is_s, p_reason = pose_score(lm, params)
        r_score, r_reason = relative_score(lm, baseline, params)
        measured = [s for s in (p_score, r_score) if s is not None]
        score = max(measured) if measured else None
        if is_s:
            score = max(score, POSE_FLOOR)  # type: ignore[type-var]  # is_s implica p_score medido
        out.append(FrameScore(score, p_score, r_score, is_s, p_reason, r_reason))
    return out


def _smooth(values: np.ndarray, half: int) -> np.ndarray:
    """Média móvel centrada; nas pontas, média dos vizinhos que existem (o legado completa com 0)."""
    n, w = len(values), 2 * half + 1
    if n >= w:
        out = np.convolve(values, np.ones(w) / w, mode="same")
    else:
        out = np.zeros(n)
    for i in [*range(min(half, n)), *range(max(min(half, n), n - half), n)]:
        out[i] = float(np.mean(values[max(0, i - half):i + half + 1], dtype=np.float64))
    return out


def _intervals(smoothed: np.ndarray, timing: Timing) -> list[SonkyoSpan]:
    mask = smoothed >= MASK_THRESHOLD
    gap_limit = timing.frames(GAP_BRIDGE)
    in_gap, gap_start = False, 0
    for i in range(len(mask)):
        if not mask[i] and not in_gap:
            in_gap, gap_start = True, i
        elif mask[i] and in_gap:
            in_gap = False
            if i - gap_start <= gap_limit and gap_start > 0:
                mask[gap_start:i] = True

    min_len = timing.frames(MIN_DURATION)
    raw: list[tuple[int, int, float]] = []
    start: int | None = None
    for f in range(len(mask) + 1):
        on = f < len(mask) and mask[f]
        if on and start is None:
            start = f
        elif not on and start is not None:
            if f - start >= min_len:
                raw.append((start, f - 1, float(np.mean(smoothed[start:f]))))
            start = None

    merge_gap = timing.frames(MERGE_GAP)
    merged: list[list[Any]] = []
    for s, e, c in raw:
        if merged and s - merged[-1][1] - 1 <= merge_gap:
            merged[-1][1] = e
            merged[-1][2] = (merged[-1][2] + c) / 2.0
        else:
            merged.append([s, e, c])
    return [SonkyoSpan(s, e, c, "detected") for s, e, c in merged]


def _manual(interval: ManualInterval, total: int) -> SonkyoSpan:
    if not (0 <= interval.start_frame <= interval.end_frame < total):
        raise ValueError(f"intervalo manual fora do vídeo ou invertido: {interval}")
    return SonkyoSpan(interval.start_frame, interval.end_frame, None, "manual")


def detect_match_bounds(
    aka_history: Sequence[Pose],
    shiro_history: Sequence[Pose] | None,
    fps: float,
    params: SonkyoParams = SonkyoParams(),
    initial_manual: ManualInterval | None = None,
    final_manual: ManualInterval | None = None,
) -> MatchBounds:
    timing = Timing.for_fps(fps)
    total = len(aka_history)
    if total == 0:
        raise ValueError("histórico vazio")
    if shiro_history and len(shiro_history) != total:
        raise ValueError("históricos de Aka e Shiro com tamanhos diferentes")

    def as_array(history: Sequence[Pose]) -> tuple[np.ndarray, np.ndarray]:
        scores = frame_scores(history, params)
        return (np.array([s.score or 0.0 for s in scores], dtype=np.float32),
                np.array([s.score is not None for s in scores]))

    probs, measured = as_array(aka_history)
    if shiro_history:
        probs2, measured2 = as_array(shiro_history)
        pair = (probs >= PAIR_THRESHOLD) & (probs2 >= PAIR_THRESHOLD)
        probs = np.maximum(probs, probs2)
        probs[pair] = np.clip(probs[pair] + PAIR_BONUS, 0.0, 1.0)
        measured = measured | measured2

    smoothed = _smooth(probs, timing.frames(SMOOTH_HALF_WINDOW))
    intervals = _intervals(smoothed, timing)
    margin = timing.frames(MATCH_MARGIN)
    half = int(total * 0.50)

    initial = _manual(initial_manual, total) if initial_manual else next((it for it in intervals if it.start_frame <= half), None)
    min_final_start = initial.end_frame + 1 + timing.frames(FINAL_AFTER_INITIAL) if initial else 0
    final: SonkyoSpan | None
    if final_manual:
        final = _manual(final_manual, total)
    else:
        late = [it for it in intervals if it.end_frame >= half and it.start_frame >= min_final_start]
        final = late[-1] if late else None

    def start_of(span: SonkyoSpan | None) -> int:
        return min(total - 1, span.end_frame + 1 + margin) if span else 0

    def end_of(span: SonkyoSpan | None) -> int:
        return span.start_frame - margin if span else total - 1

    if end_of(final) < start_of(initial):
        # Só acontece com Sonkyō final manual antes do inicial (o detectado respeita a ordem).
        if initial is not None and initial.source == "manual":
            raise ValueError("Sonkyō final manual antes do fim do Sonkyō inicial")
        initial = None
    match_start, match_end = start_of(initial), max(start_of(initial), end_of(final))

    return MatchBounds(fps, total, initial, final, match_start, match_end, tuple(intervals), int(measured.sum()))
