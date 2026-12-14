"""Referência PyTorch do YOLO26 Pose, só em CPU (decisão D1 da F04; ADR 0006).

Ferramenta de desenvolvimento, no ``.venv-baseline``: usada para exportar o modelo para ONNX
(``export_onnx.py``) e para validar o ONNX contra o modelo original (``compare_onnx.py``). Não faz
parte do produto: no produto, a pose roda só no navegador (ADR 0006).

Veio de ``services/ai-engine/src/senpai_ai_engine/pose.py`` (#83). O caminho em CUDA e FP16 saiu,
como pede o ADR 0006; o resto não mudou.

Parâmetros preservados do legado (legacy/streamlit/src/vision/pose_detector.py:80-125, 378-404):
``conf=0.25``, ``imgsz=640``, aquecimento com frame 480x640.

Carregamento estrito (aprovado na Fase 00/01, achados A1/A2): se o arquivo não existir, o SHA-256 não
bater ou a arquitetura não for a do manifesto, lança ``ModelLoadError``. Nunca troca de modelo. A saída
contém os 17 keypoints com a confiança bruta.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from senpai_schemas import COCO17_KEYPOINTS, Keypoint, ModelInfo, Person, PoseFrame

LEGACY_INFERENCE_PARAMS: dict[str, Any] = {"conf": 0.25, "imgsz": 640}
WARMUP_SHAPE = (480, 640, 3)


class ModelLoadError(RuntimeError):
    """O modelo pedido não pode ser usado. Não há substituto automático."""


@dataclass(frozen=True)
class ModelManifest:
    name: str
    weights_path: Path
    sha256: str
    arch_yaml: str
    head: str

    @classmethod
    def load(cls, manifest_path: str | Path) -> ModelManifest:
        path = Path(manifest_path)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            name=data["name"],
            weights_path=path.parent / data["file"],
            sha256=data["sha256"],
            arch_yaml=data["arch_yaml"],
            head=data["head"],
        )


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_weights(manifest: ModelManifest) -> None:
    """Confere existência e SHA-256 dos pesos antes de qualquer carregamento."""
    if not manifest.weights_path.is_file():
        raise ModelLoadError(f"Pesos não encontrados: {manifest.weights_path}")
    actual = sha256_of(manifest.weights_path)
    if actual != manifest.sha256:
        raise ModelLoadError(
            f"SHA-256 divergente para {manifest.weights_path.name}: esperado {manifest.sha256}, obtido {actual}"
        )


def verify_architecture(model: Any, manifest: ModelManifest) -> None:
    """Confere que o modelo carregado é a arquitetura declarada (evita o caso A1)."""
    head = type(model.model.model[-1]).__name__
    yaml_file = (getattr(model.model, "yaml", None) or {}).get("yaml_file")
    if head != manifest.head or yaml_file != manifest.arch_yaml:
        raise ModelLoadError(
            f"Arquitetura divergente: esperado {manifest.head}/{manifest.arch_yaml}, obtido {head}/{yaml_file}"
        )


def result_to_pose_frame(
    result: Any, model_info: ModelInfo, source_id: str, frame_index: int, timestamp_ms: float
) -> PoseFrame:
    """Converte um resultado do Ultralytics em ``pose.v1`` (todos os 17 keypoints, conf bruta)."""
    h, w = result.orig_shape
    kpts = result.keypoints.data.cpu().numpy().tolist() if result.keypoints is not None else []
    boxes = result.boxes
    if boxes is not None:
        scores = boxes.conf.cpu().numpy().tolist()
        xyxyn = boxes.xyxyn.cpu().numpy().tolist()
    else:
        scores = [0.0] * len(kpts)
        xyxyn = [[0.0, 0.0, 0.0, 0.0]] * len(kpts)
    persons = []
    for i, person in enumerate(kpts):
        keypoints = tuple(
            Keypoint(name, float(px) / w, float(py) / h, float(conf))
            for name, (px, py, conf) in zip(COCO17_KEYPOINTS, person)
        )
        box = cast("tuple[float, float, float, float]", tuple(float(v) for v in xyxyn[i]))
        persons.append(Person(i, float(scores[i]), box, keypoints))
    return PoseFrame(source_id, frame_index, float(timestamp_ms), int(w), int(h), model_info, tuple(persons))


class Yolo26PoseEstimator:
    """YOLO26 Pose no PyTorch, em CPU e FP32."""

    def __init__(self, manifest_path: str | Path, params: dict[str, Any] | None = None) -> None:
        self.manifest = ModelManifest.load(manifest_path)
        verify_weights(self.manifest)

        try:
            import numpy as np
            from ultralytics import YOLO
        except ImportError as exc:  # pragma: no cover - depende do ambiente
            raise ModelLoadError(f"Dependências da referência PyTorch ausentes (.venv-baseline): {exc}") from exc

        self.params = dict(LEGACY_INFERENCE_PARAMS if params is None else params)
        try:
            model = YOLO(str(self.manifest.weights_path))
        except Exception as exc:
            raise ModelLoadError(f"Falha ao carregar {self.manifest.weights_path.name}: {exc}") from exc
        verify_architecture(model, self.manifest)
        model.to("cpu")
        self.model = model
        self.model(np.zeros(WARMUP_SHAPE, dtype=np.uint8), device="cpu", verbose=False)

    @property
    def model_info(self) -> ModelInfo:
        return ModelInfo(
            name=self.manifest.name,
            weights_sha256=self.manifest.sha256,
            runtime="cpu",
            precision="fp32",
            params=dict(self.params),
        )

    def predict_raw(self, frames: Sequence[Any]) -> list[Any]:
        """Resultados brutos do Ultralytics (um por frame), com os parâmetros do legado."""
        return list(
            self.model(
                list(frames),
                device="cpu",
                batch=len(frames),
                verbose=False,
                half=False,
                **self.params,
            )
        )

    def result_to_frame(self, result: Any, source_id: str, frame_index: int, timestamp_ms: float) -> PoseFrame:
        return result_to_pose_frame(result, self.model_info, source_id, frame_index, timestamp_ms)

    def predict(
        self,
        frames: Sequence[Any],
        source_id: str,
        frame_indices: Sequence[int],
        timestamps_ms: Sequence[float],
    ) -> list[PoseFrame]:
        if not (len(frames) == len(frame_indices) == len(timestamps_ms)):
            raise ValueError("frames, frame_indices e timestamps_ms devem ter o mesmo tamanho")
        if not frames:
            return []
        results = self.predict_raw(frames)
        return [
            self.result_to_frame(res, source_id, idx, ts)
            for res, idx, ts in zip(results, frame_indices, timestamps_ms)
        ]
