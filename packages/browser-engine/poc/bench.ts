/**
 * Página do benchmark (F04-05, #76): roda o roteiro de benchmarkProtocol.ts no navegador e exporta o JSON.
 * Só desenvolvimento, só local (decisão D3). A lógica testável fica em benchProtocol.ts.
 */
import manifestJson from "../../../models/pose/yolo26/manifest.json";
import { PoseWorkerClient, type Ready, type WorkerLike } from "../src/client";
import type { EngineEvent, GpuInfo, GpuPreference, Mode } from "../src/engine";
import type { OrtRuntimeOptions } from "../src/ortRuntime";
import type { WorkerResponse } from "../src/protocol";
import {
  aggregateReps,
  buildBenchReport,
  type CaptureKind,
  isNotableLog,
  type MeasureWindow,
  parseReference,
  placements,
  planSteps,
  reducedSize,
  type Reference,
  type Step,
  stepLabel,
  summarizeLoss,
  summarizeWindow,
  TIMING,
  totalDurationMs,
} from "./benchProtocol";
import { SourceGate } from "./loop";
import { checkModel, type ManifestLike, sha256Hex } from "./modelCheck";
import { poseBytes } from "./report";
import type { Sample } from "./stats";

const manifest = manifestJson as ManifestLike;

function el(id: string): HTMLElement {
  const node = document.getElementById(id);
  if (node === null) throw new Error(`elemento #${id} ausente`);
  return node;
}

const ui = {
  model: el("model") as HTMLInputElement,
  reference: el("reference") as HTMLInputElement,
  video: el("video") as HTMLInputElement,
  filesStatus: el("files-status") as HTMLDivElement,
  gpuPreference: el("gpu-preference") as HTMLSelectElement,
  webgpu: el("opt-webgpu") as HTMLInputElement,
  cpu: el("opt-cpu") as HTMLInputElement,
  equivalence: el("opt-equivalence") as HTMLInputElement,
  operators: el("opt-operators") as HTMLInputElement,
  concurrency: el("opt-concurrency") as HTMLInputElement,
  reduced: el("opt-reduced") as HTMLInputElement,
  loss: el("opt-loss") as HTMLInputElement,
  plan: el("plan") as HTMLDivElement,
  start: el("start") as HTMLButtonElement,
  cancel: el("cancel") as HTMLButtonElement,
  export: el("export") as HTMLButtonElement,
  status: el("status") as HTMLDivElement,
  videos: el("videos") as HTMLDivElement,
  log: el("log") as HTMLPreElement,
};

const grab = document.createElement("canvas");
const grabCtx = (() => {
  const ctx = grab.getContext("2d", { willReadFrequently: true });
  if (ctx === null) throw new Error("canvas 2D indisponível");
  return ctx;
})();

let modelBuffer: ArrayBuffer | null = null;
let modelSha = "";
let modelVerified = false;
let reference: Reference | null = null;
const refFiles = new Map<string, File>();
let videoUrl: string | null = null;
let videoInfo: { width: number; height: number; duration_s: number } | null = null;
let cancelled = false;
let report: object | null = null;
const gate = new SourceGate();
const warnings: { step: string; level: string; line: string }[] = [];
const t0 = performance.now();

class Cancelled extends Error {}

function logLine(text: string): void {
  ui.log.textContent = `${((performance.now() - t0) / 1000).toFixed(1).padStart(7)} s  ${text}\n${ui.log.textContent}`;
}

function errText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/** Espera em pedaços curtos para o cancelamento valer no meio de uma repetição. */
async function sleep(ms: number): Promise<void> {
  const end = performance.now() + ms;
  while (performance.now() < end) {
    if (cancelled) throw new Cancelled("roteiro cancelado");
    await new Promise((r) => setTimeout(r, Math.min(200, end - performance.now())));
  }
}

function currentSteps(): Step[] {
  const modes: Mode[] = [];
  if (ui.webgpu.checked) modes.push("webgpu");
  if (ui.cpu.checked) modes.push("cpu");
  return planSteps({
    modes,
    equivalence: ui.equivalence.checked && reference !== null,
    operators: ui.operators.checked,
    concurrency: ui.concurrency.checked,
    reducedCapture: ui.reduced.checked,
    deviceLoss: ui.loss.checked,
  });
}

