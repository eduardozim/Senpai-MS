"""Compara o YOLO26 em ONNX com a referência PyTorch em CPU (F04-02, #68; decisão D1).

Uso (na raiz do repositório, no .venv-baseline):
    python tools/model/compare_onnx.py --out <pasta fora do repositório>

- Comparação `rect` (a que vale para o produto): PyTorch em CPU, FP32, com os parâmetros do ai-engine
  (`conf=0.25`, `imgsz=640`, `rect=True`, padrão do Ultralytics: retângulo mínimo) × ONNX com o mesmo letterbox.
- Comparação `square`: os dois com entrada 640x640 (`rect=False`), para mostrar que o ONNX dinâmico
  também aceita o formato quadrado.
- ONNX: onnxruntime em CPU com o pré e pós-processamento de `onnx_pose.py` (NMS fora do grafo, como o
  Ultralytics na predição).
- Critério de parada, nas duas comparações: mesmo número de pessoas e pontos com até 1 px de diferença.

Quadros: bus.jpg e zidane.jpg do Ultralytics, os dois também em 640x480, 1280x720 e 1920x1080, e um quadro
sintético sem pessoas. Grava o JSON bruto em --out e imprime o resumo. Não ajusta nada: só mede.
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
import onnx_pose
from senpai_schemas import ModelInfo, PoseFrame

RESIZES = ((480, 640), (720, 1280), (1080, 1920))  # (altura, largura)
STOP_MAX_KPT_PX = 1.0


def build_frames(assets: Path) -> list[tuple[str, np.ndarray]]:
    frames: list[tuple[str, np.ndarray]] = []
    for name in ("bus.jpg", "zidane.jpg"):
        img = cv2.imread(str(assets / name))
        if img is None:
            raise SystemExit(f"imagem não encontrada: {assets / name}")
        frames.append((f"{name}@{img.shape[0]}x{img.shape[1]}", img))
        for h, w in RESIZES:
            if (h, w) == img.shape[:2]:
                continue  # o original já tem esse tamanho
            frames.append((f"{name}@{h}x{w}", cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)))
    rng = np.random.default_rng(0)
    frames.append(("sintetico-sem-pessoas@480x640", rng.integers(0, 256, (480, 640, 3), dtype=np.uint8)))
    return frames


def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def compare_frames(ref: PoseFrame, got: PoseFrame) -> dict[str, Any]:
    """Pareia pessoas pela caixa (maior IoU, guloso) e mede as diferenças em pixels da imagem original."""
    w, h = ref.width, ref.height
    pairs = sorted(
        ((iou(r.bbox, g.bbox), i, j) for i, r in enumerate(ref.persons) for j, g in enumerate(got.persons)),
        reverse=True,
    )
    used_r: set[int] = set()
    used_g: set[int] = set()
    matched = []
    for score, i, j in pairs:
        if score <= 0 or i in used_r or j in used_g:
            continue
        used_r.add(i)
        used_g.add(j)
        matched.append((i, j, score))

    kpt_px: list[float] = []
    kpt_conf: list[float] = []
    box_px: list[float] = []
    score_diff: list[float] = []
    for i, j, _ in matched:
        r, g = ref.persons[i], got.persons[j]
        for kr, kg in zip(r.keypoints, g.keypoints):
            kpt_px.append(max(abs(kr.x - kg.x) * w, abs(kr.y - kg.y) * h))
            kpt_conf.append(abs(kr.conf - kg.conf))
        for k, (br, bg) in enumerate(zip(r.bbox, g.bbox)):
            box_px.append(abs(br - bg) * (w if k % 2 == 0 else h))
        score_diff.append(abs(r.score - g.score))

    def stats(values: list[float]) -> dict[str, float | None]:
        return {"max": max(values), "mean": float(np.mean(values))} if values else {"max": None, "mean": None}

    return {
        "persons_ref": len(ref.persons),
        "persons_onnx": len(got.persons),
        "matched": len(matched),
        "min_iou": min((m[2] for m in matched), default=None),
        "kpt_xy_px": stats(kpt_px),
        "kpt_conf": stats(kpt_conf),
        "box_px": stats(box_px),
        "score": stats(score_diff),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", default="models/pose/yolo26/manifest.json")
    parser.add_argument("--out", required=True, help="pasta para o JSON bruto (fora do repositório)")
    args = parser.parse_args(argv)

    import onnxruntime as ort
    import ultralytics
    from senpai_ai_engine.pose import LEGACY_INFERENCE_PARAMS, Yolo26PoseEstimator, sha256_of

    manifest_path = Path(args.manifest)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    onnx_info = data["exports"]["onnx"]
    onnx_path = manifest_path.parent / onnx_info["file"]
    if sha256_of(onnx_path) != onnx_info["sha256"]:
        raise SystemExit(f"SHA-256 do {onnx_path.name} difere do manifesto")

    refs = {
        "rect": Yolo26PoseEstimator(manifest_path, device="cpu", half=False),  # como o ai-engine
        "square": Yolo26PoseEstimator(
            manifest_path, device="cpu", half=False, params={**LEGACY_INFERENCE_PARAMS, "rect": False}
        ),
    }
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    onnx_model = ModelInfo(
        name=data["name"],
        weights_sha256=onnx_info["sha256"],
        runtime="cpu",
        precision="fp32",
        params={"conf": onnx_pose.CONF, "imgsz": onnx_pose.IMGSZ, "format": "onnx", "source_sha256": data["sha256"]},
    )

    frames = build_frames(Path(ultralytics.__file__).parent / "assets")
    results: list[dict[str, Any]] = []
    for idx, (label, img) in enumerate(frames):
        entry: dict[str, Any] = {"frame": label}
        for mode, ref in refs.items():
            tensor, geo = onnx_pose.preprocess(img, rect=mode == "rect")
            output = session.run(None, {input_name: tensor})[0]
            got = onnx_pose.to_pose_frame(onnx_pose.decode(output, geo), geo, onnx_model, label, idx, 0.0)
            expected = ref.predict([img], label, [idx], [0.0])[0]
            entry[mode] = {"input": [geo.in_h, geo.in_w], **compare_frames(expected, got)}
        results.append(entry)

    def ok(c: dict[str, Any]) -> bool:
        same = c["persons_ref"] == c["persons_onnx"] == c["matched"]
        kpt = c["kpt_xy_px"]["max"]
        return same and (kpt is None or kpt <= STOP_MAX_KPT_PX)

    summary = {
        "onnx_sha256": onnx_info["sha256"],
        "pt_sha256": data["sha256"],
        "frames": len(results),
        "ok": all(ok(r[mode]) for r in results for mode in refs),
        "stop_criterion": f"mesmo número de pessoas e pontos com até {STOP_MAX_KPT_PX} px de diferença",
        "versions": {"onnxruntime": ort.__version__, "ultralytics": ultralytics.__version__},
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "compare_onnx.json").write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for r in results:
        for key in refs:
            c = r[key]
            print(
                f"{r['frame']:<34} {key:<6} entrada {c['input'][0]}x{c['input'][1]:<4} pessoas {c['persons_ref']}/{c['persons_onnx']} pareadas {c['matched']} "
                f"kpt_px max {c['kpt_xy_px']['max']} conf max {c['kpt_conf']['max']} box_px max {c['box_px']['max']}"
            )
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
