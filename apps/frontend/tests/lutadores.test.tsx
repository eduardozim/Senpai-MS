/** Marcar os lutadores e ver os golpes sugeridos (F09 entrega 3, #310), com a API e o vídeo falsos. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Sha256 } from "../src/importacao/sha256";
import { relogio } from "../src/laboratorio";
import { BUSCA_VAZIA, montarSistema, PERFIL, problema, type Chamada } from "./apoio";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

vi.mock("../src/importacao/worker", () => ({ criarWorkerDoHash: () => new WorkerDoHashFalso() }));

const LAB = "/api/v1/admin/laboratorio";
const E = `${LAB}/extracoes/e1`;
const F = "10000000-0000-0000-0000-00000000000f";
const FIM_MS = 6000;
const ok = (corpo: unknown, status = 200) => ({ status, corpo });

const extracao = {
  id: "e1",
  video_id: "v1",
  situacao: "concluida",
  recusa: null,
  duracao_ms: FIM_MS,
  inicio_ms: 0,
  fim_ms: FIM_MS,
  fps: 10,
  maior_intervalo_ms: 100,
};
const video = {
  id: "v1",
  fonte_id: F,
  licenca_id: "l1",
  sha256: new Sha256().acrescentar(new TextEncoder().encode("luta")).fim(),
  tamanho_bytes: 4,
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
  extracao,
};
const licenca = {
  id: "l1",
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

type Par = [number | null, number | null];
const trecho = (ms: number, ate_ms: number, perdidos = [false, false], lutadores: Par = [0, 1]) => ({
  ms,
  ate_ms,
  lutadores,
  perdidos,
});
const estado = (situacao: string, trechos: ReturnType<typeof trecho>[], sugestoes_em: string | null = null) => ({
  extracao_id: "e1",
  situacao,
  ate_ms: trechos.at(-1)?.ate_ms,
  perdidos: trechos.at(-1)?.perdidos,
  trechos,
  sugestoes_em,
});
const PRONTO = estado("concluido", [trecho(0, FIM_MS)], "2026-12-29T12:00:00Z");

/** Dois pedaços de 3 s, a 10 quadros por segundo, com três pessoas em cada quadro. */
const quadros =
  (lutadores: Par = [null, null]) =>
  ({ consulta }: Chamada) => {
    const pedaco = Number(new URLSearchParams(consulta).get("ms")) < 3000 ? 0 : 1;
    return ok({
      pedaco,
      proximo_ms: pedaco === 0 ? 3000 : null,
      quadros: Array.from({ length: 30 }, (_, i) => ({
        ms: pedaco * 3000 + i * 100,
        pessoas: [
          [0.1, 0.2, 0.2, 0.8],
          [0.4, 0.2, 0.5, 0.8],
          [0.8, 0.2, 0.9, 0.8],
        ],
        lutadores,
        duvida: [false, false],
      })),
    });
  };
const golpe = (n: number, extra: Record<string, unknown> = {}) => ({
  id: `g${String(n)}`,
  lutador: 1,
  inicio_ms: n * 1000 - 300,
  impacto_ms: n * 1000,
  fim_ms: n * 1000 + 800,
  tecnica: "MEN",
  motivos: [],
  ...extra,
});

const base = {
  ...BUSCA_VAZIA,
  "GET /api/v1/me": ok({ ...PERFIL, administrador: true }),
  [`GET ${LAB}/fontes`]: ok([
    { id: F, tipo: "propria", nome: "Lutas", endereco: null, criada_em: "2026-12-28T12:00:00Z" },
  ]),
  [`GET ${LAB}/fontes/${F}/licencas`]: ok([licenca]),
  [`GET ${LAB}/manifesto`]: ok({ versao: "x", gerado_em: "2026-12-28T12:00:00Z", videos: [] }),
  [`GET ${LAB}/videos`]: ok([]),
  [`POST ${LAB}/videos/procurar`]: ok([video]),
  [`GET ${LAB}/acompanhamentos`]: ok([]),
  [`GET ${E}/quadros`]: quadros(),
};

