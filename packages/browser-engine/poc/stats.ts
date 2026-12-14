import type { Mode } from "../src/engine";

/** Percentil pelo método do posto mais próximo; `null` sem amostras. */
export function percentile(values: readonly number[], p: number): number | null {
  if (values.length === 0) return null;
  if (p < 0 || p > 100) throw new RangeError(`percentil fora de [0, 100]: ${String(p)}`);
  const sorted = [...values].sort((a, b) => a - b);
  const rank = Math.max(1, Math.ceil((p / 100) * sorted.length));
  return sorted[rank - 1];
}

export interface Sample {
  readonly mode: Mode;
  /** Instante em que o resultado chegou (performance.now), em ms. */
  readonly at: number;
  /** Cópia dos pixels do quadro na thread principal (drawImage + getImageData), antes do envio, em ms. */
  readonly captureMs: number;
  /** Do envio do quadro ao resultado, em ms: inclui a cópia para o worker e a fila. */
  readonly wallMs: number;
  readonly preprocessMs: number;
  readonly inferenceMs: number;
  readonly postprocessMs: number;
  /** Tamanho do `pose.v1` em JSON (UTF-8), em bytes. */
  readonly poseBytes: number;
  readonly persons: number;
}

export interface Latency {
  readonly p50: number | null;
  readonly p95: number | null;
}

export interface Summary {
  readonly frames: number;
  readonly fps: number | null;
  readonly capture: Latency;
  readonly wall: Latency;
  readonly preprocess: Latency;
  readonly inference: Latency;
  readonly postprocess: Latency;
  readonly poseBytes: Latency;
  readonly dropped: number;
}

export function latency(values: readonly number[]): Latency {
  return { p50: percentile(values, 50), p95: percentile(values, 95) };
}

/** Janela das últimas amostras de uma fonte num modo, para o painel da página. */
export class RollingStats {
  private samples: Sample[] = [];
  private droppedCount = 0;

  constructor(private readonly windowSize = 300) {
    if (!Number.isInteger(windowSize) || windowSize < 2) throw new RangeError("janela deve ter 2 amostras ou mais");
  }

  add(sample: Sample): void {
    this.samples.push(sample);
    if (this.samples.length > this.windowSize) this.samples.shift();
  }

  /** Quadro da fonte que chegou enquanto o anterior ainda era processado. */
  drop(): void {
    this.droppedCount++;
  }

  reset(): void {
    this.samples = [];
    this.droppedCount = 0;
  }

  summary(): Summary {
    const s = this.samples;
    const span = s.length >= 2 ? s[s.length - 1].at - s[0].at : 0;
    return {
      frames: s.length,
      fps: span > 0 ? ((s.length - 1) * 1000) / span : null,
      capture: latency(s.map((x) => x.captureMs)),
      wall: latency(s.map((x) => x.wallMs)),
      preprocess: latency(s.map((x) => x.preprocessMs)),
      inference: latency(s.map((x) => x.inferenceMs)),
      postprocess: latency(s.map((x) => x.postprocessMs)),
      poseBytes: latency(s.map((x) => x.poseBytes)),
      dropped: this.droppedCount,
    };
  }
}

export interface SourceSummary extends Summary {
  readonly source_id: string;
  readonly mode: Mode;
}

/**
 * Estatísticas separadas por fonte e por modo: o FPS de uma janela que mistura imagem, vídeo e webcam
 * contaria as pausas entre elas.
 */
export class StatsBook {
  private readonly bySource = new Map<string, Map<Mode, RollingStats>>();

  constructor(private readonly windowSize = 300) {}

  private stats(sourceId: string, mode: Mode): RollingStats {
    let modes = this.bySource.get(sourceId);
    if (modes === undefined) {
      modes = new Map();
      this.bySource.set(sourceId, modes);
    }
    let s = modes.get(mode);
    if (s === undefined) {
      s = new RollingStats(this.windowSize);
      modes.set(mode, s);
    }
    return s;
  }

  add(sourceId: string, sample: Sample): void {
    this.stats(sourceId, sample.mode).add(sample);
  }

  drop(sourceId: string, mode: Mode): void {
    this.stats(sourceId, mode).drop();
  }

  /** Só lê: uma fonte ou modo sem amostras não ganha linha no relatório. */
  summary(sourceId: string, mode: Mode): Summary {
    const s = this.bySource.get(sourceId)?.get(mode);
    return (s ?? new RollingStats(this.windowSize)).summary();
  }

  /** Uma linha por fonte e modo, na ordem em que apareceram. */
  summaries(): SourceSummary[] {
    const out: SourceSummary[] = [];
    for (const [source_id, modes] of this.bySource) {
      for (const [mode, s] of modes) out.push({ source_id, mode, ...s.summary() });
    }
    return out;
  }

  reset(): void {
    this.bySource.clear();
  }
}
