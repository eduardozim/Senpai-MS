import type { InferResult, PoseFrameV1, WorkerLike, WorkerRequest, WorkerResponse } from "@senpai/browser-engine";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  contagemFundidaPorLado,
  contagemPorLado,
  lerDocumento,
  lerFundido,
  marcadores,
  type Documento,
  type DocumentoFundido,
  type DocumentoLuta,
} from "../src/analise/documento";
import { nomeArquivo, paraJson, paraMarkdown } from "../src/analise/exportar";
import {
  baixarKeypoints,
  CONFIANCA_BAIXA,
  indiceMaisProximo,
  lerNdjson,
  ligacoesVisiveis,
  pontosVisiveis,
  temBaixaConfianca,
} from "../src/analise/keypoints";
import { criarCliente, ErroApi, SEM_CONEXAO } from "../src/api/cliente";
import type { Analise, Tarefa } from "../src/analise/envio";
import { medirVideo } from "../src/analise/medir-video";
import { Cancelado, type FonteDeQuadros } from "../src/analise/processar";
import type { SocketLike } from "../src/analise/tarefa";
import { iniciarI18nSistema } from "../src/i18n";
import { fundidaDesatualizada, fundidaVigente } from "../src/paginas/analise/fusao";
import { inicioDoDia, lerFiltros } from "../src/paginas/analise/lista";
import { formatadorDecimal } from "../src/numeros";
import { escalaDoCanvas } from "../src/paginas/analise/player";
import type { Config, ModeloConfig } from "../src/config";
import { hex } from "../src/motor/modelo";
import { apiFalsa, CONFIG_DEV, montarSistema, PERFIL, problema, type Chamada } from "./apoio";

/** Fonte de quadros falsa para medir o outro ângulo (o jsdom não decodifica vídeo). */
const roteiro = vi.hoisted(() => ({ tempos: [0, 40, 80, 120] as number[], falhaNoQuadro: false }));
vi.mock("../src/analise/fonte-video", async (original) => ({
  ...(await original<typeof import("../src/analise/fonte-video")>()),
  fonteDoVideo: () => Promise.resolve(fonteFixa(roteiro.tempos)),
}));

/** Worker falso para a análise de um ângulo (F08-04b): abre na CPU e responde a cada quadro com uma pessoa. */
class WorkerFalso implements WorkerLike {
  onmessage: ((ev: { data: WorkerResponse }) => void) | null = null;
  postMessage(msg: WorkerRequest): void {
    if (msg.type === "init") {
      queueMicrotask(() =>
        this.onmessage?.({ data: { type: "ready", mode: "cpu", fallbackReason: "sem WebGPU", gpu: null } }),
      );
    } else if (msg.type === "infer") {
      const resultado: InferResult = {
        frame: quadro(msg.frameIndex, msg.timestampMs),
        mode: "cpu",
        timings: { preprocessMs: 0, inferenceMs: 0, postprocessMs: 0 },
      };
      const resposta: WorkerResponse = roteiro.falhaNoQuadro
        ? { type: "error", id: msg.id, message: "motor caiu" }
        : { type: "result", id: msg.id, result: resultado };
      queueMicrotask(() => this.onmessage?.({ data: resposta }));
    } else if (msg.type === "dispose") {
      queueMicrotask(() => this.onmessage?.({ data: { type: "disposed" } }));
    }
  }
  terminate(): void {
    // nada a liberar
  }
}
vi.mock("../src/motor/worker", () => ({ criarWorker: () => new WorkerFalso() }));

function fonteFixa(tempos: number[], duracaoMs: number | null = 1000) {
  const fila = [...tempos];
  const fonte: FonteDeQuadros & { encerrada: boolean } = {
    largura: 1280,
    altura: 720,
    duracaoMs,
    encerrada: false,
    proximo: () => {
      const tempo = fila.shift();
      return Promise.resolve(tempo === undefined ? null : { tempoMs: tempo, pixels: new ArrayBuffer(0) });
    },
    encerrar: () => {
      fonte.encerrada = true;
    },
  };
  return fonte;
}