function refresh(): void {
  const steps = currentSteps();
  const minutes = totalDurationMs(steps) / 60_000;
  ui.plan.textContent = `${String(steps.length)} passos, cerca de ${minutes.toFixed(0)} min.`;
  const lines = [
    modelBuffer === null ? "modelo: —" : `modelo: ${modelVerified ? "conferido" : "SHA-256 diferente do manifesto"}`,
    reference === null
      ? "referência: — (sem equivalência)"
      : `referência: ${String(reference.frames.length)} quadros${reference.onnxSha256 === modelSha ? "" : " (gerada com outro .onnx)"}`,
    videoInfo === null
      ? "vídeo: —"
      : `vídeo: ${String(videoInfo.width)}x${String(videoInfo.height)}, ${videoInfo.duration_s.toFixed(1)} s`,
  ];
  ui.filesStatus.textContent = lines.join(" · ");
  ui.start.disabled = !(modelVerified && videoInfo !== null && steps.length > 0);
}

interface Engine {
  readonly client: PoseWorkerClient;
  readonly ready: Ready;
  readonly events: { at: number; event: EngineEvent }[];
  readonly logs: { level: string; line: string }[];
  readonly logCount: { total: number; truncated: boolean };
}

interface BenchLog {
  readonly type: "bench-log";
  readonly level: string;
  readonly line: string;
  readonly truncated: boolean;
}

function isBenchLog(d: unknown): d is BenchLog {
  return typeof d === "object" && d !== null && (d as { type?: unknown }).type === "bench-log";
}

/** Abre o modelo num worker novo. `keepAllLogs` guarda todas as linhas do console (passo do P7). */
async function openEngine(
  mode: Mode,
  step: string,
  extra: OrtRuntimeOptions = {},
  keepAllLogs = false,
): Promise<Engine> {
  if (modelBuffer === null) throw new Error("modelo não carregado");
  const worker = new Worker(new URL("./benchWorker.ts", import.meta.url), { type: "module" });
  const adapter: WorkerLike = {
    onmessage: null,
    postMessage: (msg, transfer) => {
      worker.postMessage(msg, transfer ?? []);
    },
    terminate: () => {
      worker.terminate();
    },
  };
  const events: Engine["events"] = [];
  const logs: Engine["logs"] = [];
  const logCount = { total: 0, truncated: false };
  worker.onmessage = (ev: MessageEvent<unknown>) => {
    const d = ev.data;
    if (isBenchLog(d)) {
      logCount.total++;
      logCount.truncated ||= d.truncated;
      if (keepAllLogs) logs.push({ level: d.level, line: d.line });
      else if (isNotableLog(d.line) && warnings.length < 300) warnings.push({ step, level: d.level, line: d.line });
      return;
    }
    adapter.onmessage?.({ data: d as WorkerResponse });
  };
  const client = new PoseWorkerClient(adapter, (event) => {
    events.push({ at: performance.now(), event });
  });
  const pref = ui.gpuPreference.value;
  const gpuPreference: GpuPreference = pref === "low-power" || pref === "default" ? pref : "high-performance";
  try {
    const ready = await client.start({
      model: modelBuffer.slice(0),
      identity: { name: manifest.name, weightsSha256: modelSha, params: { source_sha256: manifest.sha256 } },
      prefer: mode,
      runtime: { gpuPreference, ...extra },
    });
    return { client, ready, events, logs, logCount };
  } catch (err) {
    worker.terminate();
    throw err;
  }
}

async function closeAll(engines: readonly Engine[]): Promise<void> {
  await Promise.all(
    engines.map((e) =>
      e.client.close().catch((err: unknown) => {
        logLine(`falha ao fechar o motor: ${errText(err)}`);
      }),
    ),
  );
}

function readyInfo(r: Ready): { mode: Mode; fallback_reason: string | null; gpu: GpuInfo | null } {
  return { mode: r.mode, fallback_reason: r.fallbackReason, gpu: r.gpu };
}

