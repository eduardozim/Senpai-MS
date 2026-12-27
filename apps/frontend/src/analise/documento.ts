/**
 * Leitura dos documentos da análise (F07-06b, #150; decisões EE8 e EE9): os tipos seguem os esquemas
 * `match-analysis.v1`, `strike-evaluation.v2`, `training-analysis.v1` e `fused-match-analysis.v1` (packages/schemas;
 * a fundida desde a F08-05b, #221). A API valida o documento antes de guardar; aqui só se confere a versão do esquema,
 * para a tela não ler um documento de outro formato.
 */

export const PILARES_GOLPE = ["target_impact", "fumikomi_sync", "posture", "zanshin", "hasuji", "seme"] as const;
export type PilarGolpe = (typeof PILARES_GOLPE)[number];

export const PILARES_TREINO = ["movimentacao", "precisao", "constancia"] as const;
export type PilarTreino = (typeof PILARES_TREINO)[number];

export type Lado = "AKA" | "SHIRO";
export type Veredito = "VALIDO" | "INVALIDO" | "INCONCLUSIVO";

export interface Instante {
  frame: number;
  timestamp_ms: number;
}

export interface Intervalo {
  start: number;
  impact: number;
  end: number;
}

export interface Golpe {
  evaluation: {
    evaluation_id: string;
    strike_type: "MEN" | "KOTE" | "DO" | "TSUKI";
    attacker_id: string;
    frames: Intervalo;
    timestamps_ms: Intervalo;
    pillars: Record<PilarGolpe, number | null>;
    unmeasured: Partial<Record<PilarGolpe, string>>;
    approximated: PilarGolpe[];
    decision: {
      status: Veredito;
      total_score: number | null;
      min_total: number;
      probability: number | null;
      failed: string[];
      is_ku_totsu: boolean;
      notes: string[];
    };
  };
  context: {
    simultaneous: boolean;
    seme: { status: string | null; score: number | null; reason: string | null };
    counterattack: { is_counterattack: boolean | null; waza_type: string | null; reason: string | null };
    camera: { angle_deg: number | null; category: "FRONTAL" | "OBLIQUO" | "LATERAL" | null; reason: string | null };
    fumikomi_offset_ms: number | null;
  };
}

export interface GolpeIndeterminado {
  attacker_id: Lado;
  frames: Intervalo;
  timestamps_ms: Intervalo;
  reason: string;
  simultaneous: boolean;
}

export interface ContagemRastreio {
  observed: number;
  persisted: number;
  interpolated: number;
  absent: number;
}

/** Trecho do meio da luta sem nenhum quadro recebido da câmera, no tempo do vídeo dela (#252; RC2). */
export interface Interrupcao {
  start_ms: number;
  end_ms: number;
}

/** Até quanto depois da volta da imagem um golpe leva a ressalva: o começo do movimento pode ter ficado de fora. */
const LOGO_APOS_MS = 500;

export function logoAposInterrupcao(interrupcoes: Interrupcao[] | undefined, impactoMs: number): boolean {
  return (interrupcoes ?? []).some((i) => impactoMs > i.start_ms && impactoMs <= i.end_ms + LOGO_APOS_MS);
}

export interface DocumentoLuta {
  schema_version: "match-analysis.v1";
  video: { sha256: string | null; width: number; height: number };
  read: { first_timestamp_ms: number | null; last_timestamp_ms: number | null };
  fps: number;
  profile: { key: string; version: number };
  flags: string[];
  /** Só existe quando houve interrupção. */
  interruptions?: Interrupcao[];
  tracking: { frames: number; aka: ContagemRastreio; shiro: ContagemRastreio };
  bounds: { status: "DELIMITADA" | "PARCIAL" | "NAO_DETECTADO" };
  strikes: Golpe[];
  undetermined: GolpeIndeterminado[];
  counts: Record<Veredito | "INDETERMINADO", number>;
}

export interface Pilar {
  score: number | null;
  reason: string | null;
}

