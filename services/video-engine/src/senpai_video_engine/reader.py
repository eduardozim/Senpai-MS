"""Leitura em lote com prefetch, instantes reais, cancelamento e relatório honesto (V2–V5).

Mesmo esquema do legado (``AsyncVideoBatchReader``, pipeline.py:43-152): uma thread decodifica
lotes e os põe numa fila; com ``frame_step`` > 1 lê um frame e descarta os ``frame_step - 1``
seguintes com ``grab``. Os frames entregues são os mesmos do legado (teste diferencial).

Diferenças:

- **V3:** erro da thread de leitura vira erro para quem lê (``VideoError``), e leitura que
  termina antes do número de frames do cabeçalho sai ``INCOMPLETO`` no relatório. O legado
  guarda o erro em ``self.error`` sem consultá-lo e analisa um arquivo truncado como completo.
- **V2:** o relatório diz quantos frames foram lidos de fato; o cabeçalho é só referência.
- **V4/T4/S1:** cada ``Frame`` tem o índice real no vídeo (também com ``frame_step``) e o instante
  em ms. O fps entregue é medido pelos instantes dos frames lidos; fps variável é sinalizado.
- **V5:** ``CancelToken`` consultado a cada frame pela thread e a cada lote por quem lê; o
  cancelamento levanta ``Cancelled``. Ao fechar, a thread é aguardada e o arquivo é liberado.
"""

from __future__ import annotations

import itertools
import queue
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from statistics import median
from typing import Any, Self

import cv2
import numpy as np

from .cancel import Cancelled, CancelToken, is_cancelled
from .source import (
    TIMESTAMPS_FROM_CONTAINER_FPS,
    CaptureFactory,
    PathLike,
    VideoError,
    VideoMetadata,
    _default_capture,
    local_path,
    open_capture,
    probe,
)

COMPLETO = "COMPLETO"
INCOMPLETO = "INCOMPLETO"
CANCELADO = "CANCELADO"

# Intervalo entre frames que se afasta mais que isso da mediana marca o vídeo como de fps variável.
VFR_TOLERANCE = 0.10
QUEUE_POLL_S = 0.05
JOIN_TIMEOUT_S = 5.0


@dataclass(frozen=True)
class Frame:
    index: int              # índice do frame no vídeo (conta também os pulados por frame_step)
    timestamp_ms: float     # instante do frame no vídeo
    image: np.ndarray = field(repr=False, compare=False)


@dataclass(frozen=True)
class ReadReport:
    status: str                             # COMPLETO, INCOMPLETO ou CANCELADO
    reason: str | None
    frames_kept: int                        # frames entregues
    frames_consumed: int | None          # decodificados ou pulados (inclui frame_step); None se cancelado
    container_frame_count: int | None
    frame_step: int
    fps: float | None                    # dos frames entregues; None com um frame sem fps no arquivo
    fps_source: str | None               # "instantes" ou "fps_do_arquivo"
    container_fps: float | None
    variable_fps: bool
    first_timestamp_ms: float | None
    last_timestamp_ms: float | None


def measure_fps(timestamps: list[float], container_fps: float | None, frame_step: int,
                source_kind: str) -> tuple[float | None, str | None, bool]:
    """fps dos frames entregues, origem do valor e se o fps é variável."""
    if source_kind == TIMESTAMPS_FROM_CONTAINER_FPS:
        return container_fps / frame_step, "fps_do_arquivo", False  # type: ignore[operator]
    if len(timestamps) < 2:
        if container_fps is None:
            return None, None, False
        return container_fps / frame_step, "fps_do_arquivo", False
    intervals = [b - a for a, b in itertools.pairwise(timestamps)]
    mid = median(intervals)
    variable = max(abs(d - mid) for d in intervals) > VFR_TOLERANCE * mid
    fps = 1000.0 * (len(timestamps) - 1) / (timestamps[-1] - timestamps[0])
    return fps, "instantes", variable