async function makeVideos(n: number): Promise<HTMLVideoElement[]> {
  if (videoUrl === null) throw new Error("vídeo não carregado");
  ui.videos.replaceChildren();
  const list: HTMLVideoElement[] = [];
  for (let i = 0; i < n; i++) {
    const v = document.createElement("video");
    v.muted = true;
    v.loop = true;
    v.playsInline = true;
    v.src = videoUrl;
    ui.videos.append(v);
    list.push(v);
  }
  await Promise.all(list.map((v) => v.play()));
  return list;
}

function clearVideos(): void {
  for (const v of ui.videos.querySelectorAll("video")) {
    v.pause();
    v.removeAttribute("src");
    v.load();
  }
  ui.videos.replaceChildren();
}

interface SourceRun {
  readonly id: string;
  readonly samples: Sample[];
  readonly errorTimes: number[];
  dropped: number;
  errors: number;
}

async function processOne(
  video: HTMLVideoElement,
  client: PoseWorkerClient,
  run: SourceRun,
  index: number,
  mediaTime: number,
  capture: CaptureKind,
): Promise<void> {
  const began = performance.now();
  const size =
    capture === "full"
      ? { width: video.videoWidth, height: video.videoHeight }
      : reducedSize(video.videoWidth, video.videoHeight);
  grab.width = size.width;
  grab.height = size.height;
  grabCtx.drawImage(video, 0, 0, size.width, size.height);
  const pixels = grabCtx.getImageData(0, 0, size.width, size.height).data.buffer;
  const sent = performance.now();
  try {
    const r = await client.infer({
      pixels,
      width: size.width,
      height: size.height,
      sourceId: run.id,
      frameIndex: index,
      timestampMs: Math.max(0, mediaTime * 1000),
    });
    const at = performance.now();
    run.samples.push({
      mode: r.mode,
      at,
      captureMs: sent - began,
      wallMs: at - sent,
      ...r.timings,
      poseBytes: poseBytes(r.frame),
      persons: r.frame.persons.length,
    });
  } catch {
    run.errors++;
    run.errorTimes.push(performance.now());
  }
}

/** Processa o quadro mais recente de cada fonte; quadro que chega com a fonte ocupada é descartado. */
function runSource(video: HTMLVideoElement, client: PoseWorkerClient, id: string, capture: CaptureKind): SourceRun {
  const token = gate.open();
  return attachSource(video, client, id, capture, token);
}

function attachSource(
  video: HTMLVideoElement,
  client: PoseWorkerClient,
  id: string,
  capture: CaptureKind,
  token: number,
): SourceRun {
  const run: SourceRun = { id, samples: [], errorTimes: [], dropped: 0, errors: 0 };
  let busy = false;
  let index = 0;
  const onFrame = (_now: number, meta: VideoFrameCallbackMetadata): void => {
    if (!gate.isOpen(token)) return;
    if (busy) run.dropped++;
    else {
      busy = true;
      void processOne(video, client, run, index++, meta.mediaTime, capture).finally(() => {
        busy = false;
      });
    }
    video.requestVideoFrameCallback(onFrame);
  };
  video.requestVideoFrameCallback(onFrame);
  return run;
}

/** Várias fontes no mesmo passo: um token só, para todas pararem juntas. */
function runSources(videos: readonly HTMLVideoElement[], clientFor: (i: number) => PoseWorkerClient): SourceRun[] {
  const token = gate.open();
  return videos.map((v, i) => attachSource(v, clientFor(i), `fonte-${String(i + 1)}`, "full", token));
}

/** Para as fontes e espera as inferências em andamento terminarem antes de fechar os motores. */
async function stopSources(): Promise<void> {
  gate.close();
  await new Promise((r) => setTimeout(r, 500));
}

type StepOutcome =
  | { readonly status: "ok"; readonly data: object }
  | { readonly status: "skipped"; readonly reason: string; readonly ready?: object };

function modeMismatch(engines: readonly Engine[], mode: Mode): StepOutcome | null {
  const bad = engines.find((e) => e.ready.mode !== mode);
  if (bad === undefined) return null;
  return {
    status: "skipped",
    reason: `${mode} indisponível: ${bad.ready.fallbackReason ?? `aberto em ${bad.ready.mode}`}`,
    ready: readyInfo(bad.ready),
  };
}

