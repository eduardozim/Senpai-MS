/**
 * Página da POC (F04-04, #73): liga a tela ao motor no Web Worker. Só desenvolvimento, só local.
 * A lógica testável fica em stats.ts, skeleton.ts, modelCheck.ts e report.ts.
 */
import manifestJson from "../../../models/pose/yolo26/manifest.json";
import { PoseWorkerClient, type WorkerLike } from "../src/client";
import type { EngineEvent, GpuInfo, GpuPreference, Mode } from "../src/engine";
import type { LogLevel, OrtRuntimeOptions } from "../src/ortRuntime";
import type { PoseFrameV1 } from "../src/poseFrame";
import { SourceGate } from "./loop";
import { checkModel, type ManifestLike, sha256Hex } from "./modelCheck";
import { buildReport, FrameLog, poseBytes, sourceId } from "./report";
import { personDrawing } from "./skeleton";
import { type Latency, StatsBook } from "./stats";

const manifest = manifestJson as ManifestLike;

function el(id: string): HTMLElement {
  const node = document.getElementById(id);
  if (node === null) throw new Error(`elemento #${id} ausente`);
  return node;
}

const ui = {
  model: el("model") as HTMLInputElement,
  prefer: el("prefer") as HTMLSelectElement,
  gpuPreference: el("gpu-preference") as HTMLSelectElement,
  threads: el("threads") as HTMLSelectElement,
  verbose: el("verbose") as HTMLInputElement,
  start: el("start") as HTMLButtonElement,
  modelStatus: el("model-status") as HTMLDivElement,
  image: el("image") as HTMLInputElement,
  video: el("video") as HTMLInputElement,
  webcam: el("webcam") as HTMLButtonElement,
  stop: el("stop") as HTMLButtonElement,
  lose: el("lose") as HTMLButtonElement,
  export: el("export") as HTMLButtonElement,
  events: el("events") as HTMLPreElement,
  view: el("view") as HTMLCanvasElement,
  player: el("player") as HTMLVideoElement,
};

function context2d(canvas: HTMLCanvasElement, willReadFrequently = false): CanvasRenderingContext2D {
  const ctx = canvas.getContext("2d", { willReadFrequently });
  if (ctx === null) throw new Error("canvas 2D indisponível");
  return ctx;
}

const viewCtx = context2d(ui.view);
const grab = document.createElement("canvas");
const grabCtx = context2d(grab, true);

let client: PoseWorkerClient | null = null;
let currentMode: Mode | null = null;
let fallbackReason: string | null = null;
let gpu: GpuInfo | null = null;
let lastGpu: GpuInfo | null = null;
let gpuPreference: GpuPreference = "high-performance";
let currentSource: string | null = null;
let modelSha = "";
let modelVerified = false;
let logLevel: LogLevel | "padrão" = "padrão";
const gate = new SourceGate();
let busy = false;
let stream: MediaStream | null = null;
let objectUrl: string | null = null;
const counters = { imagem: 0, video: 0, webcam: 0 };
const stats = new StatsBook();
const frames = new FrameLog();
const events: { at_ms: number; event: EngineEvent }[] = [];
const t0 = performance.now();

function logLine(text: string, error = false): void {
  const line = `${((performance.now() - t0) / 1000).toFixed(1).padStart(7)} s  ${text}\n`;
  ui.events.textContent = line + ui.events.textContent;
  if (error) console.error(text);
}

function onEvent(event: EngineEvent): void {
  events.push({ at_ms: performance.now() - t0, event });
  if (event.type === "fallback") {
    currentMode = event.to;
    fallbackReason = event.reason;
    gpu = null;
  }
  logLine(`${event.type}: ${event.reason}`, event.type === "failed");
  render();
}

function fmt(l: Latency, digits = 1): string {
  return l.p50 === null || l.p95 === null ? "—" : `${l.p50.toFixed(digits)} / ${l.p95.toFixed(digits)}`;
}

function gpuLabel(info: GpuInfo | null): string {
  if (info === null) return "—";
  const name = [info.vendor, info.architecture, info.description].filter((x) => x !== "").join(" · ");
  return `${name === "" ? "não informada pelo navegador" : name} (pedida: ${info.preference})`;
}

function render(lastPersons?: number): void {
  const set = (id: string, text: string): void => {
    el(id).textContent = text;
  };
  set("m-source", currentSource ?? "—");
  set("m-mode", currentMode ?? "—");
  set("m-gpu", gpuLabel(gpu));
  set("m-reason", fallbackReason ?? "—");
  if (lastPersons !== undefined) set("m-persons", String(lastPersons));
  if (currentMode === null || currentSource === null) return;
  const s = stats.summary(currentSource, currentMode);
  set("m-frames", String(s.frames));
  set("m-fps", s.fps === null ? "—" : s.fps.toFixed(1));
  set("m-capture", fmt(s.capture));
  set("m-wall", fmt(s.wall));
  set("m-pre", fmt(s.preprocess));
  set("m-inf", fmt(s.inference));
  set("m-post", fmt(s.postprocess));
  set("m-bytes", fmt(s.poseBytes, 0));
  set("m-dropped", String(s.dropped));
}

