"""Análise do modo treino com medição explícita (#25, adendo de 2026-12-09 ao ADR 0001).

Mesmas fórmulas e pesos do legado (``legacy.pillar_metrics``), com as regras aprovadas:

- **Modalidade (G3, G4):** informada pelo usuário, para o vídeo inteiro ou por trecho. Sem ela, a
  modalidade fica "não informada". A regra fixa do legado vira só sugestão, sem confiança, e recebe
  a presença real do Sonkyō (K1). O classificador treinado não é usado (dados sem licença, ADR 0003).
- **Repetições (G1):** os golpes de cada praticante são contados, sem veredito.
- **Pilares (G2):** submétrica sem medida fica ``None`` com o motivo; pilar com submétrica
  obrigatória sem medida fica ``None``. O Ki-Ken-Tai-Ichi continua opcional, como no legado.
  Fórmulas e pesos são heurística não calibrada (#24).
- **G5:** a amplitude do furikaburi é limitada a 1 por frame (o legado só limita por repetição).
- **G6, G6b:** fps real; a fadiga compara as metades das notas de postura (o legado corta pelo
  número de poses e pode dar NaN) e exige o mesmo tempo mínimo do legado (15 frames de 30 fps).
- **G8:** praticante ausente num trecho não é avaliado nele (o legado usa as poses do vídeo todo).
- **G9:** cada bloco lê as poses pelas posições reais (o legado concatena trechos e lê pelo frame).
- **TR1, TR2 (#272):** falta de imagem no meio do vídeo é tempo não medido: não conta como presença, e o intervalo
  entre golpes que a atravessa não entra no ritmo.

Entrada: históricos só com pontos observados e do mesmo tamanho (posição *i* = *i*-ésimo frame).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

import numpy as np

from ..measured import Measurement
from ..sonkyo.measured import detect_match_bounds
from ..strikes.measured import DetectedStrike, Timing, detect_strikes_measured
from .legacy import auto_segments, measure_kikentai
from .modalities import FUMIKOMI_MODALITIES, KIKENTAI_MIN_MEASURED_FRACTION, MODALITIES

Pose = Mapping[str, Any] | None

MANUAL = "MANUAL"
NOT_INFORMED = "NAO_INFORMADA"
MIN_VALID_POSES = 10        # frames de 30 fps (pipeline.py:1226)
FATIGUE_MIN_HALF = 15       # frames de 30 fps (training_analyzer.py:1033)
CADENCE_MIN_MINUTES = 0.1   # o legado mede a cadência em pelo menos 6 s
PRESENCE_FULL = 0.70        # presente em 70% do trecho: conta o trecho inteiro (legado)

MOV_WEIGHTS = (("verticalidade_coluna", 0.35), ("nivelamento_ombros", 0.25),
               ("alinhamento_base_pes", 0.20), ("amplitude_furikaburi", 0.20))
CONST_WEIGHTS = (("regularidade_ritmo", 0.45), ("resistencia_fadiga", 0.35), ("adequacao_cadencia", 0.20))
OVERALL_WEIGHTS = (0.35, 0.35, 0.30)

NO_MODALITY = "modalidade não informada"
MIXED_MODALITY = "a modalidade muda ao longo do vídeo"
PARTIAL_MODALITY = "modalidade informada só em parte do vídeo"


@dataclass(frozen=True)
class Segment:
    start: int                       # posição inicial (inclusiva)
    end: int                         # posição final (exclusiva)
    modality_key: str | None
    source: str                      # MANUAL ou NAO_INFORMADA


@dataclass(frozen=True)
class Pillar:
    score: float | None           # 0-100; None se faltar submétrica obrigatória
    submetrics: Mapping[str, Measurement]
    reason: str | None = None


@dataclass(frozen=True)
class Repetition:
    strike: DetectedStrike
    center: float | None          # 0-100
    target: float | None
    posture: float | None
    furikaburi: float | None
    kikentai_ms: float | None
    kikentai: float | None


@dataclass(frozen=True)
class KenshiTraining:
    kenshi_id: str
    observed_frames: int
    presence_s: float
    repetitions: tuple[Repetition, ...]
    cadence_cpm: float
    interval_std_s: float | None
    movimentacao: Pillar
    precisao: Pillar
    constancia: Pillar
    overall: float | None         # como no legado: dos pilares arredondados a 1 casa


@dataclass(frozen=True)
class SegmentResult:
    segment: Segment
    kenshis: tuple[KenshiTraining, ...]


@dataclass(frozen=True)
class Block:
    modality_key: str
    segment_indexes: tuple[int, ...]
    frames: int
    kenshis: tuple[KenshiTraining, ...]


@dataclass(frozen=True)
class Suggestion:
    """Sugestão de modalidade pela regra fixa do legado: heurística, confiança não medida."""

    has_sonkyo: bool
    segments: tuple[tuple[int, int, str], ...]


@dataclass(frozen=True)
class TrainingAnalysis:
    fps: float
    frames: int
    modality_key: str | None      # do vídeo inteiro, quando há uma só
    strikes: Mapping[str, tuple[DetectedStrike, ...]]
    kenshis: tuple[KenshiTraining, ...]
    segments: tuple[SegmentResult, ...]
    blocks: tuple[Block, ...]
    suggestion: Suggestion


# --- Trechos ------------------------------------------------------------------------------------

def validate_segments(segments: Sequence[Segment], frames: int) -> None:
    previous_end = 0
    for seg in segments:
        if seg.modality_key not in MODALITIES:
            raise ValueError(f"modalidade desconhecida: {seg.modality_key}")
        if not (0 <= seg.start < seg.end <= frames):
            raise ValueError(f"trecho fora do vídeo: {seg.start}-{seg.end}")
        if seg.start < previous_end:
            raise ValueError("trechos fora de ordem ou sobrepostos")
        previous_end = seg.end


def segments_from_ms(timestamps_ms: Sequence[float], specs: Sequence[tuple[float, float, str]]) -> list[Segment]:
    """Trechos em ms do vídeo -> posições: entra o frame com instante em ``[início, fim)``."""
    out = []
    for start_ms, end_ms, key in specs:
        if not end_ms > start_ms:
            raise ValueError("trecho com fim antes do início")
        positions = [p for p, ts in enumerate(timestamps_ms) if start_ms <= ts < end_ms]
        if not positions:
            raise ValueError(f"trecho sem frames: {start_ms}-{end_ms} ms")
        out.append(Segment(positions[0], positions[-1] + 1, key, MANUAL))
    return out


# --- Pilares ------------------------------------------------------------------------------------

def _mean_score(values: list[float], reason: str) -> Measurement:
    return Measurement(float(np.mean(values)) * 100.0) if values else Measurement(None, reason)


def _weighted(subs: Mapping[str, Measurement], weights: Sequence[tuple[str, float]], divisor: float = 1.0) -> Pillar:
    missing = [name for name, _ in weights if not subs[name].measured]
    if missing:
        return Pillar(None, subs, "submétrica obrigatória sem medida: " + ", ".join(missing))
    total = sum(subs[name].value * w for name, w in weights) / divisor  # type: ignore[operator, misc]
    return Pillar(float(np.clip(total, 0.0, 100.0)), subs)


def _presence(observed: int, span: int, fps: float, span_rule: bool) -> float:
    """Segundos de presença. Nos trechos e blocos, o legado conta o trecho inteiro para quem está
    em 70% dele; no vídeo inteiro, conta só os frames vistos (``presence_frames`` do rastreador)."""
    if span_rule and observed / span >= PRESENCE_FULL:
        return span / fps
    return observed / fps


def _missing(gaps: Sequence[tuple[int, int]], start: int, end: int) -> int:
    """Posições de ``[start, end)`` sem frame recebido: as que ficam entre os dois lados de cada falta."""
    return sum(max(0, min(end, after) - max(start, before + 1)) for before, after in gaps)


def _crosses(gaps: Sequence[tuple[int, int]], first: int, second: int) -> bool:
    return any(first <= before and second >= after for before, after in gaps)


def kenshi_training(
    kenshi_id: str,
    history: Sequence[Pose],
    spans: Sequence[tuple[int, int]],
    strikes: Sequence[DetectedStrike],
    modality_key: str | None,
    fps: float,
    modality_reason: str = NO_MODALITY,
    span_rule: bool = True,
    gaps: Sequence[tuple[int, int]] = (),
) -> KenshiTraining | None:
    """Pilares de um praticante nos trechos ``spans``; None se ele não aparece neles.

    ``gaps`` (#272, TR1 e TR2): faltas de imagem no vídeo, da última posição antes à primeira depois. O tempo delas não
    conta como presença, e o intervalo entre golpes que atravessa uma falta não entra no ritmo.
    """
    timing = Timing.for_fps(fps)
    positions = [p for a, b in spans for p in range(a, b)]
    valid = cast("list[Mapping[str, Any]]", [history[p] for p in positions if history[p]])
    if not valid:
        return None
    presence_s = sum(_presence(sum(1 for p in range(a, b) if history[p]), b - a - _missing(gaps, a, b), fps, span_rule)
                     for a, b in spans)
    in_spans = [s for s in strikes if any(a <= s.impact_frame < b for a, b in spans)]

    posture, shoulders, heels, furi = [], [], [], []
    lm: Pose
    for lm in valid:
        if "LEFT_SHOULDER" in lm and "LEFT_HIP" in lm:
            posture.append(max(0.0, 1.0 - abs(lm["LEFT_SHOULDER"]["x"] - lm["LEFT_HIP"]["x"]) * 4.0))
        if "LEFT_SHOULDER" in lm and "RIGHT_SHOULDER" in lm:
            shoulders.append(max(0.0, 1.0 - abs(lm["LEFT_SHOULDER"]["y"] - lm["RIGHT_SHOULDER"]["y"]) * 8.0))
        if "LEFT_ANKLE" in lm and "RIGHT_ANKLE" in lm:
            heels.append(max(0.0, 1.0 - abs(lm["LEFT_ANKLE"]["y"] - lm["RIGHT_ANKLE"]["y"]) * 3.0))
        if "RIGHT_WRIST" in lm and "NOSE" in lm:
            furi.append(min(1.0, max(0.0, 1.0 - (lm["RIGHT_WRIST"]["y"] - lm["NOSE"]["y"]))))  # G5
    mov = _weighted({
        "verticalidade_coluna": _mean_score(posture, "ombro ou quadril esquerdo ausente em todos os frames"),
        "nivelamento_ombros": _mean_score(shoulders, "um dos ombros ausente em todos os frames"),
        "alinhamento_base_pes": _mean_score(heels, "um dos tornozelos ausente em todos os frames"),
        "amplitude_furikaburi": _mean_score(furi, "pulso direito ou nariz ausente em todos os frames"),
    }, MOV_WEIGHTS)

    uses_fumikomi = modality_key in FUMIKOMI_MODALITIES
    furi_window = max(3, int(round(0.6 * fps)))
    reps: list[Repetition] = []
    centers, targets, kikentai = [], [], []
    for st in in_spans:
        p = st.impact_frame
        lm = history[p]
        center = target = post = furikaburi = kkt_ms = kkt = None
        if lm and "RIGHT_WRIST" in lm and "NOSE" in lm:
            lat = abs(lm["RIGHT_WRIST"]["x"] - lm["NOSE"]["x"])
            centers.append(max(0.0, 1.0 - lat * 5.0))
            targets.append(max(0.0, 1.0 - lat * 3.5))
            center, target = centers[-1] * 100.0, targets[-1] * 100.0
        if lm and "LEFT_SHOULDER" in lm and "LEFT_HIP" in lm:
            post = max(0.0, 1.0 - abs(lm["LEFT_SHOULDER"]["x"] - lm["LEFT_HIP"]["x"]) * 4.0) * 100.0
        vals = [max(0.0, 1.0 - (b["RIGHT_WRIST"]["y"] - b["NOSE"]["y"]))
                for b in history[max(0, p - furi_window):p + 1] if b and "RIGHT_WRIST" in b and "NOSE" in b]
        if vals:
            furikaburi = min(1.0, max(vals)) * 100.0
        if uses_fumikomi:
            measured_kkt = measure_kikentai(history, p, fps)
            if measured_kkt is not None:
                kkt_ms, kkt = measured_kkt
                kikentai.append(kkt / 100.0)
        reps.append(Repetition(st, center, target, post, furikaburi, kkt_ms, kkt))

    if not in_spans:
        no_target = "nenhuma repetição"
    else:
        no_target = "pulso direito ou nariz ausente no impacto de todas as repetições"
    traj = _mean_score(targets, no_target)
    cent = _mean_score(centers, no_target)
    kkt_min = max(2, int(math.ceil(KIKENTAI_MIN_MEASURED_FRACTION * len(in_spans))))
    if modality_key is None:
        kkt_m = Measurement(None, modality_reason)
    elif not uses_fumikomi:
        kkt_m = Measurement(None, "não se aplica a esta modalidade (sem fumikomi)")
    elif not in_spans:
        kkt_m = Measurement(None, "nenhuma repetição")
    elif len(kikentai) < kkt_min:
        kkt_m = Measurement(None, f"o pé do fumikomi foi medido em {len(kikentai)} de {len(in_spans)} repetições "
                                  f"(mínimo {kkt_min})")
    else:
        kkt_m = _mean_score(kikentai, "")
    prec_subs = {"trajetoria_alvo": traj, "controle_linha_centro": cent, "kikentai_sincronismo": kkt_m}
    if kkt_m.measured:
        prec = _weighted(prec_subs, (("trajetoria_alvo", 0.40), ("kikentai_sincronismo", 0.35),
                                     ("controle_linha_centro", 0.25)))
    else:
        prec = _weighted(prec_subs, (("trajetoria_alvo", 0.40), ("controle_linha_centro", 0.25)), divisor=0.65)

    cadence = len(in_spans) / max(CADENCE_MIN_MINUTES, presence_s / 60.0)
    std_s: float | None = None
    if len(in_spans) >= 3:
        impacts = [s.impact_frame for s in in_spans]
        intervals = [(b - a) / fps for a, b in itertools.pairwise(impacts) if not _crosses(gaps, a, b)]
        if len(intervals) >= 2:
            std_s = float(np.std(intervals))
            ritmo = Measurement(max(0.0, 1.0 - std_s / max(0.1, float(np.mean(intervals)))) * 100.0)
        else:
            ritmo = Measurement(None, "menos de 2 intervalos entre golpes sem falta de imagem no meio")
    else:
        ritmo = Measurement(None, f"{len(in_spans)} repetições (mínimo 3)")
    half = len(posture) // 2
    if half >= timing.frames(FATIGUE_MIN_HALF):
        ratio = float(np.mean(posture[half:])) / max(0.01, float(np.mean(posture[:half])))
        fadiga = Measurement(float(np.clip(ratio * 100.0, 50.0, 100.0)))
    else:
        fadiga = Measurement(None, f"{len(posture)} frames com ombro e quadril esquerdos "
                                   f"(mínimo {2 * timing.frames(FATIGUE_MIN_HALF)})")
    if modality_key is None:
        adequacao = Measurement(None, modality_reason)
    else:
        lo, hi = MODALITIES[modality_key].expected_cadence_cpm
        if lo <= cadence <= hi:
            adequacao = Measurement(95.0)
        elif cadence < lo:
            adequacao = Measurement(max(50.0, 95.0 - (lo - cadence) * 3.0))
        else:
            adequacao = Measurement(max(60.0, 95.0 - (cadence - hi) * 1.5))
    const = _weighted({"regularidade_ritmo": ritmo, "resistencia_fadiga": fadiga, "adequacao_cadencia": adequacao},
                      CONST_WEIGHTS)

    pillars = (mov.score, prec.score, const.score)
    overall = None
    if all(s is not None for s in pillars):
        rounded = [round(s, 1) for s in pillars]  # type: ignore[arg-type]
        overall = round(sum(s * w for s, w in zip(rounded, OVERALL_WEIGHTS)), 1)
    return KenshiTraining(kenshi_id, len(valid), presence_s, tuple(reps), cadence, std_s, mov, prec, const, overall)


# --- Sessão --------------------------------------------------------------------------------------

def _by_presence(histories: Mapping[str, Sequence[Pose]]) -> list[str]:
    return sorted(histories, key=lambda k: sum(1 for p in histories[k] if p), reverse=True)


def suggest_modality(
    histories: Mapping[str, Sequence[Pose]],
    strikes: Mapping[str, Sequence[DetectedStrike]],
    frames: int,
    fps: float,
) -> Suggestion:
    """Regra fixa do legado (janelas, suavização, fusão), com o Sonkyō real e sem confiança."""
    order = _by_presence(histories)
    primary = list(histories[order[0]])
    secondary = list(histories[order[1]]) if len(order) > 1 else None
    bounds = detect_match_bounds(primary, secondary, fps)
    has_sonkyo = bounds.initial is not None or bounds.final is not None
    indexed = sorted(((s.impact_frame, round(s.impact_frame / fps, 2), s.strike_type or "INDETERMINADO")
                      for k in order for s in strikes.get(k, ())), key=lambda r: r[0])
    segs = auto_segments(primary, secondary, indexed, frames, fps, has_sonkyo)
    return Suggestion(has_sonkyo, tuple((s["start_frame"], s["end_frame"], s["modality_key"]) for s in segs))


def analyze_training(
    histories: Mapping[str, Sequence[Pose]],
    fps: float,
    modality_key: str | None = None,
    segments: Sequence[Segment] | None = None,
    gaps: Sequence[tuple[int, int]] = (),
) -> TrainingAnalysis:
    """Repetições, trechos, blocos e pilares de cada praticante. ``gaps``: veja ``kenshi_training``."""
    if not histories:
        raise ValueError("nenhum praticante")
    lengths = {len(h) for h in histories.values()}
    if len(lengths) != 1:
        raise ValueError("históricos com tamanhos diferentes")
    frames = lengths.pop()
    if frames == 0:
        raise ValueError("histórico vazio")
    if modality_key is not None and segments:
        raise ValueError("informe a modalidade do vídeo inteiro ou os trechos, não os dois")
    if modality_key is not None and modality_key not in MODALITIES:
        raise ValueError(f"modalidade desconhecida: {modality_key}")
    timing = Timing.for_fps(fps)
    order = _by_presence(histories)

    strikes: dict[str, tuple[DetectedStrike, ...]] = {}
    for k in order:
        if sum(1 for p in histories[k] if p) >= timing.frames(MIN_VALID_POSES):
            strikes[k] = tuple(detect_strikes_measured(histories[k], fps, attacker_id=k))
        else:
            strikes[k] = ()

    if segments:
        validate_segments(segments, frames)
        segs = list(segments)
    else:
        segs = [Segment(0, frames, modality_key, MANUAL if modality_key else NOT_INFORMED)]

    keys = {s.modality_key for s in segs}
    covers = sum(s.end - s.start for s in segs) == frames
    whole = next(iter(keys)) if len(keys) == 1 and covers else None
    informed = keys - {None}
    if not informed:
        whole_reason = NO_MODALITY
    elif len(informed) > 1:
        whole_reason = MIXED_MODALITY
    else:
        whole_reason = PARTIAL_MODALITY

    def evaluate(spans: Sequence[tuple[int, int]], key: str | None, reason: str = NO_MODALITY,
                 span_rule: bool = True) -> tuple[KenshiTraining, ...]:
        out = [kenshi_training(k, histories[k], spans, strikes[k], key, fps, reason, span_rule, gaps)
               for k in order]
        return tuple(r for r in out if r is not None)

    seg_results = tuple(SegmentResult(s, evaluate([(s.start, s.end)], s.modality_key)) for s in segs)
    blocks: list[Block] = []
    grouped: dict[str, list[int]] = {}
    for i, s in enumerate(segs):
        if s.modality_key is not None:
            grouped.setdefault(s.modality_key, []).append(i)
    for key, idxs in grouped.items():
        spans = [(segs[i].start, segs[i].end) for i in idxs]
        blocks.append(Block(key, tuple(idxs), sum(b - a - _missing(gaps, a, b) for a, b in spans),
                            evaluate(spans, key)))

    return TrainingAnalysis(
        fps=fps,
        frames=frames,
        modality_key=whole,
        strikes=strikes,
        kenshis=evaluate([(0, frames)], whole, whole_reason, span_rule=False),
        segments=seg_results,
        blocks=tuple(blocks),
        suggestion=suggest_modality(histories, strikes, frames, fps),
    )