class SocketFalso implements SocketLike {
  static criados: SocketFalso[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((evento: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(readonly url = "") {
    SocketFalso.criados.push(this);
  }
  send(): void {
    // a assinatura não importa aqui
  }
  close(): void {
    this.onclose?.();
  }
  receber(dados: unknown): void {
    this.onmessage?.({ data: JSON.stringify(dados) });
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Dados de apoio
// ---------------------------------------------------------------------------------------------------------------

const A = "10000000-0000-0000-0000-00000000000a";
const SESSAO = "30000000-0000-0000-0000-000000000001";
const POSE = "40000000-0000-0000-0000-000000000001";
const ANALISE = "60000000-0000-0000-0000-000000000001";
const ORIGINAL = "60000000-0000-0000-0000-000000000002";
const VIDEO = "70000000-0000-0000-0000-000000000001";
const SHA = "a".repeat(64);
const NOMES = [
  "NOSE",
  "LEFT_EYE",
  "RIGHT_EYE",
  "LEFT_EAR",
  "RIGHT_EAR",
  "LEFT_SHOULDER",
  "RIGHT_SHOULDER",
  "LEFT_ELBOW",
  "RIGHT_ELBOW",
  "LEFT_WRIST",
  "RIGHT_WRIST",
  "LEFT_HIP",
  "RIGHT_HIP",
  "LEFT_KNEE",
  "RIGHT_KNEE",
  "LEFT_ANKLE",
  "RIGHT_ANKLE",
] as const;

/** Quadro com uma pessoa de 17 pontos; `conf` muda a confiança de todos. */
function quadro(indice: number, tempoMs: number, conf = 0.9): PoseFrameV1 {
  return {
    schema_version: "pose.v1",
    source_id: "video-teste",
    frame_index: indice,
    timestamp_ms: tempoMs,
    image: { width: 640, height: 360 },
    model: { name: "yolo26n-pose", weights_sha256: SHA, runtime: "cpu", precision: "fp32", params: {} },
    persons: [
      {
        person_index: 0,
        score: 0.9,
        bbox: [0.1, 0.1, 0.5, 0.9],
        keypoints: NOMES.map((name, i) => ({ name, x: 0.2 + i * 0.01, y: 0.2 + i * 0.03, conf })),
      },
    ],
  };
}

const QUADROS = [0, 500, 1000, 1500, 2000].map((tempo, i) => quadro(i, tempo));
const NDJSON = `${QUADROS.map((q) => JSON.stringify(q)).join("\n")}\n`;

const pilares = (valores: Partial<Record<string, number | null>> = {}) => ({
  target_impact: 0.8,
  fumikomi_sync: null,
  posture: 0.9,
  zanshin: 0.7,
  hasuji: null,
  seme: 0.75,
  ...valores,
});

function golpe(lado: string, status: string, impacto: number, extra: Record<string, unknown> = {}) {
  return {
    evaluation: {
      schema_version: "strike-evaluation.v2",
      evaluation_id: `video-teste:${lado}:${String(impacto)}`,
      source_id: "video-teste",
      strike_type: "MEN",
      attacker_id: lado,
      frames: { start: 1, impact: 2, end: 3 },
      timestamps_ms: { start: impacto - 100, impact: impacto, end: impacto + 100 },
      fps: 30,
      pillars: pilares(),
      unmeasured: { fumikomi_sync: "pes_parados", hasuji: "motivo_novo" },
      approximated: ["zanshin"],
      decision: {
        status,
        is_valid: status === "VALIDO",
        total_score: 0.81,
        min_total: 0.7,
        probability: 0.6,
        failed: status === "INVALIDO" ? ["SEM_ZANSHIN", "FALHA_NOVA"] : [],
        is_ku_totsu: false,
        contact_valid: true,
        notes: [],
      },
      provenance: { rules_version: "1", profile: "padrao", profile_version: 1, pose_model_sha256: SHA },
      ...extra,
    },
    context: {
      simultaneous: status === "INVALIDO",
      peak_wrist_displacement: 0.1,
      maai_2d: 0.4,
      ku_totsu_limit_2d: 0.52,
      kensen_source: "projetado",
      seme: { status: "SEME_FORTE", score: 0.9, reason: null, displacement: 0.1 },
      counterattack: {
        is_counterattack: status === "INVALIDO",
        waza_type: status === "INVALIDO" ? "DEBANA_WAZA" : null,
        reason: null,
      },
      action: { rule: "r", max_wrist_velocity: 1, suppress: false },
      camera:
        status === "VALIDO"
          ? { angle_deg: 30.4, category: "OBLIQUO", method: "par", reason: null, feedback: [] }
          : { angle_deg: null, category: null, method: null, reason: "sem_par", feedback: [] },
      fumikomi_offset_ms: status === "VALIDO" ? -33 : null,
    },
  };
}

const contagemRastreio = (observed: number) => ({ observed, persisted: 1, interpolated: 2, absent: 3 });

function documentoLuta(extra: Record<string, unknown> = {}) {
  return {
    schema_version: "match-analysis.v1",
    source_id: "video-teste",
    video: { sha256: null, width: 640, height: 360 },
    read: { first_timestamp_ms: 0, last_timestamp_ms: 2000 },
    fps: 30,
    pose_model: { name: "yolo26n-pose", weights_sha256: SHA },
    profile: { key: "padrao", version: 1, approved_at: "2026-12-01" },
    rules_version: "1",
    flags: ["sem_imagem"],
    tracking: { frames: 5, aka: contagemRastreio(4), shiro: contagemRastreio(5) },
    bounds: { status: "NAO_DETECTADO" },
    strikes: [golpe("AKA", "VALIDO", 1000), golpe("SHIRO", "INVALIDO", 1500)],
    undetermined: [
      {
        attacker_id: "SHIRO",
        frames: { start: 0, impact: 1, end: 2 },
        timestamps_ms: { start: 400, impact: 500, end: 600 },
        reason: "tipo_indeterminado",
        simultaneous: false,
      },
    ],
    counts: { VALIDO: 1, INVALIDO: 1, INCONCLUSIVO: 0, INDETERMINADO: 1 },
    ...extra,
  };
}

const pilarTreino = (score: number | null, reason: string | null = null) => ({ score, reason, submetrics: {} });

function documentoTreino(kenshis?: unknown[]) {
  return {
    schema_version: "training-analysis.v1",
    source_id: "video-teste",
    video: { sha256: null, width: 640, height: 360 },
    read: { first_timestamp_ms: 0, last_timestamp_ms: 2000 },
    fps: 30,
    flags: [],
    kenshis: kenshis ?? [
      {
        kenshi_id: "k1",
        observed_frames: 5,
        presence_s: 2,
        cadence_cpm: 30,
        interval_std_s: null,
        overall: 72,
        pillars: {
          movimentacao: pilarTreino(80),
          precisao: pilarTreino(64),
          constancia: pilarTreino(null, "submétrica obrigatória sem medida: ritmo"),
        },
        repetitions: [{ frame: 2, timestamp_ms: 1000, strike_type: "MEN" }],
        diagnosis: {
          findings: [
            {
              metric: "verticalidade_coluna",
              label: "Verticalidade da coluna",
              pillar: "movimentacao",
              value: 55,
              reference: 70,
              severity: "prioritaria",
              what: "O tronco inclina no golpe.",
              where: "Nas repetições do meio.",
              moments: [{ at: { frame: 3, timestamp_ms: 1500 }, value: 50, detail: "" }],
              why: "A postura sustenta o ataque.",
              causes: [],
            },
          ],
          strengths: [{ metric: "trajetoria_alvo", label: "Trajetória", value: 90, reference: 70, text: "Boa." }],
          unmeasured: [{ metric: "regularidade_ritmo", label: "Ritmo", reason: "poucas repetições" }],
          exercises: [],
          exercises_reason: "modalidade não informada",
          plan: [],
          goals: [{ metric: "verticalidade_coluna", label: "Coluna", current: 55, target: 70, text: "Chegar a 70." }],
          repetitions_analyzed: 1,
        },
      },
      {
        kenshi_id: "k2",
        observed_frames: 2,
        presence_s: 0.5,
        cadence_cpm: 0,
        interval_std_s: null,
        overall: null,
        pillars: {
          movimentacao: pilarTreino(null),
          precisao: pilarTreino(10),
          constancia: pilarTreino(20),
        },
        repetitions: [],
      },
    ],
  };
}

function analise(documento: Record<string, unknown>, extra: Record<string, unknown> = {}) {
  return {
    status: 200,
    corpo: {
      id: ANALISE,
      sessao_id: SESSAO,
      video_id: null,
      pose_id: POSE,
      esquema: documento.schema_version,
      perfil: { nome: "padrao", versao: 1, aprovado_em: "2026-12-01" },
      modelo_sha256: SHA,
      criada_em: "2026-12-19T10:05:00Z",
      substitui_id: null,
      lados_invertidos: false,
      documento,
      ...extra,
    },
  };
}

const base = (papel = "kendoca") => ({
  "GET /api/v1/me": {
    status: 200,
    corpo: {
      ...PERFIL,
      vinculos: [{ id: "v1", dojo_id: A, dojo_nome: "Dojo Alfa", papel, desde: "2026-12-01T10:00:00Z" }],
    },
  },
  [`GET /api/v1/dojos/${A}`]: {
    status: 200,
    corpo: { id: A, nome: "Dojo Alfa", criado_em: "2026-11-01T10:00:00Z", meus_papeis: [papel] },
  },
  // F07-06c: a tela do resultado também lê a sessão (grade), os eventos (revisões) e os termos (outro ângulo).
  [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: { status: 200, corpo: sessao([]) },
  [`GET /api/v1/dojos/${A}/analises/${ANALISE}/eventos`]: { status: 200, corpo: [] },
  "GET /api/v1/termos": { status: 200, corpo: TERMOS },
});

const TERMOS = [
  { chave: "terceiros", publico: "titular", versao: "1.0", titulo: "Terceiros", texto: "Texto", rascunho: false },
];

function videoSaida(n: number, situacao = "disponivel", deslocamento_ms = 0) {
  return {
    id: `70000000-0000-0000-0000-00000000000${String(n)}`,
    sessao_id: SESSAO,
    situacao,
    tipo_midia: "video/webm",
    tamanho_bytes: 10,
    sha256: SHA,
    largura: 640,
    altura: 360,
    fps: 30,
    consentimento_id: null,
    versao_declaracao_terceiros: "1.0",
    deslocamento_ms,
    gravado_em: null,
    criado_em: `2026-12-19T10:0${String(n)}:00Z`,
    enviado_em: null,
    descartado_em: null,
  };
}

function sessao(videos: unknown[], analises: unknown[] = [], tipo = "luta") {
  return { id: SESSAO, tipo, inicio: null, lado: null, criado_em: "2026-12-19T10:00:00Z", videos, poses: [], analises };
}

const URL_POSE = {
  status: 200,
  corpo: { url: "/api/v1/objetos/pose", metodo: "GET", expira_em: "2026-12-19T10:10:00Z" },
};
const urlVideo = (n: number) => ({
  status: 200,
  corpo: { url: `/api/v1/objetos/video-${String(n)}`, metodo: "GET", expira_em: "2026-12-19T10:10:00Z" },
});
const RESULTADO = `/dojo/${A}/analises/${ANALISE}`;

/** Contexto 2D falso: o jsdom não desenha. Guarda as linhas traçadas, a cor e a espessura e o tracejado de cada traço. */
function contextoFalso() {
  const linhas: number[] = [];
  const tracos: [string, number][] = [];
  const tracejados: number[][] = [];
  let tracejado: number[] = [];
  const contexto = {
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(() => linhas.push(1)),
    stroke: vi.fn(() => {
      tracos.push([contexto.strokeStyle, contexto.lineWidth]);
      tracejados.push(tracejado);
    }),
    setLineDash: vi.fn((padrao: number[]) => {
      tracejado = padrao;
    }),
    arc: vi.fn(),
    fill: vi.fn(),
    strokeStyle: "",
    fillStyle: "",
    lineWidth: 0,
  };
  return { contexto, linhas, tracos, tracejados };
}

let desenho: ReturnType<typeof contextoFalso>;
let respostaPose: () => Response;

beforeEach(() => {
  desenho = contextoFalso();
  respostaPose = () => new Response(NDJSON, { status: 200 });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
    () => desenho.contexto as unknown as CanvasRenderingContext2D,
  );
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(respostaPose())),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

// ---------------------------------------------------------------------------------------------------------------
// Unidades
// ---------------------------------------------------------------------------------------------------------------

describe("documento", () => {
  it("lê só as versões conhecidas", () => {
    expect(lerDocumento({ schema_version: "match-analysis.v2" })).toBeNull();
    expect(lerDocumento({})).toBeNull();
    expect(lerDocumento(documentoTreino())?.schema_version).toBe("training-analysis.v1");
  });

  it("marcadores em ordem de tempo, com o lado na luta e as repetições no treino", () => {
    const luta = lerDocumento(documentoLuta()) as DocumentoLuta;
    expect(marcadores(luta).map((m) => [m.tempoMs, m.tipo, m.lado])).toEqual([
      [500, "indeterminado", "SHIRO"],
      [1000, "golpe", "AKA"],
      [1500, "golpe", "SHIRO"],
    ]);
    const outroLado = lerDocumento(documentoLuta({ strikes: [golpe("X", "VALIDO", 10)] })) as DocumentoLuta;
    expect(marcadores(outroLado)[0]?.lado).toBeNull();
    const treino = lerDocumento(documentoTreino());
    expect(treino === null ? [] : marcadores(treino)).toEqual([
      { tempoMs: 1000, tipo: "repeticao", lado: null, indice: 0 },
    ]);
  });

  it("conta por lado e veredito, com os indeterminados à parte", () => {
    const luta = lerDocumento(
      documentoLuta({ strikes: [...documentoLuta().strikes, golpe("X", "VALIDO", 10)] }),
    ) as DocumentoLuta;
    expect(contagemPorLado(luta)).toEqual({
      AKA: { VALIDO: 1, INVALIDO: 0, INCONCLUSIVO: 0, INDETERMINADO: 0 },
      SHIRO: { VALIDO: 0, INVALIDO: 1, INCONCLUSIVO: 0, INDETERMINADO: 1 },
    });
  });
});

describe("escala do overlay", () => {
  it("pixels do canvas por pixel da tela; sem medida, 1", () => {
    expect(escalaDoCanvas(1920, 800)).toBe(2.4);
    expect(escalaDoCanvas(640, 1280)).toBe(0.5);
    expect(escalaDoCanvas(1920, 0)).toBe(1);
    expect(escalaDoCanvas(0, 800)).toBe(1);
  });
});

describe("keypoints", () => {
  it("lê o NDJSON em ordem de tempo e ignora linhas em branco", () => {
    const texto = `${JSON.stringify(quadro(1, 40))}\n\n${JSON.stringify(quadro(0, 0))}\n`;
    expect(lerNdjson(texto).map((q) => q.timestamp_ms)).toEqual([0, 40]);
  });

  it("acha o quadro mais próximo; no empate, o anterior", () => {
    expect(indiceMaisProximo([], 10)).toBe(-1);
    expect(indiceMaisProximo(QUADROS, -50)).toBe(0);
    expect(indiceMaisProximo(QUADROS, 240)).toBe(0);
    expect(indiceMaisProximo(QUADROS, 250)).toBe(0);
    expect(indiceMaisProximo(QUADROS, 260)).toBe(1);
    expect(indiceMaisProximo(QUADROS, 1000)).toBe(2);
    expect(indiceMaisProximo(QUADROS, 9000)).toBe(4);
  });

  it("tracejado só entre 0,20 e 0,50 (#187); abaixo de 0,20 o ponto nem aparece", () => {
    expect(CONFIANCA_BAIXA).toBe(0.5);
    const baixas = (conf: number) => ligacoesVisiveis(pontosVisiveis(quadro(0, 0, conf))[0] ?? new Map());
    expect(baixas(0.19)).toEqual([]);
    for (const conf of [0.2, 0.4999]) {
      expect(baixas(conf).length).toBe(16);
      expect(baixas(conf).every((ligacao) => ligacao.baixa)).toBe(true);
    }
    expect(baixas(0.5).some((ligacao) => ligacao.baixa)).toBe(false);
    // Basta um dos dois pontos abaixo do limiar.
    const original = quadro(0, 0);
    const cotoveloFraco: PoseFrameV1 = {
      ...original,
      persons: original.persons.map((pessoa) => ({
        ...pessoa,
        keypoints: pessoa.keypoints.map((p) => (p.name === "LEFT_ELBOW" ? { ...p, conf: 0.3 } : p)),
      })),
    };
    expect(ligacoesVisiveis(pontosVisiveis(cotoveloFraco)[0] ?? new Map()).filter((l) => l.baixa)).toHaveLength(2);
    expect(temBaixaConfianca(cotoveloFraco)).toBe(true);
    expect(temBaixaConfianca(original)).toBe(false);
    expect(temBaixaConfianca(undefined)).toBe(false);
  });

  it("deixa de fora o ponto com confiança baixa ou no canto, como o ai-engine", () => {
    const fraco = quadro(0, 0, 0.19);
    expect(pontosVisiveis(fraco)[0]?.size).toBe(0);
    expect(pontosVisiveis(quadro(0, 0, 0.2))[0]?.size).toBe(17);
    const original = quadro(0, 0);
    const canto: PoseFrameV1 = {
      ...original,
      persons: original.persons.map((pessoa) => ({
        ...pessoa,
        keypoints: pessoa.keypoints.map((p) => (p.name === "NOSE" ? { ...p, x: 3 / 640, y: 3 / 360 } : p)),
      })),
    };
    expect(pontosVisiveis(canto)[0]?.has("NOSE")).toBe(false);
  });

  it("baixa pela URL temporária e traduz as falhas", async () => {
    const api = apiFalsa({ [`GET /api/v1/dojos/${A}/poses/${POSE}/url`]: URL_POSE });
    const cliente = criarCliente(api.buscar, "http://localhost");
    const buscar = vi.fn((url: string) => {
      expect(url).toBe("/api/v1/objetos/pose");
      return Promise.resolve(new Response(NDJSON));
    });
    expect(await baixarKeypoints(cliente, A, POSE, buscar)).toHaveLength(5);

    const falha = (resposta: Response | "rede") =>
      baixarKeypoints(cliente, A, POSE, () =>
        resposta === "rede" ? Promise.reject(new TypeError("Failed to fetch")) : Promise.resolve(resposta),
      );
    await expect(falha("rede")).rejects.toEqual(new ErroApi(0, SEM_CONEXAO));
    await expect(falha(new Response(null, { status: 404 }))).rejects.toMatchObject({
      codigo: "keypoints-indisponiveis",
    });
    await expect(falha(new Response("{nao é json"))).rejects.toMatchObject({ codigo: "keypoints-ilegiveis" });

    const negado = apiFalsa({ [`GET /api/v1/dojos/${A}/poses/${POSE}/url`]: problema(403, "sem-permissao") });
    await expect(baixarKeypoints(criarCliente(negado.buscar, "http://localhost"), A, POSE)).rejects.toMatchObject({
      codigo: "sem-permissao",
    });
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Tela do resultado
// ---------------------------------------------------------------------------------------------------------------

const rotasLuta = (documento = documentoLuta(), extra: Record<string, unknown> = {}) => ({
  ...base(),
  [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documento, extra),
  [`GET /api/v1/dojos/${A}/poses/${POSE}/url`]: URL_POSE,
});

const instante = () => screen.getByText(/ s de 2,00 s/).textContent;

describe("tela do resultado", () => {
  it("luta: contagem por lado sem placar, golpes com os pilares, contexto e acompanhamento", async () => {
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    expect(await screen.findByRole("heading", { name: "Resultado da luta" })).toBeInTheDocument();
    expect(screen.getByText(/perfil padrao, versão 1/)).toBeInTheDocument();
    expect(screen.getByText("A análise usou só os pontos da pose, sem a imagem do vídeo.")).toBeInTheDocument();

    const contagem = screen.getByRole("table", { name: "Golpes por lado e veredito" });
    const linhas = within(contagem).getAllByRole("row");
    expect(linhas[1]).toHaveTextContent("Aka1000");
    expect(linhas[2]).toHaveTextContent("Shiro0101");
    expect(screen.getByText(/não uma decisão de arbitragem/)).toBeInTheDocument();

    const golpes = screen.getAllByRole("listitem").filter((li) => /^Golpe \d/.test(li.textContent));
    expect(golpes).toHaveLength(2);
    const [primeiro, segundo] = golpes as [HTMLElement, HTMLElement];
    expect(primeiro).toHaveTextContent("Golpe 1: Men");
    expect(primeiro).toHaveTextContent("Válido");
    expect(primeiro).toHaveTextContent("Impacto no alvo80%");
    expect(primeiro).toHaveTextContent("não medido (os pés não se moveram o bastante)");
    expect(primeiro).toHaveTextContent("não medido (motivo técnico: motivo_novo)");
    expect(primeiro).toHaveTextContent("Zanshin70% · aproximação");
    expect(primeiro).toHaveTextContent("Nota total 0,81 (mínimo para válido: 0,70)");
    expect(primeiro).toHaveTextContent("Câmera oblíqua, cerca de 30°");
    expect(primeiro).toHaveTextContent("O pé chegou -33 ms");
    expect(primeiro).toHaveTextContent("Seme: forte.");
    expect(segundo).toHaveTextContent("Falhas: sem zanshin; FALHA_NOVA");
    expect(segundo).toHaveTextContent("Golpes simultâneos");
    expect(segundo).toHaveTextContent("Contra-ataque (debana-waza).");
    expect(segundo).toHaveTextContent("Ângulo da câmera não medido.");

    expect(screen.getByText("não deu para determinar o tipo do golpe")).toBeInTheDocument();
    expect(screen.getByText("5 quadros na análise. Só os quadros observados entram na avaliação.")).toBeInTheDocument();
    expect(screen.getByText(/não foram encontrados: a análise cobre o vídeo inteiro/)).toBeInTheDocument();
  });

  it("overlay no estilo da ADR 0015, com a espessura medida na tela", async () => {
    // O canvas tem a largura do vídeo e aparece com a metade dela: a escala dobra as espessuras.
    let observado: (() => void) | null = null;
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(medir: () => void) {
          observado = medir;
        }
        observe() {}
        disconnect() {
          observado = null;
        }
      },
    );
    let naTela = 640;
    vi.spyOn(HTMLCanvasElement.prototype, "clientWidth", "get").mockImplementation(function (this: HTMLCanvasElement) {
      return this.width > 0 ? naTela : 0;
    });
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    expect(await screen.findByText(/quadro 1 de 5/)).toBeInTheDocument();
    const canvas = document.querySelector("canvas");
    naTela = (canvas?.width ?? 0) / 2;
    desenho.tracos.length = 0;
    act(() => observado?.());
    await waitFor(() => {
      expect(desenho.tracos).toContainEqual(["rgba(16, 24, 39, 0.6)", 10]);
    });
    expect(desenho.tracos).toContainEqual(["#c8a97e", 5]);
    expect(new Set(desenho.tracos.map(([cor]) => cor))).toEqual(new Set(["rgba(16, 24, 39, 0.6)", "#c8a97e"]));
    // Confiança alta: nenhum trecho tracejado, sem aviso; a legenda fica sempre.
    expect(desenho.tracejados.every((padrao) => padrao.length === 0)).toBe(true);
    expect(screen.queryByText("Baixa confiança em parte do esqueleto")).toBeNull();
    expect(screen.getByText(/Linha tracejada: ponto visto com pouca confiança \(abaixo de 50%\)/)).toBeInTheDocument();
  });

  it("baixa confiança: trecho tracejado medido na tela e aviso só nos quadros afetados (#187)", async () => {
    const usuario = userEvent.setup();
    vi.spyOn(HTMLCanvasElement.prototype, "clientWidth", "get").mockImplementation(function (this: HTMLCanvasElement) {
      return this.width / 2;
    });
    const quadros = [quadro(0, 0, 0.4), quadro(1, 500), quadro(2, 1000), quadro(3, 1500), quadro(4, 2000)];
    respostaPose = () => new Response(`${quadros.map((q) => JSON.stringify(q)).join("\n")}\n`, { status: 200 });
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    expect(await screen.findByText(/quadro 1 de 5/)).toBeInTheDocument();
    const aviso = await screen.findByText("Baixa confiança em parte do esqueleto");
    expect(aviso.closest("[data-estado]")).toHaveAttribute("data-estado", "atencao");
    expect(aviso.closest(".dark")).not.toBeNull();
    // O canvas aparece com a metade da largura: o traço 6 4 dobra no canvas.
    expect(desenho.tracejados).toContainEqual([12, 8]);
    desenho.tracejados.length = 0;
    await usuario.click(screen.getByRole("button", { name: "Quadro seguinte" }));
    expect(instante()).toContain("quadro 2 de 5");
    expect(screen.queryByText("Baixa confiança em parte do esqueleto")).toBeNull();
    expect(desenho.tracejados.every((padrao) => padrao.length === 0)).toBe(true);
  });

  it("sem vídeo enviado: esqueleto sobre fundo neutro, linha do tempo e quadro a quadro", async () => {
    const usuario = userEvent.setup();
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    expect(await screen.findByText(/quadro 1 de 5/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Vídeo enviado" })).toBeDisabled();
    expect(screen.getByRole("radio", { name: "Só o esqueleto" })).toBeChecked();
    expect(screen.getByText(/O vídeo desta análise não foi enviado/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Vídeo analisado")).toBeNull();
    expect(desenho.linhas.length).toBeGreaterThan(0);

    await usuario.click(screen.getByRole("button", { name: "Ir para 1,00 s no vídeo" }));
    expect(instante()).toContain("1,00 s de 2,00 s · quadro 3 de 5");
    await usuario.click(screen.getByRole("button", { name: "Quadro seguinte" }));
    expect(instante()).toContain("1,50 s de 2,00 s · quadro 4 de 5");
    await usuario.click(screen.getByRole("button", { name: "Quadro anterior" }));
    expect(instante()).toContain("quadro 3 de 5");

    const player = screen.getByRole("group", { name: "Player do resultado" });
    player.focus();
    await usuario.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");
    expect(instante()).toContain("2,00 s de 2,00 s · quadro 5 de 5");
    await usuario.keyboard("{ArrowLeft}");
    expect(instante()).toContain("quadro 4 de 5");

    fireEvent.change(screen.getByRole("slider", { name: "Linha do tempo" }), { target: { value: "480" } });
    expect(instante()).toContain("0,48 s de 2,00 s · quadro 2 de 5");

    await usuario.keyboard(" ");
    expect(screen.getByRole("button", { name: "Pausar" })).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Pausar" }));
    expect(screen.getByRole("button", { name: "Tocar" })).toBeInTheDocument();
  });

  it("sem esqueleto toca até o fim e recomeça do zero", async () => {
    const usuario = userEvent.setup();
    let relogio = 0;
    const pedidos: FrameRequestCallback[] = [];
    vi.spyOn(performance, "now").mockImplementation(() => relogio);
    vi.stubGlobal("requestAnimationFrame", (passo: FrameRequestCallback) => pedidos.push(passo));
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    await screen.findByText(/quadro 1 de 5/);
    await usuario.click(screen.getByRole("button", { name: "Tocar" }));
    const avancar = (ms: number) => {
      relogio += ms;
      const passo = pedidos.shift();
      passo?.(relogio);
    };
    await waitFor(() => {
      expect(pedidos.length).toBeGreaterThan(0);
    });
    avancar(1000);
    await waitFor(() => {
      expect(instante()).toContain("1,00 s de 2,00 s");
    });
    avancar(1500);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Tocar" })).toBeInTheDocument();
    });
    expect(instante()).toContain("2,00 s de 2,00 s");
    await usuario.click(screen.getByRole("button", { name: "Tocar" }));
    expect(instante()).toContain("0,00 s de 2,00 s");
  });

  it("vídeo enviado: usa a URL temporária e a renova quando o vídeo falha, até desistir", async () => {
    await montarSistema(
      {
        ...rotasLuta(documentoLuta(), { video_id: VIDEO }),
        [`GET /api/v1/dojos/${A}/videos/${VIDEO}/url`]: [urlVideo(1), urlVideo(2), urlVideo(3)],
      },
      { historico: [RESULTADO] },
    );
    const video = await screen.findByLabelText<HTMLVideoElement>("Vídeo analisado");
    expect(video.getAttribute("src")).toBe("/api/v1/objetos/video-1");
    expect(screen.getByRole("radio", { name: "Vídeo enviado" })).toBeChecked();

    fireEvent.error(video);
    await waitFor(() => {
      expect(screen.getByLabelText("Vídeo analisado")).toHaveAttribute("src", "/api/v1/objetos/video-2");
    });
    fireEvent.error(screen.getByLabelText("Vídeo analisado"));
    await waitFor(() => {
      expect(screen.getByLabelText("Vídeo analisado")).toHaveAttribute("src", "/api/v1/objetos/video-3");
    });
    fireEvent.error(screen.getByLabelText("Vídeo analisado"));
    expect(await screen.findByText(/O vídeo enviado não abriu, mesmo com um endereço novo/)).toBeInTheDocument();
  });

  it("vídeo enviado: o player segue o vídeo; a URL negada vira mensagem", async () => {
    const usuario = userEvent.setup();
    const tocar = vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
    const { chamadas } = await montarSistema(
      {
        ...rotasLuta(documentoLuta(), { video_id: VIDEO }),
        [`GET /api/v1/dojos/${A}/videos/${VIDEO}/url`]: [urlVideo(1), problema(409, "video-indisponivel")],
      },
      { historico: [RESULTADO] },
    );
    const video = await screen.findByLabelText<HTMLVideoElement>("Vídeo analisado");
    fireEvent.loadedMetadata(video);
    video.currentTime = 1.5;
    fireEvent.seeked(video);
    expect(instante()).toContain("1,50 s de 2,00 s · quadro 4 de 5");
    await usuario.click(screen.getByRole("button", { name: "Tocar" }));
    expect(tocar).toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: "Pausar" })).toBeInTheDocument();
    fireEvent.ended(video);
    expect(await screen.findByRole("button", { name: "Tocar" })).toBeInTheDocument();

    await usuario.click(screen.getByRole("radio", { name: "Só o esqueleto" }));
    expect(screen.queryByLabelText("Vídeo analisado")).toBeNull();
    await usuario.click(screen.getByRole("radio", { name: "Vídeo enviado" }));
    expect(await screen.findByText("O vídeo não está na situação exigida.")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.caminho.endsWith(`/videos/${VIDEO}/url`))).toHaveLength(2);
  });

  it("vídeo que acaba antes da luta: segue só com o esqueleto, sem ninguém na interrupção, e volta ao vídeo (#260)", async () => {
    const usuario = userEvent.setup();
    let relogio = 0;
    const pedidos: FrameRequestCallback[] = [];
    vi.spyOn(performance, "now").mockImplementation(() => relogio);
    vi.stubGlobal("requestAnimationFrame", (passo: FrameRequestCallback) => pedidos.push(passo));
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
    const tocar = vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
    await montarSistema(
      {
        ...rotasLuta(documentoLuta({ interruptions: [{ start_ms: 500, end_ms: 1000 }] }), { video_id: VIDEO }),
        [`GET /api/v1/dojos/${A}/videos/${VIDEO}/url`]: urlVideo(1),
      },
      { historico: [RESULTADO] },
    );
    const video = await screen.findByLabelText<HTMLVideoElement>("Vídeo analisado");
    await screen.findByText(/quadro 1 de 5/);
    // O WebM do navegador chega sem a duração: o player vai ao fim para medi-la e volta ao começo.
    let duracao = Infinity;
    Object.defineProperty(video, "duration", { get: () => duracao });
    fireEvent.loadedMetadata(video);
    expect(video.currentTime).toBeGreaterThan(1000);
    fireEvent.seeked(video);
    expect(instante()).toContain("0,00 s de 2,00 s");
    duracao = 0.5;
    fireEvent.durationChange(video);
    expect(video.currentTime).toBe(0);
    expect(video).not.toHaveClass("invisible");

    await usuario.click(screen.getByRole("button", { name: "Tocar" }));
    expect(await screen.findByRole("button", { name: "Pausar" })).toBeInTheDocument();
    const avancar = (ms: number) => {
      relogio += ms;
      act(() => {
        for (const passo of pedidos.splice(0)) {
          passo(relogio);
        }
      });
    };
    // Segue o vídeo até o fim dele; depois, o relógio do player.
    video.currentTime = 0.5;
    avancar(500);
    fireEvent.ended(video);
    expect(screen.getByRole("button", { name: "Pausar" })).toBeInTheDocument();
    expect(video).toHaveClass("invisible");
    expect(screen.getByText(/^O vídeo gravado terminou aqui\./)).toBeInTheDocument();
    desenho.linhas.length = 0;
    avancar(200);
    expect(instante()).toContain("0,70 s de 2,00 s");
    expect(instante()).not.toContain("quadro");
    expect(screen.getByText("Câmera sem imagem")).toBeInTheDocument();
    expect(desenho.linhas).toHaveLength(0);
    avancar(400);
    expect(instante()).toContain("1,10 s de 2,00 s · quadro 3 de 5");
    expect(screen.queryByText("Câmera sem imagem")).toBeNull();
    expect(desenho.linhas.length).toBeGreaterThan(0);
    avancar(1000);
    expect(instante()).toContain("2,00 s de 2,00 s");
    expect(screen.getByRole("button", { name: "Tocar" })).toBeInTheDocument();

    // Recomeça pelo vídeo.
    tocar.mockClear();
    await usuario.click(screen.getByRole("button", { name: "Tocar" }));
    expect(video.currentTime).toBe(0);
    expect(tocar).toHaveBeenCalledTimes(1);
    expect(video).not.toHaveClass("invisible");

    // Ir a um golpe depois do fim do vídeo fica no golpe; recuar volta ao vídeo.
    await usuario.click(screen.getByRole("button", { name: "Ir para 1,50 s no vídeo" }));
    fireEvent.seeked(video);
    expect(instante()).toContain("1,50 s de 2,00 s · quadro 4 de 5");
    tocar.mockClear();
    await usuario.click(screen.getByRole("button", { name: "Tocar" }));
    expect(tocar).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Pausar" })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("slider", { name: "Linha do tempo" }), { target: { value: "300" } });
    expect(video.currentTime).toBe(0.3);
    fireEvent.seeked(video);
    expect(instante()).toContain("0,30 s de 2,00 s");
    expect(video).not.toHaveClass("invisible");
  });

  it("arquivo local: confere dimensões e duração e avisa que a identidade não é conferida", async () => {
    const usuario = userEvent.setup();
    const revogar = vi.fn();
    URL.createObjectURL = vi.fn(() => "blob:local");
    URL.revokeObjectURL = revogar;
    const { unmount } = await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    await usuario.click(await screen.findByRole("radio", { name: "Arquivo deste computador" }));
    expect(screen.getByText(/não confere se o arquivo é o mesmo vídeo analisado/)).toBeInTheDocument();
    const arquivo = new File([new Uint8Array([1])], "luta.mp4", { type: "video/mp4" });
    await usuario.upload(screen.getByLabelText("Arquivo do vídeo analisado"), arquivo);
    const video = await screen.findByLabelText<HTMLVideoElement>("Vídeo analisado");
    expect(video).toHaveAttribute("src", "blob:local");

    Object.defineProperty(video, "videoWidth", { value: 1280 });
    Object.defineProperty(video, "videoHeight", { value: 720 });
    Object.defineProperty(video, "duration", { value: 5 });
    fireEvent.loadedMetadata(video);
    expect(
      await screen.findByText("As dimensões não batem: o arquivo tem 1280×720 e a análise, 640×360."),
    ).toBeInTheDocument();
    expect(screen.getByText("A duração não bate: o arquivo tem 5,0 s e a análise, 2,0 s.")).toBeInTheDocument();

    fireEvent.error(video);
    expect(screen.queryByText(/mesmo com um endereço novo/)).toBeNull();
    unmount();
    expect(revogar).toHaveBeenCalledWith("blob:local");
  });

  it("arquivo local igual ao analisado não tem aviso", async () => {
    const usuario = userEvent.setup();
    URL.createObjectURL = vi.fn(() => "blob:igual");
    URL.revokeObjectURL = vi.fn();
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    await usuario.click(await screen.findByRole("radio", { name: "Arquivo deste computador" }));
    await usuario.upload(
      screen.getByLabelText("Arquivo do vídeo analisado"),
      new File([new Uint8Array([1])], "luta.mp4", { type: "video/mp4" }),
    );
    const video = await screen.findByLabelText<HTMLVideoElement>("Vídeo analisado");
    Object.defineProperty(video, "videoWidth", { value: 640 });
    Object.defineProperty(video, "videoHeight", { value: 360 });
    Object.defineProperty(video, "duration", { value: 2.3 });
    fireEvent.loadedMetadata(video);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("sem os keypoints: avisa, toca sem desenho e mostra o resultado", async () => {
    respostaPose = () => new Response(null, { status: 404 });
    const usuario = userEvent.setup();
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    expect(await screen.findByText(/Os pontos da pose não puderam ser carregados/)).toBeInTheDocument();
    expect(screen.getByText("Sem os pontos da pose")).toBeInTheDocument();
    expect(screen.getByText("Golpe 1: Men")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Quadro seguinte" }));
    expect(instante()).toContain("0,03 s de 2,00 s");
  });

  it("correção de lados: avisa e leva à análise original", async () => {
    await montarSistema(rotasLuta(documentoLuta(), { lados_invertidos: true, substitui_id: ORIGINAL, perfil: null }), {
      historico: [RESULTADO],
    });
    expect(await screen.findByText(/Aka e Shiro trocados em relação à análise original/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver a análise original" })).toHaveAttribute(
      "href",
      `/dojo/${A}/analises/${ORIGINAL}`,
    );
    expect(screen.queryByText(/perfil padrao/)).toBeNull();
  });

  it("lado do kendoca: o titular escolhe e salva; a falha vira mensagem (#194)", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotasLuta(),
        [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: [
          { status: 200, corpo: sessao([]) },
          { status: 200, corpo: { ...sessao([]), lado: "AKA" } },
        ],
        [`PATCH /api/v1/dojos/${A}/sessoes/${SESSAO}`]: [
          problema(409, "sessao-nao-e-luta"),
          { status: 200, corpo: { ...sessao([]), lado: "AKA" } },
        ],
      },
      { historico: [RESULTADO] },
    );
    // O titular vê o lado salvo na própria escolha, sem a linha de quem só lê.
    expect(await screen.findByRole("radio", { name: "Não sei" })).toBeChecked();
    expect(screen.queryByText(/Lado do kendoca nesta luta/)).toBeNull();
    const salvar = screen.getByRole("button", { name: "Salvar o lado" });
    expect(salvar).toBeDisabled();
    await usuario.click(screen.getByRole("radio", { name: "Aka (vermelho)" }));
    await usuario.click(salvar);
    expect(await screen.findByText("Só a sessão de luta tem o lado do kendoca.")).toBeInTheDocument();
    await usuario.click(salvar);
    expect(await screen.findByText("Lado salvo.")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Aka (vermelho)" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Salvar o lado" })).toBeDisabled();
    expect(screen.queryByText(/Lado do kendoca nesta luta/)).toBeNull();
    const pedidos = chamadas.filter((c) => c.metodo === "PATCH");
    expect(pedidos.map((c) => c.corpo)).toEqual([{ lado: "AKA" }, { lado: "AKA" }]);
    // Voltar para "não sei" manda o nulo.
    await usuario.click(screen.getByRole("radio", { name: "Não sei" }));
    expect(screen.queryByText("Lado salvo.")).toBeNull();
    expect(screen.getByRole("button", { name: "Salvar o lado" })).toBeEnabled();
  });

  it("lado do kendoca: quem tem o compartilhamento só lê; sessão que não carrega", async () => {
    const lendo = await montarSistema(
      {
        ...rotasLuta(),
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: { status: 200, corpo: { ...sessao([]), lado: "SHIRO" } },
      },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByText("Lado do kendoca nesta luta: Shiro (branco)")).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Aka (vermelho)" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Salvar o lado" })).toBeNull();
    lendo.unmount();

    await montarSistema(
      { ...rotasLuta(), [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: problema(500, "erro-interno") },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByRole("heading", { name: "Resultado da luta" })).toBeInTheDocument();
    expect((await screen.findAllByRole("button", { name: "Tentar de novo" })).length).toBeGreaterThanOrEqual(1);
  });

  it("luta com uma interrupção da câmera: o trecho e a ressalva nos golpes logo depois (#252)", async () => {
    const documento = documentoLuta({ interruptions: [{ start_ms: 100, end_ms: 450 }] });
    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documento, { pose_id: null }) },
      { historico: [`/dojo/${A}/analises/${ANALISE}`] },
    );
    expect(await screen.findByText("A câmera ficou sem imagem de 0,1 s a 0,5 s.")).toBeInTheDocument();
    expect(screen.getByText("Golpes nesse trecho não foram medidos.")).toBeInTheDocument();
    // O golpe sem tipo determinado, em 0,50 s, leva a ressalva; os de 1,00 s e 1,50 s, não.
    expect(screen.getAllByText(/^Logo após uma interrupção da câmera/)).toHaveLength(1);
  });

  it("luta sem golpes e sem pose guardada", async () => {
    await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(
          documentoLuta({ strikes: [], undetermined: [], flags: [], bounds: { status: "DELIMITADA" } }),
          { pose_id: null },
        ),
      },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByText("Nenhum golpe foi encontrado nesta luta.")).toBeInTheDocument();
    expect(screen.getByText("O começo e o fim da luta (sonkyo) foram encontrados.")).toBeInTheDocument();
    expect(screen.getByText("Sem os pontos da pose")).toBeInTheDocument();
    expect(screen.queryByText("Ressalvas")).toBeNull();
  });