const daApi = (chamadas: Chamada[]) =>
  chamadas
    .filter((c) => c.metodo !== "GET" && c.caminho.startsWith(E))
    .map((c) => `${c.metodo} ${c.caminho.replace(`${E}/`, "")}`);

/** Abre a página, a pasta com um vídeo e, se pedido, o painel dele. */
async function abrir(rotas: Parameters<typeof montarSistema>[0], botao = "Abrir os lutadores de Lutas/1.mp4") {
  const usuario = userEvent.setup();
  const sistema = await montarSistema({ ...base, ...rotas }, { historico: ["/admin/laboratorio"] });
  const arquivo = new File(["luta"], "1.mp4", { type: "video/mp4", lastModified: 1 });
  Object.defineProperty(arquivo, "webkitRelativePath", { value: "Lutas/1.mp4" });
  fireEvent.change(await screen.findByLabelText("Pasta dos vídeos, com as subpastas"), {
    target: { files: [arquivo] },
  });
  await usuario.click(await screen.findByRole("button", { name: botao }));
  const painel = screen.getByRole("group", { name: "Lutadores no vídeo 1.mp4" });
  return { ...sistema, usuario, painel, dentro: within(painel) };
}
const soltar = vi.fn();
const elemento = () => screen.getByLabelText<HTMLVideoElement>("Vídeo da pasta");
const linha = () => screen.getByRole<HTMLInputElement>("slider", { name: "Linha do tempo" });

beforeEach(() => {
  hashFalso.reiniciar();
  URL.createObjectURL = vi.fn(() => "blob:teste");
  URL.revokeObjectURL = soltar;
  soltar.mockClear();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
});
afterEach(() => {
  vi.restoreAllMocks();
});

it("o tempo sai em minutos e segundos", () => {
  expect([0, 999, 65_400, 3_600_000].map(relogio)).toEqual(["0:00", "0:00", "1:05", "60:00"]);
});

