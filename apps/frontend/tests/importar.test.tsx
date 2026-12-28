import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { calcular } from "../src/importacao/calcular";
import { ArquivoIlegivel, LeituraParada, sha256EmPartes } from "../src/importacao/hash";
import { esquecer, haLembrados, lembrado, lembrar } from "../src/importacao/lembrados";
import { ehVideo, idNoNome } from "../src/importacao/pasta";
import { Sha256 } from "../src/importacao/sha256";
import { montarSistema, PERFIL, problema } from "./apoio";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

const trabalhador = vi.hoisted(() => ({ criar: null as (() => unknown) | null }));
vi.mock("../src/importacao/worker", () => ({
  criarWorkerDoHash: () => trabalhador.criar?.() ?? new WorkerDoHashFalso(),
}));

const LAB = "/api/v1/admin/laboratorio";
const F = "10000000-0000-0000-0000-00000000000f";
const L = "20000000-0000-0000-0000-00000000000a";
const ok = (corpo: unknown, status = 200) => ({ status, corpo });
const hex = (bytes: ArrayBuffer) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
const doNavegador = async (dados: Uint8Array<ArrayBuffer>) => hex(await crypto.subtle.digest("SHA-256", dados));

function bytes(n: number): Uint8Array<ArrayBuffer> {
  return Uint8Array.from({ length: n }, (_, i) => (i * 31 + (i >> 8) * 17 + n) & 255);
}

function arquivo(caminho: string, conteudo = caminho, tipo = "video/mp4"): File {
  const novo = new File([conteudo], caminho.split("/").at(-1) ?? "", { type: tipo, lastModified: 1 });
  return Object.defineProperty(novo, "webkitRelativePath", { value: caminho });
}

const hashDe = (conteudo: string) => new Sha256().acrescentar(new TextEncoder().encode(conteudo)).fim();

beforeEach(() => {
  hashFalso.reiniciar();
  trabalhador.criar = null;
});

describe("hash em partes", () => {
  it("confere com o do navegador em todos os tamanhos em volta dos blocos", async () => {
    for (let n = 0; n <= 200; n += 1) {
      const dados = bytes(n);
      expect(new Sha256().acrescentar(dados).fim(), String(n)).toBe(await doNavegador(dados));
    }
  });

  it("não depende de como o arquivo é partido", async () => {
    const dados = bytes(100_003);
    const esperado = await doNavegador(dados);
    for (const parte of [1, 63, 64, 65, 4096, 200_000]) {
      const andamentos: number[] = [];
      expect(await calcular(new Blob([dados]), (n) => andamentos.push(n), parte)).toBe(esperado);
      expect(andamentos.at(-1)).toBe(dados.length);
      if (parte > 1000) {
        continue;
      }
      expect(andamentos).toHaveLength(Math.ceil(dados.length / parte));
    }
  }, 30_000);

  it("falha do worker, arquivo ilegível e parada antes ou durante a leitura", async () => {
    const ruim = arquivo("a/ruim.mp4");
    hashFalso.ilegiveis.add("ruim.mp4");
    await expect(sha256EmPartes(ruim)).rejects.toBeInstanceOf(ArquivoIlegivel);
    trabalhador.criar = () => {
      const worker = new WorkerDoHashFalso();
      worker.postMessage = () => {
        queueMicrotask(() => worker.onerror?.());
      };
      return worker;
    };
    await expect(sha256EmPartes(ruim)).rejects.toBeInstanceOf(ArquivoIlegivel);
    trabalhador.criar = null;

    await expect(sha256EmPartes(ruim, { sinal: AbortSignal.abort() })).rejects.toBeInstanceOf(LeituraParada);
    hashFalso.presos.add("preso.mp4");
    const controle = new AbortController();
    const leitura = sha256EmPartes(arquivo("a/preso.mp4"), { sinal: controle.signal });
    const antes = hashFalso.encerrados;
    controle.abort();
    await expect(leitura).rejects.toBeInstanceOf(LeituraParada);
    expect(hashFalso.encerrados).toBe(antes + 1);
  });
});