  it("treino: pilares, repetições e o diagnóstico com momentos clicáveis", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documentoTreino()),
        [`GET /api/v1/dojos/${A}/poses/${POSE}/url`]: URL_POSE,
      },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByRole("heading", { name: "Resultado do treino" })).toBeInTheDocument();
    const [primeiro, segundo] = screen.getAllByRole("listitem").filter((li) => /^Praticante/.test(li.textContent)) as [
      HTMLElement,
      HTMLElement,
    ];
    expect(primeiro).toHaveTextContent("Em cena por 2,0 s; cadência de 30,0 golpes por minuto; 1 repetições contadas.");
    expect(primeiro).toHaveTextContent("Geral72/100");
    expect(primeiro).toHaveTextContent("Movimentação80/100");
    expect(primeiro).toHaveTextContent("não medido (submétrica obrigatória sem medida: ritmo)");
    expect(primeiro).toHaveTextContent("Verticalidade da coluna · prioritária");
    expect(primeiro).toHaveTextContent("Valor 55/100; referência 70/100");
    expect(primeiro).toHaveTextContent("Trajetória: Boa.");
    expect(primeiro).toHaveTextContent("Ritmo: poucas repetições");
    expect(primeiro).toHaveTextContent("modalidade não informada");
    expect(primeiro).toHaveTextContent("Coluna: Chegar a 70.");
    expect(segundo).toHaveTextContent("Geralsem nota (falta medida)");
    expect(segundo).toHaveTextContent("não medido (motivo não informado)");
    expect(segundo).toHaveTextContent("Sem diagnóstico para este praticante.");

    await screen.findByText(/quadro 1 de 5/);
    await usuario.click(within(primeiro).getByRole("button", { name: "Ir para 1,50 s no vídeo" }));
    expect(instante()).toContain("quadro 4 de 5");
    await usuario.click(within(primeiro).getByRole("button", { name: "Ir para 1,00 s no vídeo" }));
    expect(instante()).toContain("quadro 3 de 5");
    expect(within(primeiro).getByRole("button", { name: "Ir para 1,00 s no vídeo" })).toHaveTextContent("1,00 s · Men");
  });

  it("treino com falta de imagem: o aviso da luta e nada desenhado no trecho (#272)", async () => {
    const documento = { ...documentoTreino(), interruptions: [{ start_ms: 100, end_ms: 900 }] };
    await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documento, { esquema: "training-analysis.v1" }),
        [`GET /api/v1/dojos/${A}/poses/${POSE}/url`]: rotasLuta()[`GET /api/v1/dojos/${A}/poses/${POSE}/url`],
      },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByText("A câmera ficou sem imagem de 0,1 s a 0,9 s.")).toBeInTheDocument();
    expect(await screen.findByText(/quadro 1 de 5/)).toBeInTheDocument();
    fireEvent.change(screen.getByRole("slider", { name: "Linha do tempo" }), { target: { value: "500" } });
    expect(screen.getByText("Câmera sem imagem")).toBeInTheDocument();
  });

  it("treino com exercícios, e treino sem praticantes", async () => {
    const comExercicio = documentoTreino();
    const [kenshi] = comExercicio.kenshis as { diagnosis: Record<string, unknown> }[];
    kenshi.diagnosis = {
      ...kenshi.diagnosis,
      findings: [],
      strengths: [],
      unmeasured: [],
      goals: [],
      exercises: [{ id: "e1", kind: "corretivo", reason: "Para a coluna.", dose: "3 x 10", target: "Suburi lento" }],
      exercises_reason: null,
    };
    const { unmount } = await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(comExercicio, { pose_id: null }),
      },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByText("Suburi lento · 3 x 10. Para a coluna.")).toBeInTheDocument();
    unmount();

    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documentoTreino([]), { pose_id: null }) },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByText("Nenhum praticante foi acompanhado neste treino.")).toBeInTheDocument();
  });

  it("documento de formato desconhecido e falha ao carregar", async () => {
    const { unmount } = await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(
          { schema_version: "outro.v9" },
          { esquema: "outro.v9" },
        ),
      },
      { historico: [RESULTADO] },
    );
    expect(
      await screen.findByText("Este resultado está num formato que esta tela não lê (outro.v9)."),
    ).toBeInTheDocument();
    unmount();

    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: problema(403, "sem-permissao") },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByText("Sem permissão para esta ação.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Lista das análises
// ---------------------------------------------------------------------------------------------------------------

const item = (n: number, esquema = "match-analysis.v1") => ({
  analise_id: `60000000-0000-0000-0000-0000000000${String(n).padStart(2, "0")}`,
  sessao_id: SESSAO,
  esquema,
  perfil: null,
  criada_em: `2026-12-${String(19 - (n % 10)).padStart(2, "0")}T10:00:00Z`,
  avisos: esquema === "match-analysis.v1" ? ["sem_imagem", "aviso_novo"] : [],
  contagem: esquema === "match-analysis.v1" ? { VALIDO: 2, INVALIDO: 1, INCONCLUSIVO: 0, INDETERMINADO: 0 } : null,
  treino:
    esquema === "match-analysis.v1"
      ? null
      : [
          { kenshi_id: "k1", overall: 72.4, pilares: { movimentacao: 80, precisao: 64, constancia: null } },
          { kenshi_id: "k2", overall: null, pilares: { movimentacao: null, precisao: 10, constancia: 20 } },
        ],
});

const LISTA = `/dojo/${A}/analises`;
const ALUNO = "90000000-0000-0000-0000-000000000001";
const RECEBIDOS = [
  {
    id: "c1",
    pessoa: { id: ALUNO, nome: "Aluno Um" },
    videos: false,
    concedido_em: "2026-12-01T10:00:00Z",
    revogado_em: null,
  },
];
/** Dojo em que a pessoa tem os papéis dados. */
const dojoCom = (papeis: string[]) => ({
  "GET /api/v1/me": {
    status: 200,
    corpo: {
      ...PERFIL,
      vinculos: papeis.map((papel) => ({
        id: `v-${papel}`,
        dojo_id: A,
        dojo_nome: "Dojo Alfa",
        papel,
        desde: "2026-12-01T10:00:00Z",
      })),
    },
  },
  [`GET /api/v1/dojos/${A}`]: {
    status: 200,
    corpo: { id: A, nome: "Dojo Alfa", criado_em: "2026-11-01T10:00:00Z", meus_papeis: papeis },
  },
});
const consultasHistorico = (chamadas: Chamada[]) =>
  chamadas.filter((c) => c.caminho.endsWith("/historico")).map((c) => c.consulta ?? "");

describe("histórico das análises", () => {
  it("o kendoca vê a aba e a lista, com mais páginas pelo cursor composto", async () => {
    const usuario = userEvent.setup();
    const primeira = Array.from({ length: 20 }, (_, i) => item(i + 1, i === 1 ? "training-analysis.v1" : undefined));
    const { chamadas } = await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/historico`]: [
          { status: 200, corpo: primeira },
          { status: 200, corpo: [item(30)] },
        ],
      },
      { historico: [LISTA] },
    );
    expect(await screen.findByRole("heading", { name: "Análises" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Análises" })).toHaveAttribute("href", LISTA);
    const links = await screen.findAllByRole("link", { name: /^(Luta|Treino) de/ });
    expect(links).toHaveLength(20);
    expect(links[0]).toHaveAttribute("href", `/dojo/${A}/analises/${item(1).analise_id}`);
    expect(screen.getAllByText("2 válidos, 1 inválidos, 0 inconclusivos")).toHaveLength(19);
    expect(screen.getByText("Praticante 1: 72/100; Praticante 2: sem nota (falta medida)")).toBeInTheDocument();
    expect(
      screen.getAllByText(/Ressalvas: A análise usou só os pontos da pose, sem a imagem do vídeo\. aviso_novo/),
    ).toHaveLength(19);
    // O kendoca sem outro papel não escolhe aluno.
    expect(screen.queryByLabelText("Análises de")).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Carregar mais" }));
    await waitFor(() => {
      expect(screen.getAllByRole("link", { name: /^(Luta|Treino) de/ })).toHaveLength(21);
    });
    const ultimo = primeira[19] ?? item(0);
    expect(consultasHistorico(chamadas)).toEqual([
      "limite=20",
      `limite=20&antes=${encodeURIComponent(ultimo.criada_em)}&antes_id=${ultimo.analise_id}`,
    ]);
    expect(screen.queryByRole("button", { name: "Carregar mais" })).toBeNull();
  });

  it("filtros de tipo e período vão para a query string e para a API", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/historico`]: [
          { status: 200, corpo: [item(1)] },
          { status: 200, corpo: [] },
          { status: 200, corpo: [item(1), item(2, "training-analysis.v1")] },
        ],
      },
      { historico: [`${LISTA}?tipo=luta&desde=2026-12-01&ate=2026-12-10&aluno=x&tipo=outro`] },
    );
    expect(await screen.findByRole("link", { name: /^Luta de/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Tipo")).toHaveValue("luta");
    expect(screen.getByLabelText("De")).toHaveValue("2026-12-01");
    expect(screen.getByLabelText("Até")).toHaveValue("2026-12-10");
    const desde = encodeURIComponent(new Date(2026, 11, 1).toISOString());
    const ate = encodeURIComponent(new Date(2026, 11, 11).toISOString());
    expect(consultasHistorico(chamadas)[0]).toBe(`limite=20&tipo=luta&desde=${desde}&ate=${ate}`);

    await usuario.selectOptions(screen.getByLabelText("Tipo"), "treino");
    expect(await screen.findByText("Nenhuma análise com esses filtros.")).toBeInTheDocument();
    expect(roteador.state.location.search).toContain("tipo=treino");
    expect(consultasHistorico(chamadas)[1]).toBe(`limite=20&tipo=treino&desde=${desde}&ate=${ate}`);

    await usuario.click(screen.getByRole("button", { name: "Limpar os filtros" }));
    expect(await screen.findByRole("link", { name: /^Treino de/ })).toBeInTheDocument();
    expect(roteador.state.location.search).toBe("");
    expect(consultasHistorico(chamadas)[2]).toBe("limite=20");
  });

  it("período invertido não consulta a API; dia vazio tira o filtro", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: [] } },
      { historico: [`${LISTA}?desde=2026-12-10&ate=2026-12-01`] },
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("A data inicial é depois da data final.");
    expect(consultasHistorico(chamadas)).toEqual([]);
    fireEvent.change(screen.getByLabelText("Até"), { target: { value: "" } });
    expect(await screen.findByText("Nenhuma análise com esses filtros.")).toBeInTheDocument();
    expect(consultasHistorico(chamadas)).toEqual([
      `limite=20&desde=${encodeURIComponent(new Date(2026, 11, 10).toISOString())}`,
    ]);
    expect(screen.queryByRole("alert")).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Limpar os filtros" }));
    expect(await screen.findByText(/Nenhuma análise ainda/)).toBeInTheDocument();
  });

  it("o professor escolhe o aluno antes de ver; o resultado tem o link de volta", async () => {
    const usuario = userEvent.setup();
    const { chamadas, unmount } = await montarSistema(
      {
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/compartilhamentos/recebidos`]: { status: 200, corpo: RECEBIDOS },
        [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: [item(3)] },
      },
      { historico: [LISTA] },
    );
    const escolha = await screen.findByLabelText("Análises de");
    expect(within(escolha).getByRole("option", { name: "Escolha um aluno" })).toBeInTheDocument();
    expect(consultasHistorico(chamadas)).toEqual([]);
    await usuario.selectOptions(escolha, ALUNO);
    expect(await screen.findByRole("link", { name: /^Luta de/ })).toBeInTheDocument();
    expect(consultasHistorico(chamadas)).toEqual([`limite=20&kendoca_id=${ALUNO}`]);
    unmount();

    const sem = await montarSistema(
      {
        ...base("gestor"),
        [`GET /api/v1/dojos/${A}/compartilhamentos/recebidos`]: { status: 200, corpo: [] },
      },
      { historico: [LISTA] },
    );
    expect(await screen.findByText(/Nenhum aluno compartilhou dados com você/)).toBeInTheDocument();
    expect(consultasHistorico(sem.chamadas)).toEqual([]);
    sem.unmount();

    const falha = await montarSistema(
      {
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/compartilhamentos/recebidos`]: problema(500, "erro-interno"),
      },
      { historico: [LISTA] },
    );
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
    falha.unmount();

    await montarSistema(
      {
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documentoLuta(), { pose_id: null }),
      },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByRole("heading", { name: "Resultado da luta" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Análises" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar para as análises" })).toHaveAttribute("href", LISTA);
  });

  it("quem é kendoca e professor vê as próprias ou as de um aluno", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base(),
        ...dojoCom(["kendoca", "professor"]),
        [`GET /api/v1/dojos/${A}/compartilhamentos/recebidos`]: { status: 200, corpo: RECEBIDOS },
        [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: [item(1)] },
      },
      { historico: [LISTA] },
    );
    const escolha = await screen.findByLabelText("Análises de");
    expect(within(escolha).getByRole("option", { name: "Minhas análises" })).toBeInTheDocument();
    await screen.findByRole("link", { name: /^Luta de/ });
    await usuario.selectOptions(escolha, ALUNO);
    await waitFor(() => {
      expect(consultasHistorico(chamadas)).toEqual(["limite=20", `limite=20&kendoca_id=${ALUNO}`]);
    });
  });

  it("lista vazia e falha", async () => {
    const { unmount } = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: [] } },
      { historico: [LISTA] },
    );
    expect(await screen.findByText(/Nenhuma análise ainda/)).toBeInTheDocument();
    unmount();

    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: problema(500, "erro-interno") },
      { historico: [LISTA] },
    );
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  it("lerFiltros ignora valores fora do formato; inicioDoDia usa o dia local", () => {
    expect(lerFiltros(new URLSearchParams("tipo=x&desde=1/12/2026&ate=2026-12-31&aluno=abc"))).toEqual({
      tipo: null,
      desde: null,
      ate: "2026-12-31",
      aluno: null,
    });
    expect(lerFiltros(new URLSearchParams(`tipo=treino&aluno=${ALUNO}`))).toEqual({
      tipo: "treino",
      desde: null,
      ate: null,
      aluno: ALUNO,
    });
    expect(inicioDoDia("2026-12-31")).toBe(new Date(2026, 11, 31).toISOString());
    expect(inicioDoDia("2026-12-31", true)).toBe(new Date(2027, 0, 1).toISOString());
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Exportação (F07-07b, FF4)
// ---------------------------------------------------------------------------------------------------------------

describe("exportação do resultado", () => {
  const corpo = (documento: Record<string, unknown>, extra: Record<string, unknown> = {}) =>
    analise(documento, extra).corpo as unknown as Analise;
  const contexto = async () => {
    const i18n = await iniciarI18nSistema("pt-BR");
    return {
      t: i18n.t,
      instante: (iso: string) => `[${iso}]`,
      agora: "2026-12-20T12:00:00Z",
      decimal: formatadorDecimal("pt-BR"),
    };
  };

  it("nome do arquivo e JSON com o documento sem mudança", () => {
    const luta = corpo(documentoLuta());
    expect(nomeArquivo(luta, "json")).toBe("senpai-luta-2026-12-19-60000000.json");
    expect(nomeArquivo(corpo(documentoTreino()), "md")).toBe("senpai-treino-2026-12-19-60000000.md");
    const lido = JSON.parse(paraJson(luta)) as Record<string, unknown>;
    expect(lido.documento).toEqual(documentoLuta());
    expect(Object.keys(lido)).toEqual([
      "id",
      "sessao_id",
      "esquema",
      "perfil",
      "criada_em",
      "substitui_id",
      "lados_invertidos",
      "modelo_sha256",
      "documento",
    ]);
    expect(paraJson(luta).endsWith("}\n")).toBe(true);
  });

  it("Markdown da luta: contagem por lado, aviso de arbitragem, pilares e indeterminados", async () => {
    const documento = documentoLuta() as unknown as DocumentoLuta;
    const texto = paraMarkdown(corpo(documentoLuta(), { lados_invertidos: true }), documento, await contexto());
    const linhas = texto.split("\n");
    expect(linhas[0]).toBe("# Resultado da luta");
    expect(texto).toContain("- Análise de [2026-12-19T10:05:00Z]");
    expect(texto).toContain("- perfil padrao, versão 1");
    expect(texto).toContain("Aka e Shiro trocados");
    expect(texto).toContain(`- Identificador da análise: ${ANALISE}`);
    expect(texto).toContain("## Ressalvas");
    expect(linhas).toContain("| Lado | Válido | Inválido | Inconclusivo | Sem tipo determinado |");
    expect(linhas).toContain("| Aka | 1 | 0 | 0 | 0 |");
    expect(linhas).toContain("| Shiro | 0 | 1 | 0 | 1 |");
    expect(texto).toContain("*É uma avaliação técnica, não uma decisão de arbitragem: não há placar.*");
    expect(texto).toContain("### Golpe 1: Men · Aka · Válido · 1,00 s");
    expect(texto).toContain("### Golpe 2: Men · Shiro · Inválido · 1,50 s");
    expect(texto).toMatch(/- .+: 80%\n/);
    expect(texto).toContain("motivo técnico: motivo_novo");
    expect(texto).toContain("(aproximação)");
    expect(texto).toContain("Nota total 0,81 (mínimo para válido: 0,70)");
    expect(texto).toContain("FALHA_NOVA");
    expect(texto).toContain("- Shiro em 0,50 s:");
    expect(texto).not.toMatch(/placar:|\d+ x \d+/i);
    expect(linhas.at(-2)).toBe(
      "Exportado do SenpAI em [2026-12-20T12:00:00Z]. Avaliação técnica, não decisão de arbitragem nem dos shinpans.",
    );
  });

  it("Markdown da luta com uma interrupção da câmera (#252)", async () => {
    const comFalta = documentoLuta({ interruptions: [{ start_ms: 300, end_ms: 900 }] });
    const texto = paraMarkdown(corpo(comFalta), comFalta as unknown as DocumentoLuta, await contexto());
    expect(texto).toContain("## Interrupções da câmera\n\n- A câmera ficou sem imagem de 0,3 s a 0,9 s.");
    // Só o golpe de 1,00 s vem logo após a volta; o de 1,50 s, não.
    expect(texto.match(/Logo após uma interrupção da câmera/g)).toHaveLength(1);
    const sem = paraMarkdown(corpo(documentoLuta()), documentoLuta() as unknown as DocumentoLuta, await contexto());
    expect(sem).not.toContain("Interrup");
  });

  it("Markdown da luta sem golpes e do treino com diagnóstico", async () => {
    const vazio = documentoLuta({ strikes: [], undetermined: [], flags: [] });
    const semGolpes = paraMarkdown(corpo(vazio), vazio as unknown as DocumentoLuta, await contexto());
    expect(semGolpes).toContain("Nenhum golpe foi encontrado nesta luta.");
    expect(semGolpes).not.toContain("## Ressalvas");
    expect(semGolpes).not.toContain("sem tipo determinado");

    const documento = documentoTreino() as unknown as Documento;
    const texto = paraMarkdown(corpo(documentoTreino(), { perfil: null }), documento, await contexto());
    expect(texto.split("\n")[0]).toBe("# Resultado do treino");
    expect(texto).not.toContain("perfil");
    expect(texto).toContain("## Praticante 1");
    expect(texto).not.toContain("Interrup");
    // Falta de imagem no treino (#272; TR3): o mesmo aviso da luta.
    const comFalta = { ...documentoTreino(), interruptions: [{ start_ms: 300, end_ms: 1500 }] };
    const textoComFalta = paraMarkdown(corpo(comFalta), comFalta as unknown as Documento, await contexto());
    expect(textoComFalta).toContain("## Interrupções da câmera\n\n- A câmera ficou sem imagem de 0,3 s a 1,5 s.");
    expect(texto).toContain("- Geral: 72/100");
    expect(texto).toContain("não medido (submétrica obrigatória sem medida: ritmo)");
    expect(texto).toContain("### Diagnóstico");
    expect(texto).toContain("- **Verticalidade da coluna · prioritária**: Valor 55/100; referência 70/100.");
    expect(texto).toContain("#### Pontos fortes");
    expect(texto).toContain("- Ritmo: poucas repetições");
    expect(texto).toContain("modalidade não informada");
    expect(texto).toContain("- Coluna: Chegar a 70.");
    expect(texto).toContain("## Praticante 2");
    expect(texto).toContain("- Geral: sem nota (falta medida)");
    expect(texto).toContain("Sem diagnóstico para este praticante.");

    const comExercicio = documentoTreino();
    const [k1] = comExercicio.kenshis as { diagnosis: Record<string, unknown> }[];
    k1.diagnosis = {
      ...k1.diagnosis,
      findings: [],
      strengths: [],
      unmeasured: [],
      goals: [],
      exercises: [{ id: "e1", kind: "kihon", reason: "Linha\nquebrada.", dose: "3x10", target: "Men" }],
    };
    const exercicio = paraMarkdown(corpo(comExercicio), comExercicio as unknown as Documento, await contexto());
    expect(exercicio).toContain("- Men · 3x10. Linha quebrada.");
    const sem = documentoTreino([]);
    expect(paraMarkdown(corpo(sem), sem as unknown as Documento, await contexto())).toContain(
      "Nenhum praticante foi acompanhado neste treino.",
    );
  });

  it("os botões baixam o JSON e o Markdown pelo navegador, sem chamar a API", async () => {
    const usuario = userEvent.setup();
    const blobs: Blob[] = [];
    URL.createObjectURL = vi.fn((blob: Blob) => {
      blobs.push(blob);
      return "blob:exportar";
    });
    const revogar = vi.fn();
    URL.revokeObjectURL = revogar;
    const clique = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    const { chamadas } = await montarSistema(rotasLuta(documentoLuta(), { pose_id: null }), { historico: [RESULTADO] });
    await usuario.click(await screen.findByRole("button", { name: "Exportar em JSON" }));
    await usuario.click(screen.getByRole("button", { name: "Exportar em Markdown" }));
    expect(clique).toHaveBeenCalledTimes(2);
    expect(revogar).toHaveBeenCalledWith("blob:exportar");
    expect(blobs.map((b) => b.type)).toEqual(["application/json;charset=utf-8", "text/markdown;charset=utf-8"]);
    const [json, md] = await Promise.all(blobs.map((b) => b.text()));
    expect((JSON.parse(json) as { documento: unknown }).documento).toEqual(documentoLuta());
    expect(md).toContain("# Resultado da luta");
    expect(document.querySelector("a[download]")).toBeNull();
    expect(screen.getByText(/sem o vídeo e sem os keypoints/)).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho.includes("export"))).toBe(false);
  });

  it("esquema desconhecido não oferece exportação", async () => {
    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise({ schema_version: "outro.v9" }) },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Exportar em JSON" })).toBeNull();
  });
});

