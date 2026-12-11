"""Compara a pose do navegador com o ONNX em Python (F04-05, #76).

Uso (na raiz do repositório, no .venv-baseline):
    python tools/model/compare_browser.py <senpai-bench-*.json> [...] \
        [--reference packages/browser-engine/tests/fixtures/local/model-reference.json] [--out <arquivo.md>]

- Entrada: os JSONs exportados pela página de benchmark (`senpai.bench-report.v1`) e a referência local
  gerada por `make_ts_fixtures.py --with-model` (os mesmos quadros RGBA, rodados no ONNX em Python, CPU).
- Comparações: navegador × Python, em cada modo (WebGPU e CPU), e WebGPU × CPU no mesmo navegador.
- Pessoas pareadas pela caixa (maior IoU primeiro). Diferenças em pixels do quadro original.
- Só mede: as tolerâncias da camada de pose ainda não existem e serão propostas no ADR 0008 (F04-06).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REFERENCE = ROOT / "packages" / "browser-engine" / "tests" / "fixtures" / "local" / "model-reference.json"

Pose = dict[str, Any]
Row = dict[str, Any]


def iou(a: list[float], b: list[float]) -> float:
    """IoU de duas caixas [x1, y1, x2, y2]."""
    w = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = w * h
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def pair_persons(ref: list[Pose], got: list[Pose]) -> list[tuple[int, int]]:
    """Pares (índice na referência, índice no navegador), do maior IoU para o menor; IoU 0 não pareia."""
    candidates = sorted(
        ((iou(r["bbox"], g["bbox"]), i, j) for i, r in enumerate(ref) for j, g in enumerate(got)),
        key=lambda c: (-c[0], c[1], c[2]),
    )
    used_ref: set[int] = set()
    used_got: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for value, i, j in candidates:
        if value <= 0 or i in used_ref or j in used_got:
            continue
        used_ref.add(i)
        used_got.add(j)
        pairs.append((i, j))
    return sorted(pairs)


def compare_frames(ref: Pose, got: Pose) -> Row:
    """Diferenças entre dois `pose.v1` do mesmo quadro, em pixels do quadro original."""
    width, height = ref["image"]["width"], ref["image"]["height"]
    if (got["image"]["width"], got["image"]["height"]) != (width, height):
        raise ValueError(f"tamanhos diferentes: {width}x{height} e {got['image']['width']}x{got['image']['height']}")
    rp, gp = ref["persons"], got["persons"]
    pairs = pair_persons(rp, gp)
    kp_dist: list[float] = []
    conf: list[float] = []
    box: list[float] = []
    score: list[float] = []
    for i, j in pairs:
        r, g = rp[i], gp[j]
        score.append(abs(r["score"] - g["score"]))
        scale = (width, height, width, height)
        box.extend(abs(a - b) * s for a, b, s in zip(r["bbox"], g["bbox"], scale, strict=True))
        for kr, kg in zip(r["keypoints"], g["keypoints"], strict=True):
            if kr["name"] != kg["name"]:
                raise ValueError(f"pontos fora de ordem: {kr['name']} e {kg['name']}")
            kp_dist.append(math.hypot((kr["x"] - kg["x"]) * width, (kr["y"] - kg["y"]) * height))
            conf.append(abs(kr["conf"] - kg["conf"]))
    return {
        "persons_ref": len(rp),
        "persons_got": len(gp),
        "paired": len(pairs),
        "kp_px_max": max(kp_dist, default=None),
        "kp_px_mean": sum(kp_dist) / len(kp_dist) if kp_dist else None,
        "conf_max": max(conf, default=None),
        "bbox_px_max": max(box, default=None),
        "score_max": max(score, default=None),
    }


def browser_name(user_agent: str) -> str:
    for pattern, name in ((r"Edg/(\d+)", "Edge"), (r"Firefox/(\d+)", "Firefox"), (r"Chrome/(\d+)", "Chrome")):
        m = re.search(pattern, user_agent)
        if m:
            return f"{name} {m.group(1)}"
    return "navegador desconhecido"


def gpu_name(gpu: dict[str, Any] | None) -> str:
    if not gpu:
        return "—"
    parts = [gpu.get("vendor", ""), gpu.get("architecture", "")]
    return "/".join(p for p in parts if p) or "não informada"


def equivalence_results(report: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        r for r in report.get("results", []) if r.get("step", {}).get("kind") == "equivalence" and r.get("status") == "ok"
    ]


def compare_report(report: dict[str, Any], reference: dict[str, Any]) -> list[Row]:
    """Linhas navegador × Python e WebGPU × CPU de um relatório do benchmark."""
    if report.get("schema") != "senpai.bench-report.v1":
        raise ValueError("não é um relatório do benchmark (senpai.bench-report.v1)")
    browser = browser_name(report.get("environment", {}).get("userAgent", ""))
    expected = {f["label"]: f["expected"] for f in reference["frames"]}
    by_mode: dict[str, dict[str, Pose]] = {}
    rows: list[Row] = []
    for result in equivalence_results(report):
        data = result["data"]
        gpu = gpu_name(data.get("ready", {}).get("gpu"))
        for frame in data["frames"]:
            mode = frame["mode"]
            by_mode.setdefault(mode, {})[frame["label"]] = frame["pose"]
            base: Row = {"browser": browser, "gpu": gpu, "comparison": f"{mode} × Python", "frame": frame["label"]}
            ref = expected.get(frame["label"])
            if ref is None:
                rows.append({**base, "note": "quadro fora da referência"})
                continue
            rows.append({**base, **compare_frames(ref, frame["pose"])})
    webgpu, cpu = by_mode.get("webgpu", {}), by_mode.get("cpu", {})
    for label in sorted(set(webgpu) & set(cpu)):
        base = {"browser": browser, "gpu": "—", "comparison": "webgpu × cpu", "frame": label}
        rows.append({**base, **compare_frames(cpu[label], webgpu[label])})
    return rows


def _fmt(value: Any, digits: int) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def to_markdown(rows: list[Row]) -> str:
    header = (
        "| Navegador | GPU | Comparação | Quadro | Pessoas (ref / nav) | Pontos máx (px) | Pontos média (px) "
        "| Confiança máx | Caixa máx (px) | Score máx |\n|---|---|---|---|---|---|---|---|---|---|"
    )
    lines = [header]
    for r in rows:
        if "note" in r:
            lines.append(f"| {r['browser']} | {r['gpu']} | {r['comparison']} | {r['frame']} | {r['note']} | | | | | |")
            continue
        persons = f"{r['persons_ref']} / {r['persons_got']}"
        if r["paired"] != max(r["persons_ref"], r["persons_got"]):
            persons += f" ({r['paired']} pareadas)"
        lines.append(
            f"| {r['browser']} | {r['gpu']} | {r['comparison']} | {r['frame']} | {persons} "
            f"| {_fmt(r['kp_px_max'], 4)} | {_fmt(r['kp_px_mean'], 4)} | {_fmt(r['conf_max'], 6)} "
            f"| {_fmt(r['bbox_px_max'], 4)} | {_fmt(r['score_max'], 6)} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reports", nargs="+", type=Path, help="JSONs exportados pela página de benchmark")
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--out", type=Path, help="grava a tabela em Markdown neste arquivo")
    args = parser.parse_args(argv)
    if not args.reference.exists():
        print(f"referência ausente: {args.reference} (rode make_ts_fixtures.py --with-model)", file=sys.stderr)
        return 2
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    rows: list[Row] = []
    for path in args.reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("model", {}).get("sha256") != reference.get("onnx_sha256"):
            print(f"aviso: {path.name} usou outro .onnx que a referência", file=sys.stderr)
        rows.extend(compare_report(report, reference))
    table = to_markdown(rows)
    if args.out is not None:
        args.out.write_text(table, encoding="utf-8")
    print(table, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