describe("arquivos da pasta", () => {
  it.each([
    ["Luta final [ficticio001].mp4", "ficticio001"],
    ["[Kendo-Final] luta [ficticio-_1].webm", "ficticio-_1"],
    ["[ficticio001] luta.mp4", null],
    ["ficticio001.mp4", null],
    ["luta [curto].mp4", null],
    ["luta [ficticio001]", null],
  ])("ID no nome de %j", (nome, esperado) => {
    expect(idNoNome(nome)).toBe(esperado);
  });

  it("reconhece vídeo pela extensão ou pelo tipo", () => {
    expect(ehVideo(arquivo("a/x.MKV", "x", ""))).toBe(true);
    expect(ehVideo(arquivo("a/x.ogv", "x", "video/ogg"))).toBe(true);
    expect(ehVideo(arquivo("a/legenda.srt", "x", ""))).toBe(false);
  });

  it("lembra o hash sem guardar o nome, e esquece", () => {
    const um = arquivo("Pasta/luta secreta.mp4");
    expect([lembrado(um), haLembrados()]).toEqual([null, false]);
    lembrar(um, "ab".repeat(32));
    expect([lembrado(um), haLembrados()]).toEqual(["ab".repeat(32), true]);
    expect(localStorage.getItem("senpai.laboratorio.hashes")).not.toContain("secreta");
    // Outro caminho ou outra data: não é o mesmo arquivo.
    expect(lembrado(arquivo("Outra/luta secreta.mp4"))).toBeNull();
    const mudado = new File(["x"], "luta secreta.mp4", { lastModified: 2 });
    expect(lembrado(mudado)).toBeNull();
    lembrar(um, "não é um hash");
    expect(lembrado(um)).toBeNull();
    esquecer();
    expect(haLembrados()).toBe(false);
  });

  it.each(["[1]", "{", "null"])("ignora o que não entende no navegador: %s", (texto) => {
    localStorage.setItem("senpai.laboratorio.hashes", texto);
    expect([haLembrados(), lembrado(arquivo("a/x.mp4"))]).toEqual([false, null]);
  });

  it("sem armazenamento no navegador, só não lembra", () => {
    const negar = () => {
      throw new DOMException("x", "SecurityError");
    };
    vi.stubGlobal("localStorage", { getItem: negar, setItem: negar, removeItem: negar });
    lembrar(arquivo("a/x.mp4"), "ab".repeat(32));
    esquecer();
    expect([haLembrados(), lembrado(arquivo("a/x.mp4"))]).toEqual([false, null]);
  });
});