// ---------------------------------------------------------------------------------------------------------------
// F07-06c: revisões, correção de Aka e Shiro, grade e outro ângulo
// ---------------------------------------------------------------------------------------------------------------

const EVENTO_1 = "80000000-0000-0000-0000-000000000001";
const EVENTO_2 = "80000000-0000-0000-0000-000000000002";
const TAREFA = "50000000-0000-0000-0000-000000000001";
const NOVA = "60000000-0000-0000-0000-000000000009";

const EVENTOS = [
  {
    id: EVENTO_1,
    tipo: "golpe",
    quadro: 2,
    instante_ms: 1000,
    dados: { evaluation_id: "video-teste:AKA:1000", attacker_id: "AKA", strike_type: "MEN" },
    avaliacao: null,
  },
  {
    id: EVENTO_2,
    tipo: "golpe",
    quadro: 3,
    instante_ms: 1500,
    dados: { evaluation_id: "video-teste:SHIRO:1500", attacker_id: "SHIRO", strike_type: "MEN" },
    avaliacao: null,
  },
  {
    id: "e3",
    tipo: "golpe_indeterminado",
    quadro: 1,
    instante_ms: 500,
    dados: { attacker_id: "SHIRO" },
    avaliacao: null,
  },
];

const revisao = (extra: Record<string, unknown> = {}) => ({
  id: "r1",
  evento_id: EVENTO_1,
  analise_id: ANALISE,
  avaliacao_id: "a1",
  revisor_id: "p1",
  revisor_nome: "Sensei Teste",
  graduacao_revisor: "4º dan",
  decisao: "confirma",
  veredito: null,
  notas: "Bom zanshin.",
  criada_em: "2026-12-19T11:00:00Z",
  ...extra,
});