export interface Repeticao {
  frame: number;
  timestamp_ms: number;
  strike_type: "MEN" | "KOTE" | "DO" | "TSUKI" | null;
}

export interface Achado {
  metric: string;
  label: string;
  pillar: PilarTreino;
  value: number;
  reference: number;
  severity: "leve" | "moderada" | "prioritaria";
  what: string;
  where: string;
  moments: { at: Instante; value: number | null; detail: string }[];
  why: string;
}

export interface Diagnostico {
  findings: Achado[];
  strengths: { metric: string; label: string; text: string }[];
  unmeasured: { metric: string; label: string; reason: string }[];
  exercises: { id: string; kind: string; reason: string; dose: string; target: string }[];
  exercises_reason: string | null;
  goals: { metric: string; label: string; current: number; target: number; text: string }[];
  repetitions_analyzed: number;
}

export interface Kenshi {
  kenshi_id: string;
  presence_s: number;
  cadence_cpm: number;
  overall: number | null;
  pillars: Record<PilarTreino, Pilar>;
  repetitions: Repeticao[];
  diagnosis?: Diagnostico | null;
}

export interface DocumentoTreino {
  schema_version: "training-analysis.v1";
  video: { sha256: string | null; width: number; height: number };
  read: { first_timestamp_ms: number | null; last_timestamp_ms: number | null };
  fps: number;
  flags: string[];
  /** Só existe quando houve interrupção (#272; TR3). */
  interruptions?: Interrupcao[];
  kenshis: Kenshi[];
}

export type Documento = DocumentoLuta | DocumentoTreino;

/** O documento, se a versão do esquema for uma das conhecidas; `null` nos outros casos. */
export function lerDocumento(documento: Record<string, unknown>): Documento | null {
  const versao = documento.schema_version;
  if (versao === "match-analysis.v1" || versao === "training-analysis.v1") {
    return documento as unknown as Documento;
  }
  return null;
}

export interface Marcador {
  /** Instante no vídeo, em milissegundos. */
  tempoMs: number;
  tipo: "golpe" | "indeterminado" | "repeticao";
  lado: Lado | null;
  /** Índice do golpe (ou da repetição) na lista do documento. */
  indice: number;
}

/** Marcadores da linha do tempo: golpes (no impacto) e indeterminados na luta; repetições no treino. */
export function marcadores(documento: Documento): Marcador[] {
  const saida: Marcador[] = [];
  if (documento.schema_version === "match-analysis.v1") {
    documento.strikes.forEach((golpe, indice) => {
      const lado = golpe.evaluation.attacker_id;
      saida.push({
        tempoMs: golpe.evaluation.timestamps_ms.impact,
        tipo: "golpe",
        lado: lado === "AKA" || lado === "SHIRO" ? lado : null,
        indice,
      });
    });
    documento.undetermined.forEach((golpe, indice) => {
      saida.push({ tempoMs: golpe.timestamps_ms.impact, tipo: "indeterminado", lado: golpe.attacker_id, indice });
    });
  } else {
    documento.kenshis.forEach((kenshi) => {
      kenshi.repetitions.forEach((repeticao, indice) => {
        saida.push({ tempoMs: repeticao.timestamp_ms, tipo: "repeticao", lado: null, indice });
      });
    });
  }
  return saida.sort((a, b) => a.tempoMs - b.tempoMs);
}

/** Golpes por lado e veredito (decisão V10: contagem, não placar). Os indeterminados ficam numa coluna à parte. */
export function contagemPorLado(documento: DocumentoLuta): Record<Lado, Record<Veredito | "INDETERMINADO", number>> {
  const vazio = () => ({ VALIDO: 0, INVALIDO: 0, INCONCLUSIVO: 0, INDETERMINADO: 0 });
  const saida: Record<Lado, Record<Veredito | "INDETERMINADO", number>> = { AKA: vazio(), SHIRO: vazio() };
  for (const golpe of documento.strikes) {
    const lado = golpe.evaluation.attacker_id;
    if (lado === "AKA" || lado === "SHIRO") {
      saida[lado][golpe.evaluation.decision.status] += 1;
    }
  }
  for (const golpe of documento.undetermined) {
    saida[golpe.attacker_id].INDETERMINADO += 1;
  }
  return saida;
}

