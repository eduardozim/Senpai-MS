/** Treinamento de IA com a pasta (F09-03b, #299): confirmação, registro, fila da extração, pausas e falhas. */
import type { InferResult, Mode, WorkerLike, WorkerRequest, WorkerResponse } from "@senpai/browser-engine";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ErroFonte } from "../src/analise/fonte-video";
import { Cancelado, type Quadro } from "../src/analise/processar";
import type { Config } from "../src/config";
import {
  arquivosDaPasta,
  escolherPasta,
  esquecerPasta,
  guardarPasta,
  pastaGuardada,
  podeLer,
  type Pasta,
} from "../src/importacao/acesso";
import { Sha256 } from "../src/importacao/sha256";
import { abrirVideo, SemLeituraDeQuadros, VideoParado } from "../src/importacao/video";
import { hex } from "../src/motor/modelo";
import { BUSCA_VAZIA, CONFIG_DEV, montarSistema, PERFIL, problema, type Chamada } from "./apoio";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

const LAB = "/api/v1/admin/laboratorio";
const F = "10000000-0000-0000-0000-00000000000f";
const L = "20000000-0000-0000-0000-00000000000a";
const ok = (corpo: unknown, status = 200) => ({ status, corpo });

/** O que o motor e o vídeo falsos fazem em cada teste. */
interface Roteiro {
  modo: (quadro: number) => string;
  falhaNoQuadro: number | null;
  abrir: ((nome: string) => Promise<unknown>) | null;
  retomadas: number[];
}
const roteiro = vi.hoisted((): Roteiro => ({
  modo: () => "webgpu",
  falhaNoQuadro: null,
  abrir: null,
  retomadas: [],
}));

class MotorFalso implements WorkerLike {
  onmessage: ((ev: { data: WorkerResponse }) => void) | null = null;
  postMessage(msg: WorkerRequest): void {
    const responder = (data: WorkerResponse) => {
      queueMicrotask(() => this.onmessage?.({ data }));
    };
    if (msg.type === "init") {
      responder({ type: "ready", mode: "webgpu", fallbackReason: null, gpu: null });
    } else if (msg.type === "dispose") {
      responder({ type: "disposed" });
    } else if (msg.type === "infer") {
      if (msg.sourceId !== "aquecimento" && msg.frameIndex === roteiro.falhaNoQuadro) {
        roteiro.falhaNoQuadro = null;
        responder({ type: "error", id: msg.id, message: "motor caiu" });
        return;
      }
      const mode = (msg.sourceId === "aquecimento" ? "webgpu" : roteiro.modo(msg.frameIndex)) as Mode;
      const result = {
        frame: { source_id: msg.sourceId, frame_index: msg.frameIndex, timestamp_ms: msg.timestampMs, persons: [] },
        mode,
        timings: { preprocessMs: 0, inferenceMs: 0, postprocessMs: 0 },
      } as unknown as InferResult;
      responder({ type: "result", id: msg.id, result });
    }
  }
  terminate(): void {
    // nada a liberar
  }
}

vi.mock("../src/importacao/worker", () => ({ criarWorkerDoHash: () => new WorkerDoHashFalso() }));
vi.mock("../src/motor/worker", () => ({ criarWorker: () => new MotorFalso() }));
vi.mock("../src/analise/fonte-video", async (original) => ({
  ...(await original<typeof import("../src/analise/fonte-video")>()),
  fonteDoVideo: (_elemento: unknown, endereco: string) =>
    roteiro.abrir === null ? Promise.reject(new Error("sem fonte")) : roteiro.abrir(endereco),
}));

/** Vídeo com quadros nestes instantes; `portao` segura o quadro até o teste liberar. */
function fonteFalsa(
  tempos: number[],
  { duracaoMs = 180_000, portao = null }: { duracaoMs?: number | null; portao?: Promise<void> | null } = {},
) {
  const fila = [...tempos];
  return {
    largura: 4,
    altura: 2,
    duracaoMs,
    retomar: (ms: number) => {
      roteiro.retomadas.push(ms);
    },
    proximo: async (): Promise<Quadro | null> => {
      await portao;
      const tempo = fila.shift();
      return tempo === undefined ? null : { tempoMs: tempo, pixels: new ArrayBuffer(32) };
    },
    encerrar: vi.fn(),
  };
}

function arquivo(caminho: string, conteudo = caminho): File {
  const novo = new File([conteudo], caminho.split("/").at(-1) ?? "", { type: "video/mp4", lastModified: 1 });
  return Object.defineProperty(novo, "webkitRelativePath", { value: caminho });
}
const hashDe = (conteudo: string) => new Sha256().acrescentar(new TextEncoder().encode(conteudo)).fim();

const BYTES = new TextEncoder().encode("modelo de teste").buffer;
const CONFIG: Config = {
  ...CONFIG_DEV,
  modelo: {
    nome: "yolo26n-pose",
    url: "/modelo/m.onnx",
    sha256: hex(await crypto.subtle.digest("SHA-256", BYTES)),
    origemSha256: null,
  },
};