const tarefa = (extra: Partial<Tarefa> = {}): Tarefa =>
  ({
    id: TAREFA,
    situacao: "pendente",
    sessao_id: SESSAO,
    pose_id: POSE,
    perfil: null,
    modalidade: null,
    progresso: 0,
    total: null,
    erro: null,
    analise_id: null,
    criada_em: "2026-12-19T10:00:00Z",
    iniciada_em: null,
    concluida_em: null,
    ...extra,
  }) as Tarefa;

const golpeItem = (numero: number) =>
  screen.getAllByRole("listitem").find((li) => li.textContent.startsWith(`Golpe ${String(numero)}:`)) as HTMLElement;

describe("revisões dos golpes", () => {
  it("o titular lê as revisões de cada golpe, sem o formulário", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotasLuta(),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}/eventos`]: { status: 200, corpo: EVENTOS },
        [`GET /api/v1/dojos/${A}/eventos/${EVENTO_1}/revisoes`]: {
          status: 200,
          corpo: [
            revisao(),
            revisao({ id: "r2", decisao: "discorda", veredito: "INVALIDO", notas: null, graduacao_revisor: null }),
            revisao({ id: "r3", decisao: "falso_positivo", veredito: null, notas: null, graduacao_revisor: "dan6" }),
          ],
        },
        [`GET /api/v1/dojos/${A}/eventos/${EVENTO_2}/revisoes`]: { status: 200, corpo: [] },
      },
      { historico: [RESULTADO] },
    );
    await screen.findByText("Golpe 1: Men");
    expect(chamadas.some((c) => c.caminho.includes("/revisoes"))).toBe(false);

    await usuario.click(await within(golpeItem(1)).findByText("Revisões do professor"));
    // A graduação da época em texto livre aparece como está; o código, pelo nome (#173).
    expect(await within(golpeItem(1)).findByText(/Sensei Teste \(4º dan\)/)).toBeInTheDocument();
    expect(within(golpeItem(1)).getByText(/Sensei Teste \(6º Dan\)/)).toBeInTheDocument();
    expect(within(golpeItem(1)).getByText("Confirma a avaliação")).toBeInTheDocument();
    expect(within(golpeItem(1)).getByText("Bom zanshin.")).toBeInTheDocument();
    expect(within(golpeItem(1)).getByText(/sem graduação informada/)).toBeInTheDocument();
    expect(within(golpeItem(1)).getByText("Discorda: para o professor, o golpe é Inválido.")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Sua revisão" })).toBeNull();

    await usuario.click(await within(golpeItem(2)).findByText("Revisões do professor"));
    expect(await within(golpeItem(2)).findByText("Nenhuma revisão deste golpe ainda.")).toBeInTheDocument();
  });

  it("o professor revisa com prévia e confirmação; a lista é recarregada", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotasLuta(documentoLuta(), { pose_id: null }),
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}/eventos`]: { status: 200, corpo: EVENTOS },
        [`GET /api/v1/dojos/${A}/eventos/${EVENTO_1}/revisoes`]: [
          { status: 200, corpo: [] },
          { status: 200, corpo: [revisao({ decisao: "discorda", veredito: "INCONCLUSIVO", notas: "Sem fumikomi." })] },
        ],
        [`POST /api/v1/dojos/${A}/eventos/${EVENTO_1}/revisoes`]: [
          problema(422, "revisao-invalida"),
          { status: 201, corpo: revisao() },
        ],
      },
      { historico: [RESULTADO] },
    );
    await screen.findByText("Golpe 1: Men");
    expect(screen.queryByRole("heading", { name: "Aka e Shiro trocados?" })).toBeNull();
    const golpe = golpeItem(1);
    await usuario.click(await within(golpe).findByText("Revisões do professor"));
    expect(await within(golpe).findByText("Nenhuma revisão deste golpe ainda.")).toBeInTheDocument();
    // A prévia aparece no formulário e no texto do diálogo (fechado).
    expect(within(golpe).getAllByText("Você confirma a avaliação: Válido. Sem notas.")).toHaveLength(2);

    await usuario.click(within(golpe).getByRole("radio", { name: "Não houve golpe (falso positivo)" }));
    expect(within(golpe).getAllByText(/Você marca que não houve golpe/)).toHaveLength(2);
    await usuario.click(within(golpe).getByRole("radio", { name: "Discorda do veredito" }));
    const seletor = within(golpe).getByLabelText("Seu veredito");
    expect(
      within(seletor)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Inválido", "Inconclusivo"]);
    await usuario.selectOptions(seletor, "INCONCLUSIVO");
    await usuario.type(within(golpe).getByLabelText("Notas (opcional)"), "  Sem fumikomi.  ");
    const previa = "Você discorda: a avaliação diz Válido, e para você o golpe é Inconclusivo. Notas: Sem fumikomi.";
    expect(within(golpe).getAllByText(previa)).toHaveLength(2);

    await usuario.click(within(golpe).getByRole("button", { name: "Enviar a revisão" }));
    const dialogo = within(golpe).getByRole("dialog", { name: "Enviar esta revisão?" });
    expect(within(dialogo).getByText(previa)).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Enviar a revisão" }));
    expect(await within(dialogo).findByText(/Só a decisão "discorda" leva veredito/)).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Enviar a revisão" }));
    expect(await within(golpe).findByText("Revisão enviada.")).toBeInTheDocument();
    expect(await within(golpe).findByText("Discorda: para o professor, o golpe é Inconclusivo.")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { decisao: "discorda", veredito: "INCONCLUSIVO", notas: "Sem fumikomi." },
      { decisao: "discorda", veredito: "INCONCLUSIVO", notas: "Sem fumikomi." },
    ]);
  });

  it("revisão sem notas manda null; eventos indisponíveis viram aviso", async () => {
    const usuario = userEvent.setup();
    const { chamadas, unmount } = await montarSistema(
      {
        ...rotasLuta(documentoLuta(), { pose_id: null }),
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}/eventos`]: { status: 200, corpo: EVENTOS },
        [`GET /api/v1/dojos/${A}/eventos/${EVENTO_2}/revisoes`]: problema(403, "sem-permissao"),
        [`POST /api/v1/dojos/${A}/eventos/${EVENTO_2}/revisoes`]: { status: 201, corpo: revisao() },
      },
      { historico: [RESULTADO] },
    );
    await screen.findByText("Golpe 2: Men");
    const golpe = golpeItem(2);
    await usuario.click(await within(golpe).findByText("Revisões do professor"));
    expect(await within(golpe).findByText("Sem permissão para esta ação.")).toBeInTheDocument();
    await usuario.click(within(golpe).getByRole("button", { name: "Enviar a revisão" }));
    await usuario.click(within(within(golpe).getByRole("dialog")).getByRole("button", { name: "Enviar a revisão" }));
    await waitFor(() => {
      expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({
        decisao: "confirma",
        veredito: null,
        notas: null,
      });
    });
    unmount();

    await montarSistema(
      { ...rotasLuta(), [`GET /api/v1/dojos/${A}/analises/${ANALISE}/eventos`]: problema(500, "erro-interno") },
      { historico: [RESULTADO] },
    );
    expect(await screen.findByText(/As revisões não puderam ser carregadas/)).toBeInTheDocument();
    expect(screen.queryByText("Revisões do professor")).toBeNull();
  });
});

describe("correção de Aka e Shiro", () => {
  beforeEach(() => {
    SocketFalso.criados = [];
    vi.stubGlobal("WebSocket", SocketFalso);
  });

  it("o titular pede a correção, acompanha a tarefa e abre a análise nova", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      {
        ...rotasLuta(),
        [`POST /api/v1/dojos/${A}/analises/${ANALISE}/correcoes`]: { status: 202, corpo: tarefa() },
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: { status: 200, corpo: tarefa() },
      },
      { historico: [RESULTADO] },
    );
    const secao = await screen.findByRole("region", { name: "Aka e Shiro trocados?" });
    expect(within(secao).getByText(/A correção pede uma análise nova/)).toBeInTheDocument();
    await usuario.click(within(secao).getByRole("button", { name: "Corrigir Aka e Shiro" }));
    const dialogo = within(secao).getByRole("dialog", { name: "Pedir a análise com Aka e Shiro trocados?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Corrigir Aka e Shiro" }));
    expect(await within(secao).findByText("Análise na fila.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({ tipo: "inverter_aka_shiro" });

    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    const ws = SocketFalso.criados[0];
    ws.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "executando" }) });
    expect(await within(secao).findByText("Analisando.")).toBeInTheDocument();
    ws.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "concluida", analise_id: NOVA }) });
    const link = await within(secao).findByRole("link", { name: "Ver a análise corrigida" });
    expect(link).toHaveAttribute("href", `/dojo/${A}/analises/${NOVA}`);
    await usuario.click(link);
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe(`/dojo/${A}/analises/${NOVA}`);
    });
  });

  it("análise já corrigida explica que desfaz; tarefa que falha mostra o motivo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...rotasLuta(documentoLuta(), { lados_invertidos: true }),
        [`POST /api/v1/dojos/${A}/analises/${ANALISE}/correcoes`]: { status: 202, corpo: tarefa() },
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: [{ status: 200, corpo: tarefa() }, problema(500, "erro-interno")],
      },
      { historico: [RESULTADO] },
    );
    const secao = await screen.findByRole("region", { name: "Aka e Shiro trocados?" });
    expect(within(secao).getByText(/já tem os lados trocados/)).toBeInTheDocument();
    await usuario.click(within(secao).getByRole("button", { name: "Corrigir Aka e Shiro" }));
    await usuario.click(
      within(within(secao).getByRole("dialog")).getByRole("button", { name: "Corrigir Aka e Shiro" }),
    );
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    const ws = SocketFalso.criados[0];
    ws.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "falhou", erro: null }) });
    expect(await within(secao).findByText("A análise parou por um erro do sistema.")).toBeInTheDocument();
  });

  it("a consulta da tarefa que falha mostra o erro; treino e análise sem pose não têm a correção", async () => {
    const usuario = userEvent.setup();
    const { unmount } = await montarSistema(
      {
        ...rotasLuta(),
        [`POST /api/v1/dojos/${A}/analises/${ANALISE}/correcoes`]: { status: 202, corpo: tarefa() },
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: problema(403, "sem-permissao"),
      },
      { historico: [RESULTADO] },
    );
    const secao = await screen.findByRole("region", { name: "Aka e Shiro trocados?" });
    await usuario.click(within(secao).getByRole("button", { name: "Corrigir Aka e Shiro" }));
    await usuario.click(
      within(within(secao).getByRole("dialog")).getByRole("button", { name: "Corrigir Aka e Shiro" }),
    );
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    SocketFalso.criados[0].close();
    expect(await within(secao).findByText("Sem permissão para esta ação.")).toBeInTheDocument();
    unmount();

    const outra = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documentoTreino(), { pose_id: null }) },
      { historico: [RESULTADO] },
    );
    await screen.findByRole("heading", { name: "Resultado do treino" });
    expect(screen.queryByText("Corrigir Aka e Shiro")).toBeNull();
    outra.unmount();

    await montarSistema(rotasLuta(documentoLuta(), { pose_id: null }), { historico: [RESULTADO] });
    await screen.findByText("Golpe 1: Men");
    expect(screen.queryByText("Corrigir Aka e Shiro")).toBeNull();
  });
});

describe("vídeos da sessão", () => {
  it("até 4 vídeos disponíveis, sincronizados, cada um pela URL temporária, renovada uma vez", async () => {
    const videos = [
      videoSaida(5),
      videoSaida(1),
      videoSaida(2, "descartado"),
      videoSaida(3),
      videoSaida(4),
      videoSaida(6),
    ];
    const rotas: Record<string, unknown> = {
      ...rotasLuta(documentoLuta(), { pose_id: null }),
      ...base("professor"),
      [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: { status: 200, corpo: sessao(videos) },
    };
    for (const n of [1, 3, 4, 5]) {
      rotas[`GET /api/v1/dojos/${A}/videos/${videoSaida(n).id}/url`] = [urlVideo(n * 10), urlVideo(n * 10 + 1)];
    }
    rotas[`GET /api/v1/dojos/${A}/videos/${videoSaida(4).id}/url`] = problema(409, "video-indisponivel");
    await montarSistema(rotas as Parameters<typeof montarSistema>[0], { historico: [RESULTADO] });

    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    const primeiro = await within(grade).findByLabelText("Ângulo 1");
    expect(primeiro).toHaveAttribute("src", "/api/v1/objetos/video-10");
    expect(await within(grade).findByLabelText("Ângulo 2")).toHaveAttribute("src", "/api/v1/objetos/video-30");
    expect(await within(grade).findByText("O vídeo não está na situação exigida.")).toBeInTheDocument();
    expect(await within(grade).findByLabelText("Ângulo 4")).toHaveAttribute("src", "/api/v1/objetos/video-50");
    expect(
      within(grade).getByText("Mais 1 vídeos nesta sessão não cabem na grade, que mostra até 4."),
    ).toBeInTheDocument();
    expect(within(grade).getByText(/Os vídeos tocam juntos/)).toBeInTheDocument();
    expect(within(grade).queryByRole("group", { name: "Adicionar outro ângulo à sessão" })).toBeNull();
    // Quem tem o compartilhamento vê os vídeos sincronizados, sem o ajuste do deslocamento (F08-04a).
    expect(within(grade).getByRole("group", { name: "Controles dos vídeos da sessão" })).toBeInTheDocument();
    expect(within(grade).queryByRole("group", { name: /Deslocamento do ângulo/ })).toBeNull();

    fireEvent.error(primeiro);
    await waitFor(() => {
      expect(within(grade).getByLabelText("Ângulo 1")).toHaveAttribute("src", "/api/v1/objetos/video-11");
    });
    fireEvent.error(within(grade).getByLabelText("Ângulo 1"));
    expect(await within(grade).findByText(/O vídeo enviado não abriu/)).toBeInTheDocument();
  });

  it("sessão sem vídeo, e sessão que não carrega", async () => {
    const { unmount } = await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    expect(await screen.findByText("Nenhum vídeo desta sessão foi enviado.")).toBeInTheDocument();
    unmount();
    await montarSistema(
      { ...rotasLuta(), [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: problema(500, "erro-interno") },
      { historico: [RESULTADO] },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(grade).findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
    expect(within(grade).queryByRole("group", { name: "Adicionar outro ângulo à sessão" })).toBeNull();
  });
});

describe("sincronia dos vídeos da sessão (F08-04a)", () => {
  const DOIS = [videoSaida(1), videoSaida(2, "disponivel", 500)];
  const rotasGrade = (videos: unknown[], extra: Record<string, unknown> = {}) => {
    const rotas: Record<string, unknown> = {
      ...rotasLuta(documentoLuta(), { pose_id: null }),
      [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: { status: 200, corpo: sessao(videos) },
      ...extra,
    };
    for (const n of [1, 2, 3, 4]) {
      rotas[`GET /api/v1/dojos/${A}/videos/${videoSaida(n).id}/url`] = urlVideo(n * 10);
    }
    return rotas as Parameters<typeof montarSistema>[0];
  };
  const comDuracao = (video: HTMLElement, segundos: number) => {
    Object.defineProperty(video, "duration", { value: segundos, configurable: true });
    fireEvent.loadedMetadata(video);
  };

  it("toca os vídeos juntos, cada um pelo seu deslocamento, e mostra quem está fora do trecho", async () => {
    const usuario = userEvent.setup();
    let relogio = 0;
    const pedidos: FrameRequestCallback[] = [];
    vi.spyOn(performance, "now").mockImplementation(() => relogio);
    vi.stubGlobal("requestAnimationFrame", (passo: FrameRequestCallback) => pedidos.push(passo));
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
    const tocar = vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
    await montarSistema(rotasGrade(DOIS), { historico: [RESULTADO] });
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    const primeiro = await within(grade).findByLabelText<HTMLVideoElement>("Ângulo 1");
    const segundo = await within(grade).findByLabelText<HTMLVideoElement>("Ângulo 2");
    comDuracao(primeiro, 2);
    comDuracao(segundo, 2);
    // A linha vai de 0 (começo do primeiro) a 2,5 s (fim do segundo, que começa 500 ms depois).
    expect(within(grade).getByText("0,00 s de 2,50 s")).toBeInTheDocument();
    expect(within(grade).getByText("Fora do trecho deste vídeo.")).toBeInTheDocument();
    expect(within(grade).getByText(/deslocamento de 500 ms/)).toBeInTheDocument();

    await usuario.click(within(grade).getByRole("button", { name: "Tocar os vídeos" }));
    await waitFor(() => {
      expect(pedidos.length).toBeGreaterThan(0);
    });
    relogio += 1000;
    pedidos.shift()?.(relogio);
    await waitFor(() => {
      expect(within(grade).getByText("1,00 s de 2,50 s")).toBeInTheDocument();
    });
    // O primeiro estava em 0 e o segundo entrou no trecho: os dois foram reposicionados e tocam.
    expect(primeiro.currentTime).toBeCloseTo(1, 3);
    expect(segundo.currentTime).toBeCloseTo(0.5, 3);
    expect(tocar).toHaveBeenCalled();
    expect(within(grade).queryByText("Fora do trecho deste vídeo.")).toBeNull();
    // Dentro da deriva tolerada (100 ms), o vídeo não é mexido.
    segundo.currentTime = 0.55;
    relogio += 50;
    pedidos.shift()?.(relogio);
    expect(segundo.currentTime).toBeCloseTo(0.55, 3);
    // Acima dela, é reposicionado.
    segundo.currentTime = 0.2;
    relogio += 50;
    pedidos.shift()?.(relogio);
    expect(segundo.currentTime).toBeCloseTo(0.6, 3);

    await usuario.click(within(grade).getByRole("button", { name: "Pausar os vídeos" }));
    expect(within(grade).getByRole("button", { name: "Tocar os vídeos" })).toBeInTheDocument();
    // A linha leva os vídeos ao instante; depois do fim do primeiro, ele fica fora do trecho.
    fireEvent.change(within(grade).getByRole("slider", { name: "Linha do tempo dos vídeos" }), {
      target: { value: "2400" },
    });
    expect(within(grade).getByText("2,40 s de 2,50 s")).toBeInTheDocument();
    expect(segundo.currentTime).toBeCloseTo(1.9, 3);
    expect(within(grade).getByText("Fora do trecho deste vídeo.")).toBeInTheDocument();
    // Quadro a quadro, pelo fps medido (30 fps: 33,3 ms); a linha não passa do fim.
    await usuario.click(within(grade).getByRole("button", { name: "Quadro anterior dos vídeos" }));
    expect(segundo.currentTime).toBeCloseTo(1.9 - 1 / 30, 3);
    await usuario.click(within(grade).getByRole("button", { name: "Quadro seguinte dos vídeos" }));
    await usuario.click(within(grade).getByRole("button", { name: "Quadro seguinte dos vídeos" }));
    await usuario.click(within(grade).getByRole("button", { name: "Quadro seguinte dos vídeos" }));
    await usuario.click(within(grade).getByRole("button", { name: "Quadro seguinte dos vídeos" }));
    expect(within(grade).getByText("2,50 s de 2,50 s")).toBeInTheDocument();
  });

  it("pausa o vídeo que toca fora do trecho ou com a grade parada; play recusado e duração infinita", async () => {
    const usuario = userEvent.setup();
    const pedidos: FrameRequestCallback[] = [];
    let relogio = 0;
    vi.spyOn(performance, "now").mockImplementation(() => relogio);
    vi.stubGlobal("requestAnimationFrame", (passo: FrameRequestCallback) => pedidos.push(passo));
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
    vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.reject(new Error("bloqueado")));
    const pausar = vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
    await montarSistema(rotasGrade(DOIS), { historico: [RESULTADO] });
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    const primeiro = await within(grade).findByLabelText<HTMLVideoElement>("Ângulo 1");
    const segundo = await within(grade).findByLabelText<HTMLVideoElement>("Ângulo 2");
    // Duração infinita (transmissão): fica desconhecida, e o vídeo marca só o começo.
    comDuracao(primeiro, Number.POSITIVE_INFINITY);
    comDuracao(segundo, 1);
    expect(within(grade).getByText("0,00 s de 1,50 s")).toBeInTheDocument();
    Object.defineProperty(primeiro, "paused", { value: false, configurable: true });
    Object.defineProperty(segundo, "paused", { value: false, configurable: true });
    pausar.mockClear();
    // Parada, a grade pausa os vídeos que estiverem tocando; o segundo, fora do trecho, também.
    fireEvent.change(within(grade).getByRole("slider", { name: "Linha do tempo dos vídeos" }), {
      target: { value: "200" },
    });
    expect(pausar.mock.contexts).toEqual(expect.arrayContaining([primeiro, segundo]));
    // O play recusado pelo navegador não derruba a grade.
    Object.defineProperty(primeiro, "paused", { value: true, configurable: true });
    await usuario.click(within(grade).getByRole("button", { name: "Tocar os vídeos" }));
    await waitFor(() => {
      expect(pedidos.length).toBeGreaterThan(0);
    });
    relogio += 100;
    pedidos.shift()?.(relogio);
    expect(within(grade).getByRole("button", { name: "Pausar os vídeos" })).toBeInTheDocument();
  });

  it("WebM do MediaRecorder sem duração: salta ao fim, mede e volta ao zero (#228)", async () => {
    await montarSistema(rotasGrade(DOIS), { historico: [RESULTADO] });
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    const primeiro = await within(grade).findByLabelText<HTMLVideoElement>("Ângulo 1");
    const segundo = await within(grade).findByLabelText<HTMLVideoElement>("Ângulo 2");
    comDuracao(primeiro, Number.POSITIVE_INFINITY);
    comDuracao(segundo, Number.POSITIVE_INFINITY);
    expect(within(grade).queryByText("0,00 s de 3,50 s")).toBeNull();
    expect(primeiro.currentTime).toBe(Number.MAX_SAFE_INTEGER);
    // Ainda sem a duração, a mudança não conta.
    fireEvent.durationChange(primeiro);
    expect(primeiro.currentTime).toBe(Number.MAX_SAFE_INTEGER);
    Object.defineProperty(primeiro, "duration", { value: 2, configurable: true });
    fireEvent.durationChange(primeiro);
    Object.defineProperty(segundo, "duration", { value: 3, configurable: true });
    fireEvent.durationChange(segundo);
    // O segundo começa 500 ms depois: a linha vai até 3,5 s.
    expect(within(grade).getByText("0,00 s de 3,50 s")).toBeInTheDocument();
    expect(primeiro.currentTime).toBe(0);
    // Outra mudança de duração depois da medida é ignorada.
    Object.defineProperty(primeiro, "duration", { value: 9, configurable: true });
    fireEvent.durationChange(primeiro);
    expect(within(grade).getByText("0,00 s de 3,50 s")).toBeInTheDocument();
  });

  it("toca até o fim e recomeça do começo da linha", async () => {
    const usuario = userEvent.setup();
    let relogio = 0;
    const pedidos: FrameRequestCallback[] = [];
    vi.spyOn(performance, "now").mockImplementation(() => relogio);
    vi.stubGlobal("requestAnimationFrame", (passo: FrameRequestCallback) => pedidos.push(passo));
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
    await montarSistema(rotasGrade([videoSaida(1, "disponivel", -300)]), { historico: [RESULTADO] });
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    comDuracao(await within(grade).findByLabelText("Ângulo 1"), 1);
    expect(within(grade).getByText("-0,30 s de 0,70 s")).toBeInTheDocument();
    await usuario.click(within(grade).getByRole("button", { name: "Tocar os vídeos" }));
    await waitFor(() => {
      expect(pedidos.length).toBeGreaterThan(0);
    });
    relogio += 5000;
    pedidos.shift()?.(relogio);
    await waitFor(() => {
      expect(within(grade).getByRole("button", { name: "Tocar os vídeos" })).toBeInTheDocument();
    });
    expect(within(grade).getByText("0,70 s de 0,70 s")).toBeInTheDocument();
    await usuario.click(within(grade).getByRole("button", { name: "Tocar os vídeos" }));
    expect(within(grade).getByText("-0,30 s de 0,70 s")).toBeInTheDocument();
  });

  it("o titular ajusta, desfaz e salva o deslocamento; valor inválido e falha da API", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      rotasGrade(DOIS, {
        [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: [
          { status: 200, corpo: sessao(DOIS) },
          { status: 200, corpo: sessao([videoSaida(1), videoSaida(2, "disponivel", 566.667)]) },
        ],
        [`PATCH /api/v1/dojos/${A}/videos/${videoSaida(2).id}`]: [
          problema(409, "video-indisponivel"),
          { status: 200, corpo: videoSaida(2, "disponivel", 566.667) },
        ],
      }),
      { historico: [RESULTADO] },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    const ajuste = await within(grade).findByRole("group", { name: "Deslocamento do ângulo 2" });
    const campo = within(ajuste).getByLabelText("Deslocamento, em ms");
    const salvar = within(ajuste).getByRole("button", { name: "Salvar o deslocamento" });
    expect(campo).toHaveValue("500");
    expect(salvar).toBeDisabled();
    await usuario.click(within(ajuste).getByRole("button", { name: "+100 ms" }));
    await usuario.click(within(ajuste).getByRole("button", { name: "−1 quadro" }));
    expect(campo).toHaveValue("566.667");
    expect(within(grade).getByText(/deslocamento de 567 ms/)).toBeInTheDocument();
    await usuario.click(within(ajuste).getByRole("button", { name: "Desfazer" }));
    expect(campo).toHaveValue("500");
    // Fora dos 10 minutos: a tela recusa sem chamar a API.
    await usuario.clear(campo);
    await usuario.type(campo, "700000");
    expect(within(ajuste).getByRole("alert")).toHaveTextContent("Use um número entre −600.000 e 600.000 ms.");
    expect(salvar).toBeDisabled();
    await usuario.clear(campo);
    await usuario.type(campo, "566,667");
    await usuario.click(salvar);
    expect(await within(ajuste).findByText("O vídeo não está na situação exigida.")).toBeInTheDocument();
    await usuario.click(salvar);
    expect(await within(grade).findByText("Deslocamento salvo.")).toBeInTheDocument();
    const pedidos = chamadas.filter((c) => c.metodo === "PATCH");
    expect(pedidos.map((c) => c.corpo)).toEqual([{ deslocamento_ms: 566.667 }, { deslocamento_ms: 566.667 }]);
    // Os botões não passam do limite de 10 minutos.
    const primeiro = within(grade).getByRole("group", { name: "Deslocamento do ângulo 1" });
    const campo1 = within(primeiro).getByLabelText("Deslocamento, em ms");
    await usuario.clear(campo1);
    await usuario.type(campo1, "599500");
    await usuario.click(within(primeiro).getByRole("button", { name: "+1 s" }));
    expect(campo1).toHaveValue("600000");
    await usuario.click(within(primeiro).getByRole("button", { name: "−1 s" }));
    await usuario.click(within(primeiro).getByRole("button", { name: "−100 ms" }));
    await usuario.click(within(primeiro).getByRole("button", { name: "+1 quadro" }));
    expect(campo1).toHaveValue("598933.333");
  });

  it("com 4 vídeos (o descartado conta), o titular não vê o adicionar; no treino também", async () => {
    const quatro = [videoSaida(1), videoSaida(2), videoSaida(3, "descartado"), videoSaida(4)];
    const { unmount } = await montarSistema(rotasGrade(quatro), { historico: [RESULTADO] });
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(grade).findByText("A sessão já tem o máximo de 4 vídeos.")).toBeInTheDocument();
    expect(within(grade).queryByRole("group", { name: "Adicionar outro ângulo à sessão" })).toBeNull();
    unmount();
    // O expirado não conta: ainda cabe outro ângulo.
    const comExpirado = [videoSaida(1), videoSaida(2), videoSaida(3, "expirado"), videoSaida(4)];
    await montarSistema(
      rotasGrade(comExpirado, {
        [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: {
          status: 200,
          corpo: { ...sessao(comExpirado), tipo: "treino" },
        },
      }),
      { historico: [RESULTADO] },
    );
    const outra = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(outra).findByRole("group", { name: "Adicionar outro ângulo à sessão" })).toBeInTheDocument();
    expect(within(outra).queryByText("A sessão já tem o máximo de 4 vídeos.")).toBeNull();
  });
});

describe("outro ângulo da sessão", () => {
  let envios: { metodo: string | undefined; url: string }[];
  const revogarAngulo = vi.fn();

  beforeEach(() => {
    roteiro.tempos = [0, 40, 40, 80, 120];
    envios = [];
    URL.createObjectURL = vi.fn(() => "blob:angulo");
    URL.revokeObjectURL = revogarAngulo;
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (url === "/api/v1/objetos/pose") {
          return Promise.resolve(new Response(NDJSON));
        }
        envios.push({ metodo: init?.method, url });
        return Promise.resolve(new Response(null, { status: 200 }));
      }),
    );
  });

  const NOVO = videoSaida(7);
  const rotasAngulo = (extra: Record<string, unknown> = {}) => ({
    ...rotasLuta(),
    [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: [
      { status: 200, corpo: sessao([]) },
      { status: 200, corpo: sessao([NOVO]) },
    ],
    [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/videos`]: {
      status: 201,
      corpo: {
        video: NOVO,
        envio: { url: "http://localhost/envio/x", metodo: "PUT", expira_em: "2026-12-19T11:00:00Z" },
      },
    },
    [`POST /api/v1/dojos/${A}/videos/${NOVO.id}/concluir`]: { status: 200, corpo: NOVO },
    [`GET /api/v1/dojos/${A}/videos/${NOVO.id}/url`]: urlVideo(7),
    ...extra,
  });

  it("mede o vídeo no navegador, envia com a declaração e atualiza a grade", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(rotasAngulo(), { historico: [RESULTADO] });
    const grupo = await screen.findByRole("group", { name: "Adicionar outro ângulo à sessão" });
    const enviar = within(grupo).getByRole("button", { name: "Medir e enviar o vídeo" });
    expect(enviar).toBeDisabled();
    await usuario.upload(
      within(grupo).getByLabelText("Vídeo (MP4 ou WebM)"),
      new File([new Uint8Array([1, 2, 3])], "angulo.webm", { type: "video/webm" }),
    );
    expect(enviar).toBeDisabled();
    await usuario.click(within(grupo).getByRole("checkbox", { name: "Li e aceito a declaração (versão 1.0)" }));
    await usuario.click(enviar);
    expect(await within(grupo).findByText("Vídeo enviado para a sessão.")).toBeInTheDocument();
    expect(await screen.findByLabelText("Ângulo 1")).toHaveAttribute("src", "/api/v1/objetos/video-7");
    expect(chamadas.find((c) => c.caminho.endsWith(`/sessoes/${SESSAO}/videos`))?.corpo).toMatchObject({
      tamanho_bytes: 3,
      tipo_midia: "video/webm",
      largura: 1280,
      altura: 720,
      fps: 25,
      declaracao_terceiros: "1.0",
    });
    expect(envios).toEqual([{ metodo: "PUT", url: "http://localhost/envio/x" }]);
    expect(revogarAngulo).toHaveBeenCalledWith("blob:angulo");
  });

  it("sem fps medido não envia; tipo errado e erro da API aparecem", async () => {
    roteiro.tempos = [0];
    const usuario = userEvent.setup({ applyAccept: false });
    await montarSistema(
      rotasAngulo({ [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/videos`]: problema(403, "consentimento-ausente") }),
      { historico: [RESULTADO] },
    );
    const grupo = await screen.findByRole("group", { name: "Adicionar outro ângulo à sessão" });
    const campo = within(grupo).getByLabelText("Vídeo (MP4 ou WebM)");
    await usuario.upload(campo, new File([new Uint8Array([1])], "a.mov", { type: "video/quicktime" }));
    expect(within(grupo).getByText("Só vídeos MP4 ou WebM podem ser enviados.")).toBeInTheDocument();
    await usuario.upload(campo, new File([new Uint8Array([1])], "a.mp4", { type: "video/mp4" }));
    await usuario.click(within(grupo).getByRole("checkbox", { name: /^Li e aceito/ }));
    await usuario.click(within(grupo).getByRole("button", { name: "Medir e enviar o vídeo" }));
    expect(await within(grupo).findByText(/não deu para medir os quadros por segundo/)).toBeInTheDocument();

    roteiro.tempos = [0, 40, 80];
    await usuario.click(within(grupo).getByRole("button", { name: "Medir e enviar o vídeo" }));
    expect(await within(grupo).findByText("Falta o consentimento de serviço vigente neste dojo.")).toBeInTheDocument();
    expect(envios).toHaveLength(0);
  });

  it("termos indisponíveis pedem nova tentativa", async () => {
    await montarSistema(rotasAngulo({ "GET /api/v1/termos": problema(500, "erro-interno") }), {
      historico: [RESULTADO],
    });
    const grupo = await screen.findByRole("group", { name: "Adicionar outro ângulo à sessão" });
    expect(await within(grupo).findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });
});

describe("análise por ângulo da luta (F08-04b)", () => {
  const BYTES = new TextEncoder().encode("modelo de teste").buffer;
  const ARQUIVO = new File([new Uint8Array([4, 2])], "angulo2.webm", { type: "video/webm" });
  const OUTRO = new File([new Uint8Array([7])], "outro.webm", { type: "video/webm" });
  let MODELO: ModeloConfig;
  let CONFIG: Config;
  let SHA_ARQUIVO: string;
  const revogar = vi.fn();

  beforeEach(async () => {
    MODELO = {
      nome: "yolo26n-pose",
      url: "/modelo/m.onnx",
      sha256: hex(await crypto.subtle.digest("SHA-256", BYTES)),
      origemSha256: null,
    };
    CONFIG = { ...CONFIG_DEV, modelo: MODELO };
    SHA_ARQUIVO = hex(await crypto.subtle.digest("SHA-256", await ARQUIVO.arrayBuffer()));
    SocketFalso.criados = [];
    roteiro.tempos = [0, 40, 80];
    roteiro.falhaNoQuadro = false;
    vi.stubGlobal("WebSocket", SocketFalso);
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url === MODELO.url) {
          return Promise.resolve(new Response(BYTES));
        }
        if (url === "/api/v1/objetos/pose") {
          return Promise.resolve(new Response(NDJSON));
        }
        return Promise.resolve(new Response(null, { status: 200 }));
      }),
    );
    URL.createObjectURL = vi.fn(() => "blob:angulo");
    URL.revokeObjectURL = revogar;
  });

  const itemAnalise = (id: string, n: number, extra: Record<string, unknown> = {}) => ({
    id,
    video_id: videoSaida(n).id,
    pose_id: `40000000-0000-0000-0000-00000000000${String(n)}`,
    esquema: "match-analysis.v1",
    substitui_id: null,
    lados_invertidos: false,
    criada_em: `2026-12-19T11:0${String(n)}:00Z`,
    ...extra,
  });
  const rotasAngulos = (corpos: unknown[], extra: Record<string, unknown> = {}, papel = "kendoca") => {
    const rotas: Record<string, unknown> = {
      ...rotasLuta(),
      ...base(papel),
      [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documentoLuta()),
      [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: corpos.map((corpo) => ({ status: 200, corpo })),
      ...extra,
    };
    for (const n of [1, 2, 3, 7]) {
      rotas[`GET /api/v1/dojos/${A}/videos/${videoSaida(n).id}/url`] = urlVideo(n * 10);
    }
    return rotas as Parameters<typeof montarSistema>[0];
  };
  const prepararMotor = async (usuario: ReturnType<typeof userEvent.setup>, painel: HTMLElement) => {
    await usuario.click(within(painel).getByRole("button", { name: "Preparar o motor" }));
    expect(await within(painel).findByText("CPU (WebAssembly), mais lento")).toBeInTheDocument();
  };

  it("cada ângulo mostra a sua análise vigente, com os lados, o link e a correção para o titular", async () => {
    const usuario = userEvent.setup();
    const analises = [
      itemAnalise(ANALISE, 1),
      itemAnalise(ORIGINAL, 2),
      itemAnalise(NOVA, 2, { substitui_id: ORIGINAL, lados_invertidos: true, criada_em: "2026-12-19T11:09:00Z" }),
    ];
    const { unmount } = await montarSistema(
      rotasAngulos([sessao([videoSaida(1), videoSaida(2), videoSaida(3)], analises)]),
      { historico: [RESULTADO], config: CONFIG },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(grade).findByText("É a análise aberta nesta tela.")).toBeInTheDocument();
    expect(within(grade).getByText("Analisado · Aka e Shiro trocados pela correção")).toBeInTheDocument();
    expect(within(grade).getByText("Analisado · Aka e Shiro como o rastreamento decidiu")).toBeInTheDocument();
    expect(within(grade).getByRole("link", { name: "Ver a análise deste ângulo" })).toHaveAttribute(
      "href",
      `/dojo/${A}/analises/${NOVA}`,
    );
    // A correção da análise aberta fica acima da grade; na grade, só a do outro ângulo.
    expect(within(grade).getAllByRole("button", { name: "Corrigir Aka e Shiro" })).toHaveLength(1);
    expect(within(grade).getByText("Este ângulo ainda não foi analisado.")).toBeInTheDocument();
    expect(within(grade).getByText(/conta no painel pela análise fundida/)).toBeInTheDocument();

    // Abrir e fechar o painel do ângulo sem analisar; enquanto aberto, os outros ângulos esperam.
    const analisarEste = within(grade).getByRole("button", { name: "Analisar este ângulo" });
    await usuario.click(analisarEste);
    const painel = within(grade).getByRole("group", { name: "Analisar o ângulo 3" });
    expect(analisarEste).toBeDisabled();
    expect(within(painel).getByRole("button", { name: "Analisar" })).toBeDisabled();
    await usuario.click(within(painel).getByRole("button", { name: "Fechar" }));
    expect(within(grade).queryByRole("group", { name: "Analisar o ângulo 3" })).toBeNull();
    expect(analisarEste).toBeEnabled();
    unmount();

    // Quem tem o compartilhamento vê a situação de cada ângulo, sem analisar nem corrigir.
    const professor = await montarSistema(
      rotasAngulos([sessao([videoSaida(1), videoSaida(2), videoSaida(3)], analises)], {}, "professor"),
      { historico: [RESULTADO], config: CONFIG },
    );
    const gradeProfessor = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(gradeProfessor).findByText("Este ângulo ainda não foi analisado.")).toBeInTheDocument();
    expect(within(gradeProfessor).queryByRole("button", { name: "Analisar este ângulo" })).toBeNull();
    expect(within(gradeProfessor).queryByRole("button", { name: "Corrigir Aka e Shiro" })).toBeNull();
    expect(within(gradeProfessor).getByRole("link", { name: "Ver a análise deste ângulo" })).toBeInTheDocument();
    professor.unmount();

    // No treino, a grade não mostra a situação por ângulo.
    await montarSistema(rotasAngulos([sessao([videoSaida(1), videoSaida(2)], [], "treino")]), {
      historico: [RESULTADO],
      config: CONFIG,
    });
    const gradeTreino = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(gradeTreino).findByLabelText("Ângulo 2")).toBeInTheDocument();
    expect(within(gradeTreino).queryByText("Este ângulo ainda não foi analisado.")).toBeNull();
  });

  it("confere o arquivo pelo SHA-256, processa a pose, envia ligada ao vídeo e atualiza a situação", async () => {
    const usuario = userEvent.setup();
    const segundo = { ...videoSaida(2), sha256: SHA_ARQUIVO };
    const antes = sessao([videoSaida(1), segundo], [itemAnalise(ANALISE, 1)]);
    const depois = sessao([videoSaida(1), segundo], [itemAnalise(ANALISE, 1), itemAnalise(NOVA, 2)]);
    const { chamadas } = await montarSistema(
      rotasAngulos([antes, depois], {
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/poses`]: { status: 201, corpo: { id: POSE } },
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analises`]: { status: 202, corpo: tarefa() },
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: { status: 200, corpo: tarefa() },
      }),
      { historico: [RESULTADO], config: CONFIG },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    await usuario.click(await within(grade).findByRole("button", { name: "Analisar este ângulo" }));
    const painel = within(grade).getByRole("group", { name: "Analisar o ângulo 2" });
    await prepararMotor(usuario, painel);
    const campo = within(painel).getByLabelText("Arquivo do vídeo deste ângulo");

    await usuario.upload(campo, OUTRO);
    await usuario.click(within(painel).getByRole("button", { name: "Analisar" }));
    expect(await within(painel).findByText("Este arquivo não é o vídeo enviado para este ângulo.")).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho.endsWith("/poses"))).toBe(false);

    await usuario.upload(campo, ARQUIVO);
    await usuario.click(within(painel).getByRole("button", { name: "Analisar" }));
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    const poses = chamadas.find((c) => c.metodo === "POST" && c.caminho.endsWith(`/sessoes/${SESSAO}/poses`));
    expect(poses?.consulta).toBe(`video_id=${segundo.id}`);
    expect(
      chamadas.find((c) => c.metodo === "POST" && c.caminho.endsWith(`/sessoes/${SESSAO}/analises`))?.corpo,
    ).toMatchObject({ pose_id: POSE });
    expect(revogar).toHaveBeenCalledWith("blob:angulo");

    SocketFalso.criados[0].receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "concluida", analise_id: NOVA }) });
    await waitFor(() => {
      expect(within(grade).queryByRole("group", { name: "Analisar o ângulo 2" })).toBeNull();
    });
    expect(within(grade).getAllByText("Analisado · Aka e Shiro como o rastreamento decidiu")).toHaveLength(2);
    expect(within(grade).getByRole("link", { name: "Ver a análise deste ângulo" })).toHaveAttribute(
      "href",
      `/dojo/${A}/analises/${NOVA}`,
    );
    expect(within(grade).getByText(/conta no painel pela análise fundida/)).toBeInTheDocument();
  });

  it("logo depois de enviar outro ângulo, analisa com o mesmo arquivo, sem escolher de novo", async () => {
    const usuario = userEvent.setup();
    const NOVO = videoSaida(7);
    const { chamadas } = await montarSistema(
      rotasAngulos([sessao([]), sessao([NOVO])], {
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/videos`]: {
          status: 201,
          corpo: {
            video: NOVO,
            envio: { url: "http://localhost/envio/x", metodo: "PUT", expira_em: "2026-12-19T11:00:00Z" },
          },
        },
        [`POST /api/v1/dojos/${A}/videos/${NOVO.id}/concluir`]: { status: 200, corpo: NOVO },
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/poses`]: { status: 201, corpo: { id: POSE } },
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analises`]: { status: 202, corpo: tarefa() },
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: { status: 200, corpo: tarefa() },
      }),
      { historico: [RESULTADO], config: CONFIG },
    );
    const grupo = await screen.findByRole("group", { name: "Adicionar outro ângulo à sessão" });
    await usuario.upload(within(grupo).getByLabelText("Vídeo (MP4 ou WebM)"), ARQUIVO);
    await usuario.click(within(grupo).getByRole("checkbox", { name: /^Li e aceito/ }));
    await usuario.click(within(grupo).getByRole("button", { name: "Medir e enviar o vídeo" }));
    await usuario.click(await within(grupo).findByRole("button", { name: "Analisar este ângulo agora" }));

    const painel = await screen.findByRole("group", { name: "Analisar o ângulo 1" });
    expect(within(painel).queryByLabelText("Arquivo do vídeo deste ângulo")).toBeNull();
    await prepararMotor(usuario, painel);
    await usuario.click(within(painel).getByRole("button", { name: "Analisar" }));
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    expect(chamadas.find((c) => c.metodo === "POST" && c.caminho.endsWith(`/sessoes/${SESSAO}/poses`))?.consulta).toBe(
      `video_id=${NOVO.id}`,
    );
    expect(within(painel).queryByRole("button", { name: "Fechar" })).toBeNull();
  });

  it("falha do processamento e da tarefa aparecem no painel, que pode ser fechado", async () => {
    const usuario = userEvent.setup();
    const segundo = { ...videoSaida(2), sha256: SHA_ARQUIVO };
    await montarSistema(
      rotasAngulos([sessao([videoSaida(1), segundo], [itemAnalise(ANALISE, 1)])], {
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/poses`]: { status: 201, corpo: { id: POSE } },
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analises`]: { status: 202, corpo: tarefa() },
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: { status: 200, corpo: tarefa() },
      }),
      { historico: [RESULTADO], config: CONFIG },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    await usuario.click(await within(grade).findByRole("button", { name: "Analisar este ângulo" }));
    const painel = within(grade).getByRole("group", { name: "Analisar o ângulo 2" });
    await prepararMotor(usuario, painel);
    await usuario.upload(within(painel).getByLabelText("Arquivo do vídeo deste ângulo"), ARQUIVO);

    roteiro.falhaNoQuadro = true;
    await usuario.click(within(painel).getByRole("button", { name: "Analisar" }));
    expect(await within(painel).findByText("O processamento parou com erro. motor caiu")).toBeInTheDocument();

    roteiro.falhaNoQuadro = false;
    await usuario.click(within(painel).getByRole("button", { name: "Analisar" }));
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    SocketFalso.criados[0].receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "falhou", erro: "erro-interno" }) });
    expect(await within(painel).findByText("A análise parou por um erro do sistema.")).toBeInTheDocument();
    await usuario.click(within(painel).getByRole("button", { name: "Fechar" }));
    expect(within(grade).queryByRole("group", { name: "Analisar o ângulo 2" })).toBeNull();
  });

  it("sem o modelo configurado, o painel avisa que o motor não está disponível", async () => {
    const usuario = userEvent.setup();
    await montarSistema(rotasAngulos([sessao([videoSaida(1), videoSaida(2)], [itemAnalise(ANALISE, 1)])]), {
      historico: [RESULTADO],
    });
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    await usuario.click(await within(grade).findByRole("button", { name: "Analisar este ângulo" }));
    const painel = within(grade).getByRole("group", { name: "Analisar o ângulo 2" });
    expect(within(painel).getByRole("alert")).toBeInTheDocument();
    expect(within(painel).queryByRole("button", { name: "Analisar" })).toBeNull();
  });
});

