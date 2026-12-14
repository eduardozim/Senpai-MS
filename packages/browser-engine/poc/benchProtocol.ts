/**
 * Roteiro do benchmark da F04-05 (#76): passos, tempos e agregação das medidas. Só lógica, sem tela,
 * para ser testada no Vitest; a página (bench.ts) só liga isto ao navegador.
 */
import type { Mode } from "../src/engine";
import { type Latency, latency, type Sample } from "./stats";

/** D6: um Web Worker com sessão própria por fonte, ou um worker só com a fila do motor. */
export type Arch = "workers" | "shared";
/** D8: `reduced` reduz o quadro na captura; muda os pixels, então só vale para medir tempo. */
export type CaptureKind = "full" | "reduced";

export interface BenchOptions {
  /** Modos incluídos, na ordem de execução. */
  readonly modes: readonly Mode[];
  readonly equivalence: boolean;
  readonly operators: boolean;
  readonly concurrency: boolean;
  readonly reducedCapture: boolean;
  readonly deviceLoss: boolean;
}

export const TIMING = {
  warmupMs: 5_000,
  reps: 5,
  repMs: 30_000,
  concurrencyMs: 20_000,
  lossBeforeMs: 5_000,
  lossAfterMs: 10_000,
  /** Estimativa de abertura do modelo e de cada passo curto, só para a previsão de término. */
  openMs: 3_000,
} as const;

export const MAX_SOURCES = 4;
/** Lado maior do quadro na captura reduzida: o mesmo `imgsz` do modelo. */
export const REDUCED_SIDE = 640;

export type Step =
  | { readonly kind: "equivalence"; readonly mode: Mode }
  | { readonly kind: "operators" }
  | { readonly kind: "performance"; readonly mode: Mode; readonly capture: CaptureKind }
  | { readonly kind: "concurrency"; readonly mode: Mode; readonly arch: Arch; readonly sources: number }
  | { readonly kind: "device-loss"; readonly arch: Arch; readonly sources: number };

/**
 * Passos na ordem de execução. Com uma fonte as duas arquiteturas são iguais, então a fila compartilhada
 * começa em duas fontes. A perda do dispositivo só existe no WebGPU.
 */
export function planSteps(o: BenchOptions): Step[] {
  const steps: Step[] = [];
  const webgpu = o.modes.includes("webgpu");
  if (o.operators && webgpu) steps.push({ kind: "operators" });
  for (const mode of o.modes) {
    if (o.equivalence) steps.push({ kind: "equivalence", mode });
    steps.push({ kind: "performance", mode, capture: "full" });
    if (o.reducedCapture) steps.push({ kind: "performance", mode, capture: "reduced" });
    if (o.concurrency) {
      for (let n = 1; n <= MAX_SOURCES; n++) steps.push({ kind: "concurrency", mode, arch: "workers", sources: n });
      for (let n = 2; n <= MAX_SOURCES; n++) steps.push({ kind: "concurrency", mode, arch: "shared", sources: n });
    }
  }
  if (o.deviceLoss && webgpu) {
    steps.push({ kind: "device-loss", arch: "workers", sources: 1 });
    steps.push({ kind: "device-loss", arch: "shared", sources: MAX_SOURCES });
    steps.push({ kind: "device-loss", arch: "workers", sources: MAX_SOURCES });
  }
  return steps;
}

export function stepDurationMs(step: Step): number {
  switch (step.kind) {
    case "equivalence":
    case "operators":
      return TIMING.openMs * 2;
    case "performance":
      return TIMING.openMs + TIMING.warmupMs + TIMING.reps * TIMING.repMs;
    case "concurrency":
      return TIMING.openMs * step.sources + TIMING.warmupMs + TIMING.concurrencyMs;
    case "device-loss":
      return TIMING.openMs * step.sources + TIMING.lossBeforeMs + TIMING.lossAfterMs;
  }
}

export function totalDurationMs(steps: readonly Step[]): number {
  return steps.reduce((sum, s) => sum + stepDurationMs(s), 0);
}

const ARCH_LABEL: Record<Arch, string> = { workers: "um worker por fonte", shared: "worker compartilhado" };

