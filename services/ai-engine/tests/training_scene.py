"""Cenas sintéticas do modo treino: históricos de poses no formato do legado (#25).

Cada praticante segue fases (suburi, golpes em dupla, trabalho de pés, parado). Nos golpes, o
pulso sobe acima da cabeça e desce rápido até o alvo; nas fases com fumikomi, o pé direito avança
perto do impacto. Há ruído, frames sem pose, pontos ausentes e quem entra ou sai no meio.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

KINDS = ("suburi", "pair", "ashi", "idle")
TARGETS = ("MEN", "KOTE", "DO", "TSUKI")


@dataclass
class Phase:
    start: int
    end: int
    kind: str
    period: int          # frames entre golpes
    target: str = "MEN"
    foot_offset: int = 0  # frames entre o impacto e a chegada do pé


@dataclass
class Kenshi:
    cx: float
    cy: float
    phases: List[Phase]
    present: Tuple[int, int]
    lean: float = 0.0
    tilt: float = 0.0
    drop_rate: float = 0.03
    partial_rate: float = 0.05
    partial_sets: Tuple[Tuple[str, ...], ...] = (
        ("LEFT_ANKLE", "RIGHT_ANKLE"), ("NOSE",), ("LEFT_SHOULDER",), ("LEFT_HIP",), ("RIGHT_WRIST",),
    )
    rng_seed: int = 0


@dataclass
class TrainingScene:
    fps: float
    n_frames: int
    histories: Dict[str, List[Optional[dict]]] = field(default_factory=dict)


def _p(x: float, y: float, v: float = 0.9) -> dict:
    return {"x": x, "y": y, "visibility": v}


def _strike_wrist(phase: Phase, f: int, cy: float) -> Tuple[float, float, float]:
    """(dx, y do pulso, dx do cotovelo) dentro de um ciclo de golpe."""
    k = (f - phase.start) % phase.period
    raise_len = max(4, int(phase.period * 0.55))
    rest_y, top_y = cy - 0.06, cy - 0.44
    impact_y = {"MEN": cy - 0.30, "KOTE": cy - 0.08, "DO": cy - 0.16, "TSUKI": cy - 0.20}[phase.target]
    elbow_dx = -0.18 if phase.target == "DO" else -0.02
    if k < raise_len:                      # sobe devagar
        return 0.0, rest_y + (top_y - rest_y) * k / raise_len, elbow_dx
    if k < raise_len + 3:                  # desce rápido até o alvo
        s = (k - raise_len + 1) / 3
        return 0.0, top_y + (impact_y - top_y) * s, elbow_dx
    back = min(1.0, (k - raise_len - 3) / max(1, phase.period - raise_len - 3))
    return 0.0, impact_y + (rest_y - impact_y) * back, elbow_dx


def _impact_frame(phase: Phase, f: int) -> int:
    k = (f - phase.start) % phase.period
    raise_len = max(4, int(phase.period * 0.55))
    return f - k + raise_len + 2


def pose_at(ks: Kenshi, f: int, rng: random.Random) -> Optional[dict]:
    if not (ks.present[0] <= f < ks.present[1]) or rng.random() < ks.drop_rate:
        return None
    phase = next((ph for ph in ks.phases if ph.start <= f < ph.end), None)
    cx, cy = ks.cx, ks.cy
    wy, wdx, elbow_dx = cy - 0.06, 0.0, -0.02
    right_ankle_dx, left_ankle_dy = 0.0, 0.0
    if phase is not None and phase.kind in ("suburi", "pair"):
        wdx, wy, elbow_dx = _strike_wrist(phase, f, cy)
        if phase.kind == "pair":
            land = _impact_frame(phase, f) + phase.foot_offset
            d = f - land
            if -2 <= d < 0:
                right_ankle_dx = 0.05 * (d + 3)       # pé avança rápido
            elif 0 <= d < 8:
                right_ankle_dx = 0.15                 # pé parado depois do fumikomi
            elif d >= 8:
                right_ankle_dx = max(0.0, 0.15 - 0.01 * (d - 8))
    elif phase is not None and phase.kind == "ashi":
        t = (f - phase.start) / phase.period
        right_ankle_dx = 0.08 * ((t % 1.0) - 0.5)
        cx += 0.05 * ((t % 1.0) - 0.5)
        left_ankle_dy = 0.02 * ((t % 2.0) - 1.0)
    j = lambda: rng.gauss(0.0, 0.002)  # noqa: E731
    lm = {
        "NOSE": _p(cx + j(), cy - 0.35 + j()),
        "LEFT_EAR": _p(cx - 0.02 + j(), cy - 0.36 + j()),
        "RIGHT_EAR": _p(cx + 0.02 + j(), cy - 0.36 + j()),
        "LEFT_SHOULDER": _p(cx - 0.05 + ks.lean + j(), cy - 0.25 + ks.tilt + j()),
        "RIGHT_SHOULDER": _p(cx + 0.05 + ks.lean + j(), cy - 0.25 - ks.tilt + j()),
        "LEFT_ELBOW": _p(cx - 0.04 + j(), cy - 0.15 + j()),
        "RIGHT_ELBOW": _p(cx + wdx + elbow_dx + j(), (cy - 0.15 + wy) / 2 + j()),
        "LEFT_WRIST": _p(cx - 0.02 + wdx + j(), wy + 0.01 + j()),
        "RIGHT_WRIST": _p(cx + 0.02 + wdx + j(), wy + j()),
        "LEFT_HIP": _p(cx - 0.04 + j(), cy + j()),
        "RIGHT_HIP": _p(cx + 0.04 + j(), cy + j()),
        "LEFT_KNEE": _p(cx - 0.04 + j(), cy + 0.17 + j()),
        "RIGHT_KNEE": _p(cx + 0.04 + right_ankle_dx / 2 + j(), cy + 0.17 + j()),
        "LEFT_ANKLE": _p(cx - 0.04 + j(), cy + 0.35 + left_ankle_dy + j()),
        "RIGHT_ANKLE": _p(cx + 0.04 + right_ankle_dx + j(), cy + 0.35 + j()),
    }
    if rng.random() < ks.partial_rate:
        for key in rng.choice(ks.partial_sets):
            lm.pop(key, None)
    return lm


def random_phases(rng: random.Random, start: int, end: int, fps: float, pair: bool) -> List[Phase]:
    phases, f = [], start
    while f < end:
        length = rng.randint(int(4 * fps), int(25 * fps))
        kind = rng.choice(("pair", "pair", "ashi", "idle") if pair else ("suburi", "suburi", "ashi", "idle"))
        period = rng.randint(max(8, int(0.9 * fps)), int(5.0 * fps))
        phases.append(Phase(f, min(end, f + length), kind, period, rng.choice(TARGETS), rng.randint(-6, 6)))
        f += length
    return phases


def random_scene(seed: int, fps: float = 30.0, n_frames: Optional[int] = None, n_kenshi: Optional[int] = None,
                 aligned: bool = True, complete: bool = False) -> TrainingScene:
    """Cena aleatória. ``aligned=False`` imita o legado (T1): quem entra depois tem histórico mais curto.
    ``complete=True``: todos em cena o tempo todo, sem frames vazios nem pontos ausentes."""
    rng = random.Random(seed)
    n = n_frames or rng.choice([int(fps * s) for s in (8, 15, 30, 45, 75, 120)])
    count = n_kenshi or rng.choice([1, 1, 2, 2, 2, 3])
    scene = TrainingScene(fps, n)
    pair = count >= 2
    for i in range(count):
        enter = 0 if rng.random() < 0.7 or complete else rng.randint(1, n // 3)
        leave = n if rng.random() < 0.8 or complete else rng.randint(2 * n // 3, n)
        ks = Kenshi(
            cx=0.25 + 0.5 * i / max(1, count - 1) if count > 1 else 0.5,
            cy=rng.uniform(0.5, 0.6),
            phases=random_phases(rng, 0, n, fps, pair),
            present=(enter, leave),
            lean=rng.uniform(-0.06, 0.06),
            tilt=rng.uniform(-0.03, 0.03),
            drop_rate=0.0 if complete else rng.choice([0.0, 0.02, 0.1]),
            partial_rate=0.0 if complete else rng.choice([0.0, 0.05, 0.3]),
        )
        prng = random.Random(rng.randrange(10**9))
        hist = [pose_at(ks, f, prng) for f in range(n)]
        if not aligned and enter > 0:
            hist = hist[enter:]
        scene.histories[f"KENSHI_{i + 1:02d}"] = hist
    return scene