describe("importar uma pasta", () => {
  const fonte = (tipo = "youtube") => ({
    id: F,
    tipo,
    nome: "Canal Fictício",
    endereco: null,
    criada_em: "2026-12-28T12:00:00Z",
  });
  const licenca = {
    id: L,
    fonte_id: F,
    referencia: "item 3",
    vale_de: "2026-01-01",
    vale_ate: null,
    retirada_em: null,
  };
  const registrado = (conteudo: string, extra: Record<string, unknown> = {}) => ({
    id: hashDe(conteudo).slice(0, 8),
    fonte_id: F,
    sha256: hashDe(conteudo),
    retirado_em: null,
    ...extra,
  });
  const rotas = {
    "GET /api/v1/me": ok({ ...PERFIL, administrador: true }),
    [`GET ${LAB}/fontes`]: ok([fonte()]),
    [`GET ${LAB}/fontes/${F}/licencas`]: ok([licenca]),
    [`GET ${LAB}/videos`]: ok([]),
    [`POST ${LAB}/videos/procurar`]: ok([]),
    [`POST ${LAB}/videos`]: ok({}, 201),
  };
  const opcoes = { historico: [`/admin/laboratorio/${F}/importar`] };
  const PASTA = "Pasta dos vídeos, com as subpastas";

  async function escolher(arquivos: File[]) {
    fireEvent.change(await screen.findByLabelText(PASTA), { target: { files: arquivos } });
  }
  async function registrar(n: number) {
    const usuario = userEvent.setup();
    const nome = `Registrar (${String(n)})`;
    await usuario.click(await screen.findByRole("button", { name: nome }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: nome }));
  }

  it("abre pela página do canal e volta", async () => {
    const usuario = userEvent.setup();
    const { roteador } = await montarSistema(rotas, { historico: [`/admin/laboratorio/${F}`] });
    await usuario.click(await screen.findByRole("link", { name: "Importar uma pasta" }));
    const campo = await screen.findByLabelText(PASTA);
    expect(campo).toHaveAttribute("webkitdirectory");
    expect(screen.getByText(/os vídeos não saem do seu computador/)).toBeInTheDocument();
    fireEvent.change(campo, { target: { files: [] } }); // desistiu de escolher
    expect(campo).toBeInTheDocument();
    await usuario.click(screen.getByRole("link", { name: "Voltar a Canal Fictício" }));
    expect(roteador.state.location.pathname).toBe(`/admin/laboratorio/${F}`);
  });

  it("separa os arquivos e registra só os novos com ID, com a mesma licença e finalidade", async () => {
    const usuario = userEvent.setup();
    hashFalso.ilegiveis.add("quebrado.mp4");
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`POST ${LAB}/videos/procurar`]: ok([
          registrado("velho"),
          registrado("retirado", { retirado_em: "2026-12-28T12:00:00Z" }),
          registrado("vizinho", { fonte_id: "outra" }),
        ]),
      },
      opcoes,
    );
    await escolher([
      arquivo("P/com id [ficticio001].mp4", "a"),
      arquivo("P/sem id.mp4", "b"),
      arquivo("P/sub/colado.mp4", "c"),
      arquivo("P/cópia.mp4", "a"),
      arquivo("P/velho.mp4", "velho"),
      arquivo("P/retirado.mp4", "retirado"),
      arquivo("P/vizinho.mp4", "vizinho"),
      arquivo("P/quebrado.mp4", "q"),
      arquivo("P/vazio.mp4", ""),
      arquivo("P/notas.txt", "x", "text/plain"),
    ]);
    expect(await screen.findByRole("heading", { name: "Vídeos novos: 3" })).toBeInTheDocument();
    for (const texto of [
      "Arquivos que não são vídeo e ficaram de fora: 1.",
      "Já registrados: 3",
      "Repetidos na pasta: 1",
      "Não foi possível ler: 2",
      "Vídeos sem um link ou ID válido, que ficam de fora: 2.",
    ]) {
      expect(screen.getByText(texto)).toBeInTheDocument();
    }
    expect(screen.getByText(/foi retirado e não pode voltar/)).toBeInTheDocument();
    expect(screen.getByText(/está em outro canal/)).toBeInTheDocument();
    expect(screen.getByText(/igual a P\/com id/)).toBeInTheDocument();

    // Quem está sem ID vem primeiro, e a ordem não muda ao digitar.
    const campos = screen.getAllByLabelText("Link do vídeo no YouTube ou ID");
    expect(campos.map((c) => (c as HTMLInputElement).value)).toEqual(["", "", "ficticio001"]);
    await usuario.type(campos[0], "errado");
    expect(screen.getByText(/^Este não é o link de um vídeo/)).toBeInTheDocument();
    await usuario.type(campos[1], "https://youtu.be/ficticio002");
    expect(campos[1]).toHaveFocus();
    await usuario.selectOptions(screen.getByLabelText("Finalidade"), "referencia");
    await registrar(2);
    expect(await screen.findAllByText("Registrado")).toHaveLength(2);
    const comum = { fonte_id: F, licenca_id: L, tamanho_bytes: 1, finalidade: "referencia" };
    expect(chamadas.filter((c) => c.caminho === `${LAB}/videos` && c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { ...comum, sha256: hashDe("c"), youtube_id: "ficticio002" },
      { ...comum, sha256: hashDe("a"), youtube_id: "ficticio001" },
    ]);
    // Nenhum nome de arquivo vai para o servidor.
    expect(JSON.stringify(chamadas)).not.toMatch(/com id|colado|quebrado/);
    expect(await screen.findByRole("button", { name: "Registrar (0)" })).toBeDisabled();
  });

  it("um vídeo repetido não para os outros; uma falha geral para, e dá para continuar", async () => {
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes`]: ok([fonte("propria")]),
        [`POST ${LAB}/videos`]: [
          problema(409, "video-repetido"),
          ok({}, 201),
          problema(409, "licenca-retirada"),
          ok({}, 201),
        ],
      },
      opcoes,
    );
    await escolher(["a", "b", "c"].map((c) => arquivo(`P/${c}.mp4`)));
    expect(await screen.findByRole("heading", { name: "Vídeos novos: 3" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Link do vídeo no YouTube ou ID")).toBeNull();
    await registrar(3);
    expect(await screen.findByText("Esta licença já foi retirada.")).toBeInTheDocument();
    expect(screen.getByText("Este vídeo já está registrado.")).toBeInTheDocument();
    expect(screen.getAllByText("Registrado")).toHaveLength(1);
    await registrar(2);
    expect(await screen.findAllByText("Registrado")).toHaveLength(3);
    const envios = chamadas.filter((c) => c.caminho === `${LAB}/videos` && c.metodo === "POST");
    expect(envios).toHaveLength(5);
    expect(envios[0].corpo).toMatchObject({ youtube_id: null });
  });

  it("para a leitura, mostra o que leu e continua sem reler", async () => {
    const usuario = userEvent.setup();
    hashFalso.presos.add("b.mp4");
    await montarSistema(rotas, opcoes);
    await escolher([arquivo("P/a.mp4"), arquivo("P/b.mp4")]);
    expect(await screen.findByText("Lendo o vídeo 2 de 2")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("value", "50");
    await usuario.click(screen.getByRole("button", { name: "Parar" }));
    expect(await screen.findByText(/^A leitura parou antes do fim/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Vídeos novos: 1" })).toBeInTheDocument();
    hashFalso.presos.clear();
    await usuario.click(screen.getByRole("button", { name: "Continuar a leitura" }));
    expect(await screen.findByRole("heading", { name: "Vídeos novos: 2" })).toBeInTheDocument();
    expect(hashFalso.lidos).toEqual(["a.mp4", "b.mp4", "b.mp4"]);
    await usuario.click(screen.getByRole("button", { name: "Esquecer os arquivos lidos" }));
    expect(haLembrados()).toBe(false);
    expect(screen.queryByRole("button", { name: "Esquecer os arquivos lidos" })).toBeNull();
  });

  it("falha ao procurar os registrados e tenta de novo; pasta sem nada novo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      { ...rotas, [`POST ${LAB}/videos/procurar`]: [problema(503, "banco-nao-configurado"), ok([registrado("a")])] },
      opcoes,
    );
    await escolher([arquivo("P/a.mp4", "a")]);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Continuar a leitura" }));
    expect(await screen.findByText("Nenhum vídeo novo nesta pasta.")).toBeInTheDocument();
    expect(hashFalso.lidos).toEqual(["a.mp4"]);
  });

  it("procura de 200 em 200, mostra de 100 em 100 e para o registro no meio", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema({ ...rotas, [`GET ${LAB}/fontes`]: ok([fonte("propria")]) }, opcoes);
    await escolher(Array.from({ length: 201 }, (_, i) => arquivo(`P/${String(i)}.mp4`)));
    expect(await screen.findByRole("heading", { name: "Vídeos novos: 201" }, { timeout: 10_000 })).toBeInTheDocument();
    const buscas = chamadas.filter((c) => c.caminho === `${LAB}/videos/procurar`);
    expect(buscas.map((c) => (c.corpo as { sha256: string[] }).sha256.length)).toEqual([200, 1]);
    expect(screen.queryByText("P/100.mp4")).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Mostrar mais (101)" }));
    expect(screen.getByText("P/100.mp4")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Registrar (201)" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Registrar (201)" }));
    fireEvent.click(screen.getByRole("button", { name: "Parar" }));
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Parar" })).toBeNull();
    });
    const enviados = chamadas.filter((c) => c.caminho === `${LAB}/videos` && c.metodo === "POST").length;
    expect(enviados).toBeGreaterThan(0);
    expect(enviados).toBeLessThan(201);
  }, 30_000);
});