describe("marcar os lutadores", () => {
  it("sem vídeo com poses prontas, o passo explica o que falta", async () => {
    await montarSistema(base, { historico: ["/admin/laboratorio"] });
    const passo = await screen.findByRole("region", { name: /Marcar os lutadores/ });
    expect(passo).toHaveTextContent("Começa quando houver um vídeo com as poses prontas.");
    expect(within(passo).queryByRole("button")).toBeNull();
  });

  it("dois cliques marcam, o sistema segue até o fim e mostra os golpes", async () => {
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: [ok([]), ok([PRONTO])],
      [`PUT ${E}/lutadores`]: ok(estado("andando", [trecho(0, 0)])),
      [`POST ${E}/acompanhar`]: [
        ok(estado("andando", [trecho(0, 3000)])),
        ok(estado("concluido", [trecho(0, FIM_MS)])),
      ],
      [`POST ${E}/sugestoes`]: ok([
        golpe(2),
        golpe(4, { lutador: 2, tecnica: null, motivos: ["golpes-simultaneos", "tecnica-indefinida"] }),
      ]),
    });
    expect(elemento().src).toBe("blob:teste");
    expect(dentro.getByText("Clique no lutador 1")).toBeInTheDocument();
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 3" }));
    expect(dentro.getByText("Clique no lutador 2")).toBeInTheDocument();
    expect(dentro.getByRole("button", { name: "Pessoa 3, lutador 1" })).toBeDisabled();
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 1" }));

    expect(await dentro.findByRole("heading", { name: "Golpes sugeridos: 2" })).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual(["PUT lutadores", "POST acompanhar", "POST acompanhar", "POST sugestoes"]);
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({ pedaco: 0, posicao: 0, lutadores: [2, 0] });
    expect(dentro.getByText(/Com motivo de dúvida: 1\./)).toBeInTheDocument();
    const [primeiro, segundo] = dentro.getAllByRole("listitem");
    expect(primeiro).toHaveTextContent("Ver em 0:02Lutador 1Parece Men");
    expect(segundo).toHaveTextContent(
      "Ver em 0:04Lutador 2Os dois golpearam quase juntos. Não deu para sugerir a técnica.",
    );
    expect(await screen.findByText("Lutadores acompanhados e golpes sugeridos")).toBeInTheDocument();
    // Ver o golpe leva o vídeo a ele.
    await usuario.click(dentro.getByRole("button", { name: "Ver em 0:04" }));
    expect(elemento().currentTime).toBeCloseTo(4.001);
  });

  it("quando perde um lutador, volta ao ponto e pede de novo; as escolhas são do quadro", async () => {
    const perdido = estado("perdido", [trecho(0, 1000, [true, false])]);
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: [ok([perdido]), ok([PRONTO])],
      [`PUT ${E}/lutadores`]: ok(estado("concluido", [trecho(0, 1000, [true, false]), trecho(4000, 5900)])),
      [`POST ${E}/sugestoes`]: ok([]),
    });
    expect(screen.getByText("Parou em 0:01: falta marcar de novo")).toBeInTheDocument();
    expect(dentro.getByText(/O sistema perdeu o lutador 1 em 0:01/)).toBeInTheDocument();
    expect(linha().value).toBe("1000");
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 1" }));
    await usuario.click(dentro.getByRole("button", { name: "Quadro seguinte" }));
    expect(linha().value).toBe("1100");
    expect(dentro.getByText("Clique no lutador 1")).toBeInTheDocument();

    // Em outro pedaço do vídeo, os quadros são pedidos ao servidor; um dos lutadores não aparece.
    fireEvent.change(linha(), { target: { value: "4000" } });
    expect(dentro.queryByRole("button", { name: "Pessoa 1" })).toBeNull();
    await dentro.findByRole("button", { name: "Pessoa 1" });
    await usuario.click(dentro.getByRole("button", { name: "O lutador 1 não aparece" }));
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 2" }));
    expect(await dentro.findByText("As regras não acharam nenhum golpe destes dois lutadores.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({ pedaco: 1, posicao: 10, lutadores: [null, 1] });
  });

  it("perdidos os dois, dá para dizer que ninguém luta dali em diante; o clique se desfaz", async () => {
    const perdido = estado("perdido", [trecho(0, 1000, [true, true])]);
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: ok([perdido]),
      [`PUT ${E}/lutadores`]: ok(estado("concluido", [trecho(0, 1000), trecho(1000, 1000, undefined, [null, null])])),
      [`POST ${E}/sugestoes`]: ok([]),
    });
    expect(dentro.getByText(/perdeu os dois lutadores em 0:01/)).toBeInTheDocument();
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 1" }));
    await usuario.click(dentro.getByRole("button", { name: "Desfazer o clique" }));
    expect(dentro.getByRole("button", { name: "Pessoa 1" })).toBeEnabled();
    await usuario.click(dentro.getByRole("button", { name: "Ninguém luta daqui em diante" }));
    await waitFor(() => {
      expect(daApi(chamadas)).toEqual(["PUT lutadores", "POST sugestoes"]);
    });
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toMatchObject({ lutadores: [null, null] });
  });

  it("se perde de novo ao seguir, para no ponto novo", async () => {
    const { usuario, dentro } = await abrir({
      [`PUT ${E}/lutadores`]: ok(estado("andando", [trecho(0, 0)])),
      [`POST ${E}/acompanhar`]: ok(estado("perdido", [trecho(0, 2000, [false, true])])),
    });
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 1" }));
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 2" }));
    expect(await dentro.findByText(/perdeu o lutador 2 em 0:02/)).toBeInTheDocument();
    expect(linha().value).toBe("2000");
  });
});

