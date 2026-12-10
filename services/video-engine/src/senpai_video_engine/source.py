"""Abertura e validação de um vídeo local, com metadados medidos (achados V1, V2, V4, V6).

Diferenças em relação ao legado (``AsyncVideoBatchReader.__init__``, pipeline.py:48-87):

- **V6:** só arquivo local. URL (``http``, ``rtsp``, ``rtmp`` ou qualquer ``esquema://``) é
  recusada: um servidor não deve buscar endereços informados pelo usuário. Fontes remotas
  ficam para a F08, com autorização.
- **V1:** nada de 30 fps nem 640x480 padrão. A largura e a altura vêm do arquivo ou do
  primeiro frame decodificado. O instante de cada frame vem do decodificador quando ele é
  crescente; senão, do fps do arquivo; sem nenhum dos dois, o vídeo é recusado.
- **V2:** o número de frames do cabeçalho é guardado só como referência
  (``container_frame_count``); o que vale é o que for lido (``reader.ReadReport``).
- **V9:** as mensagens de erro não trazem o caminho nem o nome do arquivo.
"""

from __future__ import annotations

import itertools
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Union

import cv2

PathLike = Union[str, "os.PathLike[str]"]

# Quantos frames a sondagem lê para decidir a origem dos instantes.
PROBE_FRAMES = 3

TIMESTAMPS_FROM_DECODER = "decodificador"
TIMESTAMPS_FROM_CONTAINER_FPS = "fps_do_arquivo"

_URL = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")

# Ponto de troca nos testes: cria o objeto de leitura do OpenCV.
CaptureFactory = Callable[[str], Any]


def _default_capture(path: str) -> Any:
    return cv2.VideoCapture(path)


class VideoError(Exception):
    """Vídeo recusado ou ilegível. ``code`` é estável; a mensagem não identifica o arquivo."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class VideoMetadata:
    width: int
    height: int
    container_fps: float | None          # None se o arquivo não informa
    container_frame_count: int | None    # estimativa do cabeçalho; None se não informa
    timestamp_source: str                   # TIMESTAMPS_FROM_DECODER ou TIMESTAMPS_FROM_CONTAINER_FPS
    backend: str


def local_path(source: PathLike) -> str:
    """Valida que a origem é um arquivo local não vazio e devolve o caminho como texto."""
    text = os.fspath(source)
    if not isinstance(text, str):
        raise VideoError("origem_invalida", "caminho deve ser texto")
    if _URL.match(text):
        raise VideoError("origem_nao_local", "só arquivos locais são aceitos")
    path = Path(text)
    if not path.exists():
        raise VideoError("arquivo_inexistente")
    if not path.is_file():
        raise VideoError("nao_e_arquivo")
    if path.stat().st_size == 0:
        raise VideoError("arquivo_vazio")
    return text


def _positive(value: float) -> float | None:
    return float(value) if value and value > 0 else None


def open_capture(path: str, factory: CaptureFactory) -> Any:
    cap = factory(path)
    if cap is None or not cap.isOpened():
        if cap is not None:
            cap.release()
        raise VideoError("formato_nao_suportado")
    return cap


def probe(source: PathLike, capture_factory: CaptureFactory = _default_capture) -> VideoMetadata:
    """Abre o vídeo, lê até ``PROBE_FRAMES`` frames e fecha. Não guarda imagens."""
    path = local_path(source)
    cap = open_capture(path, capture_factory)
    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        container_fps = _positive(cap.get(cv2.CAP_PROP_FPS))
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        backend = str(cap.getBackendName())
        stamps = []
        first_shape = None
        for _ in range(PROBE_FRAMES):
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if first_shape is None:
                first_shape = frame.shape
            stamps.append(float(cap.get(cv2.CAP_PROP_POS_MSEC)))
    finally:
        cap.release()
    if first_shape is None:
        raise VideoError("sem_frames")
    if width <= 0 or height <= 0:
        height, width = int(first_shape[0]), int(first_shape[1])
    if len(stamps) >= 2 and all(b > a for a, b in itertools.pairwise(stamps)) and stamps[0] >= 0:
        source_kind = TIMESTAMPS_FROM_DECODER
    elif container_fps is not None:
        source_kind = TIMESTAMPS_FROM_CONTAINER_FPS
    elif len(stamps) == 1 and stamps[0] >= 0:
        # Vídeo de um frame só: não há intervalo para medir, mas o instante existe.
        source_kind = TIMESTAMPS_FROM_DECODER
    else:
        raise VideoError("fps_indisponivel", "sem fps no arquivo e sem instantes crescentes")
    return VideoMetadata(
        width=width,
        height=height,
        container_fps=container_fps,
        container_frame_count=count if count > 0 else None,
        timestamp_source=source_kind,
        backend=backend,
    )
