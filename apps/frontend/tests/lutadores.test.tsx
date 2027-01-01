/** Marcar os lutadores e ver os golpes sugeridos (F09 entrega 3, #310), com a API e o vídeo falsos. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Sha256 } from "../src/importacao/sha256";
import { relogio } from "../src/laboratorio";
import { BUSCA_VAZIA, montarSistema, PERFIL, problema, type Chamada } from "./apoio";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

// O jsdom não decodifica vídeo: cada teste diz o que as costas de cada lutador mostram.
const fitas = vi.hoisted(() => ({ ler: vi.fn<(quadros: { ms: number }[]) => Promise<unknown[]>>() }));
vi.mock("../src/fitas/leitor", () => ({
  lerFitas: (_arquivo: File, quadros: { ms: number }[]) => fitas.ler(quadros),
}));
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
const trecho = (
  ms: number,
  ate_ms: number,
  perdidos = [false, false],
  lutadores: Par = [0, 1],
  extra: Record<string, unknown> = {},
) => ({
  pedaco: ms < 3000 ? 0 : 1,
  posicao: (ms % 3000) / 100,
  ms,
  ate_ms,
  lutadores,
  perdidos,
  cobertos: [false, false],
  situacao: "concluido",
  lados: "fita" as string | null,
  conferido: false,
  ...extra,
});
const estado = (
  situacao: string,
  trechos: ReturnType<typeof trecho>[],
  sugestoes_em: string | null = null,
  pergunta: { lutador: number; pessoa: number } | null = null,
) => ({
  pergunta,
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
        troncos: [null, null],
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
  lado: "aka",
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
  [`POST ${LAB}/curadoria/fila`]: ok({ lances: [], faltam: 0, respondidos: 0, guardados: 0, ultimos: [], peso: 2 }),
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
  fitas.ler.mockReset().mockResolvedValue([]);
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
        golpe(4, { lutador: 2, lado: null, tecnica: null, motivos: ["golpes-simultaneos", "tecnica-indefinida"] }),
      ]),
    });
    expect(elemento().src).toBe("blob:teste");
    expect(dentro.getByText("Clique no Aka (fita vermelha)")).toBeInTheDocument();
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 3" }));
    expect(dentro.getByText("Clique no Shiro (fita branca)")).toBeInTheDocument();
    expect(dentro.getByRole("button", { name: "Pessoa 3, Aka" })).toBeDisabled();
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 1" }));

    expect(await dentro.findByRole("heading", { name: "Golpes sugeridos: 2" })).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual(["PUT lutadores", "POST acompanhar", "POST acompanhar", "POST sugestoes"]);
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({
      pedaco: 0,
      posicao: 0,
      lutadores: [2, 0],
      cobertos: [false, false],
      lados: "fita",
      conferido: false,
    });
    expect(dentro.getByText(/Com motivo de dúvida: 1\./)).toBeInTheDocument();
    const [primeiro, segundo] = dentro.getAllByRole("listitem");
    expect(primeiro).toHaveTextContent("Ver em 0:02AkaParece Men");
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
    expect(dentro.getByText(/O sistema perdeu o Aka em 0:01/)).toBeInTheDocument();
    expect(linha().value).toBe("1000");
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 1" }));
    await usuario.click(dentro.getByRole("button", { name: "Quadro seguinte" }));
    expect(linha().value).toBe("1100");
    expect(dentro.getByText("Clique no Aka (fita vermelha)")).toBeInTheDocument();

    // Em outro pedaço do vídeo, os quadros são pedidos ao servidor; um dos lutadores não aparece.
    fireEvent.change(linha(), { target: { value: "4000" } });
    expect(dentro.queryByRole("button", { name: "Pessoa 1" })).toBeNull();
    await dentro.findByRole("button", { name: "Pessoa 1" });
    await usuario.click(dentro.getByRole("button", { name: "O Aka saiu de cena" }));
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 2" }));
    expect(await dentro.findByText("As regras não acharam nenhum golpe destes dois lutadores.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({
      pedaco: 1,
      posicao: 10,
      lutadores: [null, 1],
      cobertos: [false, false],
      lados: "fita",
      conferido: false,
    });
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

  it("perdido antes de uma marca já feita, para; dá para deixar o trecho sem marcar (LQ2 e LQ3)", async () => {
    const perdido = trecho(0, 1000, [false, true]);
    const seguinte = trecho(4000, FIM_MS);
    const deixado = [trecho(0, 1000), trecho(1000, 1000, undefined, [null, null]), seguinte];
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: [
        ok([
          {
            ...estado("perdido", [perdido, seguinte], "2026-12-29T12:00:00Z"),
            ate_ms: perdido.ate_ms,
            perdidos: perdido.perdidos,
          },
        ]),
        ok([estado("concluido", deixado, "2026-12-29T12:00:00Z")]),
      ],
      [`PUT ${E}/lutadores`]: ok(estado("concluido", deixado)),
      [`GET ${E}/sugestoes`]: ok([]),
      [`POST ${E}/sugestoes`]: ok([]),
    });
    expect(screen.getByText("Parou em 0:01: falta marcar de novo")).toBeInTheDocument();
    expect(dentro.getByText(/perdeu o Shiro em 0:01.*A próxima marca está em 0:04\./)).toBeInTheDocument();
    expect(linha().value).toBe("1000");
    await dentro.findByRole("button", { name: "Pessoa 1" });
    await usuario.click(dentro.getByRole("button", { name: "Avançar 1 s" }));
    expect(dentro.getByRole("button", { name: "Ninguém luta até a marca de 0:04" })).toBeEnabled();
    await usuario.click(dentro.getByRole("button", { name: "Voltar 1 s" }));
    await usuario.click(dentro.getByRole("button", { name: "Deixar este trecho sem marcar" }));
    expect(await dentro.findByText("Trechos em que faltou um lutador: 1")).toBeInTheDocument();
    expect(dentro.getByText("De 0:01 a 0:04")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toMatchObject({
      pedaco: 0,
      posicao: 10,
      lutadores: [null, null],
    });
  });

  it("se perde de novo ao seguir, para no ponto novo", async () => {
    const { usuario, dentro } = await abrir({
      [`PUT ${E}/lutadores`]: ok(estado("andando", [trecho(0, 0)])),
      [`POST ${E}/acompanhar`]: ok(estado("perdido", [trecho(0, 2000, [false, true])])),
    });
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 1" }));
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 2" }));
    expect(await dentro.findByText(/perdeu o Shiro em 0:02/)).toBeInTheDocument();
    expect(linha().value).toBe("2000");
  });
});

describe("lutador encoberto (LP1 e LP2)", () => {
  const PERGUNTA = estado(
    "pergunta",
    [trecho(0, 1000, [false, false], [0, 1], { cobertos: [false, true], situacao: "pergunta" })],
    null,
    { lutador: 2, pessoa: 2 },
  );
  const corpos = (chamadas: Chamada[]) => chamadas.filter((c) => c.metodo === "PUT").map((c) => c.corpo);

  it("na marca, um dos dois pode estar encoberto", async () => {
    const { chamadas, usuario, dentro } = await abrir({ [`PUT ${E}/lutadores`]: ok(PERGUNTA) });
    await usuario.click(await dentro.findByRole("button", { name: "Pessoa 1" }));
    await usuario.click(dentro.getByRole("button", { name: "O Shiro está encoberto" }));
    expect(await dentro.findByText("A pessoa com “?” é o Shiro?")).toBeInTheDocument();
    expect(corpos(chamadas)).toEqual([
      { pedaco: 0, posicao: 0, lutadores: [0, null], cobertos: [false, true], lados: "fita", conferido: false },
    ]);
    expect(linha().value).toBe("1000");
  });

  it.each([
    ["Sim, é ele", { lutadores: [0, 2], cobertos: [false, false] }],
    ["Não, continua encoberto", { lutadores: [0, null], cobertos: [false, true] }],
    ["Pessoa 2", { lutadores: [0, 1], cobertos: [false, false] }],
  ])("a pergunta se responde com “%s”", async (botao, corpo) => {
    const { chamadas, usuario, painel, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: [ok([PERGUNTA]), ok([PRONTO])],
      [`GET ${E}/quadros`]: quadros([0, null]),
      [`PUT ${E}/lutadores`]: ok(estado("concluido", [trecho(0, FIM_MS)])),
      [`POST ${E}/sugestoes`]: ok([]),
    });
    expect(screen.getByText("Parou em 0:01: falta responder uma pergunta")).toBeInTheDocument();
    expect(await dentro.findByRole("button", { name: "Pessoa 1, Aka" })).toBeDisabled();
    expect(within(painel).getByRole("button", { name: "Pessoa 3" })).toHaveTextContent("?");
    await usuario.click(dentro.getByRole("button", { name: botao }));
    await dentro.findByRole("heading", { name: "Golpes sugeridos: 0" });
    expect(corpos(chamadas)).toEqual([{ pedaco: 0, posicao: 10, lados: "fita", conferido: false, ...corpo }]);
  });

  it("longe do ponto da pergunta, volta a ela; também dá para marcar os dois de novo", async () => {
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: ok([PERGUNTA]),
      [`GET ${E}/quadros`]: quadros([0, null]),
    });
    await dentro.findByRole("button", { name: "Sim, é ele" });
    await usuario.click(dentro.getByRole("button", { name: "Avançar 1 s" }));
    expect(dentro.queryByRole("button", { name: "Sim, é ele" })).toBeNull();
    await usuario.click(dentro.getByRole("button", { name: "Voltar à pergunta" }));
    expect(linha().value).toBe("1000");
    await usuario.click(dentro.getByRole("button", { name: "Marcar os dois de novo" }));
    expect(dentro.getByText("Clique no Aka (fita vermelha)")).toBeInTheDocument();
    expect(corpos(chamadas)).toEqual([]);
  });

  it("perdido um só, um clique diz que ele está encoberto e continua", async () => {
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: ok([estado("perdido", [trecho(0, 1000, [true, false])])]),
      [`GET ${E}/quadros`]: quadros([null, 1]),
      [`PUT ${E}/lutadores`]: ok(PERGUNTA),
    });
    await usuario.click(await dentro.findByRole("button", { name: "O Aka está encoberto: continuar" }));
    await waitFor(() => {
      expect(corpos(chamadas)).toEqual([
        { pedaco: 0, posicao: 10, lutadores: [null, 1], cobertos: [true, false], lados: "fita", conferido: false },
      ]);
    });
  });
});

describe("Aka e Shiro (LP3 a LP5)", () => {
  it("sem ver a fita, os lados ficam como não identificados", async () => {
    const semFita = { lados: "sem-fita" };
    const { chamadas, usuario, dentro } = await abrir({
      [`PUT ${E}/lutadores`]: ok(estado("perdido", [trecho(0, 1000, [true, false], [0, 1], semFita)])),
    });
    await dentro.findByRole("button", { name: "Pessoa 1" });
    await usuario.click(dentro.getByRole("button", { name: "Não dá para ver a fita" }));
    expect(dentro.getByText("Clique no lutador 1")).toBeInTheDocument();
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 1" }));
    expect(dentro.getByRole("button", { name: "Pessoa 1, lutador 1" })).toBeDisabled();
    await usuario.click(dentro.getByRole("button", { name: "Pessoa 2" }));
    expect(await dentro.findByText(/perdeu o lutador 1 em 0:01/)).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toMatchObject({ lutadores: [0, 1], lados: "sem-fita" });
    await usuario.click(dentro.getByRole("button", { name: "Dá para ver a fita" }));
    expect(dentro.getByText("Clique no Aka (fita vermelha)")).toBeInTheDocument();
  });

  it("nas marcas antigas, pergunta marca por marca quem é o Aka e aproveita a marcação", async () => {
    const velho = { lados: null };
    const marcas = [
      trecho(0, 2000, undefined, [0, 1], velho),
      trecho(2000, 4000, undefined, [1, null], velho),
      trecho(4000, FIM_MS, undefined, [null, 2], velho),
    ];
    const com = (n: number) => marcas.map((m, i) => (i < n ? { ...m, lados: "fita" } : m));
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: [
        ok([estado("concluido", marcas, "2026-12-29T12:00:00Z")]),
        ok([estado("concluido", com(3), "2026-12-29T12:00:00Z")]),
      ],
      [`GET ${E}/sugestoes`]: ok([]),
      [`PUT ${E}/lados`]: [ok(estado("concluido", com(1))), ok(estado("concluido", com(3)))],
      [`PUT ${E}/lutadores`]: ok(estado("andando", com(2))),
      [`POST ${E}/sugestoes`]: ok([]),
    });
    expect(screen.getByText("Falta dizer quem é o Aka")).toBeInTheDocument();
    expect(dentro.getByText("Falta dizer quem é o Aka em 3 marcas.")).toBeInTheDocument();
    await dentro.findByRole("button", { name: "Dizer quem é o Aka" });
    await usuario.click(dentro.getByRole("button", { name: "Dizer quem é o Aka" }));
    await usuario.click(dentro.getByRole("button", { name: "O Aka é o lutador 2" }));

    // Com um lutador só, o sistema pode procurar o outro a partir da marca.
    expect(await dentro.findByText(/O lutador 1 é o Aka \(fita vermelha\) ou o Shiro/)).toBeInTheDocument();
    expect(linha().value).toBe("2000");
    await usuario.click(dentro.getByRole("button", { name: "É o Shiro" }));

    expect(await dentro.findByText(/O lutador 2 é o Aka \(fita vermelha\) ou o Shiro/)).toBeInTheDocument();
    await usuario.click(dentro.getByRole("checkbox", { name: /procurar por ele/ }));
    await usuario.click(dentro.getByRole("button", { name: "Não dá para ver a fita" }));
    await waitFor(() => {
      expect(chamadas.filter((c) => c.metodo === "PUT").map((c) => [c.caminho.replace(`${E}/`, ""), c.corpo])).toEqual([
        ["lados", { pedaco: 0, posicao: 0, aka: 2 }],
        [
          "lutadores",
          { pedaco: 0, posicao: 20, lutadores: [null, 1], cobertos: [true, false], lados: "fita", conferido: false },
        ],
        ["lados", { pedaco: 1, posicao: 10, aka: null }],
      ]);
    });
    expect(await dentro.findByText(/confira se cada nome fica sempre na mesma pessoa/)).toBeInTheDocument();
  });
});

it("os nomes novos nunca aparecem sobre as posições antigas (LQ1)", async () => {
  let trocou = false;
  const { usuario, painel, dentro } = await abrir({
    [`GET ${LAB}/acompanhamentos`]: [
      ok([estado("concluido", [trecho(0, FIM_MS, undefined, [0, 1], { lados: null })])]),
      ok([PRONTO]),
    ],
    [`GET ${E}/quadros`]: async (chamada: Chamada) => {
      if (trocou) {
        // As posições novas demoram: é nessa espera que os nomes não podem aparecer.
        await new Promise((pronto) => setTimeout(pronto, 50));
      }
      return quadros(trocou ? [1, 0] : [0, 1])(chamada);
    },
    [`PUT ${E}/lados`]: () => {
      trocou = true;
      return ok(estado("concluido", [trecho(0, FIM_MS)]));
    },
    [`POST ${E}/sugestoes`]: ok([]),
  });
  const nomes = () => [...painel.querySelectorAll("div[aria-hidden]")].map((c) => c.textContent).join(" ");
  await waitFor(() => {
    expect(nomes()).toBe("1 2");
  });
  const vistos = new Set<string>();
  const observador = new MutationObserver(() => vistos.add(nomes()));
  observador.observe(painel, { childList: true, subtree: true, characterData: true });
  await usuario.click(dentro.getByRole("button", { name: "Dizer quem é o Aka" }));
  await usuario.click(dentro.getByRole("button", { name: "O Aka é o lutador 2" }));
  await waitFor(() => {
    expect(nomes()).toBe("Shiro Aka");
  });
  observador.disconnect();
  expect(vistos).toContain("");
  expect(vistos).not.toContain("Aka Shiro");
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
      expect([...painel.querySelectorAll("div[aria-hidden]")].map((c) => c.textContent)).toEqual(["Aka", "Shiro"]);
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

  it("refaz com as mesmas marcas, só depois de confirmar (LR2)", async () => {
    const andando = estado("andando", [trecho(0, 0, [false, false], [0, 1], { situacao: "andando" })]);
    const { chamadas, usuario, dentro } = await abrir({
      [`GET ${LAB}/acompanhamentos`]: ok([PRONTO]),
      [`GET ${E}/sugestoes`]: ok([golpe(2)]),
      [`POST ${E}/refazer`]: ok(andando),
      [`POST ${E}/acompanhar`]: ok(estado("concluido", [trecho(0, FIM_MS)])),
      [`POST ${E}/sugestoes`]: ok([]),
    });
    await dentro.findByRole("heading", { name: "Golpes sugeridos: 1" });
    await usuario.click(dentro.getByRole("button", { name: "Refazer com as minhas marcas" }));
    expect(dentro.getByText(/^As suas marcas ficam\./)).toBeInTheDocument();
    expect(dentro.queryByRole("button", { name: "Corrigir daqui" })).toBeNull();
    await usuario.click(dentro.getByRole("button", { name: "Não refazer" }));
    expect(daApi(chamadas)).toEqual([]);

    await usuario.click(dentro.getByRole("button", { name: "Refazer com as minhas marcas" }));
    await usuario.click(dentro.getByRole("button", { name: "Refazer" }));
    await waitFor(() => {
      expect(daApi(chamadas)).toEqual(["POST refazer", "POST acompanhar", "POST sugestoes"]);
    });
    expect(await dentro.findByRole("button", { name: "Corrigir daqui" })).toBeEnabled();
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

describe("aviso dos lados trocados pela cor da fita (LR3 a LR8)", () => {
  const VERMELHA = { vermelho: 0.1, branco: 0 };
  const BRANCA = { vermelho: 0, branco: 0.2 };
  /** Trocadas de 2 s em diante. */
  const trocadas = (lidos: { ms: number }[]) =>
    Promise.resolve(lidos.map(({ ms }) => ({ ms, cores: ms < 2000 ? [VERMELHA, BRANCA] : [BRANCA, VERMELHA] })));
  const rotas = {
    [`GET ${LAB}/acompanhamentos`]: ok([PRONTO]),
    [`GET ${E}/quadros`]: quadros([0, 1]),
    [`GET ${E}/sugestoes`]: ok([golpe(2)]),
  };

  it.each([
    ["Trocar daqui em diante", [1, 0]],
    ["Está certo", [0, 1]],
  ])("leva ao ponto e pergunta; “%s” marca ali", async (botao, lutadores) => {
    fitas.ler.mockImplementationOnce(trocadas);
    const { chamadas, usuario, dentro } = await abrir({
      ...rotas,
      [`PUT ${E}/lutadores`]: ok({ ...PRONTO, sugestoes_em: null }),
      [`POST ${E}/sugestoes`]: ok([]),
      [`GET ${LAB}/acompanhamentos`]: [ok([PRONTO]), ok([{ ...PRONTO, sugestoes_em: "2026-12-31T12:00:00Z" }])],
    });
    expect(await dentro.findByText(/^De 0:02 a 0:06, a cor das fitas não combina com os nomes\./)).toBeInTheDocument();
    expect(dentro.getByRole("status")).toHaveTextContent("Os lados podem estar trocados em 1 trecho.");
    await waitFor(() => {
      expect(linha().value).toBe("2000");
    });
    await usuario.click(dentro.getByRole("button", { name: "Avançar 1 s" }));
    expect(linha().value).toBe("3000");
    await usuario.click(dentro.getAllByRole("button", { name: "Ver em 0:02" })[0]);
    expect(linha().value).toBe("2000");
    // Nada muda sem a resposta da pessoa.
    expect(daApi(chamadas)).toEqual([]);

    await usuario.click(dentro.getByRole("button", { name: botao }));
    expect(await dentro.findByText(/^As fitas que o sistema conseguiu ver combinam/)).toBeInTheDocument();
    expect(daApi(chamadas)).toEqual(["PUT lutadores", "POST sugestoes"]);
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({
      pedaco: 0,
      posicao: 20,
      lutadores,
      cobertos: [false, false],
      lados: "fita",
      conferido: true,
    });
    expect(dentro.queryByRole("button", { name: "Está certo" })).toBeNull();
    // As posições dos dois pedaços do vídeo entram na conta.
    expect(fitas.ler.mock.calls[0]?.[0]).toHaveLength(60);
  });

  it("enquanto lê, mostra o andamento; se não consegue ler, avisa", async () => {
    let falhar: (erro: Error) => void = () => undefined;
    fitas.ler.mockImplementationOnce(() => new Promise((_, falha) => (falhar = falha)));
    const { dentro } = await abrir(rotas);
    expect(await dentro.findByText("Conferindo a cor das fitas: 0:00 de 0:06")).toBeInTheDocument();
    await waitFor(() => {
      expect(fitas.ler).toHaveBeenCalled();
    });
    falhar(new Error("sem quadros"));
    expect(await dentro.findByText(/^Não foi possível conferir a cor das fitas/)).toBeInTheDocument();
  });

  it("sem o lado conhecido, não lê as fitas", async () => {
    const { dentro } = await abrir({
      ...rotas,
      [`GET ${LAB}/acompanhamentos`]: ok([
        { ...PRONTO, trechos: [trecho(0, FIM_MS, undefined, undefined, { lados: "sem-fita" })] },
      ]),
    });
    await dentro.findByRole("heading", { name: "Golpes sugeridos: 1" });
    expect(fitas.ler).not.toHaveBeenCalled();
  });

  it("um lutador seguido sozinho por mais de 5 s entra na lista, menos o encoberto (LR8)", async () => {
    const { usuario, dentro } = await abrir({
      ...rotas,
      [`GET ${LAB}/acompanhamentos`]: ok([
        {
          ...PRONTO,
          trechos: [
            trecho(0, 5500, undefined, [null, 1]),
            trecho(5500, 5900, undefined, [null, 1]),
            trecho(5900, 11_900, undefined, [0, null], { cobertos: [false, true] }),
          ],
        },
      ]),
    });
    await usuario.click(await dentro.findByText("Trechos em que faltou um lutador: 1"));
    expect(dentro.getByRole("button", { name: "De 0:00 a 0:05" })).toBeInTheDocument();
    await usuario.click(dentro.getByRole("button", { name: "Corrigir daqui" }));
    expect(dentro.getByText(/“saiu de cena” para de procurar por ele/)).toBeInTheDocument();
  });
});
