from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import numpy as np
import pytest
from senpai_schemas import COCO17_KEYPOINTS, Keypoint, ModelInfo, Person, PoseFrame

REPO_ROOT = Path(__file__).resolve().parents[3]
LEGACY_ROOT = REPO_ROOT / "legacy" / "streamlit"


class _Arr:
    """Imita um tensor do Ultralytics (``.cpu().numpy()``)."""

    def __init__(self, values):
        self._a = np.asarray(values, dtype=np.float32)

    def cpu(self):
        return self

    def numpy(self):
        return self._a


def fake_result(kpts, width, height, boxes=True, keypoints=True):
    """Resultado mínimo compatível com ultralytics.engine.results.Results."""
    kpts = np.asarray(kpts, dtype=np.float32).reshape(-1, 17, 3)
    n = len(kpts)
    return SimpleNamespace(
        orig_shape=(height, width),
        keypoints=SimpleNamespace(data=_Arr(kpts)) if keypoints else None,
        boxes=SimpleNamespace(conf=_Arr([0.9] * n), xyxyn=_Arr([[0.1, 0.2, 0.3, 0.4]] * n)) if boxes else None,
    )


@pytest.fixture(scope="session")
def legacy():
    """Módulos do legado usados como oráculo (somente leitura)."""
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        from src.analytics.biomechanics import BiomechanicsAnalyzer  # type: ignore[import-not-found]
        from src.vision.pose_detector import PoseDetector  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"dependências do legado ausentes: {exc}")
    return SimpleNamespace(bio=BiomechanicsAnalyzer(), detector=PoseDetector.__new__(PoseDetector))


def result_to_pose_frame(
    result: Any, model_info: ModelInfo, source_id: str, frame_index: int, timestamp_ms: float
) -> PoseFrame:
    """Resultado no formato do Ultralytics → ``pose.v1``, para os testes diferenciais do adaptador.

    Cópia da conversão de ``tools/model/torch_pose.py`` (antes ``senpai_ai_engine.pose``, #83): o motor
    não roda mais inferência (ADR 0006), mas o oráculo do legado recebe resultados nesse formato.
    """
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
