"""Análise de luta de ponta a ponta com medição explícita (#25).

Etapas, na ordem do legado (pipeline.py:232-680), com as regras aprovadas:

1. ``track_video``: pose (YOLO26), adaptador e rastreamento de Aka e Shiro, lote a lote. A
   imagem só é usada pelo rastreamento (fita vermelha) e não é guardada. Cada frame mantém o
   índice e o instante reais do vídeo.
2. ``analyze_tracks``: só pontos observados (pose projetada ou interpolada conta como ausente),
   limites da luta pelo Sonkyō, golpes, avaliação multimodal e câmera, pilares com o fps real e
   o veredito do ``kendo-rules`` com o perfil aprovado (#17).

Diferenças em relação ao legado, além das já aprovadas em cada módulo:

- **P1:** sem pose observada do atacante no impacto, postura e ângulo da câmera ficam sem
  medida. Nunca se usa a pose de outro lutador.
- **P2:** os dois lutadores entram juntos nos limites da luta (``detect_match_bounds``); não há
  escolha de lutador principal.
- **P5:** golpe de tipo indeterminado (S2) não é avaliado e vai para ``undetermined`` com o
  motivo.

``analyze_video`` junta tudo a partir de um arquivo (requer o extra ``video``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import senpai_kendo_rules as kr
from senpai_schemas import ModelInfo, PoseFrame

from ..legacy_adapter import frame_to_legacy
from ..measured import Measurement, measure_fumikomi, measure_zanshin, observed_track
from ..multimodal.measured import MultimodalResult, evaluate_multimodal, measure_posture_with_camera
from ..origin import INTERPOLATED, OBSERVED, PERSISTED
from ..sonkyo.measured import ManualInterval, MatchBounds, detect_match_bounds
from ..strikes.measured import AKA, DetectedStrike, detect_match_strikes_measured
from ..tracking.combatant import CombatantTracker, TrackedPose, interpolate_track


class PipelineError(ValueError):
    """Análise impossível com os dados recebidos (``code`` estável, sem dados do vídeo)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class PoseEstimator(Protocol):
    def predict(
        self, frames: Sequence[Any], source_id: str, frame_indices: Sequence[int], timestamps_ms: Sequence[float]
    ) -> list[PoseFrame]: ...


class FrameLike(Protocol):
    @property
    def index(self) -> int: ...
    @property
    def timestamp_ms(self) -> float: ...
    @property
    def image(self) -> Any: ...


class CancelLike(Protocol):
    def raise_if_cancelled(self, frames_read: int = 0) -> None: ...


# --- 1. Pose e rastreamento -------------------------------------------------------------------

@dataclass(frozen=True)
class TrackedVideo:
    """Poses rastreadas de um vídeo, sem imagens. Posição ``p`` = ``p``-ésimo frame entregue."""

    source_id: str
    width: int
    height: int
    model: ModelInfo
    frame_indices: tuple[int, ...]
    timestamps_ms: tuple[float, ...]
    aka: tuple[TrackedPose | None, ...]
    shiro: tuple[TrackedPose | None, ...]

    def __len__(self) -> int:
        return len(self.frame_indices)


