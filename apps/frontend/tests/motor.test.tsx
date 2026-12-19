import type { WorkerLike, WorkerRequest, WorkerResponse } from "@senpai/browser-engine";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { validarConfig, type Config, type ModeloConfig } from "../src/config";
import { baixarModelo, ErroModelo, hex } from "../src/motor/modelo";
import { abrirMotor, identidade } from "../src/motor/motor";
import { responder, type Leitor, type Resposta } from "../plugins/modelo-local";
import { CONFIG_DEV, montarSistema, PERFIL } from "./apoio";

/** Worker falso com o protocolo do motor: responde ao `init` conforme o roteiro do teste. */
class WorkerFalso implements WorkerLike {
  onmessage: ((ev: { data: WorkerResponse }) => void) | null = null;
  recebidas: WorkerRequest[] = [];
  encerrado = false;
  constructor(private readonly aoIniciar: WorkerResponse) {}
  postMessage(msg: WorkerRequest): void {
    this.recebidas.push(msg);
    if (msg.type === "init") {
      queueMicrotask(() => this.onmessage?.({ data: this.aoIniciar }));
    } else if (msg.type === "dispose") {
      queueMicrotask(() => this.onmessage?.({ data: { type: "disposed" } }));
    }
  }
  terminate(): void {
    this.encerrado = true;
  }
  emitir(data: WorkerResponse): void {
    this.onmessage?.({ data });
  }
}

const roteiro = vi.hoisted(() => ({ worker: null as WorkerLike | null }));
vi.mock("../src/motor/worker", () => ({ criarWorker: () => roteiro.worker }));

const BYTES = new TextEncoder().encode("modelo de teste").buffer;
const SHA = hex(await crypto.subtle.digest("SHA-256", BYTES));
const OUTRO = "f".repeat(64);
const MODELO: ModeloConfig = {
  nome: "yolo26n-pose",
  url: "/modelo/yolo26n-pose.onnx",
  sha256: SHA,
  origemSha256: OUTRO,
};
const CONFIG: Config = { ...CONFIG_DEV, modelo: MODELO };
const GPU = {
  preference: "high-performance",
  vendor: "nvidia",
  architecture: "ada",
  device: "",
  description: "",
} as const;

function respostaDoModelo(corpo: ArrayBuffer = BYTES, cabecalhos: Record<string, string> = {}) {
  return new Response(corpo, { status: 200, headers: { "content-length": String(corpo.byteLength), ...cabecalhos } });
}

describe("validarConfig com o modelo", () => {
  const base = { ambiente: "dev", site: "https://site.exemplo" };
  const modelo = { nome: "yolo26n-pose", url: "/modelo/a.onnx", sha256: SHA };

  it("aceita o bloco modelo, com ou sem o SHA-256 de origem", () => {
    expect(validarConfig({ ...base, modelo })?.modelo).toEqual({ ...modelo, origemSha256: null });
    expect(validarConfig({ ...base, modelo: { ...modelo, origem_sha256: OUTRO } })?.modelo?.origemSha256).toBe(OUTRO);
    expect(validarConfig(base)).not.toHaveProperty("modelo");
  });

  it.each([
    ["não é objeto", "x"],
    ["sem nome", { ...modelo, nome: "" }],
    ["outra origem", { ...modelo, url: "https://cdn.exemplo/a.onnx" }],
    ["sem barra inicial", { ...modelo, url: "modelo/a.onnx" }],
    ["protocolo relativo", { ...modelo, url: "//cdn.exemplo/a.onnx" }],
    ["SHA-256 inválido", { ...modelo, sha256: "abc" }],
    ["origem inválida", { ...modelo, origem_sha256: "abc" }],
  ])("recusa a configuração com o modelo %s", (_caso, bloco) => {
    expect(validarConfig({ ...base, modelo: bloco })).toBeNull();
  });
});