async function refPixels(i: number): Promise<{ pixels: ArrayBuffer; width: number; height: number; label: string }> {
  if (reference === null) throw new Error("referência não carregada");
  const f = reference.frames[i];
  const file = refFiles.get(f.file);
  if (file === undefined) throw new Error(`arquivo ${f.file} não escolhido`);
  const pixels = await file.arrayBuffer();
  if (pixels.byteLength !== f.width * f.height * 4)
    throw new Error(`${f.file} não tem ${String(f.width)}x${String(f.height)} RGBA`);
  return { pixels, width: f.width, height: f.height, label: f.label };
}

async function runEquivalence(step: Extract<Step, { kind: "equivalence" }>, label: string): Promise<StepOutcome> {
  if (reference === null) return { status: "skipped", reason: "sem referência" };
  const e = await openEngine(step.mode, label);
  try {
    const skip = modeMismatch([e], step.mode);
    if (skip !== null) return skip;
    const warm = await refPixels(0);
    await e.client.infer({ ...warm, sourceId: "aquecimento", frameIndex: 0, timestampMs: 0 });
    const frames = [];
    for (let i = 0; i < reference.frames.length; i++) {
      const f = await refPixels(i);
      const sent = performance.now();
      const r = await e.client.infer({
        pixels: f.pixels,
        width: f.width,
        height: f.height,
        sourceId: f.label,
        frameIndex: i,
        timestampMs: 0,
      });
      frames.push({
        label: f.label,
        mode: r.mode,
        wall_ms: performance.now() - sent,
        timings: r.timings,
        pose: r.frame,
      });
    }
    return { status: "ok", data: { ready: readyInfo(e.ready), frames } };
  } finally {
    await closeAll([e]);
  }
}

async function runOperators(label: string): Promise<StepOutcome> {
  const e = await openEngine("webgpu", label, { logLevel: "verbose" }, true);
  try {
    const skip = modeMismatch([e], "webgpu");
    if (skip !== null) return skip;
    const frame =
      reference !== null
        ? await refPixels(0)
        : {
            pixels: new Uint8ClampedArray(640 * 480 * 4).fill(128).buffer,
            width: 640,
            height: 480,
            label: "sintetico",
          };
    await e.client.infer({ ...frame, sourceId: "operadores", frameIndex: 0, timestampMs: 0 });
    await sleep(500);
    const lines = e.logs.map((l) => l.line);
    return {
      status: "ok",
      data: {
        ready: readyInfo(e.ready),
        lines_total: e.logCount.total,
        lines_truncated: e.logCount.truncated,
        placements: placements(lines),
        lines: e.logs,
      },
    };
  } finally {
    await closeAll([e]);
  }
}

async function runPerformance(step: Extract<Step, { kind: "performance" }>, label: string): Promise<StepOutcome> {
  const e = await openEngine(step.mode, label);
  try {
    const skip = modeMismatch([e], step.mode);
    if (skip !== null) return skip;
    const [video] = await makeVideos(1);
    const run = runSource(video, e.client, "fonte-1", step.capture);
    await sleep(TIMING.warmupMs);
    const windows: MeasureWindow[] = [];
    for (let r = 0; r < TIMING.reps; r++) {
      const d0 = run.dropped;
      const e0 = run.errors;
      const startMs = performance.now();
      await sleep(TIMING.repMs);
      windows.push({
        samples: run.samples,
        startMs,
        endMs: performance.now(),
        dropped: run.dropped - d0,
        errors: run.errors - e0,
      });
      logLine(`  ${label}: repetição ${String(r + 1)} de ${String(TIMING.reps)}`);
    }
    await stopSources();
    const frame = { width: video.videoWidth, height: video.videoHeight };
    const captured = step.capture === "full" ? frame : reducedSize(frame.width, frame.height);
    return { status: "ok", data: { ready: readyInfo(e.ready), frame, captured, ...aggregateReps(windows) } };
  } finally {
    await stopSources();
    clearVideos();
    await closeAll([e]);
  }
}

async function openMany(n: number, mode: Mode, label: string): Promise<Engine[]> {
  const engines: Engine[] = [];
  try {
    for (let i = 0; i < n; i++) engines.push(await openEngine(mode, label));
  } catch (err) {
    await closeAll(engines);
    throw err;
  }
  return engines;
}

