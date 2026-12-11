import type { EngineEvent, GpuInfo, GpuPreference, InferResult, Mode } from "../src/engine";
import type { PoseFrameV1 } from "../src/poseFrame";
import type { SourceSummary } from "./stats";

const encoder = new TextEncoder();

/** Tamanho do `pose.v1` em JSON (UTF-8): o custo de enviar os pontos de um quadro ao backend. */
export function poseBytes(frame: PoseFrameV1): number {
  return encoder.encode(JSON.stringify(frame)).length;
}

export interface Environment {
  readonly userAgent: string;
  readonly crossOriginIsolated: boolean;
  readonly hardwareConcurrency: number;
}

export interface FrameRecord {
  readonly source_id: string;
  readonly frame_index: number;
  readonly mode: Mode;
  /** Cópia dos pixels na thread principal, antes do envio ao worker. */
  readonly capture_ms: number;
  readonly wall_ms: number;
  readonly timings: InferResult["timings"];
  readonly pose_bytes: number;
  readonly pose: PoseFrameV1;
}

export interface Report {
  readonly schema: "senpai.poc-report.v1";
  readonly generated_at: string;
  readonly environment: Environment;
  readonly model: { readonly name: string; readonly sha256: string; readonly verified: boolean };
  readonly engine: {
    readonly mode: Mode | null;
    readonly fallback_reason: string | null;
    readonly log_level: string;
    readonly gpu_preference: GpuPreference;
    /** A GPU que o ONNX Runtime usou, lida do próprio dispositivo; `null` na CPU. */
    readonly gpu: GpuInfo | null;
    /** A última GPU usada na sessão; continua preenchida depois de uma troca para a CPU. */
    readonly last_gpu: GpuInfo | null;
  };
  readonly events: readonly { readonly at_ms: number; readonly event: EngineEvent }[];
  readonly summary: readonly SourceSummary[];
  readonly frames: readonly FrameRecord[];
  readonly frames_omitted: number;
}

/** Guarda os últimos quadros para o JSON exportado, sem imagens. */
export class FrameLog {
  private records: FrameRecord[] = [];
  private omitted = 0;

  constructor(private readonly limit = 2000) {
    if (!Number.isInteger(limit) || limit < 1) throw new RangeError("limite deve ser 1 ou mais");
  }

  add(record: FrameRecord): void {
    this.records.push(record);
    if (this.records.length > this.limit) {
      this.records.shift();
      this.omitted++;
    }
  }

  get frames(): readonly FrameRecord[] {
    return this.records;
  }

  get framesOmitted(): number {
    return this.omitted;
  }

  clear(): void {
    this.records = [];
    this.omitted = 0;
  }
}

/** Identificador genérico da fonte: o nome do arquivo pode ter dados pessoais e não entra no relatório. */
export function sourceId(kind: "imagem" | "video" | "webcam", counter: number): string {
  return `${kind}-${String(counter)}`;
}

export function buildReport(parts: Omit<Report, "schema" | "generated_at">, now: Date = new Date()): Report {
  return { schema: "senpai.poc-report.v1", generated_at: now.toISOString(), ...parts };
}