class VideoReader:
    """Leitor de um vídeo local. Uso único: ``with VideoReader(...) as r: for batch in r.batches()``."""

    def __init__(
        self,
        source: PathLike,
        batch_size: int = 64,
        frame_step: int = 1,
        max_queue: int = 4,
        cancel: CancelToken | None = None,
        capture_factory: CaptureFactory = _default_capture,
    ):
        if batch_size < 1 or frame_step < 1 or max_queue < 1:
            raise ValueError("batch_size, frame_step e max_queue devem ser >= 1")
        self._path = local_path(source)
        self._factory = capture_factory
        self.metadata: VideoMetadata = probe(self._path, capture_factory)
        self.batch_size = batch_size
        self.frame_step = frame_step
        self.cancel = cancel
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=max_queue)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._timestamps: list[float] = []
        self.report: ReadReport | None = None

    # --- thread de leitura ---------------------------------------------------------------

    def _put(self, item: tuple[str, Any]) -> None:
        while not self._stop.is_set():
            try:
                self._queue.put(item, timeout=QUEUE_POLL_S)
                return
            except queue.Full:
                continue

    def _timestamp(self, cap: Any, index: int, previous: float | None) -> float:
        if self.metadata.timestamp_source == TIMESTAMPS_FROM_CONTAINER_FPS:
            return index * 1000.0 / self.metadata.container_fps  # type: ignore[operator]
        ts = float(cap.get(cv2.CAP_PROP_POS_MSEC))
        if previous is not None and ts <= previous:
            raise VideoError("instantes_invalidos", f"frame {index}")
        return ts

    def _worker(self) -> None:
        cap = None
        try:
            cap = open_capture(self._path, self._factory)
            index = 0
            previous: float | None = None
            batch: list[Frame] = []
            while not self._stop.is_set() and not is_cancelled(self.cancel):
                ok, image = cap.read()
                if not ok or image is None:
                    break
                ts = self._timestamp(cap, index, previous)
                previous = ts
                batch.append(Frame(index, ts, image))
                index += 1
                for _ in range(self.frame_step - 1):
                    if not cap.grab():
                        break
                    index += 1
                if len(batch) == self.batch_size:
                    self._put(("batch", batch))
                    batch = []
            if batch:
                self._put(("batch", batch))
            self._put(("end", index))
        except Exception as exc:  # noqa: BLE001 - repassado a quem lê
            self._put(("error", exc))
        finally:
            if cap is not None:
                cap.release()

    # --- quem lê -------------------------------------------------------------------------

    def _finish(self, status: str, reason: str | None, consumed: int | None) -> None:
        fps, fps_source, variable = measure_fps(
            self._timestamps, self.metadata.container_fps, self.frame_step, self.metadata.timestamp_source
        )
        self.report = ReadReport(
            status=status,
            reason=reason,
            frames_kept=len(self._timestamps),
            frames_consumed=consumed,
            container_frame_count=self.metadata.container_frame_count,
            frame_step=self.frame_step,
            fps=fps,
            fps_source=fps_source,
            container_fps=self.metadata.container_fps,
            variable_fps=variable,
            first_timestamp_ms=self._timestamps[0] if self._timestamps else None,
            last_timestamp_ms=self._timestamps[-1] if self._timestamps else None,
        )

    def _raise_if_cancelled(self) -> None:
        if is_cancelled(self.cancel):
            self._finish(CANCELADO, "cancelado", None)
            raise Cancelled(len(self._timestamps))

    def batches(self) -> Iterator[list[Frame]]:
        if self._thread is not None:
            raise RuntimeError("VideoReader é de uso único")
        self._thread = threading.Thread(target=self._worker, daemon=True, name="senpai-video-reader")
        self._thread.start()
        try:
            while True:
                self._raise_if_cancelled()
                try:
                    kind, payload = self._queue.get(timeout=QUEUE_POLL_S)
                except queue.Empty:
                    continue
                if kind == "batch":
                    self._timestamps.extend(f.timestamp_ms for f in payload)
                    yield payload
                elif kind == "error":
                    if isinstance(payload, VideoError):
                        raise payload
                    raise VideoError("erro_de_leitura", type(payload).__name__) from payload
                else:
                    self._raise_if_cancelled()  # a thread também para ao ver o cancelamento
                    consumed = int(payload)
                    expected = self.metadata.container_frame_count
                    if expected is not None and consumed < expected:
                        self._finish(INCOMPLETO, "menos_frames_que_o_cabecalho", consumed)
                    else:
                        self._finish(COMPLETO, None, consumed)
                    return
        finally:
            self.close()

    def close(self) -> None:
        self._stop.set()
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass
        if self._thread is not None:
            self._thread.join(JOIN_TIMEOUT_S)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def read_all(source: PathLike, **kwargs: Any) -> tuple[list[Frame], ReadReport]:
    """Conveniência para vídeos curtos (testes): todos os frames e o relatório."""
    with VideoReader(source, **kwargs) as reader:
        frames = [f for batch in reader.batches() for f in batch]
    assert reader.report is not None
    return frames, reader.report