describe("baixarModelo", () => {
  it("baixa sem cache, informa o progresso e confere o SHA-256", async () => {
    const buscar = vi.fn(() => Promise.resolve(respostaDoModelo()));
    const progresso = vi.fn();
    const bytes = await baixarModelo(MODELO, { buscar, progresso });
    expect(hex(await crypto.subtle.digest("SHA-256", bytes))).toBe(SHA);
    expect(buscar).toHaveBeenCalledWith(MODELO.url, expect.objectContaining({ cache: "no-store" }));
    expect(progresso).toHaveBeenLastCalledWith({ recebidos: BYTES.byteLength, total: BYTES.byteLength });
  });

  it("sem tamanho informado, o total fica nulo; repassa o sinal", async () => {
    const progresso = vi.fn();
    const sinal = new AbortController().signal;
    const buscar = vi.fn(() => Promise.resolve(new Response(BYTES)));
    await baixarModelo(MODELO, { buscar, progresso, sinal });
    expect(progresso).toHaveBeenLastCalledWith({ recebidos: BYTES.byteLength, total: null });
    expect(buscar).toHaveBeenCalledWith(MODELO.url, expect.objectContaining({ signal: sinal }));
  });

  it("sem corpo em fluxo, lê o arquivo inteiro", async () => {
    const resposta = {
      ok: true,
      status: 200,
      headers: new Headers(),
      body: null,
      arrayBuffer: () => Promise.resolve(BYTES),
    };
    await expect(baixarModelo(MODELO, { buscar: () => Promise.resolve(resposta as Response) })).resolves.toBe(BYTES);
  });

  it("recusa o arquivo com outro SHA-256", async () => {
    const erro = await baixarModelo(
      { ...MODELO, sha256: OUTRO },
      { buscar: () => Promise.resolve(respostaDoModelo()) },
    ).catch((e: unknown) => e);
    expect(erro).toBeInstanceOf(ErroModelo);
    expect((erro as ErroModelo).motivo).toBe("divergente");
  });

  it("falha de rede e resposta de erro viram falha de download", async () => {
    const rede = await baixarModelo(MODELO, { buscar: () => Promise.reject(new Error("sem rede")) }).catch(
      (e: unknown) => e,
    );
    expect((rede as ErroModelo).motivo).toBe("download");
    const http = await baixarModelo(MODELO, {
      buscar: () => Promise.resolve(new Response(null, { status: 404 })),
    }).catch((e: unknown) => e);
    expect((http as ErroModelo).message).toBe("HTTP 404");
    // Uma rejeição que não é Error (o fetch não faz isso, mas o código trata).
    // eslint-disable-next-line @typescript-eslint/prefer-promise-reject-errors
    const texto = await baixarModelo(MODELO, { buscar: () => Promise.reject("texto") }).catch((e: unknown) => e);
    expect((texto as ErroModelo).message).toBe("texto");
  });
});

describe("abrirMotor", () => {
  it("identifica o modelo com e sem os pesos de origem", () => {
    expect(identidade(MODELO)).toEqual({ name: MODELO.nome, weightsSha256: SHA, params: { source_sha256: OUTRO } });
    expect(identidade({ ...MODELO, origemSha256: null })).toEqual({ name: MODELO.nome, weightsSha256: SHA });
  });

  it("encerra o worker quando o motor não abre", async () => {
    const worker = new WorkerFalso({ type: "error", id: null, message: "sem WebAssembly" });
    await expect(abrirMotor(MODELO, BYTES.slice(0), () => worker, vi.fn())).rejects.toThrow("sem WebAssembly");
    expect(worker.encerrado).toBe(true);
  });
});

