import type { InferResult, PoseFrameV1, WorkerLike, WorkerRequest, WorkerResponse } from "@senpai/browser-engine";
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  cancelarTarefa,
  comprimir,
  criarSessao,
  ehTipoDeVideo,
  enviarPoses,
  enviarVideo,
  ndjson,
  pedirAnalise,
  type Tarefa,
} from "../src/analise/envio";
import type { FonteDeQuadros, PedidoDeQuadro, Quadro } from "../src/analise/processar";
import { Cancelado, medirTempo, processar } from "../src/analise/processar";
import { abrirSocket, acompanharTarefa, encerrada, type SocketLike } from "../src/analise/tarefa";
import { criarCliente, ErroApi, SEM_CONEXAO } from "../src/api/cliente";
import type { Config, ModeloConfig } from "../src/config";
import { hex } from "../src/motor/modelo";
import { apiFalsa, CONFIG_DEV, json, montarSistema, PERFIL, problema } from "./apoio";

// ---------------------------------------------------------------------------------------------------------------
// Peças de apoio
// ---------------------------------------------------------------------------------------------------------------

const SHA = "a".repeat(64);

function quadroPose(indice: number, tempoMs: number, pessoas = 1): PoseFrameV1 {
  return {
    schema_version: "pose.v1",
    source_id: "video-teste",
    frame_index: indice,
    timestamp_ms: tempoMs,
    image: { width: 4, height: 2 },
    model: { name: "yolo26n-pose", weights_sha256: SHA, runtime: "cpu", precision: "fp32", params: {} },
    persons: Array.from({ length: pessoas }, (_, i) => ({
      person_index: i,
      score: 0.9,
      bbox: [0, 0, 1, 1] as const,
      keypoints: [],
    })),
  };
}

const resultadoDe = (pedido: PedidoDeQuadro, pessoas = 1): InferResult => ({
  frame: quadroPose(pedido.frameIndex, pedido.timestampMs, pessoas),
  mode: "cpu",
  timings: { preprocessMs: 0, inferenceMs: 0, postprocessMs: 0 },
});

/** Fonte de quadros com tempos fixos; `pessoas` diz quantas pessoas cada quadro terá na inferência falsa. */
function fonteFixa(tempos: number[], duracaoMs: number | null = 1000) {
  const fila = [...tempos];
  const fonte: FonteDeQuadros & { encerrada: boolean } = {
    largura: 4,
    altura: 2,
    duracaoMs,
    encerrada: false,
    proximo: () => {
      const tempo = fila.shift();
      return Promise.resolve(tempo === undefined ? null : { tempoMs: tempo, pixels: new ArrayBuffer(32) });
    },
    encerrar: () => {
      fonte.encerrada = true;
    },
  };
  return fonte;
}

/** Fonte que só entrega o quadro quando o teste libera. */
function fonteComPortao(duracaoMs: number | null) {
  let liberar: ((quadro: Quadro | null) => void) | null = null;
  const fonte: FonteDeQuadros = {
    largura: 4,
    altura: 2,
    duracaoMs,
    proximo: () =>
      new Promise((fim) => {
        liberar = fim;
      }),
    encerrar: () => undefined,
  };
  return {
    fonte,
    esperando: () => liberar !== null,
    liberar: (quadro: Quadro | null) => {
      const fim = liberar;
      liberar = null;
      fim?.(quadro);
    },
  };
}