describe("conferir e corrigir", () => {
  it("mostra os dois números, corrige daqui, e desistir não muda nada", async () => {
    const { chamadas, usuario, painel, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: ok([
        { ...PRONTO, trechos: [trecho(0, 1000, [true, false]), trecho(2000, FIM_MS)] },
      ]),
      [`GET ${E}/quadros`]: quadros([1, 2]),
      [`GET ${E}/sugestoes`]: ok([golpe(2)]),
    });
    await dentro.findByRole("heading", { name: "Golpes sugeridos: 1" });
    expect(dentro.queryByRole("button", { name: /Pessoa/ })).toBeNull();
    await waitFor(() => {
      expect([...painel.querySelectorAll("div[aria-hidden]")].map((c) => c.textContent)).toEqual(["1", "2"]);
    });
    await usuario.click(dentro.getByText("Trechos em que faltou um lutador: 1"));
    await usuario.click(dentro.getByRole("button", { name: "De 0:01 a 0:02" }));
    expect(linha().value).toBe("1000");

    await usuario.click(dentro.getByRole("button", { name: "Corrigir daqui" }));
    expect(dentro.getByRole("button", { name: "Pessoa 1" })).toBeEnabled();
    expect(dentro.queryByText(/perdeu/)).toBeNull();
    await usuario.click(dentro.getByRole("button", { name: "Não corrigir" }));
    expect(dentro.queryByRole("button", { name: "Pessoa 1" })).toBeNull();
    expect(daApi(chamadas)).toEqual([]);
    await usuario.click(screen.getByRole("button", { name: "Fechar os lutadores de Lutas/1.mp4" }));
    expect(soltar).toHaveBeenCalledWith("blob:teste");
  });

  it("o acompanhamento interrompido continua; a falha do servidor aparece", async () => {
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: [ok([estado("andando", [trecho(0, 1000)])]), ok([PRONTO])],
      [`POST ${E}/acompanhar`]: [problema(409, "poses-ilegiveis"), ok(estado("concluido", [trecho(0, FIM_MS)]))],
      [`POST ${E}/sugestoes`]: ok([]),
    });
    expect(screen.getByText("Acompanhado até 0:01: falta continuar")).toBeInTheDocument();
    await usuario.click(dentro.getByRole("button", { name: "Continuar" }));
    expect(await dentro.findByRole("alert")).toHaveTextContent("Não foi possível ler as poses guardadas deste vídeo.");
    await usuario.click(dentro.getByRole("button", { name: "Continuar" }));
    expect(await dentro.findByRole("heading", { name: "Golpes sugeridos: 0" })).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual(["POST acompanhar", "POST acompanhar", "POST sugestoes"]);
  });

  it("toca, para no quadro e anda de segundo em segundo; avisa o arquivo que não abre", async () => {
    const { usuario, dentro } = await abrir({});
    await dentro.findByRole("button", { name: "Pessoa 1" });
    fireEvent(elemento(), new Event("loadedmetadata"));
    expect(elemento().currentTime).toBeCloseTo(0.001);
    await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
    // Tocando, não dá para clicar em ninguém.
    await waitFor(() => {
      expect(dentro.queryByRole("button", { name: "Pessoa 1" })).toBeNull();
    });
    elemento().currentTime = 1.24;
    await waitFor(() => {
      expect(linha().value).toBe("1240");
    });
    await usuario.click(dentro.getByRole("button", { name: "Parar" }));
    expect(linha().value).toBe("1200");
    await usuario.click(dentro.getByRole("button", { name: "Avançar 1 s" }));
    await usuario.click(dentro.getByRole("button", { name: "Quadro anterior" }));
    expect(linha().value).toBe("2100");
    await usuario.click(dentro.getByRole("button", { name: "Voltar 1 s" }));
    expect(linha().value).toBe("1100");
    await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
    act(() => {
      fireEvent.ended(elemento());
    });
    expect(await dentro.findByRole("button", { name: "Tocar" })).toBeInTheDocument();
    fireEvent.error(elemento());
    expect(dentro.getByRole("alert")).toHaveTextContent("O navegador não conseguiu abrir este arquivo.");
  });

  it("se o navegador não deixa tocar, continua parado; sem os quadros, avisa", async () => {
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("bloqueado"));
    const { usuario, dentro } = await abrir({ [`GET ${E}/quadros`]: problema(409, "extracao-bloqueada") });
    await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
    expect(dentro.getByRole("button", { name: "Tocar" })).toBeInTheDocument();
    expect(await dentro.findByRole("alert")).toHaveTextContent("As poses deste vídeo não podem ser extraídas agora.");
  });
});