interface Extracao {
  id: string;
  situacao: string;
  recusa: string | null;
  pedacos: number;
  execucao: string | null;
  ultimo_quadro: number | null;
  fim_ms: number | null;
}
const extracao = (n: number, extra: Partial<Extracao> = {}) => ({
  id: `e${String(n)}`,
  situacao: "aberta",
  recusa: null,
  duracao_ms: 180_000,
  pedacos: 0,
  bytes: 0,
  quadros: 0,
  quadros_com_pessoa: 0,
  quadros_com_duas: 0,
  ultimo_quadro: null,
  inicio_ms: null,
  fim_ms: null,
  fps: null,
  maior_intervalo_ms: null,
  execucao: null,
  ...extra,
});

/** O registro de um vídeo cujo conteúdo é `conteudo`. */
const video = (n: number, conteudo: string, extra: Record<string, unknown> = {}) => ({
  id: `v${String(n)}`,
  fonte_id: F,
  licenca_id: L,
  sha256: hashDe(conteudo),
  tamanho_bytes: 10,
  youtube_id: null,
  finalidade: "treino",
  criado_em: "2026-12-28T12:00:00Z",
  liberado_em: null,
  retirado_em: null,
  pode_treinar: true,
  motivos: [],
  pode_extrair: true,
  nao_serve: null,
  nao_serve_em: null,
  extracao: null,
  ...extra,
});
const fonte = { id: F, tipo: "propria", nome: "Lutas", endereco: null, criada_em: "2026-12-28T12:00:00Z" };
const licenca = {
  id: L,
  fonte_id: F,
  permite_treino: true,
  permite_comercial: true,
  vale_de: "2026-01-01",
  vale_ate: null,
  sem_menores: true,
  filmados_autorizaram: true,
  referencia: "x",
  criada_em: "2026-12-28T12:00:00Z",
  retirada_em: null,
};
const base = {
  ...BUSCA_VAZIA,
  "GET /api/v1/me": ok({ ...PERFIL, administrador: true }),
  [`GET ${LAB}/fontes`]: ok([fonte]),
  [`GET ${LAB}/fontes/${F}/licencas`]: ok([licenca]),
  [`GET ${LAB}/manifesto`]: ok({ versao: "x", gerado_em: "2026-12-28T12:00:00Z", videos: [] }),
  [`GET ${LAB}/videos`]: ok([]),
  [`GET ${LAB}/acompanhamentos`]: ok([]),
};
/** As rotas da extração do vídeo `n`, com o servidor contando os pedaços. */
function rotasDaExtracao(n: number, inicial: Partial<Extracao> = {}, final: Partial<Extracao> = {}) {
  let atual = extracao(n, inicial);
  const receber = ({ caminho }: Chamada) => {
    atual = { ...atual, pedacos: Number(caminho.split("/").at(-1)) + 1 };
    return ok(atual);
  };
  return {
    [`POST ${LAB}/videos/v${String(n)}/extracao`]: () => ok(atual),
    ...Object.fromEntries(
      [0, 1, 2, 3].map((p) => [`PUT ${LAB}/extracoes/e${String(n)}/pedacos/${String(p)}`, receber]),
    ),
    [`POST ${LAB}/extracoes/e${String(n)}/concluir`]: () => ok({ ...atual, situacao: "concluida", ...final }),
    [`POST ${LAB}/extracoes/e${String(n)}/arquivo-ilegivel`]: () =>
      ok({ ...atual, situacao: "recusada", recusa: "arquivo-ilegivel" }),
    [`POST ${LAB}/extracoes/e${String(n)}/cancelar`]: () => {
      atual = extracao(n);
      return ok({ ...atual, situacao: "cancelada" });
    },
  };
}

const daApi = (chamadas: Chamada[]) =>
  chamadas.filter((c) => c.metodo !== "GET").map((c) => `${c.metodo} ${c.caminho.replace(LAB, "")}`);

async function abrirPagina(rotas: Parameters<typeof montarSistema>[0], config: Config = CONFIG) {
  const sistema = await montarSistema({ ...base, ...rotas }, { historico: ["/admin/laboratorio"], config });
  await screen.findByRole("button", { name: "Escolher a pasta" });
  return sistema;
}
const escolher = (...arquivos: File[]) => {
  const entrada = screen.getByLabelText("Pasta dos vídeos, com as subpastas");
  fireEvent.change(entrada, { target: { files: arquivos } });
};

let escondida = false;