export function stepLabel(step: Step): string {
  switch (step.kind) {
    case "equivalence":
      return `equivalência (${step.mode})`;
    case "operators":
      return "operadores no WebGPU (P7)";
    case "performance":
      return `desempenho (${step.mode}, captura ${step.capture === "full" ? "inteira" : "reduzida"})`;
    case "concurrency":
      return `${String(step.sources)} fonte(s) (${step.mode}, ${ARCH_LABEL[step.arch]})`;
    case "device-loss":
      return `perda do dispositivo com ${String(step.sources)} fonte(s) (${ARCH_LABEL[step.arch]})`;
  }
}

/** Tamanho da captura reduzida: lado maior até `maxSide`, sem ampliar e mantendo a proporção. */
export function reducedSize(width: number, height: number, maxSide = REDUCED_SIDE): { width: number; height: number } {
  if (width <= 0 || height <= 0) throw new RangeError("tamanho do quadro inválido");
  const scale = Math.min(1, maxSide / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

export interface WindowResult {
  readonly frames: number;
  /** Quadros com resultado por segundo de janela (não pelo intervalo entre o primeiro e o último). */
  readonly fps: number;
  readonly capture: Latency;
  readonly wall: Latency;
  readonly preprocess: Latency;
  readonly inference: Latency;
  readonly postprocess: Latency;
  readonly poseBytes: Latency;
  readonly dropped: number;
  readonly errors: number;
  /** Quadros por modo: mostra se algum saiu na CPU durante um passo de WebGPU. */
  readonly modes: Readonly<Partial<Record<Mode, number>>>;
}

export interface MeasureWindow {
  readonly samples: readonly Sample[];
  readonly startMs: number;
  readonly endMs: number;
  readonly dropped: number;
  readonly errors: number;
}

function inWindow(w: MeasureWindow): Sample[] {
  return w.samples.filter((s) => s.at >= w.startMs && s.at <= w.endMs);
}

function summarizeSamples(s: readonly Sample[], durationMs: number, dropped: number, errors: number): WindowResult {
  const modes: Partial<Record<Mode, number>> = {};
  for (const x of s) modes[x.mode] = (modes[x.mode] ?? 0) + 1;
  return {
    frames: s.length,
    fps: durationMs > 0 ? (s.length * 1000) / durationMs : 0,
    capture: latency(s.map((x) => x.captureMs)),
    wall: latency(s.map((x) => x.wallMs)),
    preprocess: latency(s.map((x) => x.preprocessMs)),
    inference: latency(s.map((x) => x.inferenceMs)),
    postprocess: latency(s.map((x) => x.postprocessMs)),
    poseBytes: latency(s.map((x) => x.poseBytes)),
    dropped,
    errors,
    modes,
  };
}

/** Medidas de uma janela; amostras fora dela (aquecimento, outra repetição) não entram. */
export function summarizeWindow(w: MeasureWindow): WindowResult {
  if (w.endMs < w.startMs) throw new RangeError("janela termina antes de começar");
  return summarizeSamples(inWindow(w), w.endMs - w.startMs, w.dropped, w.errors);
}

export function mean(values: readonly number[]): number | null {
  return values.length === 0 ? null : values.reduce((a, b) => a + b, 0) / values.length;
}

/** Desvio padrão amostral; `null` com menos de duas amostras. */
export function stdev(values: readonly number[]): number | null {
  const m = mean(values);
  if (m === null || values.length < 2) return null;
  return Math.sqrt(values.reduce((a, b) => a + (b - m) ** 2, 0) / (values.length - 1));
}

export interface RepsResult {
  readonly fps_per_rep: readonly number[];
  readonly fps_mean: number | null;
  readonly fps_stdev: number | null;
  /** Todas as repetições juntas: percentis sobre as amostras de todas as janelas. */
  readonly pooled: WindowResult;
}

export function aggregateReps(windows: readonly MeasureWindow[]): RepsResult {
  const perRep = windows.map((w) => summarizeWindow(w).fps);
  const samples = windows.flatMap(inWindow);
  const duration = windows.reduce((a, w) => a + (w.endMs - w.startMs), 0);
  const dropped = windows.reduce((a, w) => a + w.dropped, 0);
  const errors = windows.reduce((a, w) => a + w.errors, 0);
  return {
    fps_per_rep: perRep,
    fps_mean: mean(perRep),
    fps_stdev: stdev(perRep),
    pooled: summarizeSamples(samples, duration, dropped, errors),
  };
}

export interface LossResult {
  readonly frames_before: number;
  readonly frames_after: number;
  readonly modes_after: Readonly<Partial<Record<Mode, number>>>;
  /** Do pedido de perda até o primeiro resultado na CPU, em ms; `null` se nenhum veio. */
  readonly first_cpu_after_ms: number | null;
  readonly errors_after: number;
}

/** Uma fonte na perda do dispositivo: antes e depois do pedido, e quanto demorou o primeiro quadro na CPU. */
export function summarizeLoss(
  samples: readonly Sample[],
  triggerAt: number,
  errorTimes: readonly number[],
): LossResult {
  const before = samples.filter((s) => s.at < triggerAt);
  const after = samples.filter((s) => s.at >= triggerAt);
  const modes: Partial<Record<Mode, number>> = {};
  for (const x of after) modes[x.mode] = (modes[x.mode] ?? 0) + 1;
  const firstCpu = after.find((s) => s.mode === "cpu");
  return {
    frames_before: before.length,
    frames_after: after.length,
    modes_after: modes,
    first_cpu_after_ms: firstCpu === undefined ? null : firstCpu.at - triggerAt,
    errors_after: errorTimes.filter((t) => t >= triggerAt).length,
  };
}

/** Texto de um argumento do console, sem lançar erro em objetos cíclicos. */
export function stringify(value: unknown): string {
  if (typeof value === "string") return value;
  if (value instanceof Error) return `${value.name}: ${value.message}`;
  if (typeof value === "number" || typeof value === "boolean" || typeof value === "bigint") return value.toString();
  if (value === null || value === undefined) return String(value);
  if (typeof value === "symbol" || typeof value === "function") return typeof value;
  try {
    return JSON.stringify(value);
  } catch {
    return `[${typeof value}]`;
  }
}

export interface Placement {
  readonly provider: string;
  readonly nodes: number | null;
}

/**
 * Lê as linhas do ONNX Runtime que dizem em qual execution provider ficou cada parte do grafo (P7).
 * O formato não é documentado; as linhas brutas também vão para o relatório.
 */
export function placements(lines: readonly string[]): Placement[] {
  const out: Placement[] = [];
  for (const line of lines) {
    const m = /placed on \[(\w+)\]/i.exec(line);
    if (m === null) continue;
    const n = /number of nodes:\s*(\d+)/i.exec(line);
    out.push({ provider: m[1], nodes: n === null ? null : Number(n[1]) });
  }
  return out;
}

/** Linhas que interessam ao P7 ou indicam problema; as demais só são contadas. */
export function isNotableLog(line: string): boolean {
  return /placed on|assigned|execution ?provider|fallback|not supported|unsupported|\[W:|\[E:|warn|error/i.test(line);
}

export interface RefFrame {
  readonly label: string;
  readonly file: string;
  readonly width: number;
  readonly height: number;
}

export interface Reference {
  readonly onnxSha256: string;
  readonly frames: readonly RefFrame[];
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null;
}

/** Valida o `model-reference.json` gerado por `make_ts_fixtures.py --with-model`. */
export function parseReference(json: unknown): Reference {
  if (!isRecord(json) || typeof json.onnx_sha256 !== "string" || !Array.isArray(json.frames)) {
    throw new Error("model-reference.json inválido: faltam onnx_sha256 ou frames");
  }
  const frames = json.frames.map((f: unknown, i): RefFrame => {
    if (
      !isRecord(f) ||
      typeof f.label !== "string" ||
      typeof f.file !== "string" ||
      typeof f.width !== "number" ||
      typeof f.height !== "number" ||
      !Number.isInteger(f.width) ||
      !Number.isInteger(f.height) ||
      f.width <= 0 ||
      f.height <= 0
    ) {
      throw new Error(`model-reference.json inválido: quadro ${String(i)}`);
    }
    return { label: f.label, file: f.file, width: f.width, height: f.height };
  });
  if (frames.length === 0) throw new Error("model-reference.json sem quadros");
  return { onnxSha256: json.onnx_sha256, frames };
}

/** Relatório do benchmark: sem imagens nem nomes de arquivo, como o da POC. */
export function buildBenchReport<T extends object>(
  parts: T,
  now: Date = new Date(),
): { readonly schema: "senpai.bench-report.v1"; readonly generated_at: string } & T {
  return { schema: "senpai.bench-report.v1", generated_at: now.toISOString(), ...parts };
}