describe("plugin do modelo local", () => {
  const pasta = new URL("file:///modelos/");
  const publico = new URL("file:///publico/config.json");
  const manifesto = {
    name: "yolo26n-pose",
    sha256: OUTRO,
    exports: { onnx: { file: "yolo26n-pose.onnx", sha256: SHA } },
  };
  const leitor = (existe: boolean, man: object = manifesto): Leitor => ({
    existe: () => existe,
    ler: () => new Uint8Array([1, 2, 3]),
    lerTexto: (url) => JSON.stringify(url.href.endsWith("manifest.json") ? man : { ambiente: "dev", site: "http://s" }),
  });
  const resposta = () => {
    const r = { statusCode: 0, cabecalhos: {} as Record<string, string>, corpo: undefined as unknown };
    const res: Resposta = {
      get statusCode() {
        return r.statusCode;
      },
      set statusCode(valor: number) {
        r.statusCode = valor;
      },
      setHeader: (nome, valor) => {
        r.cabecalhos[nome] = valor;
      },
      end: (corpo) => {
        r.corpo = corpo;
      },
    };
    return { r, res };
  };

  it("acrescenta o modelo ao config.json só se o arquivo existir", () => {
    const com = resposta();
    expect(responder({ url: "/config.json?x=1", method: "GET" }, com.res, pasta, publico, leitor(true))).toBe(true);
    expect(JSON.parse(com.r.corpo as string)).toEqual({
      ambiente: "dev",
      site: "http://s",
      modelo: { nome: "yolo26n-pose", url: "/modelo/yolo26n-pose.onnx", sha256: SHA, origem_sha256: OUTRO },
    });
    expect(com.r.cabecalhos["Cache-Control"]).toBe("no-store");
    const sem = resposta();
    responder({ url: "/config.json" }, sem.res, pasta, publico, leitor(false));
    expect(JSON.parse(sem.r.corpo as string)).not.toHaveProperty("modelo");
    const semOnnx = resposta();
    responder({ url: "/config.json" }, semOnnx.res, pasta, publico, leitor(true, { name: "x", sha256: OUTRO }));
    expect(JSON.parse(semOnnx.r.corpo as string)).not.toHaveProperty("modelo");
  });

  it("entrega só o arquivo do manifesto; o resto segue para o Vite", () => {
    const ok = resposta();
    responder({ url: "/modelo/yolo26n-pose.onnx", method: "GET" }, ok.res, pasta, publico, leitor(true));
    expect(ok.r).toMatchObject({ statusCode: 200, corpo: new Uint8Array([1, 2, 3]) });
    expect(ok.r.cabecalhos["Content-Type"]).toBe("application/octet-stream");
    const outro = resposta();
    responder({ url: "/modelo/outro.onnx" }, outro.res, pasta, publico, leitor(true));
    expect(outro.r.statusCode).toBe(404);
    const ausente = resposta();
    responder({ url: "/modelo/yolo26n-pose.onnx" }, ausente.res, pasta, publico, leitor(false));
    expect(ausente.r.statusCode).toBe(404);
    expect(responder({ url: "/index.html" }, resposta().res, pasta, publico, leitor(true))).toBe(false);
    expect(responder({}, resposta().res, pasta, publico, leitor(true))).toBe(false);
    expect(responder({ url: "/config.json", method: "POST" }, resposta().res, pasta, publico, leitor(true))).toBe(
      false,
    );
  });
});