def track_video(
    batches: Iterable[Sequence[FrameLike]],
    estimator: PoseEstimator,
    source_id: str,
    cancel: CancelLike | None = None,
    progress: Callable[[int], None] | None = None,
    tracker: CombatantTracker | None = None,
) -> TrackedVideo:
    """Pose, adaptador e rastreamento (pipeline.py:300-360), lote a lote."""
    tracker = tracker or CombatantTracker()
    indices: list[int] = []
    stamps: list[float] = []
    aka: list[TrackedPose | None] = []
    shiro: list[TrackedPose | None] = []
    first: PoseFrame | None = None
    for batch in batches:
        if cancel is not None:
            cancel.raise_if_cancelled(len(indices))
        if not batch:
            continue
        poses = estimator.predict(
            [f.image for f in batch], source_id, [f.index for f in batch], [f.timestamp_ms for f in batch]
        )
        if len(poses) != len(batch):
            raise PipelineError("estimador_inconsistente", f"{len(poses)} poses para {len(batch)} frames")
        for frame, pose in zip(batch, poses):
            if pose.frame_index != frame.index:
                raise PipelineError("estimador_inconsistente", f"frame {frame.index} recebeu {pose.frame_index}")
            if first is None:
                first = pose
            candidates = frame_to_legacy(pose)
            tf = tracker.track(
                [c.landmarks for c in candidates], frame=frame.image, synthesized=[c.synthesized for c in candidates]
            )
            indices.append(frame.index)
            stamps.append(frame.timestamp_ms)
            aka.append(tf.aka)
            shiro.append(tf.shiro)
        if progress is not None:
            progress(len(indices))
    if first is None:
        raise PipelineError("sem_frames")
    return TrackedVideo(
        source_id, first.width, first.height, first.model, tuple(indices), tuple(stamps), tuple(aka), tuple(shiro)
    )


# --- 2. Análise -------------------------------------------------------------------------------

@dataclass(frozen=True)
class StrikeAnalysis:
    strike: DetectedStrike
    multimodal: MultimodalResult
    fumikomi: Measurement
    posture: Measurement
    zanshin: Measurement
    approximated: tuple[str, ...]
    verdict: Mapping[str, Any]


@dataclass(frozen=True)
class MatchAnalysis:
    tracked: TrackedVideo
    fps: float
    profile: kr.ProfileVersion
    bounds: MatchBounds
    strikes: tuple[StrikeAnalysis, ...]
    undetermined: tuple[DetectedStrike, ...]

    def frame(self, position: int) -> int:
        return self.tracked.frame_indices[position]

    def timestamp_ms(self, position: int) -> float:
        return self.tracked.timestamps_ms[position]


def _approximated(mm: MultimodalResult, posture: Measurement, zanshin: Measurement) -> tuple[str, ...]:
    out: list[str] = []
    if mm.collision.measured and mm.collision.approximation:
        out.append("target_impact")  # ponta do shinai projetada pelo antebraço (M5)
    if posture.measured and posture.detail and posture.detail.get("compensated"):
        out.append("posture")  # compensada por um ângulo heurístico (C3)
    if zanshin.measured:
        out.append("zanshin")  # #16
    if mm.seme.measured:
        out.append("seme")  # M7
    return tuple(out)


def evaluate_strike_measured(
    strike: DetectedStrike,
    attacker: Sequence[Mapping[str, Any] | None],
    defender: Sequence[Mapping[str, Any] | None],
    fps: float,
    profile: kr.ProfileVersion,
) -> StrikeAnalysis:
    """Passo 5 do legado para um golpe de tipo determinado, com medição explícita."""
    if strike.strike_type is None:
        raise ValueError("golpe de tipo indeterminado não é avaliado (S2)")
    impact = strike.impact_frame
    mm = evaluate_multimodal(strike.strike_type, attacker, defender, impact, fps)
    inputs = kr.resolve_measured_inputs(mm.pillar_inputs(), mm.maai_3d.value, profile.config)
    fumikomi = measure_fumikomi(attacker, impact, fps)
    posture = measure_posture_with_camera(attacker[impact] if impact < len(attacker) else None, mm.camera_angle)
    zanshin = measure_zanshin(attacker, impact, strike.end_frame)
    approximated = _approximated(mm, posture, zanshin)
    verdict = kr.evaluate_measured_strike(
        profile.config,
        target_score=inputs.target_score,
        fumikomi_score=fumikomi.value,
        posture_score=posture.value,
        zanshin_score=zanshin.value,
        hasuji_score=inputs.hasuji_score,
        seme_score=inputs.seme_score,
        strike_type=strike.strike_type,
        is_ku_totsu=inputs.is_ku_totsu,
        suppressed_by=mm.action.rule if mm.action.suppress else None,
        is_contact_range=inputs.is_contact_range,
        approximated=approximated,
    )
    verdict = {**verdict, "maai_3d": inputs.maai_3d, "ku_totsu_threshold": inputs.ku_totsu_threshold}
    return StrikeAnalysis(strike, mm, fumikomi, posture, zanshin, approximated, verdict)