/** Os 4 pilares medidos em cada câmera da análise fundida (o legado multicâmera não mede hasuji nem seme). */
export const PILARES_FUNDIDA = ["target_impact", "fumikomi_sync", "posture", "zanshin"] as const;
export type PilarFundida = (typeof PILARES_FUNDIDA)[number];
export type Tecnica = "MEN" | "KOTE" | "DO" | "TSUKI";

export interface CameraFundida {
  camera_id: string;
  label: string;
  analysis_id: string | null;
  video_sha256: string | null;
  fps: number;
  offset_ms: number;
  frames: number;
  sides_swapped: boolean;
  /** No tempo do vídeo desta câmera (sem o `offset_ms`); só existe quando houve interrupção. */
  interruptions?: Interrupcao[];
}

export interface CandidatoFundido {
  camera_id: string;
  attacker_id: Lado;
  strike_type: Tecnica | null;
  frame: number;
  time_ms: number;
  within_bounds: boolean;
}

export interface AvaliacaoFundida {
  status: Veredito;
  failed: string[];
  total_score: number | null;
  unmeasured: string[];
  strike_type: string | null;
}

export interface VereditoDaCamera {
  camera_id: string;
  status: Veredito;
  reason: string | null;
  window: [number, number] | null;
  observed_frames: number;
  impact_frame: number | null;
  impact_ms: number | null;
  peak_velocity: number;
  velocity_threshold: number;
  technique: Tecnica | null;
  technique_reason: string | null;
  technique_matches: boolean | null;
  pillars: Record<PilarFundida, { value: number | null; reason: string | null; approximation: boolean } | null>;
  evaluation: AvaliacaoFundida | null;
  pillars_valid: boolean;
}

export interface GolpeFundido {
  status: Veredito;
  reason: string | null;
  /** Instante do impacto no tempo comum da grade (o vídeo vai a `impact_ms − deslocamento`). */
  impact_ms: number;
  attacker_id: Lado;
  reference_technique: Tecnica | null;
  technique: Tecnica | null;
  technique_reason: string | null;
  trigger: CandidatoFundido;
  absorbed: CandidatoFundido[];
  num_cameras: number;
  required_quorum: number;
  valid_cameras: number;
  inconclusive_cameras: number;
  pillars: Record<PilarFundida, number | null>;
  fumikomi_offset_ms: number | null;
  joint_evaluation: AvaliacaoFundida | null;
  joint_score: number | null;
  pillars_valid: boolean;
  cameras: VereditoDaCamera[];
}

/** Análise fundida dos ângulos da luta (`fused-match-analysis.v1`; F08-05a, #219). */
export interface DocumentoFundido {
  schema_version: "fused-match-analysis.v1";
  profile: { key: string; version: number; approved_at: string };
  rules_version: string;
  flags: string[];
  fusion: { profile_name: string; window_ms: number; cooldown_ms: number; velocity_threshold: number };
  cameras: CameraFundida[];
  strikes: GolpeFundido[];
  counts: Record<Veredito, number>;
}

/** O documento da análise fundida, se a versão for a conhecida; `null` nos outros casos. */
export function lerFundido(documento: Record<string, unknown>): DocumentoFundido | null {
  return documento.schema_version === "fused-match-analysis.v1" ? (documento as unknown as DocumentoFundido) : null;
}

/** Golpes fundidos por lado e veredito (V10: contagem, não placar). */
export function contagemFundidaPorLado(documento: DocumentoFundido): Record<Lado, Record<Veredito, number>> {
  const vazio = () => ({ VALIDO: 0, INVALIDO: 0, INCONCLUSIVO: 0 });
  const saida: Record<Lado, Record<Veredito, number>> = { AKA: vazio(), SHIRO: vazio() };
  for (const golpe of documento.strikes) {
    saida[golpe.attacker_id][golpe.status] += 1;
  }
  return saida;
}
