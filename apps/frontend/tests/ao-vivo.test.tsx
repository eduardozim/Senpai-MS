import type { InferResult, Mode, WorkerLike, WorkerRequest, WorkerResponse } from "@senpai/browser-engine";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { QuadroCapturado } from "../src/analise/camera";
import type { Tarefa } from "../src/analise/envio";
import type { Config, ModeloConfig } from "../src/config";
import { hex } from "../src/motor/modelo";
import { CONFIG_DEV, local, montarSistema, PERFIL, problema } from "./apoio";

// ---------------------------------------------------------------------------------------------------------------
// Peças de apoio: motor, câmeras e servidor falsos
// ---------------------------------------------------------------------------------------------------------------

const A = "10000000-0000-0000-0000-00000000000a";
const SESSAO = "30000000-0000-0000-0000-000000000001";
const ANALISE = "60000000-0000-0000-0000-000000000001";
const VIDEO = "70000000-0000-0000-0000-000000000001";
const TR = ["80000000-0000-0000-0000-000000000001", "80000000-0000-0000-0000-000000000002"];
const POSES = ["40000000-0000-0000-0000-000000000001", "40000000-0000-0000-0000-000000000002"];
const TAREFAS = ["50000000-0000-0000-0000-000000000001", "50000000-0000-0000-0000-000000000002"];
const SHA = "a".repeat(64);

const roteiro = vi.hoisted(() => ({
  cameras: [] as { id: string; rotulo: string }[],
  erroLista: null as null | string,
  erroAbrir: null as null | string,
  erroCaptura: false,
  leitorDireto: true,
  capturas: [] as { aoQuadro: (quadro: unknown) => void; parada: boolean }[],
  gravacoes: 0,
  modo: "cpu",
  falhaNoQuadro: false,
  recusarVideo: false,
  instantes: [] as string[],
  // Fonte RTSP pelo gateway (F08-08c): o erro da leitura WHEP e as leituras abertas.
  erroWhep: null as null | string,
  // Segura a próxima leitura WHEP até o teste soltar (#253).
  segurarWhep: null as null | Promise<void>,
  leituras: [] as {
    url: string;
    token: string;
    aoPerder?: () => void;
    aoSinal?: (comSinal: boolean) => void;
    esperaVideoMs?: number;
    fechada: boolean;
  }[],
}));

vi.mock("../src/analise/whep", async (original) => {
  const real = await original<typeof import("../src/analise/whep")>();
  return {
    ...real,
    lerWhep: (opcoes: { url: string; token: string; aoPerder?: () => void; aoSinal?: (comSinal: boolean) => void }) => {
      if (roteiro.erroWhep !== null) {
        return Promise.reject(new real.ErroWhep(roteiro.erroWhep as "sem-video"));
      }
      const leitura = { ...opcoes, fechada: false };
      roteiro.leituras.push(leitura);
      return (roteiro.segurarWhep ?? Promise.resolve()).then(() => ({
        fluxo: { id: "whep" } as unknown as MediaStream,
        fechar: () => {
          leitura.fechada = true;
          // Como o `lerWhep`: ao fechar, o aviso provisório sai.
          opcoes.aoSinal?.(true);
          return Promise.resolve();
        },
      }));
    },
  };
});

vi.mock("../src/analise/camera", async (original) => {
  const real = await original<typeof import("../src/analise/camera")>();
  return {
    ...real,
    listarCameras: () =>
      roteiro.erroLista === null
        ? Promise.resolve(roteiro.cameras)
        : Promise.reject(new real.ErroCamera(roteiro.erroLista as "camera-negada")),
    abrirCamera: (id: string) =>
      roteiro.erroAbrir === null
        ? Promise.resolve({ id } as unknown as MediaStream)
        : Promise.reject(new real.ErroCamera(roteiro.erroAbrir as "camera-indisponivel")),
    fecharCamera: () => undefined,
    capturaComJanelaEscondida: () => roteiro.leitorDireto,
    medidasDa: () => ({ largura: 4, altura: 2, fps: 30 }),
    tipoDeGravacao: () => "video/webm",
    gravar: () => {
      roteiro.gravacoes += 1;
      return { parar: () => Promise.resolve(new Blob([new Uint8Array([1, 2, 3])], { type: "video/webm" })) };
    },
    capturar: (_video: unknown, _fluxo: unknown, aoQuadro: (quadro: unknown) => void, instante = "captura") => {
      if (roteiro.erroCaptura) {
        return Promise.reject(new Error("sem vídeo"));
      }
      roteiro.instantes.push(instante);
      const captura = { aoQuadro, parada: false };
      roteiro.capturas.push(captura);
      return Promise.resolve(() => {
        captura.parada = true;
      });
    },
  };
});

const resultadoDe = (msg: Extract<WorkerRequest, { type: "infer" }>): InferResult => ({
  frame: {
    schema_version: "pose.v1",
    source_id: msg.sourceId,
    frame_index: msg.frameIndex,
    timestamp_ms: msg.timestampMs,
    image: { width: msg.width, height: msg.height },
    model: { name: "yolo26n-pose", weights_sha256: SHA, runtime: "cpu", precision: "fp32", params: {} },
    persons: [],
  },
  mode: roteiro.modo as Mode,
  timings: { preprocessMs: 0, inferenceMs: 0, postprocessMs: 0 },
});