async function runConcurrency(step: Extract<Step, { kind: "concurrency" }>, label: string): Promise<StepOutcome> {
  const engines = await openMany(step.arch === "workers" ? step.sources : 1, step.mode, label);
  try {
    const skip = modeMismatch(engines, step.mode);
    if (skip !== null) return skip;
    const videos = await makeVideos(step.sources);
    const runs = runSources(videos, (i) => (step.arch === "workers" ? engines[i] : engines[0]).client);
    await sleep(TIMING.warmupMs);
    const d0 = runs.map((r) => r.dropped);
    const e0 = runs.map((r) => r.errors);
    const startMs = performance.now();
    await sleep(TIMING.concurrencyMs);
    const endMs = performance.now();
    await stopSources();
    const perSource = runs.map((r, i) => ({
      source_id: r.id,
      ...summarizeWindow({ samples: r.samples, startMs, endMs, dropped: r.dropped - d0[i], errors: r.errors - e0[i] }),
    }));
    return {
      status: "ok",
      data: {
        ready: engines.map((e) => readyInfo(e.ready)),
        total_fps: perSource.reduce((a, s) => a + s.fps, 0),
        sources: perSource,
      },
    };
  } finally {
    await stopSources();
    clearVideos();
    await closeAll(engines);
  }
}

async function runLoss(step: Extract<Step, { kind: "device-loss" }>, label: string): Promise<StepOutcome> {
  const engines = await openMany(step.arch === "workers" ? step.sources : 1, "webgpu", label);
  try {
    const skip = modeMismatch(engines, "webgpu");
    if (skip !== null) return skip;
    const videos = await makeVideos(step.sources);
    const runs = runSources(videos, (i) => (step.arch === "workers" ? engines[i] : engines[0]).client);
    await sleep(TIMING.lossBeforeMs);
    const triggerAt = performance.now();
    const diagnostics = await Promise.all(
      engines.map((e) =>
        e.client.simulateDeviceLoss().then(
          (msg) => ({ ok: true, message: msg }),
          (err: unknown) => ({ ok: false, message: errText(err) }),
        ),
      ),
    );
    await sleep(TIMING.lossAfterMs);
    const endMs = performance.now();
    await stopSources();
    return {
      status: "ok",
      data: {
        diagnostics,
        engines: engines.map((e) => ({
          ready: readyInfo(e.ready),
          events: e.events.map((x) => ({ at_ms: x.at - triggerAt, event: x.event })),
        })),
        sources: runs.map((r) => ({
          source_id: r.id,
          ...summarizeLoss(
            r.samples.filter((s) => s.at <= endMs),
            triggerAt,
            r.errorTimes.filter((t) => t <= endMs),
          ),
        })),
      },
    };
  } finally {
    await stopSources();
    clearVideos();
    await closeAll(engines);
  }
}

function runStep(step: Step, label: string): Promise<StepOutcome> {
  switch (step.kind) {
    case "equivalence":
      return runEquivalence(step, label);
    case "operators":
      return runOperators(label);
    case "performance":
      return runPerformance(step, label);
    case "concurrency":
      return runConcurrency(step, label);
    case "device-loss":
      return runLoss(step, label);
  }
}

function setRunning(running: boolean): void {
  ui.start.disabled = running;
  ui.cancel.disabled = !running;
  ui.export.disabled = running || report === null;
  for (const input of [
    ui.model,
    ui.reference,
    ui.video,
    ui.gpuPreference,
    ui.webgpu,
    ui.cpu,
    ui.equivalence,
    ui.operators,
    ui.concurrency,
    ui.reduced,
    ui.loss,
  ]) {
    input.disabled = running;
  }
}