def analyze_tracks(
    tracked: TrackedVideo,
    fps: float,
    profile: kr.ProfileVersion,
    initial_manual: ManualInterval | None = None,
    final_manual: ManualInterval | None = None,
) -> MatchAnalysis:
    """Limites, golpes e vereditos a partir das poses rastreadas (só pontos observados)."""
    if not isinstance(profile, kr.ProfileVersion):
        raise TypeError("profile deve ser um ProfileVersion aprovado (#17)")
    kr.validate_profile(profile.config)
    if len(tracked) == 0:
        raise PipelineError("sem_frames")
    aka = [observed_track(tp) for tp in tracked.aka]
    shiro = [observed_track(tp) for tp in tracked.shiro]
    bounds = detect_match_bounds(aka, shiro, fps, initial_manual=initial_manual, final_manual=final_manual)
    detected = detect_match_strikes_measured(aka, shiro, fps, bounds.match_start_frame, bounds.match_end_frame)
    strikes: list[StrikeAnalysis] = []
    undetermined: list[DetectedStrike] = []
    for strike in detected:
        if strike.strike_type is None:
            undetermined.append(strike)
            continue
        attacker, defender = (aka, shiro) if strike.attacker_id == AKA else (shiro, aka)
        strikes.append(evaluate_strike_measured(strike, attacker, defender, fps, profile))
    return MatchAnalysis(tracked, fps, profile, bounds, tuple(strikes), tuple(undetermined))


def track_counts(timeline: Sequence[TrackedPose | None]) -> dict:
    """Frames por origem da pose, depois da interpolação de lacunas que o legado faz."""
    filled = interpolate_track(timeline)
    counts = {"observed": 0, "persisted": 0, "interpolated": 0, "absent": 0}
    names = {OBSERVED: "observed", PERSISTED: "persisted", INTERPOLATED: "interpolated"}
    for tp in filled:
        counts[names[tp.source] if tp is not None else "absent"] += 1
    return counts


# --- Vídeo inteiro ----------------------------------------------------------------------------

def analyze_video(
    path: Any,
    estimator: PoseEstimator,
    profile: kr.ProfileVersion,
    *,
    source_id: str | None = None,
    batch_size: int = 16,
    frame_step: int = 1,
    cancel: CancelLike | None = None,
    progress: Callable[[int], None] | None = None,
    initial_manual: ManualInterval | None = None,
    final_manual: ManualInterval | None = None,
    capture_factory: Callable[..., Any] | None = None,
) -> dict:
    """Lê o vídeo, analisa e devolve o documento ``match-analysis.v1``.

    ``source_id`` padrão é o SHA-256 do arquivo (o nome do arquivo nunca entra no resultado).
    Cancelamento levanta ``senpai_video_engine.Cancelled``.
    """
    from senpai_video_engine import VideoReader, file_sha256

    from .result import match_document

    sha = file_sha256(path, cancel)  # type: ignore[arg-type]
    kwargs = {"capture_factory": capture_factory} if capture_factory is not None else {}
    with VideoReader(path, batch_size=batch_size, frame_step=frame_step, cancel=cancel, **kwargs) as reader:  # type: ignore[arg-type]
        tracked = track_video(reader.batches(), estimator, source_id or sha, cancel=cancel, progress=progress)
    report = reader.report
    assert report is not None  # batches() terminou sem erro: o relatório existe
    if report.fps is None:
        raise PipelineError("fps_indisponivel", "o vídeo não informa o fps e tem um só frame")
    if cancel is not None:
        cancel.raise_if_cancelled(len(tracked))
    analysis = analyze_tracks(tracked, report.fps, profile, initial_manual, final_manual)
    return match_document(analysis, report, sha)