function setSourcesEnabled(enabled: boolean): void {
  ui.image.disabled = !enabled;
  ui.video.disabled = !enabled;
  ui.webcam.disabled = !enabled;
  ui.lose.disabled = !enabled;
  ui.export.disabled = !enabled;
}

function draw(source: CanvasImageSource, width: number, height: number, frame: PoseFrameV1 | null): void {
  ui.view.width = width;
  ui.view.height = height;
  viewCtx.drawImage(source, 0, 0, width, height);
  if (frame === null) return;
  const scale = Math.max(1, Math.round(Math.max(width, height) / 640));
  viewCtx.lineWidth = 2 * scale;
  for (const person of frame.persons) {
    const d = personDrawing(person, width, height);
    viewCtx.strokeStyle = "#00e5ff";
    viewCtx.strokeRect(d.box[0], d.box[1], d.box[2] - d.box[0], d.box[3] - d.box[1]);
    viewCtx.strokeStyle = "#ffcc00";
    for (const [x1, y1, x2, y2] of d.segments) {
      viewCtx.beginPath();
      viewCtx.moveTo(x1, y1);
      viewCtx.lineTo(x2, y2);
      viewCtx.stroke();
    }
    viewCtx.fillStyle = "#ff3d71";
    for (const [x, y] of d.points) {
      viewCtx.beginPath();
      viewCtx.arc(x, y, 3 * scale, 0, 2 * Math.PI);
      viewCtx.fill();
    }
  }
}

/** Copia os pixels RGBA do quadro; o buffer é transferido ao worker. */
function capture(source: CanvasImageSource, width: number, height: number): ArrayBuffer {
  grab.width = width;
  grab.height = height;
  grabCtx.drawImage(source, 0, 0, width, height);
  return grabCtx.getImageData(0, 0, width, height).data.buffer;
}

async function processFrame(
  source: CanvasImageSource,
  width: number,
  height: number,
  id: string,
  index: number,
  timestampMs: number,
  live: () => boolean = () => true,
): Promise<void> {
  if (client === null) return;
  const grabbed = performance.now();
  const pixels = capture(source, width, height);
  const sent = performance.now();
  const captureMs = sent - grabbed;
  const result = await client.infer({ pixels, width, height, sourceId: id, frameIndex: index, timestampMs });
  const at = performance.now();
  currentMode = result.mode;
  const bytes = poseBytes(result.frame);
  stats.add(id, {
    mode: result.mode,
    at,
    captureMs,
    wallMs: at - sent,
    ...result.timings,
    poseBytes: bytes,
    persons: result.frame.persons.length,
  });
  frames.add({
    source_id: id,
    frame_index: index,
    mode: result.mode,
    capture_ms: captureMs,
    wall_ms: at - sent,
    timings: result.timings,
    pose_bytes: bytes,
    pose: result.frame,
  });
  // Resultado de uma fonte já trocada: os números ficam com a fonte certa, mas não vão para a tela.
  if (!live()) return;
  currentSource = id;
  draw(source, width, height, result.frame);
  render(result.frame.persons.length);
}

function stopSources(): void {
  gate.close();
  stream?.getTracks().forEach((t) => {
    t.stop();
  });
  stream = null;
  ui.player.pause();
  ui.player.removeAttribute("src");
  ui.player.srcObject = null;
  if (objectUrl !== null) URL.revokeObjectURL(objectUrl);
  objectUrl = null;
  ui.stop.disabled = true;
}

/** Processa o quadro mais recente; quadros que chegam com o motor ocupado contam como descartados. */
function runVideo(id: string): void {
  const token = gate.open();
  const live = (): boolean => gate.isOpen(token);
  ui.stop.disabled = false;
  let index = 0;
  const video = ui.player;
  const onFrame = (_now: number, meta: VideoFrameCallbackMetadata): void => {
    if (!live()) return;
    if (busy) {
      if (currentMode !== null) stats.drop(id, currentMode);
    } else {
      busy = true;
      processFrame(video, video.videoWidth, video.videoHeight, id, index++, Math.max(0, meta.mediaTime * 1000), live)
        .catch((err: unknown) => {
          logLine(`erro no quadro: ${err instanceof Error ? err.message : String(err)}`, true);
        })
        .finally(() => {
          busy = false;
        });
    }
    video.requestVideoFrameCallback(onFrame);
  };
  video.requestVideoFrameCallback(onFrame);
}

