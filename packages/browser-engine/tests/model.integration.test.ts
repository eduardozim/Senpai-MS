/**
 * Integração com o modelo real, em CPU (WebAssembly) no Node: o motor do navegador × o ONNX em Python
 * (`onnx_pose.py` + onnxruntime), nos mesmos quadros. Só roda se a referência local existir:
 *   python tools/model/make_ts_fixtures.py --with-model
 * O .onnx e os quadros ficam fora do Git (decisão D3). Critério de desenvolvimento, o mesmo da F04-02:
 * mesmo número de pessoas e pontos com até 1 px de diferença. As tolerâncias do produto vêm no ADR 0008.
 */
import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { PoseEngine } from "../src/engine";
import { createOrtRuntime } from "../src/ortRuntime";
import type { PoseFrameV1 } from "../src/poseFrame";

const REFERENCE = new URL("./fixtures/local/model-reference.json", import.meta.url);
const ROOT = new URL("../../../", import.meta.url);
const MAX_KPT_PX = 1;

interface ModelReference {
  onnx_file: string;
  onnx_sha256: string;
  onnxruntime: string;
  frames: { label: string; file: string; width: number; height: number; expected: PoseFrameV1 }[];
}

function boxIou(a: readonly number[], b: readonly number[]): number {
  const ix = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]));
  const iy = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
  const inter = ix * iy;
  const union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter;
  return union > 0 ? inter / union : 0;
}

/** Pareia pela caixa (guloso, maior IoU) e mede a maior diferença dos pontos em pixels. */
function compare(ref: PoseFrameV1, got: PoseFrameV1): { matched: number; maxKptPx: number; maxConf: number } {
  const pairs = ref.persons
    .flatMap((r, i) => got.persons.map((g, j) => ({ i, j, iou: boxIou(r.bbox, g.bbox) })))
    .sort((p, q) => q.iou - p.iou);
  const usedR = new Set<number>();
  const usedG = new Set<number>();
  let maxKptPx = 0;
  let maxConf = 0;
  for (const { i, j, iou } of pairs) {
    if (iou <= 0 || usedR.has(i) || usedG.has(j)) continue;
    usedR.add(i);
    usedG.add(j);
    ref.persons[i].keypoints.forEach((kr, k) => {
      const kg = got.persons[j].keypoints[k];
      maxKptPx = Math.max(maxKptPx, Math.abs(kr.x - kg.x) * ref.image.width, Math.abs(kr.y - kg.y) * ref.image.height);
      maxConf = Math.max(maxConf, Math.abs(kr.conf - kg.conf));
    });
  }
  return { matched: usedR.size, maxKptPx, maxConf };
}

const available = existsSync(REFERENCE);

describe.skipIf(!available)("modelo real em CPU × ONNX em Python", () => {
  it("mesmas pessoas e pontos com até 1 px", async () => {
    const ref = JSON.parse(readFileSync(REFERENCE, "utf-8")) as ModelReference;
    const engine = await PoseEngine.create({
      model: readFileSync(new URL(ref.onnx_file, ROOT)),
      identity: { name: "yolo26n-pose", weightsSha256: ref.onnx_sha256 },
      runtime: createOrtRuntime({ numThreads: 1 }, undefined),
      prefer: "cpu",
    });
    const rows: string[] = [];
    for (const [index, f] of ref.frames.entries()) {
      const pixels = readFileSync(new URL(`./fixtures/local/${f.file}`, import.meta.url));
      const result = await engine.infer({
        pixels,
        width: f.width,
        height: f.height,
        sourceId: f.label,
        frameIndex: index,
        timestampMs: 0,
      });
      const c = compare(f.expected, result.frame);
      rows.push(
        `${f.label}: pessoas ${String(f.expected.persons.length)}/${String(result.frame.persons.length)}, ` +
          `kpt máx ${c.maxKptPx.toExponential(2)} px, conf máx ${c.maxConf.toExponential(2)}, ` +
          `inferência ${result.timings.inferenceMs.toFixed(0)} ms`,
      );
      expect(result.frame.persons).toHaveLength(f.expected.persons.length);
      expect(c.matched).toBe(f.expected.persons.length);
      expect(c.maxKptPx).toBeLessThanOrEqual(MAX_KPT_PX);
    }
    await engine.dispose();
    console.info(`onnxruntime (Python) ${ref.onnxruntime}\n${rows.join("\n")}`);
  });
});

describe.skipIf(available)("modelo real", () => {
  it.skip("referência local ausente: rode make_ts_fixtures.py --with-model", () => undefined);
});
