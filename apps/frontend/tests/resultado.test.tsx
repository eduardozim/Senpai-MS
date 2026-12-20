import type { PoseFrameV1 } from "@senpai/browser-engine";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { contagemPorLado, lerDocumento, marcadores, type DocumentoLuta } from "../src/analise/documento";
import { baixarKeypoints, indiceMaisProximo, lerNdjson, pontosVisiveis } from "../src/analise/keypoints";
import { criarCliente, ErroApi, SEM_CONEXAO } from "../src/api/cliente";
import { apiFalsa, montarSistema, PERFIL, problema } from "./apoio";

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
});

const URL_POSE = {
  status: 200,
  corpo: { url: "/api/v1/objetos/pose", metodo: "GET", expira_em: "2026-12-19T10:10:00Z" },
};
const urlVideo = (n: number) => ({
  status: 200,
  corpo: { url: `/api/v1/objetos/video-${String(n)}`, metodo: "GET", expira_em: "2026-12-19T10:10:00Z" },
});
const RESULTADO = `/dojo/${A}/analises/${ANALISE}`;

/** Contexto 2D falso: o jsdom não desenha. Guarda as linhas traçadas. */
function contextoFalso() {
  const linhas: number[] = [];
  const contexto = {
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(() => linhas.push(1)),
    stroke: vi.fn(),
    arc: vi.fn(),
    fill: vi.fn(),
    strokeStyle: "",
    fillStyle: "",
    lineWidth: 0,
  };
  return { contexto, linhas };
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

const instante = () => screen.getByText(/ s de 2\.00 s/).textContent;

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
    expect(primeiro).toHaveTextContent("Nota total 0.81 (mínimo para válido: 0.70)");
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

  it("sem vídeo enviado: esqueleto sobre fundo neutro, linha do tempo e quadro a quadro", async () => {
    const usuario = userEvent.setup();
    await montarSistema(rotasLuta(), { historico: [RESULTADO] });
    expect(await screen.findByText(/quadro 1 de 5/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Vídeo enviado" })).toBeDisabled();
    expect(screen.getByRole("radio", { name: "Só o esqueleto" })).toBeChecked();
    expect(screen.getByText(/O vídeo desta análise não foi enviado/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Vídeo analisado")).toBeNull();
    expect(desenho.linhas.length).toBeGreaterThan(0);

    await usuario.click(screen.getByRole("button", { name: "Ir para 1.00 s no vídeo" }));
    expect(instante()).toContain("1.00 s de 2.00 s · quadro 3 de 5");
    await usuario.click(screen.getByRole("button", { name: "Quadro seguinte" }));
    expect(instante()).toContain("1.50 s de 2.00 s · quadro 4 de 5");
    await usuario.click(screen.getByRole("button", { name: "Quadro anterior" }));
    expect(instante()).toContain("quadro 3 de 5");

    const player = screen.getByRole("group", { name: "Player do resultado" });
    player.focus();
    await usuario.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");
    expect(instante()).toContain("2.00 s de 2.00 s · quadro 5 de 5");
    await usuario.keyboard("{ArrowLeft}");
    expect(instante()).toContain("quadro 4 de 5");

    fireEvent.change(screen.getByRole("slider", { name: "Linha do tempo" }), { target: { value: "480" } });
    expect(instante()).toContain("0.48 s de 2.00 s · quadro 2 de 5");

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
      expect(instante()).toContain("1.00 s de 2.00 s");
    });
    avancar(1500);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Tocar" })).toBeInTheDocument();
    });
    expect(instante()).toContain("2.00 s de 2.00 s");
    await usuario.click(screen.getByRole("button", { name: "Tocar" }));
    expect(instante()).toContain("0.00 s de 2.00 s");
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
    expect(instante()).toContain("1.50 s de 2.00 s · quadro 4 de 5");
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
    expect(screen.getByText("A duração não bate: o arquivo tem 5.0 s e a análise, 2.0 s.")).toBeInTheDocument();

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
    expect(instante()).toContain("0.03 s de 2.00 s");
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
    expect(primeiro).toHaveTextContent("Em cena por 2.0 s; cadência de 30.0 golpes por minuto; 1 repetições contadas.");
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
    await usuario.click(within(primeiro).getByRole("button", { name: "Ir para 1.50 s no vídeo" }));
    expect(instante()).toContain("quadro 4 de 5");
    await usuario.click(within(primeiro).getByRole("button", { name: "Ir para 1.00 s no vídeo" }));
    expect(instante()).toContain("quadro 3 de 5");
    expect(within(primeiro).getByRole("button", { name: "Ir para 1.00 s no vídeo" })).toHaveTextContent("1.00 s · Men");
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
});

describe("lista das análises", () => {
  it("o kendoca vê a aba e a lista, com mais páginas", async () => {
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
      { historico: [`/dojo/${A}/analises`] },
    );
    expect(await screen.findByRole("heading", { name: "Análises" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Análises" })).toHaveAttribute("href", `/dojo/${A}/analises`);
    const links = screen.getAllByRole("link", { name: /^(Luta|Treino) de/ });
    expect(links).toHaveLength(20);
    expect(links[0]).toHaveAttribute("href", `/dojo/${A}/analises/${item(1).analise_id}`);
    expect(screen.getAllByText("2 válidos, 1 inválidos, 0 inconclusivos")).toHaveLength(19);
    expect(
      screen.getAllByText(/Ressalvas: A análise usou só os pontos da pose, sem a imagem do vídeo\. aviso_novo/),
    ).toHaveLength(19);
    await usuario.click(screen.getByRole("button", { name: "Carregar mais" }));
    await waitFor(() => {
      expect(screen.getAllByRole("link", { name: /^(Luta|Treino) de/ })).toHaveLength(21);
    });
    expect(chamadas.filter((c) => c.caminho.endsWith("/historico")).map((c) => c.consulta)).toEqual([
      "limite=20",
      `limite=20&antes=${encodeURIComponent(primeira[19]?.criada_em ?? "")}`,
    ]);
    expect(screen.queryByRole("button", { name: "Carregar mais" })).toBeNull();
  });

  it("lista vazia, falha, e professor sem a aba", async () => {
    const { unmount } = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: [] } },
      { historico: [`/dojo/${A}/analises`] },
    );
    expect(await screen.findByText(/Nenhuma análise ainda/)).toBeInTheDocument();
    unmount();

    const falha = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: problema(500, "erro-interno") },
      { historico: [`/dojo/${A}/analises`] },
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
    expect(screen.queryByRole("link", { name: "Análises" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Voltar para as análises" })).toBeNull();
  });
});
