"""Gera os casos de referência do motor do navegador a partir de `onnx_pose.py` (F04-03, #71).

Uso (na raiz do repositório, no .venv-baseline):
    python tools/model/make_ts_fixtures.py               # casos sintéticos, versionados
    python tools/model/make_ts_fixtures.py --with-model  # também a referência local do modelo, fora do Git

- Casos sintéticos (`packages/browser-engine/tests/fixtures/reference.json`): arredondamento, letterbox,
  redimensionamento (cv2.INTER_LINEAR é a referência), normalização, tensor de entrada, NMS, decode e
  `pose.v1`. As imagens são padrões calculados (a mesma fórmula existe nos testes em TypeScript) e as
  saídas do modelo são aleatórias. Nada vem de foto, de vídeo ou dos pesos.
- Referência do modelo (`--with-model`, em `tests/fixtures/local/`, ignorada pelo Git): quadros RGBA e a
  pose que o ONNX dá em Python (onnxruntime em CPU), para o teste de integração em Node. Usa as imagens
  de exemplo do Ultralytics e um quadro sintético; fica só na máquina local (decisão D3).

O JSON sai igual a cada execução: o teste `tests/test_make_ts_fixtures.py` confere que o arquivo
versionado está em dia com `onnx_pose.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

os.environ["YOLO_OFFLINE"] = "1"
os.environ["YOLO_AUTOINSTALL"] = "False"

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2
import numpy as np
import onnx_pose as op
from senpai_schemas import ModelInfo, validate

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "packages" / "browser-engine" / "tests" / "fixtures"
REFERENCE = FIXTURES / "reference.json"
LOCAL = FIXTURES / "local"

LETTERBOX_SHAPES = [
    (1080, 810),
    (810, 1080),
    (720, 1280),
    (480, 640),
    (640, 640),
    (1080, 1920),
    (1, 3000),
    (3000, 1),
    (101, 333),
    (333, 101),
    (2, 2),
    (1, 1),
    (17, 33),
    (639, 641),
    (2160, 3840),
    (300, 500),
]
PY_ROUND = [0.5, 1.5, 2.5, -0.5, -1.5, -2.5, 2.4999, 2.5001, 15.9, 16.1, 0.0, 3.0, 479.5, 480.5, 1e6 + 0.5]
RESIZE_SMALL = [  # (altura, largura, canais, semente, altura destino, largura destino)
    (9, 7, 3, 1, 17, 23),
    (30, 40, 3, 2, 13, 11),
    (5, 5, 4, 3, 5, 9),
    (64, 48, 4, 4, 31, 17),
    (3, 20, 1, 5, 7, 64),
    (1, 1, 3, 6, 4, 4),
    (6, 4, 3, 7, 6, 2),
    (12, 12, 3, 8, 6, 6),
]
RESIZE_LARGE = [(720, 1280, 4, 9), (1080, 1920, 4, 10), (300, 500, 4, 11), (17, 33, 4, 12), (1440, 1080, 3, 13)]
TENSOR_CASES = [(720, 1280, 21, True), (1080, 810, 22, True), (480, 640, 23, True), (300, 500, 24, False)]
NMS_SEEDS = [0, 1, 2, 3, 4]
DECODE_CASES = [  # (semente, altura, largura, rect, âncoras, max_nms)
    (100, 720, 1280, True, 48, None),
    (101, 1080, 810, True, 40, None),
    (102, 300, 500, False, 40, None),
    (103, 480, 640, True, 32, 5),
    (104, 1, 3000, True, 16, None),
]
MODEL_SHA = "0" * 64


def pattern(h: int, w: int, cn: int, seed: int) -> np.ndarray:
    """Imagem determinística (h, w, cn), canal 0 = R; a mesma fórmula está em tests/helpers.ts."""
    y, x, c = np.meshgrid(np.arange(h), np.arange(w), np.arange(cn), indexing="ij")
    v = x * 31 + y * 17 + c * 101 + ((x ^ (y * 3)) & 63) * 5 + ((x * y) % 13) * 7 + seed * 53
    return (v & 255).astype(np.uint8)


def fnv1a(data: bytes) -> int:
    """FNV-1a de 32 bits; o mesmo de tests/helpers.ts."""
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def cv2_resize(src: np.ndarray, dh: int, dw: int) -> np.ndarray:
    out = cv2.resize(src, (dw, dh), interpolation=cv2.INTER_LINEAR)
    return out[..., None] if out.ndim == 2 else out


def geo_dict(geo: op.Letterbox) -> dict[str, Any]:
    return {
        "orig_h": geo.orig_h,
        "orig_w": geo.orig_w,
        "in_h": geo.in_h,
        "in_w": geo.in_w,
        "new_w": geo.new_w,
        "new_h": geo.new_h,
        "top": geo.top,
        "bottom": geo.bottom,
        "left": geo.left,
        "right": geo.right,
        "gain_x": geo.gain_x,
        "gain_y": geo.gain_y,
    }


def floats(a: np.ndarray) -> list[float]:
    """float32 para float do Python: o JSON guarda o valor exato, e o JavaScript o lê igual."""
    return [float(v) for v in np.asarray(a, dtype=np.float32).ravel()]


def nms_case(seed: int) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    n = 40
    centers = rng.integers(0, 6, (n, 2)) * 40 + rng.integers(-8, 9, (n, 2))
    sizes = rng.integers(20, 90, (n, 2))
    boxes = np.concatenate((centers - sizes / 2, centers + sizes / 2), axis=1).astype(np.float32)
    scores = (rng.integers(0, 64, n) / 64).astype(np.float32)  # empates de propósito
    iou = [0.5, 0.3, 0.7, 0.45, 0.5][seed % 5]
    keep = op.nms(boxes, scores, iou)
    return {"seed": seed, "boxes": floats(boxes), "scores": floats(scores), "iou": iou, "keep": keep.tolist()}


def decode_case(seed: int, h: int, w: int, rect: bool, anchors: int, max_nms: int | None) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    geo = op.letterbox_params(h, w, rect=rect)
    out = np.zeros((1, op.CHANNELS, anchors), np.float32)
    groups = rng.integers(0, 4, anchors)
    base = rng.integers(0, max(geo.in_w, 2) * 4, (4, 1)) / 4, rng.integers(0, max(geo.in_h, 2) * 4, (4, 1)) / 4
    out[0, 0] = base[0][groups, 0] + rng.integers(-24, 25, anchors) / 4
    out[0, 1] = base[1][groups, 0] + rng.integers(-24, 25, anchors) / 4
    out[0, 2] = rng.integers(40, 800, anchors) / 4
    out[0, 3] = rng.integers(40, 800, anchors) / 4
    out[0, 4] = rng.integers(0, 1024, anchors) / 1024
    out[0, 5::3] = rng.integers(-200, (geo.in_w + 200) * 4, (op.NUM_KPTS, anchors)) / 4
    out[0, 6::3] = rng.integers(-200, (geo.in_h + 200) * 4, (op.NUM_KPTS, anchors)) / 4
    out[0, 7::3] = rng.integers(0, 1024, (op.NUM_KPTS, anchors)) / 1024
    saved = op.MAX_NMS
    try:
        if max_nms is not None:
            op.MAX_NMS = max_nms
        dets = op.decode(out, geo)
    finally:
        op.MAX_NMS = saved
    return {
        "seed": seed,
        "orig": [h, w],
        "rect": rect,
        "anchors": anchors,
        "max_nms": max_nms,
        "output": floats(out),
        "detections": [{"box": list(d.box), "score": d.score, "keypoints": floats(d.keypoints)} for d in dets],
    }


def pose_frame_case() -> dict[str, Any]:
    case = decode_case(100, 720, 1280, True, 48, None)
    geo = op.letterbox_params(720, 1280)
    out = np.asarray(case["output"], np.float32).reshape(1, op.CHANNELS, case["anchors"])
    model = ModelInfo("yolo26n-pose", MODEL_SHA, "cpu", "fp32", {"conf": op.CONF, "imgsz": op.IMGSZ})
    frame = op.to_pose_frame(op.decode(out, geo), geo, model, "fonte-sintetica", 7, 233.5).to_dict()
    validate(frame)
    return {"decode_seed": 100, "frame": frame}


def build_reference() -> dict[str, Any]:
    resize_small = []
    for h, w, cn, seed, dh, dw in RESIZE_SMALL:
        out = cv2_resize(pattern(h, w, cn, seed), dh, dw)
        resize_small.append({"src": [h, w, cn], "seed": seed, "dst": [dh, dw], "pixels": out.ravel().tolist()})

    resize_large = []
    for h, w, cn, seed in RESIZE_LARGE:
        geo = op.letterbox_params(h, w)
        out = cv2_resize(pattern(h, w, cn, seed), geo.new_h, geo.new_w)
        resize_large.append(
            {"src": [h, w, cn], "seed": seed, "dst": [geo.new_h, geo.new_w], "fnv1a": fnv1a(out.tobytes())}
        )

    tensors = []
    for h, w, seed, rect in TENSOR_CASES:
        bgr = np.ascontiguousarray(pattern(h, w, 3, seed)[..., ::-1])
        tensor, geo = op.preprocess(bgr, rect=rect)
        tensors.append(
            {"orig": [h, w], "seed": seed, "rect": rect, "shape": list(tensor.shape), "fnv1a": fnv1a(tensor.tobytes())}
        )

    return {
        "generator": "tools/model/make_ts_fixtures.py",
        "reference": "tools/model/onnx_pose.py",
        "opencv": cv2.__version__,
        "numpy": np.__version__,
        "constants": {
            "IMGSZ": op.IMGSZ,
            "STRIDE": op.STRIDE,
            "PAD_VALUE": op.PAD_VALUE,
            "CONF": op.CONF,
            "IOU": op.IOU,
            "MAX_DET": op.MAX_DET,
            "MAX_NMS": op.MAX_NMS,
            "NUM_KPTS": op.NUM_KPTS,
            "CHANNELS": op.CHANNELS,
        },
        "py_round": [[x, round(x)] for x in PY_ROUND],
        "letterbox": [
            {"orig": [h, w], "rect": rect, "geo": geo_dict(op.letterbox_params(h, w, rect=rect))}
            for h, w in LETTERBOX_SHAPES
            for rect in (True, False)
        ],
        "resize_small": resize_small,
        "resize_large": resize_large,
        "normalize": floats(np.arange(256, dtype=np.uint8).astype(np.float32) / 255.0),
        "tensor": tensors,
        "nms": [nms_case(s) for s in NMS_SEEDS],
        "decode": [decode_case(*c) for c in DECODE_CASES],
        "pose_frame": pose_frame_case(),
    }


def dump(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def write_model_reference(manifest_path: Path) -> None:
    """Quadros RGBA e a pose do ONNX em Python (CPU), só na máquina local."""
    import onnxruntime as ort
    import ultralytics
    from senpai_ai_engine.pose import sha256_of

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    info = data["exports"]["onnx"]
    onnx_path = manifest_path.parent / info["file"]
    if sha256_of(onnx_path) != info["sha256"]:
        raise SystemExit(f"SHA-256 do {onnx_path.name} difere do manifesto")
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    model = ModelInfo(data["name"], info["sha256"], "cpu", "fp32", {"conf": op.CONF, "imgsz": op.IMGSZ})

    assets = Path(ultralytics.__file__).parent / "assets"
    frames: list[tuple[str, np.ndarray]] = []
    for name, size in (("bus.jpg", None), ("zidane.jpg", None), ("zidane.jpg", (480, 640))):
        img = cv2.imread(str(assets / name))
        if img is None:
            raise SystemExit(f"imagem não encontrada: {assets / name}")
        if size is not None:
            img = cv2.resize(img, (size[1], size[0]), interpolation=cv2.INTER_AREA)
        frames.append((f"{name}@{img.shape[0]}x{img.shape[1]}", img))
    frames.append(
        ("sintetico-sem-pessoas@1080x1920", np.random.default_rng(0).integers(0, 256, (1080, 1920, 3), np.uint8))
    )

    LOCAL.mkdir(parents=True, exist_ok=True)
    entries = []
    for idx, (label, bgr) in enumerate(frames):
        rgba = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGBA)
        raw = f"frame{idx}.rgba"
        (LOCAL / raw).write_bytes(rgba.tobytes())
        tensor, geo = op.preprocess(bgr)
        output = session.run(None, {session.get_inputs()[0].name: tensor})[0]
        frame = op.to_pose_frame(op.decode(output, geo), geo, model, label, idx, 0.0).to_dict()
        entries.append({"label": label, "file": raw, "width": bgr.shape[1], "height": bgr.shape[0], "expected": frame})
    reference = {"onnx_file": str(onnx_path.relative_to(ROOT)).replace("\\", "/"), "onnx_sha256": info["sha256"]}
    reference |= {"onnxruntime": ort.__version__, "frames": entries}
    (LOCAL / "model-reference.json").write_text(json.dumps(reference, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"referência do modelo: {len(entries)} quadros em {LOCAL}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--with-model", action="store_true", help="grava também a referência local do modelo")
    parser.add_argument("--manifest", default=str(ROOT / "models" / "pose" / "yolo26" / "manifest.json"))
    args = parser.parse_args(argv)

    text = dump(build_reference())
    REFERENCE.parent.mkdir(parents=True, exist_ok=True)
    REFERENCE.write_bytes(text.encode("utf-8"))
    print(f"{REFERENCE.relative_to(ROOT)}: {len(text.encode('utf-8'))} bytes")
    if args.with_model:
        write_model_reference(Path(args.manifest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
