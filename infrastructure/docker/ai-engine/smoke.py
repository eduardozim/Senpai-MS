"""Teste rápido da imagem do motor: YOLO26 em modo estrito, em CUDA, numa imagem de exemplo.

Imprime um JSON com o ambiente e o resultado. Sai com código 1 se algo falhar.
Não usa vídeos nem dados de Kendo: a imagem de exemplo (``bus.jpg``) vem com o Ultralytics.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def main() -> int:
    import cv2
    import torch
    import ultralytics
    from senpai_ai_engine.pose import ModelLoadError, Yolo26PoseEstimator
    from ultralytics.utils import ASSETS

    report: dict[str, object] = {
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "ultralytics": ultralytics.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_runtime": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }
    manifest = Path(os.environ["SENPAI_MODEL_MANIFEST"])
    try:
        started = time.perf_counter()
        estimator = Yolo26PoseEstimator(manifest)
        report["load_s"] = round(time.perf_counter() - started, 3)
        image = cv2.imread(str(Path(ASSETS) / "bus.jpg"))
        started = time.perf_counter()
        frames = estimator.predict([image], "smoke", [0], [0.0])
        report["inference_ms"] = round((time.perf_counter() - started) * 1000, 1)
    except ModelLoadError as exc:
        report["error"] = str(exc)
        print(json.dumps(report, ensure_ascii=False))
        return 1
    info = estimator.model_info
    report.update(
        model=info.name,
        weights_sha256=info.weights_sha256,
        runtime=info.runtime,
        precision=info.precision,
        persons=len(frames[0].persons),
        image=f"{frames[0].width}x{frames[0].height}",
    )
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["persons"] else 1


if __name__ == "__main__":
    sys.exit(main())
