"""Exporta o YOLO26 Pose para ONNX e registra o resultado no manifesto (F04-02, #68).

Uso (na raiz do repositório, no .venv-baseline):
    python tools/model/export_onnx.py [--manifest models/pose/yolo26/manifest.json] [--opset 17]

- Confere os pesos pelo manifesto (SHA-256 e arquitetura), com o carregador estrito de `torch_pose.py`.
- Exporta em CPU e FP32, com imgsz 640, grafo simplificado e entrada dinâmica (`dynamic=True`): o consumidor
  usa o mesmo letterbox de retângulo mínimo do ai-engine (`rect=True`; decisão de 2026-12-11, achado P3).
- Usa a cabeça tradicional, com NMS feito fora do grafo (`nms=None`, padrão do Ultralytics 8.4). É a mesma
  cabeça que o ai-engine e a baseline usam na predição. A cabeça sem NMS (`nms=False`) muda a pose e não foi
  aprovada (decisão de 2026-12-11, F04-02).
- Não baixa nada e não instala nada (YOLO_OFFLINE=1, YOLO_AUTOINSTALL=False).
- Grava o .onnx ao lado do .pt (fora do Git) e o bloco `exports.onnx` no manifesto.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

os.environ["YOLO_OFFLINE"] = "1"
os.environ["YOLO_AUTOINSTALL"] = "False"

sys.path.insert(0, str(Path(__file__).resolve().parent))

IMGSZ = 640
DEFAULT_OPSET = 17


def export_params(opset: int) -> dict[str, Any]:
    """Parâmetros passados ao `export` do Ultralytics (os demais ficam no padrão: FP32 e NMS fora do grafo)."""
    return {
        "format": "onnx",
        "imgsz": IMGSZ,
        "opset": opset,
        "dynamic": True,
        "simplify": True,
        "device": "cpu",
    }


def graph_summary(onnx_path: Path) -> dict[str, Any]:
    """Entradas, saídas e operadores do grafo exportado."""
    import onnx

    model = onnx.load(str(onnx_path))
    onnx.checker.check_model(model)

    def shape(value: Any) -> list[int | str]:
        dims = value.type.tensor_type.shape.dim
        return [d.dim_value if d.HasField("dim_value") else d.dim_param for d in dims]

    ops = Counter(node.op_type for node in model.graph.node)
    return {
        "inputs": {v.name: shape(v) for v in model.graph.input},
        "outputs": {v.name: shape(v) for v in model.graph.output},
        "opset_imports": {imp.domain or "ai.onnx": imp.version for imp in model.opset_import},
        "operators": dict(sorted(ops.items())),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", default="models/pose/yolo26/manifest.json")
    parser.add_argument("--opset", type=int, default=DEFAULT_OPSET)
    args = parser.parse_args(argv)

    import onnx
    import onnxruntime
    import onnxslim
    import torch
    import ultralytics
    from torch_pose import ModelManifest, sha256_of, verify_architecture, verify_weights
    from ultralytics import YOLO

    manifest_path = Path(args.manifest)
    manifest = ModelManifest.load(manifest_path)
    verify_weights(manifest)
    model = YOLO(str(manifest.weights_path))
    verify_architecture(model, manifest)

    params = export_params(args.opset)
    out = Path(model.export(**{k: v for k, v in params.items() if k != "format"}, format="onnx", verbose=False))
    expected = manifest.weights_path.with_suffix(".onnx")
    if out.resolve() != expected.resolve():
        raise SystemExit(f"exportação gravou em local inesperado: {out}")

    summary = graph_summary(out)
    record = {
        "file": out.name,
        "sha256": sha256_of(out),
        "size_bytes": out.stat().st_size,
        "source_sha256": manifest.sha256,
        "params": {**params, "precision": "fp32", "nms": "fora do grafo (no consumidor)"},
        "tools": {
            "ultralytics": ultralytics.__version__,
            "torch": torch.__version__,
            "onnx": onnx.__version__,
            "onnxslim": onnxslim.__version__,
            "onnxruntime": onnxruntime.__version__,
        },
        **summary,
    }

    raw = manifest_path.read_text(encoding="utf-8")
    data = json.loads(raw)
    data.setdefault("exports", {})["onnx"] = record
    newline = "\r\n" if "\r\n" in raw else "\n"
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    manifest_path.write_text(text.replace("\n", newline), encoding="utf-8", newline="")

    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