beforeEach(() => {
  hashFalso.reiniciar();
  escondida = false;
  roteiro.modo = () => "webgpu";
  roteiro.falhaNoQuadro = null;
  roteiro.abrir = () => Promise.resolve(fonteFalsa([0, 40]));
  roteiro.retomadas = [];
  URL.createObjectURL = vi.fn(() => "blob:teste");
  URL.revokeObjectURL = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(BYTES))),
  );
  vi.spyOn(document, "hidden", "get").mockImplementation(() => escondida);
  // O jsdom não tem a leitura dos quadros nem o erro do vídeo, que no navegador é nulo enquanto ele está bom.
  Object.assign(HTMLVideoElement.prototype, { requestVideoFrameCallback: () => 0, error: null });
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  Reflect.deleteProperty(HTMLVideoElement.prototype, "requestVideoFrameCallback");
  Reflect.deleteProperty(HTMLVideoElement.prototype, "error");
  Reflect.deleteProperty(window, "showDirectoryPicker");
  Reflect.deleteProperty(navigator, "locks");
  Reflect.deleteProperty(navigator, "wakeLock");
});

describe("a pasta", () => {
  it("sem confirmação, nada é lido nem registrado; com ela, registra e extrai sozinho", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await abrirPagina({
      [`GET ${LAB}/fontes`]: [ok([])],
      [`POST ${LAB}/fontes`]: ok(fonte, 201),
      [`POST ${LAB}/fontes/${F}/licencas`]: [problema(503, "banco-nao-configurado"), ok(licenca, 201)],
      [`POST ${LAB}/licencas/${L}/aplicar`]: ok({ videos: 0 }),
      [`POST ${LAB}/videos/procurar`]: ok([]),
      [`POST ${LAB}/videos`]: ok(video(1, "luta"), 201),
      ...rotasDaExtracao(1),
    });
    escolher(arquivo("Lutas/a.mp4", "luta"), arquivo("Lutas/sub/copia.mp4", "luta"), arquivo("Lutas/notas.txt"));
    // O File do teste diz que tudo é vídeo; o texto vai junto só para conferir a contagem.
    const form = within(await screen.findByRole("region", { name: 'Confirme os vídeos da pasta "Lutas"' }));
    expect(form.getAllByRole("listitem")).toHaveLength(4);
    const confirmar = form.getByRole("button", { name: "Confirmar e começar" });
    expect(confirmar).toBeDisabled();
    expect(hashFalso.lidos).toEqual([]);
    expect(daApi(chamadas)).toEqual([]);
    await usuario.click(form.getByRole("checkbox"));
    await usuario.click(confirmar);
    expect(await form.findByRole("alert")).toBeInTheDocument();
    expect(hashFalso.lidos).toEqual([]);
    await usuario.click(confirmar);
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
    expect(screen.getByText("Poses extraídas nesta visita: 1")).toBeInTheDocument();
    expect(screen.getByText("Repetidos na pasta: 1")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "POST" && c.caminho.endsWith("/licencas"))?.corpo).toMatchObject({
      permite_treino: true,
      permite_comercial: true,
      sem_menores: true,
      filmados_autorizaram: true,
    });
    expect(chamadas.find((c) => c.metodo === "POST" && c.caminho === `${LAB}/videos`)?.corpo).toEqual({
      fonte_id: F,
      licenca_id: L,
      sha256: hashDe("luta"),
      tamanho_bytes: 4,
      youtube_id: null,
      finalidade: "treino",
    });
  });

  it("a pasta já confirmada vai direto; bloqueados, recusados e prontos ficam fora da fila", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await abrirPagina({
      [`POST ${LAB}/videos/procurar`]: ok([
        video(1, "pronto", { extracao: extracao(1, { situacao: "concluida" }) }),
        video(2, "recusado", { extracao: extracao(2, { situacao: "recusada", recusa: "sem-pessoas" }) }),
        video(3, "bloqueado", { pode_extrair: false, pode_treinar: false, motivos: ["licenca-retirada"] }),
      ]),
      ...rotasDaExtracao(2),
    });
    escolher(arquivo("Lutas/1.mp4", "pronto"), arquivo("Lutas/2.mp4", "recusado"), arquivo("Lutas/3.mp4", "bloqueado"));
    expect(await screen.findByText('Vídeos em "Lutas": 3')).toBeInTheDocument();
    expect(screen.getByText("Bloqueados: 1")).toBeInTheDocument();
    expect(screen.getByText("A confirmação da pasta foi retirada.")).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual(["POST /videos/procurar"]);
    await usuario.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
    expect(daApi(chamadas)).toContain("POST /videos/v2/extracao");
  });

  it("pasta sem vídeo e arquivo ilegível", async () => {
    await abrirPagina({ [`POST ${LAB}/videos/procurar`]: ok([video(1, "bom", { pode_extrair: false })]) });
    escolher(Object.defineProperty(new File(["x"], "n.txt"), "webkitRelativePath", { value: "Lutas/n.txt" }));
    expect(await screen.findByText(/^Não há vídeos nesta pasta/)).toBeInTheDocument();
    hashFalso.ilegiveis.add("ruim.mp4");
    escolher(arquivo("Lutas/ruim.mp4"), arquivo("Lutas/bom.mp4", "bom"));
    expect(await screen.findByText("Não foi possível ler: 1")).toBeInTheDocument();
  });

  it("para a leitura e continua; a falha do servidor deixa tentar de novo", async () => {
    const usuario = userEvent.setup();
    hashFalso.presos.add("preso.mp4");
    await abrirPagina({
      [`POST ${LAB}/videos/procurar`]: [
        problema(503, "banco-nao-configurado"),
        ok([video(1, "um", { pode_extrair: false })]),
      ],
    });
    escolher(arquivo("Lutas/preso.mp4", "um"));
    await usuario.click(await screen.findByRole("button", { name: "Parar" }));
    expect(await screen.findByText(/^A leitura parou antes do fim/)).toBeInTheDocument();
    hashFalso.presos.clear();
    await usuario.click(screen.getByRole("button", { name: "Continuar a leitura" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Continuar a leitura" }));
    expect(await screen.findByText('Vídeos em "Lutas": 1')).toBeInTheDocument();
  });

  it("o vídeo que outra aba acabou de registrar entra na fila", async () => {
    await abrirPagina({
      [`POST ${LAB}/videos/procurar`]: [ok([]), ok([video(1, "um")])],
      [`POST ${LAB}/videos`]: problema(409, "video-repetido"),
      ...rotasDaExtracao(1),
    });
    escolher(arquivo("Lutas/a.mp4", "um"));
    expect(await screen.findByText("Poses extraídas nesta visita: 1")).toBeInTheDocument();
  });

  it("sem o modelo no endereço, registra e avisa que não extrai", async () => {
    const { chamadas } = await abrirPagina(
      { [`POST ${LAB}/videos/procurar`]: ok([]), [`POST ${LAB}/videos`]: ok(video(1, "um"), 201) },
      CONFIG_DEV,
    );
    escolher(arquivo("Lutas/a.mp4", "um"));
    expect(await screen.findByText(/^Novos nesta visita: 1/)).toBeInTheDocument();
    const aviso = screen
      .getAllByRole("note")
      .filter((nota) => nota.textContent.includes("não tem o modelo de análise"))[0];
    expect(within(aviso).getByRole("link")).toHaveAttribute("href", "http://localhost:5173/admin/laboratorio");
    // O aviso vem antes do primeiro passo.
    const primeiro = screen.getByRole("region", { name: "Passo 1: Escolher a pasta" });
    expect(aviso.compareDocumentPosition(primeiro) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(daApi(chamadas)).toEqual(["POST /videos/procurar", "POST /videos"]);
  });
});

describe("os passos da pasta", () => {
  const atual = () =>
    screen
      .getAllByRole("region", { name: /^Passo/ })
      .filter((p) => p.hasAttribute("aria-current"))
      .map((p) => p.querySelector("h3")?.textContent.slice(1));

  it("o destaque anda de escolher para confirmar e para analisar", async () => {
    const usuario = userEvent.setup();
    await abrirPagina({
      [`GET ${LAB}/fontes`]: [ok([])],
      [`POST ${LAB}/fontes`]: ok(fonte, 201),
      [`POST ${LAB}/fontes/${F}/licencas`]: ok(licenca, 201),
      [`POST ${LAB}/licencas/${L}/aplicar`]: ok({ videos: 0 }),
      [`POST ${LAB}/videos/procurar`]: ok([video(1, "um", { pode_extrair: false })]),
    });
    expect(atual()).toEqual(["Passo 1: Escolher a pasta"]);
    expect(screen.getByText("Primeiro, escolha a pasta.")).toBeInTheDocument();
    expect(screen.getByText(/^Começa sozinha depois da confirmação/)).toBeInTheDocument();
    escolher(arquivo("Lutas/a.mp4", "um"));
    expect(await screen.findByText("Falta confirmar")).toBeInTheDocument();
    expect(atual()).toEqual(["Passo 2: Confirmar a origem dos vídeos"]);
    await usuario.click(screen.getByRole("checkbox"));
    await usuario.click(screen.getByRole("button", { name: "Confirmar e começar" }));
    expect(await screen.findByText('Vídeos em "Lutas": 1')).toBeInTheDocument();
    expect(atual()).toEqual(["Passo 3: Analisar os vídeos"]);
    expect(screen.getByText("Pasta confirmada")).toBeInTheDocument();
  });

  it("trocar de caminho não para a análise: o vídeo é o mesmo, e o andamento aparece nos dois", async () => {
    const usuario = userEvent.setup();
    let liberar: () => void = () => undefined;
    const portao = new Promise<void>((fim) => (liberar = fim));
    roteiro.abrir = () => Promise.resolve(fonteFalsa([0], { portao }));
    const { chamadas } = await abrirPagina({
      [`POST ${LAB}/videos/procurar`]: ok([video(1, "um")]),
      ...rotasDaExtracao(1),
    });
    escolher(arquivo("Lutas/a.mp4", "um"));
    expect(await screen.findByText(/^Extraindo as poses/)).toBeVisible();
    const previa = screen.getByLabelText("Vídeo em leitura");
    await usuario.click(screen.getByRole("link", { name: /^Da internet/ }));
    expect(screen.queryByRole("button", { name: "Escolher a pasta" })).toBeNull();
    const analise = screen.getByRole("region", { name: "Análise dos vídeos da pasta" });
    expect(within(analise).getByText(/^Extraindo as poses/)).toBeVisible();
    expect(screen.getByLabelText("Vídeo em leitura")).toBe(previa);
    act(() => {
      liberar();
    });
    expect(await screen.findByText("Fila terminada.")).toBeVisible();
    expect(daApi(chamadas).some((c) => c.endsWith("/cancelar"))).toBe(false);
  });

  it("sem análise, a internet não mostra o quadro dela", async () => {
    await montarSistema(base, { historico: ["/admin/laboratorio?origem=internet"], config: CONFIG });
    expect(await screen.findByRole("heading", { name: "Da internet" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Análise dos vídeos da pasta" })).toBeNull();
  });
});

describe("a fila", () => {
  const umVideo = (extra: Record<string, unknown> = {}) => ({
    [`POST ${LAB}/videos/procurar`]: ok([video(1, "um", extra)]),
  });
  const abrirUm = async (rotas: Parameters<typeof montarSistema>[0], extra: Record<string, unknown> = {}) => {
    const sistema = await abrirPagina({ ...umVideo(extra), ...rotas });
    escolher(arquivo("Lutas/a.mp4", "um"));
    return sistema;
  };

  it("manda um pedaço por minuto de vídeo e conclui com a contagem", async () => {
    roteiro.abrir = () => Promise.resolve(fonteFalsa([0, 30_000, 60_000, 60_040, 90_000]));
    const { chamadas } = await abrirUm(rotasDaExtracao(1));
    expect(await screen.findByText("Poses extraídas nesta visita: 1")).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual([
      "POST /videos/procurar",
      "POST /videos/v1/extracao",
      "PUT /extracoes/e1/pedacos/0",
      "PUT /extracoes/e1/pedacos/1",
      "POST /extracoes/e1/concluir",
    ]);
    expect(chamadas.at(-1)).toBeDefined();
    expect(chamadas.find((c) => c.caminho.endsWith("/concluir"))?.corpo).toEqual({ pedacos: 2 });
  });

  it("continua do último pedaço, sem repetir os quadros já guardados", async () => {
    const indices: number[] = [];
    roteiro.modo = (n) => {
      indices.push(n);
      return "webgpu";
    };
    roteiro.abrir = () => Promise.resolve(fonteFalsa([59_960, 60_000, 60_040]));
    const { chamadas } = await abrirUm(
      rotasDaExtracao(1, { pedacos: 1, ultimo_quadro: 1500, fim_ms: 60_000, execucao: "webgpu" }),
      { extracao: extracao(1) },
    );
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
    expect(roteiro.retomadas).toEqual([60_000]);
    expect(indices).toEqual([1501]);
    expect(daApi(chamadas)).toContain("PUT /extracoes/e1/pedacos/1");
  });

  it("recusa o arquivo que o navegador não lê, ao abrir ou no meio, e segue para o próximo", async () => {
    let vez = 0;
    roteiro.abrir = () => {
      vez += 1;
      if (vez === 1) {
        return Promise.reject(new ErroFonte("video-ilegivel"));
      }
      const boa = fonteFalsa([0]);
      return Promise.resolve(
        vez === 2 ? { ...boa, proximo: () => Promise.reject(new ErroFonte("video-ilegivel")) } : boa,
      );
    };
    const { chamadas } = await abrirPagina({
      [`POST ${LAB}/videos/procurar`]: ok([video(1, "um"), video(2, "dois"), video(3, "tres")]),
      ...rotasDaExtracao(1),
      ...rotasDaExtracao(2),
      ...rotasDaExtracao(3),
    });
    escolher(arquivo("Lutas/1.mp4", "um"), arquivo("Lutas/2.mp4", "dois"), arquivo("Lutas/3.mp4", "tres"));
    expect(await screen.findByText("Não deram certo: 2")).toBeInTheDocument();
    expect(await screen.findByText("Poses extraídas nesta visita: 1")).toBeInTheDocument();
    expect(screen.getAllByText("O navegador não conseguiu ler o arquivo.")).toHaveLength(2);
    expect(daApi(chamadas).filter((c) => c.endsWith("arquivo-ilegivel"))).toHaveLength(2);
  });

  it("o arquivo que mudou depois de lido não é extraído", async () => {
    const { chamadas } = await abrirPagina(umVideo());
    const mudado = arquivo("Lutas/a.mp4", "outro conteúdo");
    // A leitura da pasta lembrava do hash antigo.
    const { lembrar } = await import("../src/importacao/lembrados");
    lembrar(mudado, hashDe("um"));
    escolher(mudado);
    expect(await screen.findByText(/^O arquivo mudou ou saiu da pasta/)).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual(["POST /videos/procurar"]);
  });

  it("a falha de um vídeo no servidor não para a fila; a que é de todos pausa", async () => {
    await abrirPagina({
      [`POST ${LAB}/videos/procurar`]: ok([video(1, "um"), video(2, "dois")]),
      [`POST ${LAB}/videos/v1/extracao`]: problema(409, "extracao-bloqueada"),
      [`POST ${LAB}/videos/v2/extracao`]: problema(503, "pose-nao-configurada"),
    });
    escolher(arquivo("Lutas/1.mp4", "um"), arquivo("Lutas/2.mp4", "dois"));
    expect(await screen.findByText(/^As poses deste vídeo não podem ser extraídas agora/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Continuar" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("O servidor não conseguiu atender agora.");
  });

  it("sem conexão, espera e tenta de novo sozinha", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const rotas = rotasDaExtracao(1);
    await abrirUm({
      ...rotas,
      [`POST ${LAB}/videos/v1/extracao`]: ["rede", ok(extracao(1))],
    });
    expect(await screen.findByText(/^Sem resposta do servidor/)).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(30_000));
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
  });

  it("pausa sem conexão a pedido", async () => {
    const usuario = userEvent.setup();
    await abrirUm({ [`POST ${LAB}/videos/v1/extracao`]: "rede" });
    await screen.findByText(/^Sem resposta do servidor/);
    await usuario.click(screen.getByRole("button", { name: "Pausar" }));
    expect(await screen.findByText(/^Fila pausada/)).toBeInTheDocument();
  });

  it("pausa no meio do vídeo, solta a tela e continua", async () => {
    const usuario = userEvent.setup();
    const solta = vi.fn(() => Promise.resolve());
    const pedido = vi.fn(() => Promise.resolve({ release: solta }));
    Object.defineProperty(navigator, "wakeLock", { configurable: true, value: { request: pedido } });
    roteiro.abrir = () => Promise.resolve(fonteFalsa([0], { portao: new Promise(() => undefined) }));
    const { chamadas } = await abrirUm(rotasDaExtracao(1));
    await waitFor(() => {
      expect(daApi(chamadas)).toContain("POST /videos/v1/extracao");
    });
    expect(screen.getByText(/^Extraindo as poses/)).toBeInTheDocument();
    expect(pedido).toHaveBeenCalledWith("screen");
    await usuario.click(screen.getByRole("button", { name: "Pausar" }));
    expect(await screen.findByText(/^Fila pausada/)).toBeInTheDocument();
    expect(solta).toHaveBeenCalled();
    roteiro.abrir = () => Promise.resolve(fonteFalsa([0]));
    await usuario.click(screen.getByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
  });

  it("mostra o andamento e o tempo que falta", async () => {
    const inicio = performance.now();
    let agora = inicio;
    vi.spyOn(performance, "now").mockImplementation(() => (agora += 1000));
    let liberar: () => void = () => undefined;
    const portao = new Promise<void>((fim) => (liberar = fim));
    let quadros = 0;
    roteiro.abrir = () => {
      const comum = fonteFalsa([30_000, 90_000]);
      return Promise.resolve({
        ...comum,
        proximo: async () => {
          quadros += 1;
          if (quadros === 2) {
            await portao;
          }
          return comum.proximo();
        },
      });
    };
    await abrirUm(rotasDaExtracao(1));
    expect(await screen.findByText(/^Lido até 0,5 de 3,0 min\. Faltam cerca de/)).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Andamento deste vídeo" })).toHaveAttribute("value", "30000");
    act(() => {
      liberar();
    });
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
  });

  it("na troca da GPU pela CPU, pergunta: recomeçar cancela e extrai do começo", async () => {
    const usuario = userEvent.setup();
    roteiro.modo = (n) => (n === 0 ? "webgpu" : "cpu");
    const { chamadas } = await abrirUm(rotasDaExtracao(1));
    expect(await screen.findByText(/^A placa de vídeo parou/)).toBeInTheDocument();
    roteiro.modo = () => "cpu";
    await usuario.click(screen.getByRole("button", { name: "Recomeçar este vídeo" }));
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
    expect(daApi(chamadas).filter((c) => c.endsWith("/cancelar"))).toHaveLength(1);
  });

  it("na troca, também dá para deixar o vídeo para outra vez, sem apagar nada", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await abrirUm(rotasDaExtracao(1, { execucao: "cpu", pedacos: 1 }));
    expect(await screen.findByText(/^Este vídeo começou no processador/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Deixar para outra vez" }));
    expect(await screen.findByText("Ficou para outra vez.")).toBeInTheDocument();
    expect(daApi(chamadas).some((c) => c.endsWith("/cancelar"))).toBe(false);
  });

  it("quando o motor cai, continuar abre outro motor", async () => {
    const usuario = userEvent.setup();
    roteiro.falhaNoQuadro = 1;
    await abrirUm(rotasDaExtracao(1));
    expect(await screen.findByText(/^O motor de análise falhou/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("Fila terminada.")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("sem o motor ou sem leitura de quadros, pausa e não recusa o vídeo", async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("rede"));
    const usuario = userEvent.setup();
    Reflect.deleteProperty(HTMLVideoElement.prototype, "requestVideoFrameCallback");
    const { chamadas } = await abrirUm({});
    expect(await screen.findByText(/^O motor de análise falhou/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Continuar" }));
    expect(await screen.findByText(/^Este navegador não lê os quadros/)).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual(["POST /videos/procurar"]);
  });

  it("só uma aba extrai por vez", async () => {
    const request = vi.fn((_nome: string, _o: unknown, acao: (t: unknown) => Promise<boolean>) => acao(null));
    Object.defineProperty(navigator, "locks", { configurable: true, value: { request } });
    await abrirUm({});
    expect(await screen.findByText(/^Outra aba já está extraindo/)).toBeInTheDocument();
    request.mockImplementation((_nome, _o, acao) => acao({}));
    await userEvent.setup().click(screen.getByRole("button", { name: "Continuar" }));
    await waitFor(() => {
      expect(request).toHaveBeenCalledTimes(2);
    });
  });

  it("sair da página com a fila andando pede confirmação", async () => {
    const usuario = userEvent.setup();
    roteiro.abrir = () => Promise.resolve(fonteFalsa([0], { portao: new Promise(() => undefined) }));
    const { roteador } = await abrirUm(rotasDaExtracao(1));
    await screen.findByText(/^Extraindo as poses/);
    const fechar = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(fechar);
    expect(fechar.defaultPrevented).toBe(true);
    await act(() => roteador.navigate("/admin/contas"));
    await usuario.click(await screen.findByRole("button", { name: "Ficar" }));
    expect(roteador.state.location.pathname).toBe("/admin/laboratorio");
    await act(() => roteador.navigate("/"));
    await usuario.click(await screen.findByRole("button", { name: "Sair desta página" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/");
    });
  });
});

/** Um IndexedDB só com o que o módulo usa. */
function bancoFalso() {
  const dados = new Map<string, unknown>();
  const pedido = <T,>(result: T) => {
    const p = {
      result,
      onsuccess: null as (() => void) | null,
      onerror: null,
      onupgradeneeded: null as (() => void) | null,
    };
    queueMicrotask(() => {
      p.onupgradeneeded?.();
      p.onsuccess?.();
    });
    return p;
  };
  const tabela = {
    put: (valor: unknown, chave: string) => pedido(dados.set(chave, valor)),
    get: (chave: string) => pedido(dados.get(chave)),
    delete: (chave: string) => pedido(dados.delete(chave)),
  };
  const banco = { createObjectStore: vi.fn(), transaction: () => ({ objectStore: () => tabela }), close: vi.fn() };
  return { open: () => pedido(banco) };
}

function pastaFalsa(nome: string, itens: (File | Pasta)[], permissao = "granted"): Pasta {
  return {
    kind: "directory",
    name: nome,
    async *values() {
      for (const item of itens) {
        await Promise.resolve();
        yield item instanceof File
          ? { kind: "file" as const, name: item.name, getFile: () => Promise.resolve(item) }
          : item;
      }
    },
    queryPermission: vi.fn(() => Promise.resolve(permissao as "granted")),
    requestPermission: vi.fn(() => Promise.resolve("granted" as const)),
  };
}

describe("a pasta lembrada", () => {
  const solto = (nome: string, conteudo: string) => new File([conteudo], nome, { type: "video/mp4" });
  const seletor = (escolha: () => Promise<Pasta>) => {
    Object.defineProperty(window, "showDirectoryPicker", { configurable: true, value: vi.fn(escolha) });
  };
  const bloqueado = { [`POST ${LAB}/videos/procurar`]: ok([video(1, "um", { pode_extrair: false })]) };

  it("escolhe, guarda, abre sozinha na volta e esquece", async () => {
    vi.stubGlobal("indexedDB", bancoFalso());
    const usuario = userEvent.setup();
    const pasta = pastaFalsa("Lutas", [pastaFalsa("sub", [solto("a.mp4", "um")])]);
    seletor(() => Promise.resolve(pasta));
    const primeira = await abrirPagina(bloqueado);
    await usuario.click(screen.getByRole("button", { name: "Escolher a pasta" }));
    expect(await screen.findByText("Lutas/sub/a.mp4")).toBeInTheDocument();
    primeira.unmount();

    await montarSistema({ ...base, ...bloqueado }, { historico: ["/admin/laboratorio"], config: CONFIG });
    expect(await screen.findByText('Vídeos em "Lutas": 1')).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: 'Procurar vídeos novos em "Lutas"' }));
    expect(await screen.findByText('Vídeos em "Lutas": 1')).toBeInTheDocument();
    await usuario.click(await screen.findByRole("button", { name: "Esquecer a pasta neste navegador" }));
    expect(screen.getByRole("button", { name: "Escolher a pasta" })).toBeInTheDocument();
    await waitFor(async () => {
      expect(await pastaGuardada()).toBeNull();
    });
  });

  it("sem permissão guardada, espera o clique; negada ou sumida, avisa", async () => {
    vi.stubGlobal("indexedDB", bancoFalso());
    const usuario = userEvent.setup();
    const pasta = pastaFalsa("Lutas", [], "prompt");
    vi.mocked(pasta.requestPermission as () => Promise<string>).mockResolvedValueOnce("denied");
    pasta.values = () => {
      throw new DOMException("x", "NotFoundError");
    };
    await guardarPasta(pasta);
    await montarSistema(base, { historico: ["/admin/laboratorio"], config: CONFIG });
    const procurar = await screen.findByRole("button", { name: 'Procurar vídeos novos em "Lutas"' });
    expect(pasta.requestPermission).not.toHaveBeenCalled();
    await usuario.click(procurar);
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível abrir a pasta.");
    await usuario.click(screen.getByRole("button", { name: 'Procurar vídeos novos em "Lutas"' }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível abrir a pasta.");
  });

  it("desistir não muda nada; se o navegador recusa o seletor, usa o comum", async () => {
    const usuario = userEvent.setup();
    seletor(() => Promise.reject(new DOMException("x", "AbortError")));
    await abrirPagina({});
    const comum = vi.spyOn(HTMLInputElement.prototype, "click").mockImplementation(() => undefined);
    const botao = screen.getByRole("button", { name: "Escolher a pasta" });
    await usuario.click(botao);
    expect(comum).not.toHaveBeenCalled();
    seletor(() => Promise.reject(new DOMException("x", "SecurityError")));
    await usuario.click(botao);
    expect(comum).toHaveBeenCalledTimes(1);
    Reflect.deleteProperty(window, "showDirectoryPicker");
    await usuario.click(botao);
    expect(comum).toHaveBeenCalledTimes(2);
  });

  it("sem IndexedDB ou sem consulta de permissão, segue sem lembrar", async () => {
    vi.stubGlobal("indexedDB", undefined);
    const pasta = pastaFalsa("Lutas", []);
    await guardarPasta(pasta);
    await esquecerPasta();
    expect(await pastaGuardada()).toBeNull();
    expect(await escolherPasta()).toBeNull();
    expect(await arquivosDaPasta(pasta)).toEqual([]);
    delete pasta.queryPermission;
    expect(await podeLer(pasta, false)).toBe(true);
    pasta.queryPermission = () => Promise.reject(new Error("x"));
    expect(await podeLer(pasta, true)).toBe(false);
  });
});

describe("o vídeo aberto para extrair", () => {
  const elemento = () => document.createElement("video");
  const preso = () => fonteFalsa([0], { portao: new Promise(() => undefined) });

  it("sem leitura de quadros, não culpa o arquivo; ao falhar na abertura, solta o endereço", async () => {
    roteiro.abrir = () => Promise.reject(new ErroFonte("video-ilegivel"));
    const soltar = vi.fn();
    URL.revokeObjectURL = soltar;
    const sinal = new AbortController().signal;
    await expect(abrirVideo(elemento(), new Blob(), sinal)).rejects.toBeInstanceOf(ErroFonte);
    expect(soltar).toHaveBeenCalledWith("blob:teste");
    Reflect.deleteProperty(HTMLVideoElement.prototype, "requestVideoFrameCallback");
    await expect(abrirVideo(elemento(), new Blob(), sinal)).rejects.toBeInstanceOf(SemLeituraDeQuadros);
  });

  it("para na hora quando pedido, e percebe o arquivo que estraga no meio", async () => {
    roteiro.abrir = () => Promise.resolve(preso());
    const controle = new AbortController();
    const video = elemento();
    const aberto = await abrirVideo(video, new Blob(), controle.signal);
    const primeiro = aberto.proximo();
    video.dispatchEvent(new Event("error"));
    await expect(primeiro).rejects.toBeInstanceOf(ErroFonte);
    const segundo = aberto.proximo();
    controle.abort();
    await expect(segundo).rejects.toBeInstanceOf(Cancelado);
    await expect(aberto.proximo()).rejects.toBeInstanceOf(Cancelado);

    // O navegador diz "fim" num vídeo com erro: não é o fim.
    roteiro.abrir = () => Promise.resolve(fonteFalsa([]));
    const outro = await abrirVideo(video, new Blob(), new AbortController().signal);
    Object.defineProperty(video, "error", { value: {} });
    await expect(outro.proximo()).rejects.toBeInstanceOf(ErroFonte);
  });

  it("um minuto sem quadro conta como parado, mas não com a página escondida", async () => {
    vi.useFakeTimers();
    roteiro.abrir = () => Promise.resolve(preso());
    const aberto = await abrirVideo(elemento(), new Blob(), new AbortController().signal);
    const desfecho = vi.fn();
    aberto.proximo().catch(desfecho);
    escondida = true;
    await vi.advanceTimersByTimeAsync(300_000);
    expect(desfecho).not.toHaveBeenCalled();
    escondida = false;
    await vi.advanceTimersByTimeAsync(50_000);
    expect(desfecho).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(desfecho).toHaveBeenCalledWith(expect.any(VideoParado));
  });
});