ui.start.addEventListener("click", () => {
  void (async () => {
    const steps = currentSteps();
    cancelled = false;
    report = null;
    warnings.length = 0;
    setRunning(true);
    const startedAt = new Date();
    const results: object[] = [];
    let wasCancelled = false;
    for (const [i, step] of steps.entries()) {
      const label = stepLabel(step);
      const remaining = totalDurationMs(steps.slice(i)) / 60_000;
      ui.status.textContent = `Passo ${String(i + 1)} de ${String(steps.length)}: ${label} · faltam cerca de ${remaining.toFixed(0)} min`;
      logLine(`início: ${label}`);
      const began = performance.now();
      try {
        const out = await runStep(step, label);
        results.push({ step, label, duration_ms: performance.now() - began, ...out });
        logLine(out.status === "ok" ? `fim: ${label}` : `pulado: ${label} (${out.reason})`);
      } catch (err) {
        if (err instanceof Cancelled) {
          wasCancelled = true;
          results.push({ step, label, status: "cancelled" });
          break;
        }
        results.push({ step, label, status: "failed", reason: errText(err) });
        logLine(`falhou: ${label}: ${errText(err)}`);
      }
    }
    report = buildBenchReport({
      environment: {
        userAgent: navigator.userAgent,
        crossOriginIsolated: globalThis.crossOriginIsolated,
        hardwareConcurrency: navigator.hardwareConcurrency,
        ort_web: __ORT_VERSION__,
      },
      model: { name: manifest.name, sha256: modelSha, verified: modelVerified },
      reference:
        reference === null
          ? null
          : {
              onnx_sha256: reference.onnxSha256,
              frames: reference.frames.length,
              matches_model: reference.onnxSha256 === modelSha,
            },
      video: videoInfo,
      settings: { gpu_preference: ui.gpuPreference.value, timing: TIMING },
      started_at: startedAt.toISOString(),
      cancelled: wasCancelled,
      results,
      warnings,
    });
    ui.status.textContent = wasCancelled
      ? "Roteiro cancelado. O JSON tem os passos concluídos."
      : "Roteiro concluído. Exporte o JSON.";
    logLine(ui.status.textContent);
    setRunning(false);
    refresh();
  })();
});

ui.cancel.addEventListener("click", () => {
  cancelled = true;
  gate.close();
  logLine("cancelamento pedido");
});

ui.export.addEventListener("click", () => {
  if (report === null) return;
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const blob = new Blob([JSON.stringify(report, null, 1)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `senpai-bench-${stamp}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
  logLine("JSON exportado");
});

ui.model.addEventListener("change", () => {
  const file = ui.model.files?.[0];
  if (file === undefined) return;
  void (async () => {
    modelBuffer = await file.arrayBuffer();
    modelSha = await sha256Hex(modelBuffer);
    const check = checkModel(modelSha, manifest);
    modelVerified = check.ok;
    logLine(check.message);
    refresh();
  })();
});

ui.reference.addEventListener("change", () => {
  void (async () => {
    reference = null;
    refFiles.clear();
    const files = [...(ui.reference.files ?? [])];
    for (const f of files) refFiles.set(f.name, f);
    const json = refFiles.get("model-reference.json");
    try {
      if (json === undefined) throw new Error("escolha também o model-reference.json");
      const parsed = parseReference(JSON.parse(await json.text()) as unknown);
      const missing = parsed.frames.filter((f) => !refFiles.has(f.file)).map((f) => f.file);
      if (missing.length > 0) throw new Error(`faltam ${missing.join(", ")}`);
      reference = parsed;
      logLine(`referência carregada: ${String(parsed.frames.length)} quadros`);
    } catch (err) {
      logLine(`referência inválida: ${errText(err)}`);
    }
    refresh();
  })();
});

ui.video.addEventListener("change", () => {
  const file = ui.video.files?.[0];
  if (file === undefined) return;
  if (videoUrl !== null) URL.revokeObjectURL(videoUrl);
  videoUrl = URL.createObjectURL(file);
  videoInfo = null;
  const probe = document.createElement("video");
  probe.preload = "metadata";
  probe.onloadedmetadata = () => {
    videoInfo = { width: probe.videoWidth, height: probe.videoHeight, duration_s: probe.duration };
    probe.removeAttribute("src");
    refresh();
  };
  probe.src = videoUrl;
});

for (const input of [ui.webgpu, ui.cpu, ui.equivalence, ui.operators, ui.concurrency, ui.reduced, ui.loss]) {
  input.addEventListener("change", refresh);
}

refresh();
logLine(`página pronta; isolamento entre origens: ${String(globalThis.crossOriginIsolated)}`);