describe("tela do motor", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(respostaDoModelo())),
    );
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    roteiro.worker = null;
  });

  const ME = { "GET /api/v1/me": { status: 200, corpo: PERFIL } };

  it("sem o modelo na configuração, avisa que a análise não está disponível", async () => {
    await montarSistema(ME, { historico: ["/motor"] });
    expect(await screen.findByText("A análise com pose não está disponível neste ambiente.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Preparar o motor" })).toBeNull();
    expect(screen.getByRole("link", { name: "Motor de análise" })).toBeInTheDocument();
  });

  it("prepara no WebGPU, mostra a GPU, passa para a CPU com o motivo e encerra", async () => {
    const usuario = userEvent.setup();
    const worker = new WorkerFalso({ type: "ready", mode: "webgpu", fallbackReason: null, gpu: GPU });
    roteiro.worker = worker;
    await montarSistema(ME, { historico: ["/motor"], config: CONFIG });
    expect(await screen.findByText(/^Modelo yolo26n-pose/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("WebGPU (placa de vídeo)")).toBeInTheDocument();
    expect(screen.getByText("nvidia · ada")).toBeInTheDocument();
    const init = worker.recebidas.find((m) => m.type === "init");
    expect(init?.type === "init" && init.identity.weightsSha256).toBe(SHA);

    worker.emitir({ type: "event", event: { type: "warning", reason: "lento" } });
    expect(await screen.findByText("Aviso do motor: lento")).toBeInTheDocument();
    worker.emitir({
      type: "event",
      event: { type: "fallback", from: "webgpu", to: "cpu", reason: "dispositivo perdido" },
    });
    expect(await screen.findByText("CPU (WebAssembly), mais lento")).toBeInTheDocument();
    expect(screen.getByText("dispositivo perdido")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Encerrar o motor" }));
    expect(await screen.findByRole("button", { name: "Preparar o motor" })).toBeInTheDocument();
    expect(worker.recebidas.some((m) => m.type === "dispose")).toBe(true);
  });

  it("na CPU desde o início, mostra o motivo; GPU sem nome; falha durante a execução", async () => {
    const usuario = userEvent.setup();
    const worker = new WorkerFalso({ type: "ready", mode: "cpu", fallbackReason: "navigator.gpu ausente", gpu: null });
    roteiro.worker = worker;
    await montarSistema(ME, { historico: ["/motor"], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("navigator.gpu ausente")).toBeInTheDocument();
    worker.emitir({ type: "event", event: { type: "failed", reason: "quebrou" } });
    expect(await screen.findByText("O motor parou com erro.")).toBeInTheDocument();
    expect(screen.getByText("Detalhe técnico: quebrou")).toBeInTheDocument();
    worker.emitir({ type: "event", event: { type: "warning", reason: "ignorado" } });
    expect(screen.queryByText("Aviso do motor: ignorado")).toBeNull();
  });

  it("WebGPU sem nome da placa", async () => {
    const usuario = userEvent.setup();
    roteiro.worker = new WorkerFalso({
      type: "ready",
      mode: "webgpu",
      fallbackReason: null,
      gpu: { ...GPU, vendor: "", architecture: "" },
    });
    await montarSistema(ME, { historico: ["/motor"], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("não informada pelo navegador")).toBeInTheDocument();
  });

  it("modelo divergente é recusado; abertura com erro; tentar de novo", async () => {
    const usuario = userEvent.setup();
    roteiro.worker = new WorkerFalso({ type: "error", id: null, message: "sem WebAssembly" });
    await montarSistema(ME, { historico: ["/motor"], config: { ...CONFIG, modelo: { ...MODELO, sha256: OUTRO } } });
    await usuario.click(await screen.findByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("O modelo baixado não confere com o esperado e foi recusado.")).toBeInTheDocument();
    expect(roteiro.worker).toBeInstanceOf(WorkerFalso);
  });

  it("falha ao abrir e progresso sem tamanho", async () => {
    const usuario = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response(BYTES))),
    );
    roteiro.worker = new WorkerFalso({ type: "error", id: null, message: "sem WebAssembly" });
    await montarSistema(ME, { historico: ["/motor"], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("O motor não abriu neste navegador.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  it("falha de rede ao baixar", async () => {
    const usuario = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new Error("sem rede"))),
    );
    await montarSistema(ME, { historico: ["/motor"], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText("Não foi possível baixar o modelo.")).toBeInTheDocument();
  });

  it("sair da tela durante o preparo encerra o motor que abrir depois", async () => {
    const usuario = userEvent.setup();
    let liberar: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise<Response>((fim) => {
            liberar = fim;
          }),
      ),
    );
    const worker = new WorkerFalso({ type: "ready", mode: "cpu", fallbackReason: null, gpu: null });
    roteiro.worker = worker;
    const { roteador } = await montarSistema(ME, { historico: ["/motor"], config: CONFIG });
    await usuario.click(await screen.findByRole("button", { name: "Preparar o motor" }));
    expect(await screen.findByText(/^Baixando o modelo/)).toBeInTheDocument();
    await roteador.navigate("/");
    liberar(respostaDoModelo());
    await waitFor(() => {
      expect(worker.recebidas).toHaveLength(0);
    });
  });
});
