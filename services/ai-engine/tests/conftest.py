from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
LEGACY_ROOT = REPO_ROOT / "legacy" / "streamlit"
MANIFEST = REPO_ROOT / "models" / "pose" / "yolo26" / "manifest.json"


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


@pytest.fixture(scope="session")
def estimator():
    torch = pytest.importorskip("torch")
    pytest.importorskip("ultralytics")
    if not torch.cuda.is_available():  # pragma: no cover - depende do hardware
        pytest.skip("CUDA indisponível")
    from senpai_ai_engine.pose import Yolo26PoseEstimator

    return Yolo26PoseEstimator(MANIFEST)


@pytest.fixture(scope="session")
def sample_images():
    import cv2
    from ultralytics.utils import ASSETS

    images = {p.name: cv2.imread(str(p)) for p in sorted(Path(ASSETS).glob("*.jpg"))}
    if not images:  # pragma: no cover
        pytest.skip("imagens de exemplo do Ultralytics ausentes")
    return images
