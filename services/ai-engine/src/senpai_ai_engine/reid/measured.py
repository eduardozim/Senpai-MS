"""Rastreamento de vários praticantes no modo treino, com as regras aprovadas em 2026-12-09 (#25).

Mesmas etapas de ``training_tracker.TrainingMultiKenshiTracker`` (associação com quem está em
cena, religação de quem sumiu há pouco, confirmação de pessoas novas), com estas mudanças:

- **T1, histórico no frame do vídeo:** ``process_frame`` recebe o índice real do frame
  (funciona com ``frame_step``). ``history`` devolve uma lista em que a posição *i* é o frame *i*;
  os frames observados durante a confirmação entram no histórico. Intervalos começam em 0.
- **T2, sem Re-ID automático por aparência:** quem sai (mais de ~3 s sem ser visto) não volta com
  o mesmo ID. Quem entra depois ganha ID novo, e ``merge_suggestions`` lista os pares possíveis
  com a nota de aparência, marcada como não calibrada. A junção é decisão do usuário.
- **T3, religação registrada:** a religação por posição de quem sumiu há pouco continua (é o que
  mantém o ID nas oclusões curtas), mas cada uma vira um ``ReassociationEvent`` com o tempo
  sumido e a distância.
- **T4, tempo real:** janelas convertidas pelo fps; a velocidade é deslocamento por tempo
  decorrido (o legado usa o deslocamento total depois de uma oclusão).
- **T5, sem estimativas:** proporções do corpo só com ombros, quadris e tornozelo observados, sem
  a altura na imagem; recorte da nuca só com orelha observada; candidato sem quadril nem nariz
  não tem posição e é descartado (o legado o coloca no centro da imagem).
- **T6, sem imagens:** nenhum recorte é guardado; a assinatura é só numérica.

- **T10:** cada candidato provisório recebe no máximo uma pessoa por frame. No legado, duas
  pessoas próximas contam duas confirmações no mesmo frame, e o candidato confirmado continua na
  lista de provisórios: o mesmo praticante pode ganhar dois IDs e uma pessoa real fica sem ID.
- **T9 (mantido):** como no legado, o candidato provisório precisa ser visto em frames
  processados seguidos; a tolerância de 3 frames do legado nunca age e não foi copiada.

Os raios de associação (0,44, 0,42 e 0,32 da imagem) são os do legado (T8, sem decisão).
Os candidatos devem conter só pontos observados.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..strikes.measured import Timing
from .signature import (
    KenshiAppearanceSignature,
    KenshiAppearanceSnapshot,
    KenshiReIDExtractor,
    _crop_safe,
    _extract_color_histogram,
    _extract_texture_edge_profile,
)

Landmarks = Mapping[str, Any]

# Constantes do legado, em frames de 30 fps (33,3 ms) ou em fração da imagem.
LOST_WINDOW = 90
SNAPSHOT_EVERY = 6
DENSE_SAMPLES = 15
EARLY_FRAMES = 12
MIN_HITS = 3
SPATIAL_RADIUS = 0.44
LOST_RADIUS = 0.42
TENTATIVE_RADIUS = 0.32
VELOCITY_CLIP = 0.08
VELOCITY_KEEP = 0.70


@dataclass(frozen=True)
class ReassociationEvent:
    kenshi_id: str
    frame_index: int
    gap_frames: int
    gap_ms: float
    distance: float


@dataclass(frozen=True)
class MergeSuggestion:
    earlier_id: str
    later_id: str
    score: float                     # nota de aparência do legado (não calibrada, T2)
    details: dict[str, float]
    gap_ms: float
    calibrated: bool = False


@dataclass(frozen=True)
class KenshiSummary:
    kenshi_id: str
    first_frame: int
    last_frame: int
    presence_frames: int
    reassociations: int
    left_scene: bool                 # passou mais de ~3 s sem ser visto


def center(lm: Landmarks) -> tuple[float, float] | None:
    """Centro do quadril, ou o nariz; ``None`` sem nenhum dos dois (o legado usa 0,5, 0,5)."""
    l_hip, r_hip = lm.get("LEFT_HIP"), lm.get("RIGHT_HIP")
    if l_hip and r_hip:
        return (l_hip["x"] + r_hip["x"]) / 2.0, (l_hip["y"] + r_hip["y"]) / 2.0
    nose = lm.get("NOSE")
    if nose:
        return nose["x"], nose["y"]
    return None


def measured_biometrics(lm: Landmarks) -> np.ndarray | None:
    """[tronco/perna, ombros/tronco, quadril/tronco] só com pontos observados (sem a altura na imagem)."""
    l_sh, r_sh = lm.get("LEFT_SHOULDER"), lm.get("RIGHT_SHOULDER")
    l_hip, r_hip = lm.get("LEFT_HIP"), lm.get("RIGHT_HIP")
    ankles = [a["y"] for a in (lm.get("LEFT_ANKLE"), lm.get("RIGHT_ANKLE")) if a is not None]
    if not (l_sh and r_sh and l_hip and r_hip and ankles):
        return None
    sh_y = (l_sh["y"] + r_sh["y"]) / 2.0
    hip_y = (l_hip["y"] + r_hip["y"]) / 2.0
    torso_h = abs(hip_y - sh_y)
    if torso_h < 0.02:
        return None
    legs_h = max(0.05, abs(float(np.mean(ankles)) - hip_y))
    return np.array([
        float(np.clip(torso_h / legs_h, 0.2, 2.5)),
        float(np.clip(abs(l_sh["x"] - r_sh["x"]) / torso_h, 0.4, 2.8)),
        float(np.clip(abs(l_hip["x"] - r_hip["x"]) / torso_h, 0.3, 2.2)),
    ], dtype=np.float32)


Cues = tuple[np.ndarray | None, np.ndarray | None, bool]


def _cues(crop: np.ndarray | None) -> Cues:
    if crop is None:
        return None, None, False
    return _extract_color_histogram(crop), _extract_texture_edge_profile(crop), True


def measured_snapshot(frame: np.ndarray | None, lm: Landmarks) -> KenshiAppearanceSnapshot:
    """Recortes do legado (zekken, nuca, lateral do tare) sem estimativas e sem guardar imagem."""
    orientation = KenshiReIDExtractor.determine_orientation(dict(lm))
    bio = measured_biometrics(lm)
    if frame is None or frame.size == 0:
        return KenshiAppearanceSnapshot(orientation=orientation, biometric_vector=bio, quality_score=0.4)

    h, w = frame.shape[:2]
    l_sh, r_sh = lm.get("LEFT_SHOULDER"), lm.get("RIGHT_SHOULDER")
    l_hip, r_hip = lm.get("LEFT_HIP"), lm.get("RIGHT_HIP")
    ears = [e for e in (lm.get("LEFT_EAR"), lm.get("RIGHT_EAR")) if e]
    torso_ok = bool(l_hip and r_hip and l_sh and r_sh)
    quality = 0.5
    zekken: Cues
    tenugui: Cues
    side: Cues
    zekken = tenugui = side = (None, None, False)

    if torso_ok:
        # torso_ok garante os quatro pontos; mypy não estreita por meio do bool.
        hip_mid_x = (l_hip["x"] + r_hip["x"]) / 2.0  # type: ignore[index]
        hip_mid_y = (l_hip["y"] + r_hip["y"]) / 2.0  # type: ignore[index]
        torso_h = abs(hip_mid_y - (l_sh["y"] + r_sh["y"]) / 2.0)  # type: ignore[index]
        if orientation in ("FRONT", "SIDE_LEFT", "SIDE_RIGHT"):
            zw = max(18, int(abs(l_hip["x"] - r_hip["x"]) * w * 0.90))  # type: ignore[index]
            zh = max(18, int(torso_h * h * 0.55))
            zx1, zy1 = int(hip_mid_x * w - zw // 2), int(hip_mid_y * h)
            zekken = _cues(_crop_safe(frame, zx1, zy1, zx1 + zw, zy1 + zh))
        if orientation in ("SIDE_LEFT", "SIDE_RIGHT"):
            chosen = l_hip if orientation == "SIDE_LEFT" else r_hip
            sw, sh_box = int(0.14 * w), int(torso_h * h * 0.45)
            sx1, sy1 = int(chosen["x"] * w - sw // 2), int(hip_mid_y * h)  # type: ignore[index]
            side = _cues(_crop_safe(frame, sx1, sy1, sx1 + sw, sy1 + sh_box))

    if orientation in ("BACK", "SIDE_LEFT", "SIDE_RIGHT") and ears:
        ear_x = float(np.mean([e["x"] for e in ears]))
        ear_y = float(np.mean([e["y"] for e in ears]))
        tw, th = int(0.12 * w), int(0.10 * h)
        tx1, ty1 = int(ear_x * w - tw // 2), int(ear_y * h - th * 0.3)
        tenugui = _cues(_crop_safe(frame, tx1, ty1, tx1 + tw, ty1 + th))

    quality += 0.25 * zekken[2] + 0.20 * tenugui[2] + 0.15 * side[2]
    return KenshiAppearanceSnapshot(
        orientation=orientation,
        zekken_hist=zekken[0], zekken_texture=zekken[1],
        tenugui_hist=tenugui[0], tenugui_texture=tenugui[1],
        side_tare_hist=side[0], side_tare_texture=side[1],
        biometric_vector=bio, quality_score=min(1.0, quality), best_crop=None,
    )


class _Track:
    def __init__(self, kenshi_id: str, lm: Landmarks, xy: tuple[float, float], frame_index: int):
        self.kenshi_id = kenshi_id
        self.status = "ACTIVE"           # "ACTIVE", "LOST" ou "DORMANT"
        self.hits = 1
        self.first_frame = frame_index
        self.last_seen = frame_index
        self.last_sample: int | None = None
        self.cx, self.cy = xy
        self.vx = self.vy = 0.0
        self.observations: dict[int, Landmarks] = {frame_index: lm}
        self.signature = KenshiAppearanceSignature(kenshi_id)
        self.reassociations = 0

    def update(self, lm: Landmarks, xy: tuple[float, float], frame_index: int, scale: float,
               snap: KenshiAppearanceSnapshot | None) -> None:
        dt = (frame_index - self.last_seen) * scale
        for axis, pos in (("x", xy[0]), ("y", xy[1])):
            raw = (pos - getattr(self, f"c{axis}")) / dt
            v = VELOCITY_KEEP * getattr(self, f"v{axis}") + (1 - VELOCITY_KEEP) * float(np.clip(raw, -VELOCITY_CLIP, VELOCITY_CLIP))
            setattr(self, f"v{axis}", v)
        self.cx, self.cy = xy
        self.last_seen = frame_index
        self.hits += 1
        self.status = "ACTIVE"
        self.observations[frame_index] = lm
        if snap is not None:
            self.signature.update(snap)
            self.last_sample = frame_index


class TrainingTracker:
    def __init__(self, fps: float):
        self.timing = Timing.for_fps(fps)
        self.fps = fps
        self.tracks: dict[str, _Track] = {}
        self.tentatives: list[_Track] = []
        self.reassociation_events: list[ReassociationEvent] = []
        self.unpositioned_candidates = 0
        self._next_num = 1
        self._last_frame: int | None = None

    def _new_id(self) -> str:
        k_id = f"KENSHI_{self._next_num:02d}"
        self._next_num += 1
        return k_id

    def _wants_sample(self, track: _Track, frame_index: int) -> bool:
        return (track.signature.sample_count < DENSE_SAMPLES or track.last_sample is None
                or frame_index - track.last_sample >= self.timing.frames(SNAPSHOT_EVERY))

    def process_frame(self, candidates: Sequence[Landmarks], frame_index: int,
                      frame: np.ndarray | None = None) -> dict[str, Landmarks | None]:
        if self._last_frame is not None and frame_index <= self._last_frame:
            raise ValueError("frame_index deve ser crescente")
        if frame_index < 0:
            raise ValueError("frame_index negativo")
        t, scale = self.timing, self.timing.displacement_scale
        step = 0 if self._last_frame is None else frame_index - self._last_frame
        self._last_frame = frame_index

        centers = [center(lm) for lm in candidates]
        self.unpositioned_candidates += sum(c is None for c in centers)
        free = [j for j, c in enumerate(centers) if c is not None]

        def snap_for(j: int) -> KenshiAppearanceSnapshot:
            return measured_snapshot(frame, candidates[j])

        results: dict[str, Landmarks | None] = {}

        def assign(ids: list[str], radius: float, predict: bool) -> list[tuple[str, int, float]]:
            if not ids or not free:
                return []
            cost = np.zeros((len(ids), len(free)), dtype=np.float32)
            for i, k_id in enumerate(ids):
                tr = self.tracks[k_id]
                dt = (frame_index - tr.last_seen) * scale if predict else 0.0
                px, py = tr.cx + tr.vx * dt, tr.cy + tr.vy * dt
                for jj, j in enumerate(free):
                    cx, cy = centers[j]  # type: ignore[misc]
                    cost[i, jj] = float(np.hypot(px - cx, py - cy))
            rows, cols = linear_sum_assignment(cost)
            out = [(ids[r], free[c], float(cost[r, c])) for r, c in zip(rows, cols) if cost[r, c] <= radius]
            for _, j, _ in out:
                free.remove(j)
            return out

        # 1. Quem está em cena (posição prevista pela velocidade)
        for k_id, j, _ in assign([k for k, tr in self.tracks.items() if tr.status == "ACTIVE"], SPATIAL_RADIUS, True):
            tr = self.tracks[k_id]
            tr.update(candidates[j], centers[j], frame_index, scale, snap_for(j) if self._wants_sample(tr, frame_index) else None)  # type: ignore[arg-type]
            results[k_id] = candidates[j]

        # 2. Quem sumiu há pouco: religação por posição, registrada (T3)
        for k_id, j, dist in assign([k for k, tr in self.tracks.items() if tr.status == "LOST"], LOST_RADIUS, False):
            tr = self.tracks[k_id]
            gap = frame_index - tr.last_seen
            self.reassociation_events.append(ReassociationEvent(k_id, frame_index, gap, gap * 1000.0 / self.fps, dist))
            tr.reassociations += 1
            tr.update(candidates[j], centers[j], frame_index, scale, snap_for(j) if self._wants_sample(tr, frame_index) else None)  # type: ignore[arg-type]
            results[k_id] = candidates[j]

        # 3. Pessoas novas: confirmação (sem Re-ID por aparência, T2)
        early = frame_index < t.frames(EARLY_FRAMES)
        kept: list[_Track] = []
        for j in free:
            xy = centers[j]
            best, best_d = None, TENTATIVE_RADIUS
            for tent in self.tentatives:
                if tent.last_seen == frame_index:   # já recebeu uma pessoa neste frame
                    continue
                d = float(np.hypot(tent.cx - xy[0], tent.cy - xy[1]))  # type: ignore[index]
                if d < best_d:
                    best, best_d = tent, d
            if best is not None:
                best.update(candidates[j], xy, frame_index, scale, snap_for(j))  # type: ignore[arg-type]
                if best.hits >= (1 if early else t.frames(MIN_HITS)):
                    best.kenshi_id = self._new_id()
                    best.signature.kenshi_id = best.kenshi_id
                    self.tracks[best.kenshi_id] = best
                    results[best.kenshi_id] = candidates[j]
                else:
                    kept.append(best)
            else:
                new = _Track("TENTATIVE", candidates[j], xy, frame_index)  # type: ignore[arg-type]
                new.signature.update(snap_for(j))
                new.last_sample = frame_index
                if early:
                    new.kenshi_id = self._new_id()
                    new.signature.kenshi_id = new.kenshi_id
                    self.tracks[new.kenshi_id] = new
                    results[new.kenshi_id] = candidates[j]
                else:
                    kept.append(new)
        # Como no legado, quem não foi visto neste frame deixa de ser candidato (T9).
        self.tentatives = kept

        # 4. Quem não foi visto
        for k_id, tr in self.tracks.items():
            if k_id in results:
                continue
            results[k_id] = None
            if tr.status == "ACTIVE":
                tr.status = "LOST"
            tr.hits = 0
            decay = VELOCITY_KEEP ** (step * scale)
            tr.vx *= decay
            tr.vy *= decay
            if frame_index - tr.last_seen > t.frames(LOST_WINDOW):
                tr.status = "DORMANT"
        return results

    def history(self, kenshi_id: str, total_frames: int) -> list[Landmarks | None]:
        """Poses do praticante; a posição *i* é o frame *i* do vídeo."""
        obs = self.tracks[kenshi_id].observations
        return [obs.get(f) for f in range(total_frames)]

    def presence_intervals(self, kenshi_id: str) -> list[tuple[int, int]]:
        tr = self.tracks[kenshi_id]
        return [(tr.first_frame, tr.last_seen)]

    def summary(self) -> list[KenshiSummary]:
        return [KenshiSummary(k, tr.first_frame, tr.last_seen, len(tr.observations), tr.reassociations,
                              tr.status == "DORMANT") for k, tr in self.tracks.items()]

    def merge_suggestions(self) -> list[MergeSuggestion]:
        """Pares (quem saiu, quem entrou depois), da maior para a menor nota de aparência."""
        out = []
        for a in self.tracks.values():
            for b in self.tracks.values():
                if a.last_seen < b.first_frame:
                    score, details = a.signature.compute_similarity(b.signature)
                    out.append(MergeSuggestion(a.kenshi_id, b.kenshi_id, score, details,
                                               (b.first_frame - a.last_seen) * 1000.0 / self.fps))
        return sorted(out, key=lambda s: (-s.score, s.earlier_id, s.later_id))