ui.start.addEventListener("click", () => {
  void (async () => {
    const file = ui.model.files?.[0];
    if (file === undefined) {
      ui.modelStatus.textContent = "Escolha o arquivo .onnx.";
      return;
    }
    stopSources();
    setSourcesEnabled(false);
    if (client !== null) await client.close();
    client = null;
    currentMode = null;
    fallbackReason = null;
    gpu = null;
    lastGpu = null;
    currentSource = null;
    stats.reset();
    frames.clear();
    ui.modelStatus.textContent = "Conferindo o SHA-256…";
    const buffer = await file.arrayBuffer();
    modelSha = await sha256Hex(buffer);
    const check = checkModel(modelSha, manifest);
    modelVerified = check.ok;
    ui.modelStatus.textContent = check.message;
    ui.modelStatus.className = check.ok ? "note ok" : "note err";
    if (!check.ok) return;

    const runtime: { -readonly [K in keyof OrtRuntimeOptions]: OrtRuntimeOptions[K] } = {};
    const threads = Number(ui.threads.value);
    if (threads > 0) runtime.numThreads = threads;
    logLevel = ui.verbose.checked ? "verbose" : "padrão";
    if (ui.verbose.checked) runtime.logLevel = "verbose";
    const pref = ui.gpuPreference.value;
    gpuPreference = pref === "low-power" || pref === "default" ? pref : "high-performance";
    runtime.gpuPreference = gpuPreference;
    const worker = new Worker(new URL("../src/worker.ts", import.meta.url), { type: "module" });
    client = new PoseWorkerClient(worker as unknown as WorkerLike, onEvent);
    try {
      const ready = await client.start({
        model: buffer,
        identity: { name: manifest.name, weightsSha256: modelSha, params: { source_sha256: manifest.sha256 } },
        prefer: ui.prefer.value === "cpu" ? "cpu" : "webgpu",
        runtime,
      });
      currentMode = ready.mode;
      fallbackReason = ready.fallbackReason;
      gpu = ready.gpu;
      lastGpu = ready.gpu;
      logLine(`modelo aberto: ${ready.mode}${ready.fallbackReason === null ? "" : ` (${ready.fallbackReason})`}`);
      if (ready.mode === "webgpu") logLine(`GPU usada: ${gpuLabel(ready.gpu)}`);
      setSourcesEnabled(true);
    } catch (err) {
      logLine(`falha ao abrir o modelo: ${err instanceof Error ? err.message : String(err)}`, true);
    }
    render();
  })();
});

ui.image.addEventListener("change", () => {
  const file = ui.image.files?.[0];
  if (file === undefined) return;
  stopSources();
  void (async () => {
    const bitmap = await createImageBitmap(file);
    counters.imagem++;
    try {
      await processFrame(bitmap, bitmap.width, bitmap.height, sourceId("imagem", counters.imagem), 0, 0);
    } catch (err) {
      logLine(`erro na imagem: ${err instanceof Error ? err.message : String(err)}`, true);
    } finally {
      bitmap.close();
    }
  })();
});

ui.video.addEventListener("change", () => {
  const file = ui.video.files?.[0];
  if (file === undefined) return;
  stopSources();
  counters.video++;
  objectUrl = URL.createObjectURL(file);
  ui.player.src = objectUrl;
  ui.player.onended = () => {
    stopSources();
    logLine("vídeo terminou");
  };
  void ui.player.play().then(() => {
    runVideo(sourceId("video", counters.video));
  });
});

ui.webcam.addEventListener("click", () => {
  stopSources();
  void (async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
    } catch (err) {
      logLine(`webcam indisponível: ${err instanceof Error ? err.message : String(err)}`, true);
      return;
    }
    counters.webcam++;
    ui.player.srcObject = stream;
    await ui.player.play();
    const settings = stream.getVideoTracks().at(0)?.getSettings();
    logLine(
      `webcam ligada: ${String(settings?.width)}x${String(settings?.height)} a ${String(settings?.frameRate)} fps`,
    );
    runVideo(sourceId("webcam", counters.webcam));
  })();
});

ui.stop.addEventListener("click", () => {
  stopSources();
  logLine("fonte parada");
});

ui.lose.addEventListener("click", () => {
  if (client === null) return;
  void client.simulateDeviceLoss().then(
    (msg) => {
      logLine(`diagnóstico: ${msg}`);
    },
    (err: unknown) => {
      logLine(`diagnóstico recusado: ${err instanceof Error ? err.message : String(err)}`, true);
    },
  );
});

ui.export.addEventListener("click", () => {
  {
    const report = buildReport({
      environment: {
        userAgent: navigator.userAgent,
        crossOriginIsolated: globalThis.crossOriginIsolated,
        hardwareConcurrency: navigator.hardwareConcurrency,
      },
      model: { name: manifest.name, sha256: modelSha, verified: modelVerified },
      engine: {
        mode: currentMode,
        fallback_reason: fallbackReason,
        log_level: logLevel,
        gpu_preference: gpuPreference,
        gpu,
        last_gpu: lastGpu,
      },
      events,
      summary: stats.summaries(),
      frames: frames.frames,
      frames_omitted: frames.framesOmitted,
    });
    const blob = new Blob([JSON.stringify(report, null, 1)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `senpai-poc-${report.generated_at.replace(/[:.]/g, "-")}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    logLine(`JSON exportado: ${String(report.frames.length)} quadros`);
  }
});

render();
logLine(`página pronta; isolamento entre origens: ${String(globalThis.crossOriginIsolated)}`);