class WorkerFalso implements WorkerLike {
  onmessage: ((ev: { data: WorkerResponse }) => void) | null = null;
  postMessage(msg: WorkerRequest): void {
    if (msg.type === "init") {
      queueMicrotask(() =>
        this.onmessage?.({
          data: {
            type: "ready",
            mode: roteiro.modo as Mode,
            fallbackReason: roteiro.modo === "cpu" ? "sem WebGPU" : null,
            gpu: null,
          },
        }),
      );
    } else if (msg.type === "infer") {
      const resposta: WorkerResponse = roteiro.falhaNoQuadro
        ? { type: "error", id: msg.id, message: "motor caiu" }
        : { type: "result", id: msg.id, result: resultadoDe(msg) };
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

const tarefa = (id: string, poseId: string, extra: Partial<Tarefa> = {}): Tarefa =>
  ({
    id,
    situacao: "pendente",
    sessao_id: SESSAO,
    pose_id: poseId,
    perfil: null,
    modalidade: null,
    progresso: 0,
    total: null,
    erro: null,
    analise_id: null,
    criada_em: "2026-12-24T10:00:00Z",
    iniciada_em: null,
    concluida_em: null,
    ...extra,
  }) as Tarefa;

/** WebSocket falso que responde como o servidor: transmissões (F08-06a) e tarefas (F07-05b). */
class WsFalso {
  static criados: WsFalso[] = [];
  static tarefaFinal: (id: string) => Tarefa = (id) => tarefa(id, "", { situacao: "concluida", analise_id: ANALISE });
  onopen: (() => void) | null = null;
  onmessage: ((evento: { data: unknown }) => void) | null = null;
  onclose: ((evento: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;
  enviadas: Record<string, unknown>[] = [];
  fechado = false;
  aceitos = 0;
  constructor(readonly url: string) {
    WsFalso.criados.push(this);
    if (this.transmissao() !== null) {
      this.responder({ tipo: "estado", situacao: "aberta", quadros: 0, ultimo_quadro: null });
    } else {
      setTimeout(() => this.onopen?.(), 0);
    }
  }
  transmissao(): number | null {
    const indice = TR.findIndex((id) => this.url.includes(`/ws/transmissoes/${id}`));
    return indice < 0 ? null : indice;
  }
  responder(mensagem: unknown) {
    setTimeout(() => {
      if (!this.fechado) {
        this.onmessage?.({ data: JSON.stringify(mensagem) });
      }
    }, 0);
  }
  send(dados: string): void {
    const m = JSON.parse(dados) as Record<string, unknown>;
    this.enviadas.push(m);
    if (m.assinar !== undefined) {
      const { tarefa_id } = m.assinar as { tarefa_id: string };
      this.responder({ tipo: "tarefa", tarefa: WsFalso.tarefaFinal(tarefa_id) });
      return;
    }
    switch (m.tipo) {
      case "relogio":
        this.responder({ tipo: "relogio", cliente_ms: m.cliente_ms, servidor_ms: Number(m.cliente_ms) + 5000 });
        break;
      case "lote": {
        const quadros = m.quadros as { frame_index: number }[];
        this.aceitos += quadros.length;
        this.responder({
          tipo: "confirmado",
          numero: m.numero,
          quadros: this.aceitos,
          ultimo_quadro: quadros.at(-1)?.frame_index ?? null,
        });
        break;
      }
      case "fim":
        if (m.video_id !== null && roteiro.recusarVideo) {
          this.responder({ tipo: "erro", codigo: "video-indisponivel" });
        } else {
          this.responder({ tipo: "concluida", pose_id: POSES[this.transmissao() ?? 0] });
        }
        break;
      case "cancelar":
        this.responder({ tipo: "cancelada" });
        break;
    }
  }
  close(): void {
    this.fechado = true;
  }
}

const BYTES = new TextEncoder().encode("modelo de teste").buffer;
const SHA_MODELO = hex(await crypto.subtle.digest("SHA-256", BYTES));
const MODELO: ModeloConfig = { nome: "yolo26n-pose", url: "/modelo/m.onnx", sha256: SHA_MODELO, origemSha256: null };
const CONFIG: Config = { ...CONFIG_DEV, modelo: MODELO };
const CAMINHO = `/dojo/${A}/lutas/ao-vivo`;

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

const transmissaoSaida = (indice: number, extra: Record<string, unknown> = {}) => ({
  id: TR[indice],
  sessao_id: SESSAO,
  situacao: "aberta",
  erro: null,
  video_id: null,
  pose_id: null,
  ultimo_quadro: null,
  inicio_em: null,
  metricas: {
    recebidos: 3,
    descartados: 0,
    pulados: 0,
    reconexoes: 0,
    latencia_p50_ms: 40,
    latencia_p95_ms: 90,
    fps: 29.5,
  },
  criada_em: "2026-12-24T10:00:00Z",
  atualizada_em: "2026-12-24T10:00:00Z",
  encerrada_em: null,
  ...extra,
});

const TERMOS = {
  status: 200,
  corpo: [
    {
      chave: "terceiros",
      publico: "titular",
      versao: "1.0",
      rascunho: false,
      titulo: "Declaração sobre terceiros",
      texto: "Texto da declaração.",
      atualizado_em: "2026-12-01T10:00:00Z",
      tamanho_bytes: 10,
    },
  ],
};

const LUTA = {
  [`POST /api/v1/dojos/${A}/sessoes`]: { status: 201, corpo: { id: SESSAO } },
  [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/transmissoes`]: [
    { status: 201, corpo: transmissaoSaida(0) },
    { status: 201, corpo: transmissaoSaida(1) },
  ],
  [`GET /api/v1/dojos/${A}/transmissoes/${TR[0]}`]: { status: 200, corpo: transmissaoSaida(0) },
  [`GET /api/v1/dojos/${A}/transmissoes/${TR[1]}`]: { status: 200, corpo: transmissaoSaida(1) },
  [`POST /api/v1/dojos/${A}/transmissoes/${TR[0]}/cancelar`]: { status: 200, corpo: transmissaoSaida(0) },
  [`POST /api/v1/dojos/${A}/transmissoes/${TR[1]}/cancelar`]: { status: 200, corpo: transmissaoSaida(1) },
  [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/analises`]: (chamada: { corpo: unknown }) => {
    const poseId = (chamada.corpo as { pose_id: string }).pose_id;
    const indice = POSES.indexOf(poseId);
    return { status: 202, corpo: tarefa(TAREFAS[indice] ?? "", poseId) };
  },
  [`GET /api/v1/dojos/${A}/tarefas/${TAREFAS[0]}`]: { status: 200, corpo: tarefa(TAREFAS[0] ?? "", POSES[0] ?? "") },
  [`GET /api/v1/dojos/${A}/tarefas/${TAREFAS[1]}`]: { status: 200, corpo: tarefa(TAREFAS[1] ?? "", POSES[1] ?? "") },
  "GET /api/v1/termos": TERMOS,
  [`POST /api/v1/dojos/${A}/sessoes/${SESSAO}/videos`]: {
    status: 201,
    corpo: { video: { id: VIDEO }, envio: { url: "/api/v1/objetos/envio", metodo: "PUT" } },
  },
  [`POST /api/v1/dojos/${A}/videos/${VIDEO}/concluir`]: { status: 200, corpo: { id: VIDEO } },
};

const capturado = (capturadoMs: number): QuadroCapturado => ({
  capturadoMs,
  pixels: () => ({ pixels: new ArrayBuffer(32), largura: 4, altura: 2 }),
});

/** Manda um quadro por câmera, esperando o motor, que responde num microtask. */
async function quadros(n: number) {
  for (let i = 0; i < n; i += 1) {
    for (const captura of roteiro.capturas) {
      captura.aoQuadro(capturado(performance.now()));
    }
    await new Promise((pronto) => setTimeout(pronto, 0));
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Tela
// ---------------------------------------------------------------------------------------------------------------

describe("luta ao vivo", () => {
  let envios: { metodo: string | undefined; url: string }[];

  beforeEach(() => {
    roteiro.cameras = [
      { id: "cam-1", rotulo: "Câmera Falsa 1" },
      { id: "cam-2", rotulo: "Câmera Falsa 2" },
    ];
    roteiro.erroLista = null;
    roteiro.erroAbrir = null;
    roteiro.erroCaptura = false;
    roteiro.leitorDireto = true;
    roteiro.capturas = [];
    roteiro.gravacoes = 0;
    roteiro.modo = "webgpu";
    roteiro.falhaNoQuadro = false;
    roteiro.recusarVideo = false;
    roteiro.instantes = [];
    roteiro.erroWhep = null;
    roteiro.segurarWhep = null;
    roteiro.leituras = [];
    WsFalso.criados = [];
    WsFalso.tarefaFinal = (id) => tarefa(id, "", { situacao: "concluida", analise_id: ANALISE });
    envios = [];
    vi.stubGlobal("WebSocket", WsFalso);
    vi.stubGlobal(
      "fetch",
      vi.fn((entrada: string, init?: RequestInit) => {
        if (entrada === MODELO.url) {
          return Promise.resolve(new Response(BYTES));
        }
        envios.push({ metodo: init?.method, url: entrada });
        return Promise.resolve(new Response(null, { status: 200 }));
      }),
    );
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockReturnValue();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  /** Procura e escolhe as câmeras, prepara o motor e, se pedido, liga a gravação com a declaração. */
  async function prepararAte(usuario: ReturnType<typeof userEvent.setup>, { gravar = false, cameras = 2 } = {}) {
    await usuario.click(await screen.findByRole("button", { name: "Procurar câmeras deste computador" }));
    for (let i = 1; i <= cameras; i += 1) {
      await usuario.click(await screen.findByLabelText(`Câmera Falsa ${String(i)}`));
    }
    await waitFor(() => {
      expect(screen.getAllByLabelText(/^Imagem da câmera/)).toHaveLength(cameras);
    });
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText(/^\d motores? para \d câmeras?$/)).toBeInTheDocument();
    if (gravar) {
      await usuario.click(screen.getByRole("checkbox", { name: "Gravar o vídeo de cada câmera" }));
      await usuario.click(await screen.findByRole("checkbox", { name: /^Li e aceito a declaração/ }));
    }
  }

  const camera = (n: number) => screen.getByRole("region", { name: new RegExp(`^Câmera ${String(n)}:`) });

  it("só o kendoca com o modelo e o consentimento; o menu leva à tela", async () => {
    const usuario = userEvent.setup();
    const { roteador } = await montarSistema(base(), { historico: [`/dojo/${A}`], config: CONFIG });
    await usuario.click(await screen.findByRole("link", { name: "Luta ao vivo" }));
    expect(await screen.findByRole("heading", { name: "Luta ao vivo" })).toBeInTheDocument();
    expect(local(roteador)).toBe(CAMINHO);
    expect(screen.getByRole("button", { name: "Procurar câmeras deste computador" })).toBeInTheDocument();
  });

  it("recusa quem não é kendoca, sem modelo e sem consentimento", async () => {
    const professor = await montarSistema(base("professor"), { historico: [CAMINHO], config: CONFIG });
    expect(await screen.findByText("Só quem é kendoca neste dojo analisa os próprios vídeos.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Luta ao vivo" })).toBeNull();
    professor.unmount();

    const semModelo = await montarSistema(base(), { historico: [CAMINHO] });
    expect(await screen.findByText("A análise com pose não está disponível neste ambiente.")).toBeInTheDocument();
    semModelo.unmount();

    const revogado = await montarSistema(base("kendoca", [consentimento("2026-12-02T10:00:00Z")]), {
      historico: [CAMINHO],
      config: CONFIG,
    });
    expect(await screen.findByText(/Falta o seu consentimento de serviço/)).toBeInTheDocument();
    revogado.unmount();

    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/consentimentos`]: problema(500, "erro-interno") },
      { historico: [CAMINHO], config: CONFIG },
    );
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  it("duas câmeras com gravação: transmite, mostra as métricas, para, envia os vídeos e abre o resultado", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      { ...base(), ...LUTA },
      { historico: [CAMINHO], config: CONFIG },
    );
    await prepararAte(usuario, { gravar: true });
    expect(screen.getByText("2 motores para 2 câmeras")).toBeInTheDocument();
    expect(screen.queryByText(/algumas câmeras dividem um motor/)).toBeNull();

    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(roteiro.capturas).toHaveLength(2);
    });
    expect(roteiro.gravacoes).toBe(2);
    await waitFor(() => {
      expect(within(camera(1)).getAllByRole("status")[0]).toHaveTextContent("ao vivo");
    });
    await quadros(3);
    expect(await within(camera(1)).findByText("3 no servidor, 0 esperando", {}, { timeout: 2000 })).toBeVisible();
    expect(await within(camera(2)).findByText("3 no servidor, 0 esperando", {}, { timeout: 2000 })).toBeVisible();
    expect(within(camera(1)).getByText("WebGPU (placa de vídeo)")).toBeInTheDocument();
    expect(await within(camera(1)).findByText("mediana 40 ms, 95% até 90 ms", {}, { timeout: 3000 })).toBeVisible();

    // Os lotes levam o instante da captura no relógio do servidor (5 s à frente, na troca falsa).
    const socket = WsFalso.criados.find((s) => s.transmissao() === 0);
    const lote = socket?.enviadas.find((m) => m.tipo === "lote");
    expect((lote?.capturados_ms as number[]).length).toBeGreaterThan(0);

    await usuario.click(screen.getByRole("button", { name: "Parar" }));
    await waitFor(() => {
      expect(local(roteador)).toBe(`/dojo/${A}/analises/${ANALISE}`);
    });
    expect(roteiro.capturas.every((c) => c.parada)).toBe(true);
    const videos = chamadas.filter((c) => c.caminho === `/api/v1/dojos/${A}/sessoes/${SESSAO}/videos`);
    expect(videos).toHaveLength(2);
    expect(videos[0]?.corpo).toMatchObject({ tipo_midia: "video/webm", largura: 4, altura: 2, fps: 30 });
    expect(envios.filter((e) => e.metodo === "PUT")).toHaveLength(2);
    expect(socket?.enviadas.find((m) => m.tipo === "fim")).toEqual({ tipo: "fim", video_id: VIDEO });
    const pedidos = chamadas.filter((c) => c.caminho === `/api/v1/dojos/${A}/sessoes/${SESSAO}/analises`);
    expect(pedidos.map((p) => (p.corpo as { pose_id: string }).pose_id).sort()).toEqual([...POSES].sort());
    expect(chamadas.find((c) => c.caminho === `/api/v1/dojos/${A}/sessoes`)?.corpo).toMatchObject({ tipo: "luta" });
  });

  it("na CPU com poucos núcleos, as câmeras dividem um motor; sem gravação, avisa que fica sem vídeo", async () => {
    roteiro.modo = "cpu";
    vi.spyOn(navigator, "hardwareConcurrency", "get").mockReturnValue(2);
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario);
    expect(screen.getByText("1 motores para 2 câmeras")).toBeInTheDocument();
    expect(screen.getByText(/algumas câmeras dividem um motor/)).toBeInTheDocument();
    expect(screen.getByText(/Sem gravação, os pontos ficam sem vídeo/)).toBeInTheDocument();

    // Mudar as câmeras pede um novo preparo do motor.
    await usuario.click(screen.getByLabelText("Câmera Falsa 2"));
    expect(screen.getByRole("button", { name: "Preparar o motor" })).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("1 motores para 1 câmeras")).toBeInTheDocument();
  });

  it("parar sem quadros: a câmera fica fora, e nada é analisado", async () => {
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario, { cameras: 1 });
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(within(camera(1)).getAllByRole("status")[0]).toHaveTextContent("ao vivo");
    });
    await usuario.click(screen.getByRole("button", { name: "Parar" }));
    expect(await screen.findByText("Nenhuma câmera terminou com pontos guardados.")).toBeInTheDocument();
    expect(within(camera(1)).getByText(/não enviou nenhum quadro/)).toBeInTheDocument();
    expect(WsFalso.criados[0]?.enviadas.some((m) => m.tipo === "cancelar")).toBe(true);
    expect(screen.getByRole("link", { name: "Ir para as análises" })).toHaveAttribute("href", `/dojo/${A}/analises`);
  });

  it("vídeo recusado no fim: conclui sem ele; análise que falha encerra com a mensagem", async () => {
    roteiro.recusarVideo = true;
    WsFalso.tarefaFinal = (id) => tarefa(id, "", { situacao: "falhou", erro: "erro-interno" });
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario, { gravar: true, cameras: 1 });
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(within(camera(1)).getAllByRole("status")[0]).toHaveTextContent("ao vivo");
    });
    await quadros(2);
    await usuario.click(screen.getByRole("button", { name: "Parar" }));
    expect(await screen.findByText("Nenhuma análise foi concluída.")).toBeInTheDocument();
    expect(within(camera(1)).getByText(/O vídeo desta câmera não foi guardado/)).toBeInTheDocument();
    const fins = WsFalso.criados[0]?.enviadas.filter((m) => m.tipo === "fim");
    expect(fins).toEqual([
      { tipo: "fim", video_id: VIDEO },
      { tipo: "fim", video_id: null },
    ]);
    // O vídeo declarado não é enviado: a pose ficou sem ele.
    expect(envios.filter((e) => e.metodo === "PUT")).toHaveLength(0);
  });

  it("janela escondida durante a luta: recomenda antes, avisa por quanto tempo na volta e diz se parou (#250)", async () => {
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario, { cameras: 1 });
    expect(screen.getByText(/^Durante a luta, deixe esta janela visível/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    expect(await screen.findByRole("button", { name: "Parar" })).toBeInTheDocument();
    expect(screen.queryByText(/^Esta janela ficou escondida/)).toBeNull();

    const escondida = vi.spyOn(document, "hidden", "get");
    const relogio = vi.spyOn(performance, "now");
    const esconderPor = (ms: number) => {
      const inicio = performance.now();
      relogio.mockReturnValue(inicio);
      escondida.mockReturnValue(true);
      fireEvent(document, new Event("visibilitychange"));
      relogio.mockReturnValue(inicio + ms);
      escondida.mockReturnValue(false);
      fireEvent(document, new Event("visibilitychange"));
    };
    esconderPor(12_000);
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Esta janela ficou escondida por 12 s nesta luta. Nesse tempo, a análise pode ter menos quadros.",
    );
    roteiro.leitorDireto = false;
    esconderPor(3000);
    expect(screen.getByRole("alert")).toHaveTextContent(/por 15 s nesta luta.*parou de capturar as câmeras/);
  });

  it("cancelar pede confirmação e apaga os pontos de todas as câmeras", async () => {
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario);
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(within(camera(2)).getAllByRole("status")[0]).toHaveTextContent("ao vivo");
    });
    await quadros(1);
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(screen.getByText(/Cancelar apaga os pontos de todas as câmeras/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Voltar" }));
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }));
    await usuario.click(screen.getByRole("button", { name: "Sim, cancelar e apagar" }));
    expect(
      await screen.findByText("A luta ao vivo foi cancelada, e os pontos recebidos foram apagados."),
    ).toBeInTheDocument();
    const transmissoes = WsFalso.criados.filter((s) => s.transmissao() !== null);
    expect(transmissoes.every((s) => s.enviadas.some((m) => m.tipo === "cancelar"))).toBe(true);
    expect(roteiro.capturas.every((c) => c.parada)).toBe(true);
  });

  it("erros das câmeras: permissão negada, câmera que não abre e captura que falha", async () => {
    roteiro.erroLista = "camera-negada";
    const usuario = userEvent.setup();
    const primeira = await montarSistema(base(), { historico: [CAMINHO], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Procurar câmeras deste computador" }));
    expect(await screen.findByText("O navegador não deu permissão para usar a câmera.")).toBeInTheDocument();
    primeira.unmount();

    roteiro.erroLista = null;
    roteiro.erroAbrir = "camera-indisponivel";
    const segunda = await montarSistema(base(), { historico: [CAMINHO], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Procurar câmeras deste computador" }));
    await usuario.click(await screen.findByLabelText("Câmera Falsa 1"));
    expect(await screen.findByText("Não foi possível usar a câmera neste navegador.")).toBeInTheDocument();
    expect(screen.getByLabelText("Câmera Falsa 1")).not.toBeChecked();
    segunda.unmount();

    roteiro.erroAbrir = null;
    roteiro.erroCaptura = true;
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario, { cameras: 1 });
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    expect(await screen.findByText("Não foi possível usar a câmera neste navegador.")).toBeInTheDocument();
    expect(screen.getByText(/Detalhe técnico/)).toBeInTheDocument();
  });

  it("procurar de novo: acha a câmera nova, mantém a marcada e desmarca a desconectada", async () => {
    const usuario = userEvent.setup();
    const todas = roteiro.cameras;
    roteiro.cameras = todas.slice(0, 1);
    await montarSistema(base(), { historico: [CAMINHO], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Procurar câmeras deste computador" }));
    await usuario.click(await screen.findByLabelText("Câmera Falsa 1"));
    expect(screen.getByText("Câmeras encontradas neste computador: 1")).toBeInTheDocument();
    expect(screen.queryByLabelText("Câmera Falsa 2")).toBeNull();

    const deNovo = screen.getByRole("button", { name: "Procurar de novo neste computador" });
    roteiro.cameras = todas.slice(0, 2);
    await usuario.click(deNovo);
    await usuario.click(await screen.findByLabelText("Câmera Falsa 2"));
    expect(screen.getByLabelText("Câmera Falsa 1")).toBeChecked();
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText(/^\d motores? para 2 câmeras$/)).toBeInTheDocument();

    // A primeira saiu: só ela é desmarcada, e o motor é preparado de novo para o número certo.
    roteiro.cameras = todas.slice(1, 2);
    await usuario.click(deNovo);
    await waitFor(() => {
      expect(screen.queryByLabelText("Câmera Falsa 1")).toBeNull();
    });
    expect(screen.getByLabelText("Câmera Falsa 2")).toBeChecked();
    expect(camera(1)).toHaveAccessibleName("Câmera 1: Câmera Falsa 2");
    expect(screen.getByRole("button", { name: "Preparar o motor" })).toBeEnabled();

    // Uma falha que não diz quais câmeras existem mantém a lista; sem nenhuma câmera, ela fica vazia.
    roteiro.erroLista = "camera-negada";
    await usuario.click(deNovo);
    expect(await screen.findByText("O navegador não deu permissão para usar a câmera.")).toBeInTheDocument();
    expect(screen.getByLabelText("Câmera Falsa 2")).toBeChecked();
    roteiro.erroLista = "sem-camera";
    await usuario.click(deNovo);
    expect(await screen.findByText("Câmeras encontradas neste computador: 0")).toBeInTheDocument();
    expect(screen.queryByLabelText("Câmera Falsa 2")).toBeNull();
    roteiro.erroLista = null;
    roteiro.cameras = todas;
  });

  it("falha ao abrir a sessão e motor que cai durante a luta", async () => {
    const usuario = userEvent.setup();
    const primeira = await montarSistema(
      { ...base(), ...LUTA, [`POST /api/v1/dojos/${A}/sessoes`]: problema(403, "consentimento-ausente") },
      { historico: [CAMINHO], config: CONFIG },
    );
    await prepararAte(usuario, { cameras: 1 });
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    primeira.unmount();

    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario, { cameras: 1 });
    roteiro.falhaNoQuadro = true;
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(roteiro.capturas).toHaveLength(1);
    });
    await quadros(1);
    expect(await within(camera(1)).findByText(/O motor desta câmera parou com erro/)).toBeInTheDocument();
    expect(roteiro.capturas[0]?.parada).toBe(true);
  });

  it("falha no download do modelo permite tentar de novo", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response(null, { status: 500 }))),
    );
    const usuario = userEvent.setup();
    await montarSistema(base(), { historico: [CAMINHO], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Procurar câmeras deste computador" }));
    await usuario.click(await screen.findByLabelText("Câmera Falsa 1"));
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  // --- Celular ou câmera IP pelo gateway (F08-08c, #237) ---------------------------------------------------------

  const ENDERECO = "rtsp://u1234567:SenhaDeTeste12345678@192.168.50.20:8554/live";
  const FONTE = `/api/v1/dojos/${A}/transmissoes/${TR[1]}/fonte-rtsp`;
  const fonteSaida = {
    status: 200,
    corpo: {
      whep_url: `http://127.0.0.1:8889/t-${TR[1]}-1/whep`,
      token: "token-de-leitura",
      token_expira_em: "2026-12-24T10:15:00Z",
      fonte_expira_em: "2026-12-24T12:00:00Z",
    },
  };

  async function adicionarCelular(usuario: ReturnType<typeof userEvent.setup>, endereco = ENDERECO) {
    await usuario.click(screen.getByLabelText("IP"));
    await usuario.paste(endereco);
    await usuario.click(screen.getByRole("button", { name: "Adicionar" }));
  }

  /** Uma câmera do navegador e o celular, com o motor pronto. */
  async function prepararComCelular(usuario: ReturnType<typeof userEvent.setup>) {
    await usuario.click(await screen.findByRole("button", { name: "Procurar câmeras deste computador" }));
    await usuario.click(await screen.findByLabelText("Câmera Falsa 1"));
    await adicionarCelular(usuario);
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText(/^\d motores? para 2 câmeras$/)).toBeInTheDocument();
  }

  it("celular: cadastra sem prévia, conecta pelo gateway ao começar, usa a chegada como instante e para", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      { ...base(), ...LUTA, [`PUT ${FONTE}`]: fonteSaida },
      { historico: [CAMINHO], config: CONFIG },
    );
    await prepararComCelular(usuario);
    for (const [campo, valor] of [
      ["IP", ""],
      ["Porta", "8554"],
      ["Caminho", "/live"],
      ["Usuário (opcional)", ""],
      ["Senha (opcional)", ""],
    ] as const) {
      expect(screen.getByLabelText(campo)).toHaveValue(valor);
    }
    const cartao = camera(2);
    expect(cartao).toHaveAccessibleName("Câmera 2: Celular ou câmera IP 1");
    expect(within(cartao).getByText("O vídeo aparece ao começar.")).toBeInTheDocument();
    expect(within(cartao).getByText(/sem criptografia pelo Wi-Fi/)).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("SenhaDeTeste");

    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(roteiro.capturas).toHaveLength(2);
    });
    expect(chamadas.find((c) => c.metodo === "PUT" && c.caminho === FONTE)?.corpo).toEqual({ endereco: ENDERECO });
    expect(roteiro.leituras.map(({ url, token }) => ({ url, token }))).toEqual([
      { url: fonteSaida.corpo.whep_url, token: "token-de-leitura" },
    ]);
    expect(roteiro.instantes).toEqual(["captura", "chegada"]);
    expect(within(camera(2)).getByLabelText("Imagem da câmera Celular ou câmera IP 1")).toBeInTheDocument();

    await quadros(2);
    expect(await within(camera(2)).findByText("2 no servidor, 0 esperando", {}, { timeout: 2000 })).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Parar" }));
    await waitFor(() => {
      expect(local(roteador)).toBe(`/dojo/${A}/analises/${ANALISE}`);
    });
    expect(roteiro.leituras[0]?.fechada).toBe(true);
  });

  it("campo a corrigir é apontado na tela; remover tira a fonte; o limite de 4 vale também para ela", async () => {
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Procurar câmeras deste computador" }));
    await adicionarCelular(usuario, "http://192.168.50.20/live");
    expect(screen.getByRole("alert")).toHaveTextContent(/^Confira o IP/);
    expect(screen.queryByText("Celular ou câmera IP 1")).toBeNull();

    await usuario.clear(screen.getByLabelText("IP"));
    for (let i = 0; i < 2; i += 1) {
      await adicionarCelular(usuario);
    }
    await usuario.click(screen.getByLabelText("Câmera Falsa 1"));
    await usuario.click(screen.getByLabelText("Câmera Falsa 2"));
    expect(screen.getByLabelText("IP")).toBeDisabled();

    await usuario.click(screen.getByRole("button", { name: "Remover Celular ou câmera IP 1" }));
    expect(screen.queryByRole("region", { name: /Celular ou câmera IP 1$/ })).toBeNull();
    expect(screen.getByRole("region", { name: "Câmera 3: Celular ou câmera IP 2" })).toBeInTheDocument();
    expect(screen.getByLabelText("IP")).toBeEnabled();
  });

  it("colar em qualquer campo separa o endereço; digitado no IP, separa ao adicionar, para conferir", async () => {
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await usuario.click(await screen.findByLabelText("Senha (opcional)"));
    await usuario.paste("rtsp://teste:a%40b@192.168.50.30:1554/cam?channel=1");
    const conferir = () => {
      expect(screen.getByLabelText("IP")).toHaveValue("192.168.50.30");
      expect(screen.getByLabelText("Porta")).toHaveValue("1554");
      expect(screen.getByLabelText("Caminho")).toHaveValue("/cam?channel=1");
      expect(screen.getByLabelText("Usuário (opcional)")).toHaveValue("teste");
      expect(screen.getByLabelText("Senha (opcional)")).toHaveValue("a@b");
    };
    conferir();

    await usuario.clear(screen.getByLabelText("IP"));
    await usuario.type(screen.getByLabelText("IP"), "rtsp://teste:a%40b@192.168.50.30:1554/cam?channel=1");
    await usuario.click(screen.getByRole("button", { name: "Adicionar" }));
    conferir();
    expect(screen.queryByRole("region", { name: /^Câmera 1/ })).toBeNull();

    // Colar um texto comum num campo continua sendo colar.
    await usuario.clear(screen.getByLabelText("Senha (opcional)"));
    await usuario.click(screen.getByLabelText("Senha (opcional)"));
    await usuario.paste("outra");
    expect(screen.getByLabelText("Senha (opcional)")).toHaveValue("outra");
  });

  it("câmera sem usuário e senha: basta deixar os dois em branco; com o nome dado", async () => {
    const usuario = userEvent.setup();
    const FONTE_0 = FONTE.replace(TR[1] ?? "", TR[0] ?? "");
    const { chamadas } = await montarSistema(
      { ...base(), ...LUTA, [`PUT ${FONTE_0}`]: fonteSaida },
      { historico: [CAMINHO], config: CONFIG },
    );
    await usuario.type(await screen.findByLabelText("Nome (opcional)"), "Câmera do fundo");
    await usuario.click(screen.getByLabelText("IP"));
    await usuario.paste("rtsp://192.168.50.30/cam/realmonitor?channel=1");
    expect(screen.getByText(/pode ser vista por qualquer pessoa na mesma rede/)).toBeInTheDocument();

    // Só um dos dois é recusado; os dois em branco servem.
    await usuario.type(screen.getByLabelText("Usuário (opcional)"), "teste");
    await usuario.click(screen.getByRole("button", { name: "Adicionar" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/^Falta o usuário ou a senha/);
    await usuario.clear(screen.getByLabelText("Usuário (opcional)"));

    await usuario.click(screen.getByRole("button", { name: "Adicionar" }));
    expect(camera(1)).toHaveAccessibleName("Câmera 1: Câmera do fundo");
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    await usuario.click(await screen.findByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(chamadas.find((c) => c.metodo === "PUT" && c.caminho === FONTE_0)?.corpo).toEqual({
        endereco: "rtsp://192.168.50.30:554/cam/realmonitor?channel=1",
      });
    });
  });

  it("endereço recusado pelo backend: mostra o motivo com o nome da fonte e cancela as transmissões", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      { ...base(), ...LUTA, [`PUT ${FONTE}`]: problema(422, "endereco-recusado") },
      { historico: [CAMINHO], config: CONFIG },
    );
    await prepararComCelular(usuario);
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    expect(await screen.findByText(/^Celular ou câmera IP 1: Endereço RTSP recusado/)).toBeInTheDocument();
    await waitFor(() => {
      expect(chamadas.filter((c) => c.caminho.endsWith("/cancelar")).map((c) => c.caminho)).toEqual([
        `/api/v1/dojos/${A}/transmissoes/${TR[0]}/cancelar`,
        `/api/v1/dojos/${A}/transmissoes/${TR[1]}/cancelar`,
      ]);
    });
    expect(roteiro.capturas).toHaveLength(0);
  });

  it.each([
    ["whep-indisponivel", /^Celular ou câmera IP 1: O gateway não respondeu\./],
    ["fonte-sem-resposta", /^Celular ou câmera IP 1: A câmera recusou a conexão ou não respondeu\./],
    ["sem-video", /^Celular ou câmera IP 1: A câmera conectou, mas não mandou imagem em 20 s\..* H\.264\.$/],
  ])("sem vídeo do gateway (%s): a mensagem diz o que conferir", async (motivo, mensagem) => {
    roteiro.erroWhep = motivo;
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA, [`PUT ${FONTE}`]: fonteSaida }, { historico: [CAMINHO], config: CONFIG });
    await prepararComCelular(usuario);
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    expect(await screen.findByText(mensagem)).toBeInTheDocument();
    expect(roteiro.capturas).toHaveLength(0);
  });