class SocketFalso implements SocketLike {
  static criados: SocketFalso[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((evento: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  enviadas: string[] = [];
  fechado = false;
  constructor(readonly url = "") {
    SocketFalso.criados.push(this);
  }
  send(dados: string): void {
    this.enviadas.push(dados);
  }
  close(): void {
    this.fechado = true;
    this.onclose?.();
  }
  receber(dados: unknown): void {
    this.onmessage?.({ data: typeof dados === "string" ? dados : JSON.stringify(dados) });
  }
}

const A = "10000000-0000-0000-0000-00000000000a";
const SESSAO = "30000000-0000-0000-0000-000000000001";
const POSE = "40000000-0000-0000-0000-000000000001";
const TAREFA = "50000000-0000-0000-0000-000000000001";
const ANALISE = "60000000-0000-0000-0000-000000000001";
const VIDEO = "70000000-0000-0000-0000-000000000001";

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

/** Cliente que guarda os pedidos inteiros (com cabeçalhos e corpo binário). */
function clienteQueGuarda(status: number, corpo: unknown) {
  const pedidos: Request[] = [];
  const cliente = criarCliente((entrada, init) => {
    pedidos.push(new Request(entrada, init));
    return Promise.resolve(json(status, corpo));
  }, "http://localhost");
  return { cliente, pedidos };
}

async function descomprimir(corpo: BufferSource): Promise<string> {
  const fluxo = new Response(corpo).body as ReadableStream<Uint8Array<ArrayBuffer>>;
  return new Response(fluxo.pipeThrough(new DecompressionStream("gzip"))).text();
}

// ---------------------------------------------------------------------------------------------------------------
// Processamento
// ---------------------------------------------------------------------------------------------------------------

describe("medirTempo", () => {
  it("sem intervalos positivos, não mede o fps", () => {
    expect(medirTempo([])).toEqual({ fps: null, lacunas: 0 });
    expect(medirTempo([0])).toEqual({ fps: null, lacunas: 0 });
    expect(medirTempo([5, 5])).toEqual({ fps: null, lacunas: 0 });
  });

  it("usa a mediana dos intervalos e conta as lacunas acima de 1,5 vez a mediana", () => {
    expect(medirTempo([0, 40, 80, 200])).toEqual({ fps: 25, lacunas: 1 });
    // Número par de intervalos: média dos dois do meio (30 e 40 → 35 ms).
    expect(medirTempo([0, 30, 70])).toEqual({ fps: 28.571, lacunas: 0 });
  });
});

describe("processar", () => {
  it("analisa cada quadro uma vez, em ordem, e mede o fps real", async () => {
    const fonte = fonteFixa([0, 40, 40, 80, 120]);
    const pedidos: PedidoDeQuadro[] = [];
    const aoAndar = vi.fn();
    const resultado = await processar(
      fonte,
      (pedido) => {
        pedidos.push(pedido);
        return Promise.resolve(resultadoDe(pedido, pedido.frameIndex === 1 ? 0 : 1));
      },
      { sourceId: "video-teste", aoAndar },
    );
    expect(pedidos.map((p) => [p.frameIndex, p.timestampMs, p.width, p.height, p.sourceId])).toEqual([
      [0, 0, 4, 2, "video-teste"],
      [1, 40, 4, 2, "video-teste"],
      [2, 80, 4, 2, "video-teste"],
      [3, 120, 4, 2, "video-teste"],
    ]);
    expect(resultado).toMatchObject({ largura: 4, altura: 2, comPessoa: 3, repetidos: 1, fps: 25, lacunas: 0 });
    expect(resultado.quadros).toHaveLength(4);
    expect(aoAndar).toHaveBeenLastCalledWith({ quadros: 4, comPessoa: 3, tempoMs: 120, duracaoMs: 1000, modo: "cpu" });
    expect(fonte.encerrada).toBe(true);
  });

  it("cancelado antes de começar, não pede quadro e encerra a fonte", async () => {
    const fonte = fonteFixa([0, 40]);
    const controle = new AbortController();
    controle.abort();
    const inferir = vi.fn();
    await expect(processar(fonte, inferir, { sourceId: "s", sinal: controle.signal })).rejects.toBeInstanceOf(
      Cancelado,
    );
    expect(inferir).not.toHaveBeenCalled();
    expect(fonte.encerrada).toBe(true);
  });

  it("cancelado enquanto espera o quadro, não analisa o quadro que chega depois", async () => {
    const { fonte, liberar } = fonteComPortao(null);
    const controle = new AbortController();
    const inferir = vi.fn();
    const promessa = processar(fonte, inferir, { sourceId: "s", sinal: controle.signal });
    controle.abort();
    liberar({ tempoMs: 0, pixels: new ArrayBuffer(32) });
    await expect(promessa).rejects.toThrow("processamento cancelado");
    expect(inferir).not.toHaveBeenCalled();
  });

  it("erro do motor encerra a fonte e sobe", async () => {
    const fonte = fonteFixa([0]);
    await expect(processar(fonte, () => Promise.reject(new Error("motor caiu")), { sourceId: "s" })).rejects.toThrow(
      "motor caiu",
    );
    expect(fonte.encerrada).toBe(true);
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Envio
// ---------------------------------------------------------------------------------------------------------------

describe("envio", () => {
  it("aceita só MP4 e WebM", () => {
    expect(ehTipoDeVideo("video/mp4")).toBe(true);
    expect(ehTipoDeVideo("video/webm")).toBe(true);
    expect(ehTipoDeVideo("video/quicktime")).toBe(false);
  });

  it("NDJSON com um quadro por linha, comprimido com gzip", async () => {
    const quadros = [quadroPose(0, 0), quadroPose(1, 40)];
    const texto = await ndjson(quadros).text();
    expect(texto.split("\n")).toEqual([JSON.stringify(quadros[0]), JSON.stringify(quadros[1]), ""]);
    expect(await descomprimir(await comprimir(ndjson(quadros)))).toBe(texto);
  });

  it("cria a sessão do tipo pedido e cancela a tarefa", async () => {
    const api = apiFalsa({
      [`POST /api/v1/dojos/${A}/sessoes`]: { status: 201, corpo: { id: SESSAO } },
      [`POST /api/v1/dojos/${A}/tarefas/${TAREFA}/cancelar`]: { status: 202, corpo: tarefa() },
    });
    const cliente = criarCliente(api.buscar, "http://localhost");
    await expect(criarSessao(cliente, A, "treino")).resolves.toBe(SESSAO);
    // O lado só vai na luta (#194); no treino, sempre nulo.
    await criarSessao(cliente, A, "treino", "AKA");
    await criarSessao(cliente, A, "luta", "AKA");
    await cancelarTarefa(cliente, A, TAREFA);
    expect(api.chamadas.map((c) => [c.metodo, c.corpo])).toEqual([
      ["POST", { tipo: "treino", inicio: null, lado: null }],
      ["POST", { tipo: "treino", inicio: null, lado: null }],
      ["POST", { tipo: "luta", inicio: null, lado: "AKA" }],
      ["POST", undefined],
    ]);
  });

  it("envia os keypoints em NDJSON com gzip, com o vídeo quando houver", async () => {
    const { cliente, pedidos } = clienteQueGuarda(201, { id: POSE });
    const quadros = [quadroPose(0, 0)];
    await expect(enviarPoses(cliente, A, SESSAO, quadros, VIDEO)).resolves.toBe(POSE);
    await enviarPoses(cliente, A, SESSAO, quadros, null);
    const [comVideo, semVideo] = pedidos as [Request, Request];
    expect(new URL(comVideo.url).pathname).toBe(`/api/v1/dojos/${A}/sessoes/${SESSAO}/poses`);
    expect(new URL(comVideo.url).searchParams.get("video_id")).toBe(VIDEO);
    expect(new URL(semVideo.url).searchParams.has("video_id")).toBe(false);
    expect(comVideo.headers.get("content-type")).toBe("application/x-ndjson");
    expect(comVideo.headers.get("content-encoding")).toBe("gzip");
    expect(await descomprimir(await comVideo.arrayBuffer())).toBe(`${JSON.stringify(quadros[0])}\n`);
  });

  it("pede a análise com a Idempotency-Key e o perfil padrão", async () => {
    const { cliente, pedidos } = clienteQueGuarda(202, tarefa());
    await expect(pedirAnalise(cliente, A, SESSAO, POSE, "chave-1")).resolves.toMatchObject({ id: TAREFA });
    const pedido = pedidos[0];
    expect(pedido.headers.get("idempotency-key")).toBe("chave-1");
    expect(await pedido.json()).toEqual({ pose_id: POSE, perfil: null, modalidade: null, trechos_ms: null });
  });

  describe("enviarVideo", () => {
    const arquivo = new File([new Uint8Array([1, 2, 3])], "luta.webm", { type: "video/webm" });
    const video = { arquivo, tipo: "video/webm" as const, largura: 640, altura: 360, fps: 29.97, declaracao: "1.0" };
    const rotas = () => ({
      [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/videos`]: {
        status: 201,
        corpo: {
          video: { id: VIDEO },
          envio: { url: "http://localhost/envio/abc", metodo: "PUT", expira_em: "2026-12-19T11:00:00Z" },
        },
      },
      [`POST /api/v1/dojos/${A}/videos/${VIDEO}/concluir`]: { status: 200, corpo: { id: VIDEO } },
    });

    it("declara com o SHA-256, envia pela URL temporária e conclui", async () => {
      const api = apiFalsa(rotas());
      const buscar = vi.fn(() => Promise.resolve(new Response(null, { status: 200 })));
      await expect(enviarVideo(criarCliente(api.buscar, "http://localhost"), A, SESSAO, video, buscar)).resolves.toBe(
        VIDEO,
      );
      const sha = hex(await crypto.subtle.digest("SHA-256", new Uint8Array([1, 2, 3])));
      expect(api.chamadas[0]?.corpo).toEqual({
        sha256: sha,
        tamanho_bytes: 3,
        tipo_midia: "video/webm",
        largura: 640,
        altura: 360,
        fps: 29.97,
        declaracao_terceiros: "1.0",
      });
      expect(buscar).toHaveBeenCalledWith(
        "http://localhost/envio/abc",
        expect.objectContaining({ method: "PUT", body: arquivo, headers: { "Content-Type": "video/webm" } }),
      );
      expect(api.chamadas.map((c) => c.caminho)).toEqual([
        `/api/v1/dojos/${A}/sessoes/${SESSAO}/videos`,
        `/api/v1/dojos/${A}/videos/${VIDEO}/concluir`,
      ]);
    });

    it.each([
      ["com código", () => Promise.resolve(json(413, { codigo: "video-grande" })), 413, "video-grande"],
      ["sem corpo legível", () => Promise.resolve(new Response("x", { status: 500 })), 500, "erro-http"],
      ["sem rede", () => Promise.reject(new TypeError("Failed to fetch")), 0, SEM_CONEXAO],
    ])("falha no envio do arquivo (%s) vira ErroApi e não conclui", async (_caso, buscar, status, codigo) => {
      const api = apiFalsa(rotas());
      const erro = await enviarVideo(criarCliente(api.buscar, "http://localhost"), A, SESSAO, video, buscar).catch(
        (e: unknown) => e,
      );
      expect(erro).toBeInstanceOf(ErroApi);
      expect(erro).toMatchObject({ status, codigo });
      expect(api.chamadas).toHaveLength(1);
    });
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Acompanhamento da tarefa
// ---------------------------------------------------------------------------------------------------------------

describe("acompanharTarefa", () => {
  beforeEach(() => {
    SocketFalso.criados = [];
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  const iniciar = (consultar: () => Promise<Tarefa>, abrir: () => SocketLike = () => new SocketFalso()) => {
    const aoMudar = vi.fn<(tarefa: Tarefa) => void>();
    const aoFalhar = vi.fn();
    const parar = acompanharTarefa({
      dojoId: A,
      tarefaId: TAREFA,
      abrir,
      consultar,
      aoMudar,
      aoFalhar,
      intervaloMs: 50,
    });
    return { aoMudar, aoFalhar, parar };
  };

  it("assina pelo WebSocket, recebe as mudanças e para no fim", async () => {
    const consultar = vi.fn(() => Promise.resolve(tarefa()));
    const { aoMudar } = iniciar(consultar);
    const socket = SocketFalso.criados[0];
    socket.onopen?.();
    expect(JSON.parse(socket.enviadas[0])).toEqual({ assinar: { dojo_id: A, tarefa_id: TAREFA } });
    await waitFor(() => {
      expect(aoMudar).toHaveBeenCalledWith(tarefa());
    });
    socket.receber("não é JSON");
    socket.receber({ tipo: "tarefa", tarefa: tarefa({ id: "outra" }) });
    socket.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "executando", progresso: 3, total: 10 }) });
    socket.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "concluida", analise_id: ANALISE }) });
    socket.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "executando" }) });
    expect(aoMudar.mock.calls.map(([t]) => t.situacao)).toEqual(["pendente", "executando", "concluida"]);
    expect(socket.fechado).toBe(true);
    expect(consultar).toHaveBeenCalledTimes(1);
  });

  it("erro do WebSocket passa para a consulta periódica até o fim", async () => {
    const consultar = vi
      .fn<() => Promise<Tarefa>>()
      .mockResolvedValueOnce(tarefa())
      .mockResolvedValueOnce(tarefa({ situacao: "executando" }))
      .mockResolvedValueOnce(tarefa({ situacao: "falhou", erro: "sem-praticantes" }));
    const { aoMudar } = iniciar(consultar);
    SocketFalso.criados[0].onerror?.();
    await waitFor(() => {
      expect(aoMudar).toHaveBeenLastCalledWith(tarefa({ situacao: "falhou", erro: "sem-praticantes" }));
    });
    await new Promise((fim) => setTimeout(fim, 120));
    expect(consultar).toHaveBeenCalledTimes(3);
  });

  it("mensagem de erro da API fecha o WebSocket e cai na consulta", async () => {
    const consultar = vi.fn(() => Promise.resolve(tarefa()));
    iniciar(consultar);
    const socket = SocketFalso.criados[0];
    socket.receber({ tipo: "erro", codigo: "nao-encontrado" });
    expect(socket.fechado).toBe(true);
    await waitFor(() => {
      expect(consultar.mock.calls.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("sem WebSocket, consulta; falha da consulta avisa e para", async () => {
    const erro = new ErroApi(404, "nao-encontrado");
    const consultar = vi.fn(() => Promise.reject(erro));
    const { aoFalhar, aoMudar } = iniciar(consultar, () => {
      throw new Error("sem WebSocket");
    });
    await waitFor(() => {
      expect(aoFalhar).toHaveBeenCalledWith(erro);
    });
    await new Promise((fim) => setTimeout(fim, 120));
    expect(consultar).toHaveBeenCalledTimes(1);
    expect(aoMudar).not.toHaveBeenCalled();
  });

  it("parar cancela a consulta agendada e ignora o que chega depois", async () => {
    let liberar: (t: Tarefa) => void = () => undefined;
    const consultar = vi.fn(
      () =>
        new Promise<Tarefa>((fim) => {
          liberar = fim;
        }),
    );
    const { aoMudar, parar } = iniciar(consultar);
    const socket = SocketFalso.criados[0];
    socket.onclose?.();
    parar();
    liberar(tarefa());
    await new Promise((fim) => setTimeout(fim, 80));
    expect(aoMudar).not.toHaveBeenCalled();
    expect(consultar).toHaveBeenCalledTimes(1);
  });

  it("encerrada reconhece as situações finais", () => {
    expect(encerrada(tarefa({ situacao: "cancelada" }))).toBe(true);
    expect(encerrada(tarefa({ situacao: "executando" }))).toBe(false);
  });

  it("abrirSocket usa ws ou wss na mesma origem", () => {
    vi.stubGlobal("WebSocket", SocketFalso);
    abrirSocket("http://sistema.exemplo");
    abrirSocket("https://sistema.exemplo");
    abrirSocket();
    expect(SocketFalso.criados.map((s) => s.url)).toEqual([
      "ws://sistema.exemplo/api/v1/ws",
      "wss://sistema.exemplo/api/v1/ws",
      `ws://${window.location.host}/api/v1/ws`,
    ]);
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Tela
// ---------------------------------------------------------------------------------------------------------------

/** Worker falso: abre na CPU e responde a cada quadro com o número de pessoas que o roteiro mandar. */
class WorkerFalso implements WorkerLike {
  onmessage: ((ev: { data: WorkerResponse }) => void) | null = null;
  recebidas: WorkerRequest[] = [];
  postMessage(msg: WorkerRequest): void {
    this.recebidas.push(msg);
    if (msg.type === "init") {
      queueMicrotask(() =>
        this.onmessage?.({ data: { type: "ready", mode: "cpu", fallbackReason: "sem WebGPU", gpu: null } }),
      );
    } else if (msg.type === "infer") {
      const resposta: WorkerResponse = roteiro.falhaNoQuadro
        ? { type: "error", id: msg.id, message: "motor caiu" }
        : { type: "result", id: msg.id, result: resultadoDe(msg, msg.frameIndex === 0 ? 0 : 1) };
      queueMicrotask(() => this.onmessage?.({ data: resposta }));
    } else if (msg.type === "dispose") {
      queueMicrotask(() => this.onmessage?.({ data: { type: "disposed" } }));
    }
  }
  terminate(): void {
    // nada a liberar
  }
}

const roteiro = vi.hoisted(() => ({
  fonte: null as null | (() => Promise<unknown>),
  falhaNoQuadro: false,
}));
vi.mock("../src/motor/worker", () => ({ criarWorker: () => new WorkerFalso() }));
vi.mock("../src/analise/fonte-video", async (original) => ({
  ...(await original<typeof import("../src/analise/fonte-video")>()),
  fonteDoVideo: () => (roteiro.fonte === null ? Promise.reject(new Error("sem fonte")) : roteiro.fonte()),
}));

const BYTES = new TextEncoder().encode("modelo de teste").buffer;
const SHA_MODELO = hex(await crypto.subtle.digest("SHA-256", BYTES));
const MODELO: ModeloConfig = { nome: "yolo26n-pose", url: "/modelo/m.onnx", sha256: SHA_MODELO, origemSha256: null };
const CONFIG: Config = { ...CONFIG_DEV, modelo: MODELO };

const perfil = (papel: string) => ({
  ...PERFIL,
  vinculos: [{ id: "v1", dojo_id: A, dojo_nome: "Dojo Alfa", papel, desde: "2026-12-01T10:00:00Z" }],
});
const consentimento = (revogado_em: string | null = null) => ({
  id: "c1",
  dojo_id: A,
  finalidade: "servico",
  versao_termo: "1.0",
  pelo_responsavel: false,
  concedido_em: "2026-12-01T10:00:00Z",
  revogado_em,
});
const base = (papel = "kendoca", consentimentos: unknown[] = [consentimento()]) => ({
  "GET /api/v1/me": { status: 200, corpo: perfil(papel) },
  [`GET /api/v1/dojos/${A}`]: {
    status: 200,
    corpo: { id: A, nome: "Dojo Alfa", criado_em: "2026-11-01T10:00:00Z", meus_papeis: [papel] },
  },
  [`GET /api/v1/dojos/${A}/consentimentos`]: { status: 200, corpo: consentimentos },
});
const ENVIO = {
  [`POST /api/v1/dojos/${A}/sessoes`]: { status: 201, corpo: { id: SESSAO } },
  [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/poses`]: { status: 201, corpo: { id: POSE } },
  [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analises`]: { status: 202, corpo: tarefa() },
  [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: { status: 200, corpo: tarefa() },
};
const analise = (documento: Record<string, unknown>) => ({
  status: 200,
  corpo: {
    id: ANALISE,
    sessao_id: SESSAO,
    video_id: null,
    pose_id: POSE,
    esquema: "match-analysis.v1",
    perfil: null,
    documento,
    criada_em: "2026-12-19T10:05:00Z",
  },
});

describe("tela de nova análise", () => {
  let enviosDeArquivo: { metodo: string | undefined; url: string; corpo: unknown }[];
  let respostaDoArquivo: Response;
  const revogar = vi.fn();

  beforeEach(() => {
    SocketFalso.criados = [];
    roteiro.fonte = () => Promise.resolve(fonteFixa([0, 40, 80]));
    roteiro.falhaNoQuadro = false;
    enviosDeArquivo = [];
    respostaDoArquivo = new Response(null, { status: 200 });
    vi.stubGlobal("WebSocket", SocketFalso);
    vi.stubGlobal(
      "fetch",
      vi.fn((entrada: string, init?: RequestInit) => {
        if (entrada === MODELO.url) {
          return Promise.resolve(new Response(BYTES));
        }
        // Sem montar um Request: o jsdom do Vitest não lê os bytes do File dele.
        enviosDeArquivo.push({ metodo: init?.method, url: entrada, corpo: init?.body });
        return Promise.resolve(respostaDoArquivo);
      }),
    );
    URL.createObjectURL = vi.fn(() => "blob:teste");
    URL.revokeObjectURL = revogar;
  });

  const ARQUIVO = new File([new Uint8Array([9, 9])], "luta.webm", { type: "video/webm" });

  /** Prepara o motor, escolhe o vídeo e processa até o resumo do processamento. */
  async function processarAte(usuario: ReturnType<typeof userEvent.setup>, arquivo = ARQUIVO) {
    await usuario.click(await screen.findByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("CPU (WebAssembly), mais lento")).toBeInTheDocument();
    await usuario.upload(screen.getByLabelText("Vídeo (MP4 ou WebM)"), arquivo);
    await usuario.click(screen.getByRole("button", { name: "Processar o vídeo" }));
  }

  const socket = async () => {
    await waitFor(() => {
      expect(SocketFalso.criados).toHaveLength(1);
    });
    return SocketFalso.criados[0];
  };

  it("só o kendoca analisa; os itens do menu só aparecem para ele", async () => {
    await montarSistema(base("professor"), { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG });
    expect(await screen.findByText("Só quem é kendoca neste dojo analisa os próprios vídeos.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Nova luta gravada" })).toBeNull();
  });

  it("sem o modelo, avisa que a análise não está disponível", async () => {
    await montarSistema(base(), { historico: [`/dojo/${A}/treinos/novo`] });
    expect(await screen.findByRole("heading", { name: "Novo treino" })).toBeInTheDocument();
    expect(screen.getByText("A análise com pose não está disponível neste ambiente.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Novo treino" })).toBeInTheDocument();
  });

  it("sem consentimento de serviço vigente, leva aos consentimentos", async () => {
    await montarSistema(base("kendoca", [consentimento("2026-12-02T10:00:00Z")]), {
      historico: [`/dojo/${A}/lutas/nova`],
      config: CONFIG,
    });
    expect(await screen.findByText(/Falta o seu consentimento de serviço/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir para os consentimentos" })).toHaveAttribute(
      "href",
      "/conta/consentimentos",
    );
    expect(screen.queryByRole("button", { name: "Preparar o motor" })).toBeNull();
  });

  it("falha ao ler os consentimentos mostra o erro com nova tentativa", async () => {
    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/consentimentos`]: problema(500, "erro-interno") },
      { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG },
    );
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  it("luta sem vídeo: processa, envia os keypoints, acompanha a tarefa e mostra o resumo", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base(),
        ...ENVIO,
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise({
          counts: { VALIDO: 2, INVALIDO: 1, INCONCLUSIVO: 0 },
          flags: ["limites_nao_detectados", "ressalva_nova"],
          schema_version: "match-analysis.v1",
          interruptions: [{ start_ms: 1000, end_ms: 3500 }],
        }),
      },
      { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG },
    );
    expect(screen.queryByRole("button", { name: "Processar o vídeo" })).toBeNull();
    await processarAte(usuario);
    expect(await screen.findByText("3 quadros analisados, 2 com alguém")).toBeInTheDocument();
    expect(
      screen.getByText("25,00 quadros por segundo, medidos no vídeo; 0 intervalos maiores que o normal"),
    ).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Enviar também o vídeo" })).not.toBeChecked();

    // O lado do kendoca (#194): "Não sei" é o padrão.
    expect(screen.getByRole("radio", { name: "Não sei" })).toBeChecked();
    await usuario.click(screen.getByRole("radio", { name: "Shiro (branco)" }));
    await usuario.click(screen.getByRole("button", { name: "Enviar e analisar" }));
    const ws = await socket();
    ws.onopen?.();
    expect(JSON.parse(ws.enviadas[0])).toEqual({ assinar: { dojo_id: A, tarefa_id: TAREFA } });
    expect(await screen.findByText("Análise na fila.")).toBeInTheDocument();
    ws.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "executando", progresso: 1, total: 3 }) });
    expect(await screen.findByText("Analisando. 1 de 3 quadros")).toBeInTheDocument();
    ws.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "concluida", analise_id: ANALISE }) });

    expect(await screen.findByRole("heading", { name: "Análise concluída" })).toBeInTheDocument();
    expect(screen.getAllByRole("status").some((s) => s.textContent === "Análise concluída")).toBe(true);
    expect(screen.getByText("Válidos: 2")).toBeInTheDocument();
    expect(screen.getByText("Inválidos: 1")).toBeInTheDocument();
    expect(screen.getByText("Sem tipo determinado: 0")).toBeInTheDocument();
    expect(screen.getByText(/não um placar/)).toBeInTheDocument();
    expect(screen.getByText("O início e o fim da luta (sonkyo) não foram encontrados.")).toBeInTheDocument();
    expect(screen.getByText("ressalva_nova")).toBeInTheDocument();
    expect(screen.getByText("A câmera ficou sem imagem de 1,0 s a 3,5 s.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver o resultado" })).toHaveAttribute(
      "href",
      `/dojo/${A}/analises/${ANALISE}`,
    );

    const sessao = chamadas.find((c) => c.caminho.endsWith("/sessoes"));
    expect(sessao?.corpo).toEqual({ tipo: "luta", inicio: null, lado: "SHIRO" });
    const poses = chamadas.find((c) => c.caminho.endsWith("/poses"));
    expect(poses?.consulta).toBeUndefined();
    const pedido = chamadas.find((c) => c.caminho.endsWith("/analises"));
    expect(pedido?.corpo).toEqual({ pose_id: POSE, perfil: null, modalidade: null, trechos_ms: null });
    expect(chamadas.some((c) => c.caminho.includes("/videos"))).toBe(false);
    expect(enviosDeArquivo).toHaveLength(0);

    await usuario.click(screen.getByRole("button", { name: "Analisar outro vídeo" }));
    expect(await screen.findByRole("button", { name: "Processar o vídeo" })).toBeDisabled();
  });

  it("treino com vídeo: exige a declaração, envia o arquivo e mostra a falha da tarefa", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base(),
        ...ENVIO,
        "GET /api/v1/termos": {
          status: 200,
          corpo: [
            { chave: "terceiros", publico: "responsavel", versao: "9", titulo: "Outra", texto: "x", rascunho: false },
            {
              chave: "terceiros",
              publico: "titular",
              versao: "1.0",
              titulo: "Terceiros",
              texto: "Texto",
              rascunho: true,
            },
          ],
        },
        [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/videos`]: {
          status: 201,
          corpo: {
            video: { id: VIDEO },
            envio: { url: "http://localhost/envio/abc", metodo: "PUT", expira_em: "2026-12-19T11:00:00Z" },
          },
        },
        [`POST /api/v1/dojos/${A}/videos/${VIDEO}/concluir`]: { status: 200, corpo: { id: VIDEO } },
      },
      { historico: [`/dojo/${A}/treinos/novo`], config: CONFIG },
    );
    await processarAte(usuario);
    await usuario.click(await screen.findByRole("checkbox", { name: "Enviar também o vídeo" }));
    expect(await screen.findByText("Terceiros")).toBeInTheDocument();
    expect(screen.getByText("Os termos são rascunho, sem validação jurídica.")).toBeInTheDocument();
    const enviar = screen.getByRole("button", { name: "Enviar e analisar" });
    expect(enviar).toBeDisabled();
    // O treino não tem lado (#194).
    expect(screen.queryByRole("radio", { name: "Não sei" })).toBeNull();
    await usuario.click(screen.getByRole("checkbox", { name: "Li e aceito a declaração (versão 1.0)" }));
    expect(enviar).toBeEnabled();
    await usuario.click(enviar);

    const ws = await socket();
    ws.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "falhou", erro: "sem-praticantes" }) });
    expect(await screen.findByText("Ninguém foi acompanhado por tempo suficiente para a análise.")).toBeInTheDocument();
    expect(screen.getByText("Detalhe técnico: sem-praticantes")).toBeInTheDocument();

    expect(chamadas.find((c) => c.caminho.endsWith("/sessoes"))?.corpo).toEqual({
      tipo: "treino",
      inicio: null,
      lado: null,
    });
    expect(chamadas.find((c) => c.caminho.endsWith(`/sessoes/${SESSAO}/videos`))?.corpo).toMatchObject({
      tamanho_bytes: 2,
      tipo_midia: "video/webm",
      largura: 4,
      altura: 2,
      fps: 25,
      declaracao_terceiros: "1.0",
    });
    expect(enviosDeArquivo).toEqual([{ metodo: "PUT", url: "http://localhost/envio/abc", corpo: ARQUIVO }]);
    expect(chamadas.find((c) => c.caminho.endsWith("/poses"))?.consulta).toBe(`video_id=${VIDEO}`);

    await usuario.click(screen.getByRole("button", { name: "Recomeçar" }));
    expect(await screen.findByRole("button", { name: "Processar o vídeo" })).toBeDisabled();
  });

  it("vídeo de outro tipo não pode ser enviado; erro no envio permite tentar de novo", async () => {
    // O campo sugere MP4 e WebM, mas o navegador deixa escolher outro arquivo.
    const usuario = userEvent.setup({ applyAccept: false });
    await montarSistema(
      { ...base(), [`POST /api/v1/dojos/${A}/sessoes`]: problema(403, "consentimento-ausente") },
      { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG },
    );
    await processarAte(usuario, new File([new Uint8Array([1])], "luta.mov", { type: "video/quicktime" }));
    expect(await screen.findByText("Só vídeos MP4 ou WebM podem ser enviados.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Enviar e analisar" }));
    expect(await screen.findByText("Falta o consentimento de serviço vigente neste dojo.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Tentar enviar de novo" }));
    expect(await screen.findByRole("button", { name: "Enviar e analisar" })).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Descartar" }));
    expect(await screen.findByRole("button", { name: "Processar o vídeo" })).toBeDisabled();
  });

  it("vídeo de um quadro: sem fps, sem envio do vídeo; quadros repetidos aparecem", async () => {
    const usuario = userEvent.setup();
    roteiro.fonte = () => Promise.resolve(fonteFixa([0, 0], null));
    await montarSistema(base(), { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG });
    await processarAte(usuario);
    expect(await screen.findByText(/Não deu para medir os quadros por segundo/)).toBeInTheDocument();
    expect(screen.getByText("1 quadros repetidos pelo navegador não foram analisados de novo.")).toBeInTheDocument();
    expect(screen.getByText(/Nenhuma pessoa foi encontrada/)).toBeInTheDocument();
    expect(
      screen.getByText("O vídeo não pode ser enviado: não deu para medir os quadros por segundo."),
    ).toBeInTheDocument();
  });

  it("mostra o andamento e cancela o processamento", async () => {
    const usuario = userEvent.setup();
    const portao = fonteComPortao(2000);
    roteiro.fonte = () => Promise.resolve(portao.fonte);
    await montarSistema(base(), { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG });
    await processarAte(usuario);
    expect(await screen.findByText("Abrindo o vídeo…")).toBeInTheDocument();
    await waitFor(() => {
      expect(portao.esperando()).toBe(true);
    });
    portao.liberar({ tempoMs: 500, pixels: new ArrayBuffer(32) });
    expect(await screen.findByText("Processado 0,5 s de 2,0 s")).toBeInTheDocument();
    expect(screen.getByText("1 quadros analisados, 0 com alguém")).toBeInTheDocument();
    await waitFor(() => {
      expect(portao.esperando()).toBe(true);
    });

    // Janela escondida (#270; VE2): o pedido fica na tela, e a volta diz quanto tempo ficou parado.
    expect(screen.getByText(/^Deixe esta janela visível/)).toBeInTheDocument();
    expect(screen.queryByText(/^O processamento ficou parado/)).toBeNull();
    let relogio = performance.now();
    vi.spyOn(performance, "now").mockImplementation(() => relogio);
    const esconder = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    relogio += 8000;
    esconder.mockReturnValue(false);
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    expect(screen.getByText(/^O processamento ficou parado por 8 s/)).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Cancelar o processamento" }));
    portao.liberar({ tempoMs: 540, pixels: new ArrayBuffer(32) });
    expect(await screen.findByRole("button", { name: "Processar o vídeo" })).toBeInTheDocument();
    expect(revogar).toHaveBeenCalledWith("blob:teste");
  });

  it("andamento sem duração conhecida", async () => {
    const usuario = userEvent.setup();
    const portao = fonteComPortao(null);
    roteiro.fonte = () => Promise.resolve(portao.fonte);
    await montarSistema(base(), { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG });
    await processarAte(usuario);
    expect(await screen.findByText("Abrindo o vídeo…")).toBeInTheDocument();
    await waitFor(() => {
      expect(portao.esperando()).toBe(true);
    });
    portao.liberar({ tempoMs: 1500, pixels: new ArrayBuffer(32) });
    expect(await screen.findByText("Processado 1,5 s")).toBeInTheDocument();
  });

  it.each([
    ["vídeo ilegível", "video-ilegivel", "O navegador não conseguiu abrir este vídeo."],
    ["sem quadros", "sem-quadros", "Não saíram quadros deste vídeo neste navegador."],
  ])("erro da fonte (%s) vira mensagem", async (_caso, motivo, texto) => {
    const usuario = userEvent.setup();
    const { ErroFonte } = await import("../src/analise/fonte-video");
    roteiro.fonte = () => Promise.reject(new ErroFonte(motivo as "video-ilegivel" | "sem-quadros"));
    await montarSistema(base(), { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG });
    await processarAte(usuario);
    expect(await screen.findByText(texto)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Tentar enviar de novo" })).toBeNull();
  });

  it("vídeo sem nenhum quadro e erro do motor durante o processamento", async () => {
    const usuario = userEvent.setup();
    roteiro.fonte = () => Promise.resolve(fonteFixa([]));
    await montarSistema(base(), { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG });
    await processarAte(usuario);
    expect(await screen.findByText("Não saíram quadros deste vídeo neste navegador.")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Recomeçar" }));
    roteiro.fonte = () => Promise.resolve(fonteFixa([0]));
    roteiro.falhaNoQuadro = true;
    await usuario.upload(screen.getByLabelText("Vídeo (MP4 ou WebM)"), ARQUIVO);
    await usuario.click(screen.getByRole("button", { name: "Processar o vídeo" }));
    expect(await screen.findByText("O processamento parou com erro.")).toBeInTheDocument();
    expect(screen.getByText("Detalhe técnico: motor caiu")).toBeInTheDocument();
  });

  it("cancela a análise na fila; erro ao cancelar aparece", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base(),
        ...ENVIO,
        [`POST /api/v1/dojos/${A}/tarefas/${TAREFA}/cancelar`]: [
          { status: 202, corpo: tarefa() },
          problema(409, "tarefa-encerrada"),
        ],
      },
      { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG },
    );
    await processarAte(usuario);
    await usuario.click(await screen.findByRole("button", { name: "Enviar e analisar" }));
    const ws = await socket();
    await usuario.click(await screen.findByRole("button", { name: "Cancelar a análise" }));
    ws.receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "cancelada" }) });
    expect(await screen.findByText("A análise foi cancelada.")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Recomeçar" }));
    await usuario.upload(screen.getByLabelText("Vídeo (MP4 ou WebM)"), ARQUIVO);
    await usuario.click(screen.getByRole("button", { name: "Processar o vídeo" }));
    await usuario.click(await screen.findByRole("button", { name: "Enviar e analisar" }));
    await usuario.click(await screen.findByRole("button", { name: "Cancelar a análise" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it.each([
    ["sem código", null, "A análise parou por um erro do sistema."],
    ["código desconhecido", "codigo-novo", "A análise falhou."],
  ])("tarefa que falhou %s", async (_caso, erro, texto) => {
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...ENVIO }, { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG });
    await processarAte(usuario);
    await usuario.click(await screen.findByRole("button", { name: "Enviar e analisar" }));
    (await socket()).receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "falhou", erro }) });
    expect(await screen.findByText(texto)).toBeInTheDocument();
  });

  it("concluída mas a análise não carrega; consulta que falha depois do WebSocket", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base(),
        ...ENVIO,
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: problema(404, "nao-encontrado"),
      },
      { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG },
    );
    await processarAte(usuario);
    await usuario.click(await screen.findByRole("button", { name: "Enviar e analisar" }));
    (await socket()).receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "concluida", analise_id: ANALISE }) });
    expect(await screen.findByText("Recurso não encontrado.")).toBeInTheDocument();
  });

  it("WebSocket caído e consulta com erro encerram com a mensagem", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base(),
        ...ENVIO,
        [`GET /api/v1/dojos/${A}/tarefas/${TAREFA}`]: [{ status: 200, corpo: tarefa() }, "rede"],
      },
      { historico: [`/dojo/${A}/lutas/nova`], config: CONFIG },
    );
    await processarAte(usuario);
    await usuario.click(await screen.findByRole("button", { name: "Enviar e analisar" }));
    (await socket()).onerror?.();
    expect(await screen.findByText(/Sem conexão com o servidor/)).toBeInTheDocument();
  });

  it("treino concluído mostra os praticantes encontrados", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base(),
        ...ENVIO,
        [`GET /api/v1/dojos/${A}/analises/${ANALISE}`]: analise({ kenshis: [{}, {}], flags: "não é lista" }),
      },
      { historico: [`/dojo/${A}/treinos/novo`], config: CONFIG },
    );
    await processarAte(usuario);
    await usuario.click(await screen.findByRole("button", { name: "Enviar e analisar" }));
    (await socket()).receber({ tipo: "tarefa", tarefa: tarefa({ situacao: "concluida", analise_id: ANALISE }) });
    expect(await screen.findByText("Praticantes encontrados: 2")).toBeInTheDocument();
    expect(screen.queryByText("Ressalvas")).toBeNull();
    expect(screen.queryByText(/Válidos/)).toBeNull();
  });
});