describe("análise fundida dos ângulos (F08-05b)", () => {
  const FUNDIDA = "60000000-0000-0000-0000-0000000000f1";
  const V1 = videoSaida(1);
  const V2 = videoSaida(2, "disponivel", 500);
  const medida = (value: number | null, reason: string | null = null) => ({ value, reason, approximation: false });
  const daCamera = (camera_id: string, status: string, reason: string | null) => ({
    camera_id,
    status,
    reason,
    window: [10, 30],
    observed_frames: 18,
    impact_frame: 20,
    impact_ms: 1166.7,
    peak_velocity: 0.4,
    velocity_threshold: 0.2,
    technique: status === "VALIDO" ? "MEN" : null,
    technique_reason: null,
    technique_matches: status === "VALIDO" ? true : null,
    pillars: {
      target_impact: medida(0.8),
      fumikomi_sync: medida(null, "codigo_novo"),
      posture: medida(0.7),
      zanshin: null,
    },
    evaluation: null,
    pillars_valid: status === "VALIDO",
  });
  const candidato = (camera_id: string, time_ms: number) => ({
    camera_id,
    attacker_id: "AKA",
    strike_type: "MEN",
    frame: 20,
    time_ms,
    within_bounds: true,
  });
  const golpeFundido = (status: string, lado: string, impact_ms: number, extra: Record<string, unknown> = {}) => ({
    status,
    reason: null,
    impact_ms,
    attacker_id: lado,
    reference_technique: "MEN",
    technique: "MEN",
    technique_reason: null,
    trigger: candidato(V1.id, impact_ms),
    absorbed: [candidato(V2.id, impact_ms + 30)],
    num_cameras: 2,
    required_quorum: 2,
    valid_cameras: status === "VALIDO" ? 2 : 1,
    inconclusive_cameras: 0,
    pillars: { target_impact: 0.8, fumikomi_sync: null, posture: 0.75, zanshin: 0.6 },
    fumikomi_offset_ms: 40,
    joint_evaluation: null,
    joint_score: status === "VALIDO" ? 0.71 : null,
    pillars_valid: status === "VALIDO",
    cameras: [daCamera(V1.id, "VALIDO", null), daCamera(V2.id, status, status === "VALIDO" ? null : "oclusao")],
    ...extra,
  });
  const documentoFundido = (extra: Record<string, unknown> = {}) => ({
    schema_version: "fused-match-analysis.v1",
    profile: { key: "normal", version: 1, approved_at: "2026-12-01" },
    rules_version: "legado",
    flags: ["sem_imagem"],
    fusion: { profile_name: "normal", window_ms: 333.3, cooldown_ms: 666.7, velocity_threshold: 0.2 },
    cameras: [
      {
        camera_id: V1.id,
        label: "1",
        analysis_id: ANALISE,
        video_sha256: SHA,
        fps: 30,
        offset_ms: 0,
        frames: 60,
        sides_swapped: false,
      },
      {
        camera_id: V2.id,
        label: "2",
        analysis_id: ORIGINAL,
        video_sha256: SHA,
        fps: 30,
        offset_ms: 500,
        frames: 60,
        sides_swapped: true,
      },
    ],
    strikes: [
      golpeFundido("VALIDO", "AKA", 1200),
      golpeFundido("INCONCLUSIVO", "SHIRO", 2100, {
        reason: "quorum_depende_de_inconclusivas",
        technique: null,
        technique_reason: "empate_de_tecnica",
        inconclusive_cameras: 1,
      }),
    ],
    counts: { VALIDO: 1, INVALIDO: 0, INCONCLUSIVO: 1 },
    ...extra,
  });
  const daSessao = (id: string, n: number | null, extra: Record<string, unknown> = {}) => ({
    id,
    video_id: n === null ? null : videoSaida(n).id,
    pose_id: n === null ? null : `40000000-0000-0000-0000-00000000000${String(n)}`,
    esquema: n === null ? "fused-match-analysis.v1" : "match-analysis.v1",
    substitui_id: null,
    lados_invertidos: false,
    criada_em: `2026-12-19T11:0${String(n ?? 5)}:00Z`,
    ...extra,
  });
  const ANGULOS = [daSessao(ANALISE, 1), daSessao(ORIGINAL, 2)];
  const rotasFundida = (corpos: unknown[], extra: Record<string, unknown> = {}, papel = "kendoca") => {
    const rotas: Record<string, unknown> = {
      ...base(papel),
      [`GET /api/v1/dojos/${A}/analises/${FUNDIDA}`]: analise(documentoFundido(), {
        id: FUNDIDA,
        esquema: "fused-match-analysis.v1",
        video_id: null,
        pose_id: null,
      }),
      [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise(documentoLuta()),
      [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: corpos.map((corpo) => ({ status: 200, corpo })),
      ...extra,
    };
    for (const n of [1, 2]) {
      rotas[`GET /api/v1/dojos/${A}/videos/${videoSaida(n).id}/url`] = urlVideo(n * 10);
    }
    return rotas as Parameters<typeof montarSistema>[0];
  };
  const comDuracao = (video: HTMLElement, segundos: number) => {
    Object.defineProperty(video, "duration", { value: segundos, configurable: true });
    fireEvent.loadedMetadata(video);
  };

  const rolar = vi.fn();

  beforeEach(() => {
    SocketFalso.criados = [];
    vi.stubGlobal("WebSocket", SocketFalso);
    Element.prototype.scrollIntoView = rolar;
  });

  it("lê a fundida, conta por lado e acha a vigente e a desatualizada", () => {
    const documento = lerFundido(documentoFundido());
    expect(documento?.cameras).toHaveLength(2);
    expect(lerFundido(documentoLuta())).toBeNull();
    expect(lerDocumento(documentoFundido())).toBeNull();
    expect(contagemFundidaPorLado(documento as DocumentoFundido)).toEqual({
      AKA: { VALIDO: 1, INVALIDO: 0, INCONCLUSIVO: 0 },
      SHIRO: { VALIDO: 0, INVALIDO: 0, INCONCLUSIVO: 1 },
    });

    const antiga = daSessao("f0", null);
    const nova = daSessao(FUNDIDA, null, { substitui_id: "f0" });
    type Item = Parameters<typeof fundidaVigente>[0][number];
    const lista = [...ANGULOS, antiga, nova] as Item[];
    expect(fundidaVigente(lista)?.id).toBe(FUNDIDA);
    expect(fundidaVigente(ANGULOS as Item[])).toBeUndefined();

    const vigentes = new Map(lista.slice(0, 2).map((a) => [a.video_id ?? "", a]));
    const doc = documento as DocumentoFundido;
    type Video = Parameters<typeof fundidaDesatualizada>[2][number];
    expect(fundidaDesatualizada(doc, vigentes, [V1, V2] as Video[])).toBe(false);
    // Outro deslocamento salvo, outra análise vigente ou outro número de ângulos.
    expect(fundidaDesatualizada(doc, vigentes, [V1, { ...V2, deslocamento_ms: 600 }] as Video[])).toBe(true);
    const outraVigente = new Map(vigentes).set(V2.id, { ...(vigentes.get(V2.id) as Item), id: NOVA });
    expect(fundidaDesatualizada(doc, outraVigente, [V1, V2] as Video[])).toBe(true);
    expect(fundidaDesatualizada(doc, new Map([...vigentes].slice(0, 1)), [V1, V2] as Video[])).toBe(true);
  });

  it("fundida com um ângulo interrompido: o trecho no tempo do vídeo e a ressalva no golpe (#252)", async () => {
    const documento = documentoFundido();
    // O segundo ângulo está 500 ms adiante: o golpe de 1200 ms da grade é o instante 700 ms do vídeo dele.
    Object.assign(documento.cameras[1] as object, { interruptions: [{ start_ms: 100, end_ms: 650 }] });
    await montarSistema(
      rotasFundida([sessao([V1, V2], [...ANGULOS, daSessao(FUNDIDA, null)])], {
        [`GET /api/v1/dojos/${A}/analises/${FUNDIDA}`]: analise(documento, {
          id: FUNDIDA,
          esquema: "fused-match-analysis.v1",
          video_id: null,
          pose_id: null,
        }),
      }),
      { historico: [`/dojo/${A}/analises/${FUNDIDA}`] },
    );
    expect(await screen.findByText("O ângulo 2 ficou sem imagem de 0,1 s a 0,7 s do vídeo dele.")).toBeInTheDocument();
    expect(screen.getAllByText(/^Logo após uma interrupção no ângulo 2/)).toHaveLength(1);
    expect(screen.queryByText(/ângulo 1 ficou sem imagem/)).toBeNull();
  });

  it("tela da fundida: contagem, ângulos, golpes com o quórum e os motivos, e Ver nos vídeos", async () => {
    const usuario = userEvent.setup();
    await montarSistema(rotasFundida([sessao([V1, V2], [...ANGULOS, daSessao(FUNDIDA, null)])]), {
      historico: [`/dojo/${A}/analises/${FUNDIDA}`],
    });
    expect(await screen.findByRole("heading", { name: "Resultado da luta com 2 ângulos" })).toBeInTheDocument();
    expect(screen.getByText(/A análise usou só os pontos da pose/)).toBeInTheDocument();
    expect(screen.getByText(/não uma decisão de arbitragem\.$/)).toBeInTheDocument();
    // Sem exportação nem player de esqueleto nesta etapa (R5; F6).
    expect(screen.queryByRole("button", { name: /JSON/ })).toBeNull();
    expect(screen.queryByRole("group", { name: "Imagem do player" })).toBeNull();

    const contagem = screen.getByRole("table", { name: "Golpes por lado e veredito" });
    expect(
      within(contagem)
        .getAllByRole("columnheader")
        .map((c) => c.textContent),
    ).toEqual(["Lado", "Válido", "Inválido", "Inconclusivo"]);
    expect(within(contagem).getAllByRole("row")[1]).toHaveTextContent("Aka100");

    const angulos = screen.getByRole("region", { name: "Ângulos usados" });
    expect(within(angulos).getByText("deslocamento 500 ms")).toBeInTheDocument();
    expect(within(angulos).getByText("Aka e Shiro trocados pela correção")).toBeInTheDocument();
    expect(within(angulos).getAllByRole("link", { name: "Ver a análise deste ângulo" })[1]).toHaveAttribute(
      "href",
      `/dojo/${A}/analises/${ORIGINAL}`,
    );

    const golpes = screen.getByRole("region", { name: "Golpes da luta" });
    expect(within(golpes).getByText("Golpe 1: Men")).toBeInTheDocument();
    expect(within(golpes).getByText("Golpe 2: tipo não determinado")).toBeInTheDocument();
    expect(within(golpes).getByText("2 de 2 ângulos confirmaram; quórum 2")).toBeInTheDocument();
    expect(
      within(golpes).getByText("1 de 2 ângulos confirmaram; quórum 2 · 1 ângulos inconclusivos"),
    ).toBeInTheDocument();
    expect(within(golpes).getByText("Motivo: o quórum depende de ângulos inconclusivos")).toBeInTheDocument();
    expect(within(golpes).getByText("Técnica: os ângulos se dividiram entre técnicas")).toBeInTheDocument();
    expect(within(golpes).getAllByText("Nota conjunta 0,71")).toHaveLength(1);
    expect(within(golpes).getAllByText("Ângulo 2: Inconclusivo")).toHaveLength(1);
    expect(within(golpes).getAllByText("Motivo: o lutador ficou encoberto neste ângulo")).toHaveLength(1);
    // Motivo de pilar sem texto conhecido aparece como código, nunca como nota.
    expect(within(golpes).getAllByText(/motivo técnico: codigo_novo/).length).toBeGreaterThan(0);

    // Ver nos vídeos leva a grade ao instante comum do golpe.
    const grade = screen.getByRole("region", { name: "Vídeos da sessão" });
    comDuracao(await within(grade).findByLabelText("Ângulo 1"), 3);
    comDuracao(await within(grade).findByLabelText("Ângulo 2"), 3);
    expect(within(grade).getByText("0,00 s de 3,50 s")).toBeInTheDocument();
    await usuario.click(within(golpes).getByRole("button", { name: "Ver nos vídeos · 2,10 s" }));
    expect(within(grade).getByText("2,10 s de 3,50 s")).toBeInTheDocument();
    expect(rolar).toHaveBeenCalled();
    expect(within(grade).getByText("Esta é a análise fundida vigente.")).toBeInTheDocument();
    expect(within(grade).queryByText(/não reflete a grade atual/)).toBeNull();
    expect(within(grade).queryByRole("button", { name: /Analisar/ })).toBeNull();
  });

  it("o titular pede a fusão na grade, acompanha a tarefa e vê o link; a falha vira mensagem", async () => {
    const usuario = userEvent.setup();
    const antes = sessao([V1, V2], ANGULOS);
    const depois = sessao([V1, V2], [...ANGULOS, daSessao(FUNDIDA, null)]);
    const { chamadas } = await montarSistema(
      rotasFundida([antes, depois], {
        ...rotasLuta(),
        [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: [antes, depois].map((corpo) => ({ status: 200, corpo })),
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analise-fundida`]: [
          { status: 202, corpo: tarefa({ pose_id: null, total: 120 }) },
          problema(409, "angulos-insuficientes"),
        ],
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: { status: 200, corpo: tarefa({ pose_id: null }) },
      }),
      { historico: [RESULTADO] },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(grade).findByText(/conta no painel pela análise fundida/)).toBeInTheDocument();
    await usuario.click(within(grade).getByRole("button", { name: "Analisar a luta com todos os ângulos" }));
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    const pedido = chamadas.find((c) => c.metodo === "POST" && c.caminho.endsWith("/analise-fundida"));
    expect(pedido?.corpo).toEqual({ perfil: null });
    expect(within(grade).getByRole("button", { name: "Analisar a luta com todos os ângulos" })).toBeDisabled();
    SocketFalso.criados[0].receber({
      tipo: "tarefa",
      tarefa: tarefa({ situacao: "executando", progresso: 30, total: 120 }),
    });
    expect(await within(grade).findByText("30 de 120 quadros")).toBeInTheDocument();
    SocketFalso.criados[0].receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "concluida", analise_id: FUNDIDA }) });
    expect(await within(grade).findByText("Análise fundida concluída.")).toBeInTheDocument();
    expect(await within(grade).findByRole("link", { name: "Ver a análise fundida dos ângulos" })).toHaveAttribute(
      "href",
      `/dojo/${A}/analises/${FUNDIDA}`,
    );
    expect(within(grade).queryByRole("button", { name: /Analisar a luta/ })).toBeNull();
  });

  it("fundida desatualizada: aviso e Analisar de novo para o titular; a recusa vira mensagem", async () => {
    const usuario = userEvent.setup();
    const movido = { ...V2, deslocamento_ms: 800 };
    const corpo = sessao([V1, movido], [...ANGULOS, daSessao(FUNDIDA, null)]);
    const { unmount } = await montarSistema(
      rotasFundida([corpo], {
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analise-fundida`]: problema(409, "angulos-insuficientes"),
      }),
      { historico: [`/dojo/${A}/analises/${FUNDIDA}`] },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(grade).findByText(/não reflete a grade atual/)).toBeInTheDocument();
    await usuario.click(within(grade).getByRole("button", { name: "Analisar de novo" }));
    expect(
      await within(grade).findByText("A análise fundida precisa de 2 ou mais ângulos com análise."),
    ).toBeInTheDocument();
    unmount();

    // Quem tem o compartilhamento vê o aviso, sem pedir.
    await montarSistema(rotasFundida([corpo], {}, "professor"), { historico: [`/dojo/${A}/analises/${FUNDIDA}`] });
    const gradeProfessor = await screen.findByRole("region", { name: "Vídeos da sessão" });
    expect(await within(gradeProfessor).findByText(/não reflete a grade atual/)).toBeInTheDocument();
    expect(within(gradeProfessor).queryByRole("button", { name: "Analisar de novo" })).toBeNull();
  });

  it("a lista mostra a fundida como luta com os ângulos", async () => {
    await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/historico`]: {
          status: 200,
          corpo: [{ ...item(1), esquema: "fused-match-analysis.v1", angulos: 3 }, item(2)],
        },
      },
      { historico: [`/dojo/${A}/analises`] },
    );
    expect(await screen.findByRole("link", { name: /^Luta com 3 ângulos de/ })).toHaveAttribute(
      "href",
      `/dojo/${A}/analises/${item(1).analise_id}`,
    );
    expect(screen.getByRole("link", { name: /^Luta de/ })).toBeInTheDocument();
  });

  it("tarefa da fusão que falha ou é cancelada vira mensagem", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      rotasFundida([sessao([V1, V2], ANGULOS)], {
        ...rotasLuta(),
        [`GET /api/v1/dojos/${A}/sessoes/${SESSAO}`]: { status: 200, corpo: sessao([V1, V2], ANGULOS) },
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analise-fundida`]: { status: 202, corpo: tarefa() },
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: { status: 200, corpo: tarefa() },
      }),
      { historico: [RESULTADO] },
    );
    const grade = await screen.findByRole("region", { name: "Vídeos da sessão" });
    await usuario.click(await within(grade).findByRole("button", { name: "Analisar a luta com todos os ângulos" }));
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    SocketFalso.criados[0].receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "executando", total: null }) });
    expect(await within(grade).findByText("Analisando.")).toBeInTheDocument();
    SocketFalso.criados[0].receber({
      tipo: "tarefa",
      tarefa: tarefa({ situacao: "falhou", erro: "keypoints-indisponiveis" }),
    });
    expect(await within(grade).findByText("Os pontos da pose não estão mais disponíveis.")).toBeInTheDocument();
    // Pedir de novo acompanha a nova tarefa; a cancelada também vira mensagem.
    await usuario.click(within(grade).getByRole("button", { name: "Analisar a luta com todos os ângulos" }));
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(2);
    });
    SocketFalso.criados[1].receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "cancelada" }) });
    expect(await within(grade).findByText("A análise foi cancelada.")).toBeInTheDocument();
  });
});

describe("medirVideo", () => {
  it("mede largura, altura e fps, ignora quadros repetidos e encerra a fonte", async () => {
    const fonte = fonteFixa([0, 40, 40, 80]);
    const andamento: number[] = [];
    expect(await medirVideo(fonte, { aoAndar: (tempo) => andamento.push(tempo) })).toEqual({
      largura: 1280,
      altura: 720,
      fps: 25,
      quadros: 3,
    });
    expect(andamento).toEqual([0, 40, 80]);
    expect(fonte.encerrada).toBe(true);
    expect((await medirVideo(fonteFixa([]))).fps).toBeNull();
  });

  it("para quando cancelado, encerrando a fonte", async () => {
    const fonte = fonteFixa([0, 40]);
    const controle = new AbortController();
    controle.abort();
    await expect(medirVideo(fonte, { sinal: controle.signal })).rejects.toBeInstanceOf(Cancelado);
    expect(fonte.encerrada).toBe(true);
  });
});