  // --- Celulares da conta (F08-08g, #258) ------------------------------------------------------------------------

  const CELULARES = "GET /api/v1/me/cameras";
  const CEL = "90000000-0000-0000-0000-000000000001";
  const celular = (extra: Record<string, unknown> = {}) => ({
    id: CEL,
    nome: "Moto do Edu",
    estado: "pronta",
    em_uso: false,
    ...extra,
  });
  /** A lista que o servidor devolve agora; o teste a troca, e a tela a lê a cada 3 s. */
  const listaViva = (inicial: unknown[]) => {
    const lista = { atual: { status: 200, corpo: inicial as unknown } };
    return { lista, rota: { [CELULARES]: () => lista.atual } };
  };
  const PRAZO = { timeout: 5000 };

  it("celular da conta: marca na lista, junto da webcam, e começa sem digitar o endereço (#258)", async () => {
    const usuario = userEvent.setup();
    const { rota } = listaViva([celular(), celular({ id: "outro", nome: "Tablet", em_uso: true })]);
    const { chamadas } = await montarSistema(
      { ...base(), ...LUTA, ...rota, [`PUT ${FONTE}`]: fonteSaida },
      { historico: [CAMINHO], config: CONFIG },
    );
    const lista = await screen.findByRole("group", { name: "Seus celulares" });
    // Nenhum vem marcado (GG3); o que está em outra luta não pode ser marcado.
    expect(await within(lista).findByLabelText("Moto do Edu")).not.toBeChecked();
    expect(within(lista).getByLabelText("Tablet")).toBeDisabled();
    expect(within(lista).getByText("em uso em outra luta")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Procurar câmeras deste computador" }));
    await usuario.click(await screen.findByLabelText("Câmera Falsa 1"));
    await usuario.click(within(lista).getByLabelText("Moto do Edu"));
    expect(camera(2)).toHaveAccessibleName("Câmera 2: Moto do Edu");
    expect(within(camera(2)).getByText("O vídeo aparece ao começar.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText(/^\d motores? para 2 câmeras$/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    expect(await screen.findByRole("button", { name: "Parar" })).toBeEnabled();
    expect(chamadas.find((c) => c.metodo === "PUT" && c.caminho === FONTE)?.corpo).toEqual({ camera_id: CEL });
    expect(roteiro.instantes).toEqual(["captura", "chegada"]);

    // A lista não é mais consultada depois que a luta começa (GG4).
    const antes = chamadas.filter((c) => c.caminho === "/api/v1/me/cameras").length;
    await new Promise((pronto) => setTimeout(pronto, 3300));
    expect(chamadas.filter((c) => c.caminho === "/api/v1/me/cameras")).toHaveLength(antes);
  }, 15_000);

  it("celular marcado que pausa ou some continua marcado e bloqueia o começo até voltar (GG1, #258)", async () => {
    const usuario = userEvent.setup();
    const { lista, rota } = listaViva([]);
    await montarSistema({ ...base(), ...LUTA, ...rota }, { historico: [CAMINHO], config: CONFIG });
    expect(await screen.findByText(/^Abra a SenpAI Camera no celular/)).toBeInTheDocument();
    lista.atual = { status: 200, corpo: [celular()] };
    await usuario.click(await screen.findByLabelText("Moto do Edu", {}, PRAZO));
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    const comecarLuta = screen.getByRole("button", { name: "Começar a luta ao vivo" });
    await waitFor(() => {
      expect(comecarLuta).toBeEnabled();
    });

    lista.atual = { status: 200, corpo: [celular({ estado: "pausada" })] };
    expect(await screen.findByText(/^Moto do Edu está pausado\./, {}, PRAZO)).toBeInTheDocument();
    expect(comecarLuta).toBeDisabled();
    lista.atual = { status: 200, corpo: [] };
    expect(await screen.findByText(/^Moto do Edu saiu da lista\./, {}, PRAZO)).toBeInTheDocument();
    expect(screen.getByLabelText("Moto do Edu")).toBeChecked();
    expect(comecarLuta).toBeDisabled();
    lista.atual = { status: 200, corpo: [celular()] };
    await waitFor(() => {
      expect(comecarLuta).toBeEnabled();
    }, PRAZO);

    // O servidor perdeu o gateway: o marcado continua na tela, para poder ser desmarcado; depois, a lista some.
    lista.atual = problema(503, "gateway-indisponivel");
    expect(await screen.findByText(/^Moto do Edu saiu da lista\./, {}, PRAZO)).toBeInTheDocument();
    await usuario.click(screen.getByLabelText("Moto do Edu"));
    expect(screen.queryByRole("group", { name: "Seus celulares" })).toBeNull();
    expect(screen.queryByText(/saiu da lista/)).toBeNull();
  }, 30_000);

  it("servidor sem o app ou sem o gateway: a lista não aparece, e a conexão pelo IP continua (GG2, #258)", async () => {
    const { chamadas } = await montarSistema(
      { ...base(), ...LUTA, [CELULARES]: problema(503, "app-desligado") },
      { historico: [CAMINHO], config: CONFIG },
    );
    expect(await screen.findByLabelText("IP")).toBeInTheDocument();
    await waitFor(() => {
      expect(chamadas.some((c) => c.caminho === "/api/v1/me/cameras")).toBe(true);
    });
    await new Promise((pronto) => setTimeout(pronto, 3300));
    expect(chamadas.filter((c) => c.caminho === "/api/v1/me/cameras")).toHaveLength(1);
    expect(screen.queryByText("Seus celulares")).toBeNull();
  }, 15_000);

  it("limite de 4 câmeras vale também para os celulares (#258)", async () => {
    const usuario = userEvent.setup();
    const cinco = [1, 2, 3, 4, 5].map((n) => celular({ id: `c${String(n)}`, nome: `Cel ${String(n)}` }));
    await montarSistema({ ...base(), ...LUTA, ...listaViva(cinco).rota }, { historico: [CAMINHO], config: CONFIG });
    for (const n of [1, 2, 3, 4]) {
      await usuario.click(await screen.findByLabelText(`Cel ${String(n)}`));
    }
    expect(screen.getByLabelText("Cel 5")).toBeDisabled();
    await usuario.click(screen.getByLabelText("Cel 2"));
    expect(screen.getByLabelText("Cel 5")).toBeEnabled();
    expect(screen.getAllByRole("region", { name: /^Câmera \d/ })).toHaveLength(3);
  });

  const TOKEN = `POST ${FONTE}/token`;
  const tokenNovo = { status: 200, corpo: { token: "token-novo", token_expira_em: "2026-12-24T10:30:00Z" } };

  /** A luta no ar com uma câmera do navegador e o celular. */
  async function lutaComCelular(usuario: ReturnType<typeof userEvent.setup>, extra: Record<string, unknown>) {
    const montado = await montarSistema(
      { ...base(), ...LUTA, [`PUT ${FONTE}`]: fonteSaida, ...extra },
      { historico: [CAMINHO], config: CONFIG },
    );
    await prepararComCelular(usuario);
    return montado;
  }
  const comecar = async (usuario: ReturnType<typeof userEvent.setup>) => {
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    expect(await screen.findByRole("button", { name: "Parar" })).toBeEnabled();
    expect(roteiro.capturas).toHaveLength(2);
  };

  it("queda do celular: reconecta na mesma transmissão, com token novo, e a luta segue (#253)", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await lutaComCelular(usuario, { [TOKEN]: tokenNovo });
    await usuario.click(screen.getByLabelText(/Gravar/));
    await usuario.click(await screen.findByLabelText(/declar/i));
    await comecar(usuario);
    await quadros(2);
    for (const vez of [1, 2]) {
      const caida = roteiro.leituras.at(-1);
      let soltar: () => void = () => undefined;
      roteiro.segurarWhep = new Promise((r) => {
        soltar = r;
      });
      caida?.aoPerder?.();
      expect(await within(camera(2)).findByText(/^Reconectando à câmera/)).toBeInTheDocument();
      expect(within(camera(1)).queryByText(/^Reconectando/)).toBeNull();
      expect(caida?.fechada).toBe(true);
      expect(roteiro.capturas[vez]?.parada).toBe(true);
      soltar();
      await waitFor(() => {
        expect(within(camera(2)).queryByText(/^Reconectando/)).toBeNull();
      });
      expect(roteiro.capturas).toHaveLength(2 + vez);
    }
    expect(roteiro.capturas.map((c) => c.parada)).toEqual([false, true, true, false]);
    expect(roteiro.leituras.slice(1).map(({ url, token, esperaVideoMs }) => ({ url, token, esperaVideoMs }))).toEqual(
      Array(2).fill({ url: fonteSaida.corpo.whep_url, token: "token-novo", esperaVideoMs: 10_000 }),
    );
    // O endereço só foi ao servidor uma vez, e nenhuma transmissão nova foi aberta.
    expect(chamadas.filter((c) => c.metodo === "PUT" && c.caminho === FONTE)).toHaveLength(1);
    expect(chamadas.filter((c) => c.metodo === "POST" && c.caminho.endsWith("/transmissoes"))).toHaveLength(2);
    expect(within(camera(2)).getByText(/^A gravação desta câmera termina na primeira queda/)).toBeInTheDocument();
    expect(within(camera(1)).queryByText(/^A gravação desta câmera termina/)).toBeNull();

    roteiro.capturas[3]?.aoQuadro(capturado(performance.now()));
    expect(await within(camera(2)).findByText("3 no servidor, 0 esperando", {}, { timeout: 2000 })).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Parar" }));
    await waitFor(() => {
      expect(local(roteador)).toBe(`/dojo/${A}/analises/${ANALISE}`);
    });
    expect(roteiro.leituras.every((l) => l.fechada)).toBe(true);
  });

  it("gateway sem resposta: tenta de novo; Parar no meio fecha a conexão que chega tarde (#253)", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await lutaComCelular(usuario, {
      [TOKEN]: [problema(503, "gateway-indisponivel"), tokenNovo],
    });
    await comecar(usuario);
    await quadros(2);
    let soltar: () => void = () => undefined;
    roteiro.segurarWhep = new Promise((r) => {
      soltar = r;
    });
    roteiro.leituras[0]?.aoPerder?.();
    await waitFor(
      () => {
        expect(roteiro.leituras).toHaveLength(2);
      },
      { timeout: 4000 },
    );
    expect(chamadas.filter((c) => c.caminho === `${FONTE}/token`)).toHaveLength(2);
    expect(within(camera(2)).getByText(/^Reconectando/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Parar" }));
    soltar();
    await waitFor(() => {
      expect(roteiro.leituras[1]?.fechada).toBe(true);
    });
    expect(roteiro.capturas).toHaveLength(2);
    await waitFor(() => {
      expect(local(roteador)).toBe(`/dojo/${A}/analises/${ANALISE}`);
    });
  });

  it("queda enquanto as câmeras abrem: a reconexão começa com a luta; Cancelar no meio a encerra (#253)", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await lutaComCelular(usuario, { [TOKEN]: problema(503, "gateway-indisponivel") });
    let soltar: () => void = () => undefined;
    roteiro.segurarWhep = new Promise((r) => {
      soltar = r;
    });
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(roteiro.leituras).toHaveLength(1);
    });
    roteiro.leituras[0]?.aoPerder?.();
    soltar();
    expect(await within(camera(2)).findByText(/^Reconectando/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }));
    await usuario.click(screen.getByRole("button", { name: "Sim, cancelar e apagar" }));
    const tentativas = chamadas.filter((c) => c.caminho === `${FONTE}/token`).length;
    await new Promise((pronto) => setTimeout(pronto, 2300));
    expect(chamadas.filter((c) => c.caminho === `${FONTE}/token`)).toHaveLength(tentativas);
    expect(roteiro.leituras).toHaveLength(1);
  });

  it("imagem que muda de tamanho: avisa só naquela câmera, e o aviso some quando a posição volta (#264)", async () => {
    const usuario = userEvent.setup();
    await montarSistema({ ...base(), ...LUTA }, { historico: [CAMINHO], config: CONFIG });
    await prepararAte(usuario);
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(roteiro.capturas).toHaveLength(2);
    });
    await quadros(1);
    const girado = (): QuadroCapturado => ({
      capturadoMs: performance.now(),
      pixels: () => ({ pixels: new ArrayBuffer(32), largura: 2, altura: 4 }),
    });
    act(() => {
      roteiro.capturas[1]?.aoQuadro(girado());
    });
    const aviso = /^A imagem mudou de posição, e os quadros novos não entram na análise\./;
    expect(await within(camera(2)).findByText(aviso)).toBeInTheDocument();
    expect(within(camera(1)).queryByText(aviso)).toBeNull();
    await quadros(1);
    await waitFor(() => {
      expect(within(camera(2)).queryByText(aviso)).toBeNull();
    });
  });

  it("fonte perdida durante a luta: avisa no cartão e para só a captura dela", async () => {
    const usuario = userEvent.setup();
    // A fonte já saiu do gateway (reinício ou 2 h): não adianta tentar de novo (RC6).
    await montarSistema(
      { ...base(), ...LUTA, [`PUT ${FONTE}`]: fonteSaida, [TOKEN]: problema(409, "fonte-ausente") },
      { historico: [CAMINHO], config: CONFIG },
    );
    await prepararComCelular(usuario);
    await usuario.click(screen.getByRole("button", { name: "Começar a luta ao vivo" }));
    await waitFor(() => {
      expect(roteiro.capturas).toHaveLength(2);
    });
    // Sem sinal: aviso provisório, que some com a volta do vídeo, sem parar a captura (#247).
    roteiro.leituras[0]?.aoSinal?.(false);
    expect(await within(camera(2)).findByText(/^Sem sinal da câmera/)).toBeInTheDocument();
    expect(within(camera(1)).queryByText(/^Sem sinal da câmera/)).toBeNull();
    expect(roteiro.capturas[1]?.parada).toBe(false);
    roteiro.leituras[0]?.aoSinal?.(true);
    await waitFor(() => {
      expect(within(camera(2)).queryByText(/^Sem sinal da câmera/)).toBeNull();
    });

    roteiro.leituras[0]?.aoSinal?.(false);
    roteiro.leituras[0]?.aoPerder?.();
    expect(await within(camera(2)).findByText(/^Conexão com a fonte perdida/)).toBeInTheDocument();
    expect(within(camera(2)).queryByText(/^Sem sinal da câmera/)).toBeNull();
    expect(roteiro.capturas[1]?.parada).toBe(true);
    expect(roteiro.capturas[0]?.parada).toBe(false);
  });
});
