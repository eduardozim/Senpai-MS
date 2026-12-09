"""Lutas sintéticas para os testes do pipeline: dois lutadores, Sonkyō, golpes e oclusões.

Gera ``pose.v1`` (o que o YOLO26 entregaria) para cada frame, mais uma imagem pequena com a
fita vermelha de Aka. Coordenadas em fração da imagem; ``conf`` baixa simula ponto não visto.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from senpai_schemas import COCO17_KEYPOINTS, Keypoint, ModelInfo, Person, PoseFrame

W, H = 320, 180
LEGACY_FPS = 1000 / 33.3
MODEL = ModelInfo("yolo26n-pose", "ab" * 32, "cuda", "fp16", {})
SEEN, UNSEEN = 0.9, 0.1

# Alvo no oponente: ponto de referência, deslocamento vertical (imagem) e quanto o cotovelo fica
# atrás do pulso (em alturas). O pulso termina a um shinai (0,27) do alvo.
TARGETS = {
    "MEN": ("NOSE", -0.03, 0.14),
    "KOTE": ("RIGHT_WRIST", 0.0, 0.14),
    "DO": ("RIGHT_HIP", -0.04, 0.45),
    "TSUKI": ("NOSE", 0.09, 0.14),
}
SHINAI = 0.27


@dataclass
class Strike:
    fighter: int          # 0 = Aka (esquerda), 1 = Shiro (direita)
    impact: int
    target: str
    hide_elbow: bool = False
    lean: float = 0.0     # inclinação do tronco no golpe (em alturas)


@dataclass
class Scene:
    n: int
    fps: float
    sonkyo: List[Tuple[int, int]]
    strikes: List[Strike]
    drop: float = 0.0
    absent: float = 0.0
    extra: float = 0.0
    noise: float = 0.002
    gap: Optional[Tuple[int, int, int]] = None      # (lutador, início, fim): some do vídeo
    spread: float = 0.40                             # distância entre os lutadores (fração da largura)
    seed: int = 0
    frames: List[PoseFrame] = field(default_factory=list)
    images: List[Optional[np.ndarray]] = field(default_factory=list)


def _ramp(t: float, a: float, b: float, width: float = 4.0) -> float:
    """1 dentro de [a, b], rampa linear de ``width`` frames nas bordas."""
    if t < a - width or t > b + width:
        return 0.0
    if t < a:
        return (t - (a - width)) / width
    if t > b:
        return ((b + width) - t) / width
    return 1.0


def _strike_k(t: float, impact: int) -> float:
    if impact - 6 <= t <= impact:
        return ((t - (impact - 6)) / 6.0) ** 2  # acelera até o impacto
    if impact < t <= impact + 12:
        return 1.0 - (t - impact) / 12.0
    return 0.0


def fighter_points(cx: float, ground: float, height: float, facing: int, crouch: float = 0.0,
                   k: float = 0.0, wrist_end: Optional[Tuple[float, float]] = None, elbow_back: float = 0.14,
                   advance: float = 0.0, step: float = 0.0, lean: float = 0.0) -> Dict[str, Tuple[float, float]]:
    f = facing
    top = ground - height
    drop = 0.25 * crouch
    cx = cx + advance * f

    def P(dx: float, dy: float) -> Tuple[float, float]:
        return (cx + dx * height, top + dy * height)

    head = 0.06 + drop
    sh = 0.20 + drop
    hip = 0.50 + 0.28 * crouch
    tilt = lean * k * f
    kamae = P(0.15 * f, 0.45 + 0.8 * drop)
    if wrist_end is None or k == 0:
        wx, wy = kamae
    else:
        wx, wy = kamae[0] + (wrist_end[0] - kamae[0]) * k, kamae[1] + (wrist_end[1] - kamae[1]) * k
    back = (0.14 + (elbow_back - 0.14) * k) * height
    ex, ey = wx - back * f, wy
    pts = {
        "NOSE": P(0.03 * f + tilt, head),
        "LEFT_EYE": P(0.02 * f - 0.012 + tilt, head - 0.012),
        "RIGHT_EYE": P(0.02 * f + 0.012 + tilt, head - 0.012),
        "LEFT_EAR": P(-0.03 + tilt, head),
        "RIGHT_EAR": P(0.03 + tilt, head),
        "LEFT_SHOULDER": P(-0.07 + tilt, sh),
        "RIGHT_SHOULDER": P(0.07 + tilt, sh + 0.004),
        "LEFT_ELBOW": (ex - 0.01 * f, ey + 0.01),
        "RIGHT_ELBOW": (ex, ey),
        "LEFT_WRIST": (wx - 0.015 * f, wy + 0.01),
        "RIGHT_WRIST": (wx, wy),
        "LEFT_HIP": P(-0.05, hip),
        "RIGHT_HIP": P(0.05, hip + 0.003),
        "LEFT_KNEE": P(-0.06 + 0.15 * crouch * f, 0.74 + 0.04 * crouch),
        "RIGHT_KNEE": P(0.06 + 0.15 * crouch * f, 0.74 + 0.04 * crouch),
        "LEFT_ANKLE": P(-0.07, 0.97),
        "RIGHT_ANKLE": P(0.07 + step * f, 0.97),
    }
    return pts


def _person(rng: random.Random, idx: int, pts: Dict[str, Tuple[float, float]], scene: Scene,
            hidden: Tuple[str, ...] = ()) -> Person:
    kps = []
    for name in COCO17_KEYPOINTS:
        x, y = pts[name]
        x = min(1.0, max(0.0, x + rng.gauss(0, scene.noise)))
        y = min(1.0, max(0.0, y + rng.gauss(0, scene.noise)))
        conf = UNSEEN if (name in hidden or rng.random() < scene.drop) else SEEN
        kps.append(Keypoint(name, x, y, conf))
    xs, ys = [p[0] for p in pts.values()], [p[1] for p in pts.values()]
    return Person(idx, 0.9, (min(xs), min(ys), max(xs), max(ys)), tuple(kps))


def _image(rng: random.Random, aka: Optional[Dict[str, Tuple[float, float]]]) -> Optional[np.ndarray]:
    if rng.random() < 0.2:
        return None
    img = np.full((H, W, 3), 70, dtype=np.uint8)
    if aka is not None:
        sx, sy = aka["RIGHT_SHOULDER"]
        _, hy = aka["RIGHT_HIP"]
        x0 = int(sx * W)
        img[int(sy * H):int(hy * H), max(0, x0 - 5):x0 + 5] = (30, 30, 220)  # fita vermelha (BGR)
    return img


def build(scene: Scene) -> Scene:
    rng = random.Random(scene.seed)
    bases = [(0.5 - scene.spread / 2, 0.88, 0.45, 1), (0.5 + scene.spread / 2, 0.87, 0.44, -1)]
    rest = [fighter_points(*b) for b in bases]
    scene.frames, scene.images = [], []
    for t in range(scene.n):
        crouch = max((_ramp(t, a, b) for a, b in scene.sonkyo), default=0.0)
        persons: List[Person] = []
        aka_pts = None
        for fi, (cx, ground, height, facing) in enumerate(bases):
            k, end, back, lean, adv, step, hidden = 0.0, None, 0.14, 0.0, 0.0, 0.0, ()
            for s in scene.strikes:
                if s.fighter != fi:
                    continue
                ks = _strike_k(t, s.impact)
                if ks > k:
                    ref, dy, back = TARGETS[s.target]
                    tx, ty = rest[1 - fi][ref]
                    k, lean = ks, s.lean
                    end = (tx - SHINAI * facing - 0.045 * facing, ty + dy)
                    hidden = ("RIGHT_ELBOW", "LEFT_ELBOW") if s.hide_elbow else ()
                adv = max(adv, 0.10 * _ramp(t, s.impact - 1, s.impact + 8, 3))
                step = max(step, 0.12 * _ramp(t, s.impact - 1, s.impact + 6, 2))
            pts = fighter_points(cx, ground, height, facing, crouch, k, end, back, adv, step, lean)
            if fi == 0:
                aka_pts = pts
            if scene.gap and scene.gap[0] == fi and scene.gap[1] <= t <= scene.gap[2]:
                continue
            if rng.random() < scene.absent:
                continue
            persons.append(_person(rng, 0, pts, scene, hidden))
        if rng.random() < scene.extra:  # árbitro na borda, mãos afastadas
            ref = fighter_points(rng.choice([0.08, 0.92]), 0.80, 0.40, 1)
            ref["LEFT_WRIST"], ref["RIGHT_WRIST"] = (ref["LEFT_HIP"][0] - 0.12, 0.6), (ref["RIGHT_HIP"][0] + 0.12, 0.6)
            persons.append(_person(rng, 0, ref, scene))
        rng.shuffle(persons)
        persons = [Person(i, p.score, p.bbox, p.keypoints) for i, p in enumerate(persons)]
        ts = t * 1000.0 / scene.fps
        scene.frames.append(PoseFrame("cena", t, ts, W, H, MODEL, tuple(persons)))
        scene.images.append(_image(rng, aka_pts))
    return scene


def random_scene(seed: int, complete: bool = False, fps: float = LEGACY_FPS) -> Scene:
    rng = random.Random(seed)
    n = rng.randint(260, 360)
    sonkyo = []
    if rng.random() < 0.8:
        sonkyo.append((rng.randint(8, 16), rng.randint(36, 48)))
    if rng.random() < 0.7:
        a = n - rng.randint(46, 56)
        sonkyo.append((a, a + rng.randint(24, 34)))
    strikes: List[Strike] = []
    t = rng.randint(70, 90)
    while t < n - 80:
        fighter = rng.randint(0, 1)
        strikes.append(Strike(fighter, t, rng.choice(list(TARGETS)), hide_elbow=not complete and rng.random() < 0.15,
                              lean=rng.choice([0.0, 0.0, 0.1, 0.25])))
        if rng.random() < 0.25:  # golpe quase simultâneo do outro lutador
            strikes.append(Strike(1 - fighter, t + rng.randint(3, 12), rng.choice(list(TARGETS))))
        t += rng.randint(45, 70)
    scene = Scene(n, fps, sonkyo, strikes, seed=seed, spread=rng.choice([0.40, 0.40, 0.40, 0.70, 0.16]))
    if not complete:
        scene.drop = rng.choice([0.0, 0.03, 0.10])
        scene.absent = rng.choice([0.0, 0.02, 0.06])
        scene.extra = rng.choice([0.0, 0.1])
        if rng.random() < 0.3:
            a = rng.randint(60, n - 60)
            scene.gap = (rng.randint(0, 1), a, a + rng.randint(3, 15))
    return build(scene)
