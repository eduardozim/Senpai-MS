"""Teste rápido da imagem do motor: pacotes instalados e uma pose.v1 sintética pelo contrato e pelo adaptador.

O motor não roda inferência (ADR 0006, #83): a pose vem do navegador. Este teste confere que os quatro
pacotes importam, que uma pose.v1 sintética passa no contrato e que o adaptador do legado a converte.
Imprime um JSON com o ambiente e o resultado. Sai com código 1 se algo falhar. Não usa vídeos, imagens
nem dados de pessoas.
"""

from __future__ import annotations

import json
import sys
from importlib.metadata import version


def main() -> int:
    report: dict[str, object] = {"python": sys.version.split()[0]}
    try:
        import senpai_kendo_rules  # noqa: F401
        import senpai_video_engine  # noqa: F401
        from senpai_ai_engine.legacy_adapter import frame_to_legacy
        from senpai_schemas import COCO17_KEYPOINTS, Keypoint, ModelInfo, Person, PoseFrame, validate

        report["packages"] = {
            name: version(name)
            for name in ("senpai-schemas", "senpai-kendo-rules", "senpai-video-engine", "senpai-ai-engine")
        }
        model = ModelInfo("yolo26n-pose", "0" * 64, "cpu", "fp32", {"conf": 0.25, "imgsz": 640})
        keypoints = tuple(
            Keypoint(name, 0.4 + 0.01 * i, 0.2 + 0.03 * i, 0.9) for i, name in enumerate(COCO17_KEYPOINTS)
        )
        frame = PoseFrame("smoke", 0, 0.0, 640, 480, model, (Person(0, 0.9, (0.3, 0.1, 0.7, 0.9), keypoints),))
        validate(frame.to_dict())
        candidates = frame_to_legacy(frame)
        report.update(persons=len(frame.persons), legacy_candidates=len(candidates))
    except Exception as exc:  # noqa: BLE001 - o teste rápido informa qualquer falha e sai com código 1
        report["error"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(report, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False))
    return 0 if candidates else 1


if __name__ == "__main__":
    sys.exit(main())
