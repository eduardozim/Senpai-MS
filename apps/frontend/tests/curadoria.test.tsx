/** Revisão dos golpes por lances (F09 entrega 3, #322, #334, #336 e #338), com a API e o vídeo falsos. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi, type MockInstance } from "vitest";

import { Sha256 } from "../src/importacao/sha256";
import { BUSCA_VAZIA, montarSistema, PERFIL, problema } from "./apoio";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

vi.mock("../src/fitas/leitor", () => ({ lerFitas: () => Promise.resolve([]) }));
vi.mock("../src/importacao/worker", () => ({ criarWorkerDoHash: () => new WorkerDoHashFalso() }));

const LAB = "/api/v1/admin/laboratorio";
const FILA = `POST ${LAB}/curadoria/fila`;
const RESPONDER = `POST ${LAB}/curadoria/lances`;
const MARCAS = `POST ${LAB}/curadoria/marcas`;
const F = "10000000-0000-0000-0000-00000000000f";
const ok = (corpo: unknown, status = 200) => ({ status, corpo });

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
  extracao: {
    id: "e1",
    video_id: "v1",
    situacao: "concluida",
    recusa: null,
    duracao_ms: 9000,
    inicio_ms: 0,
    fim_ms: 9000,
    fps: 10,
    maior_intervalo_ms: 100,
  },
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
const acompanhamento = (extra: Record<string, unknown> = {}, lados: string | null = "fita") => ({
  extracao_id: "e1",
  situacao: "concluido",
  ate_ms: 9000,
  perdidos: [false, false],
  pergunta: null,
  sugestoes_em: "2026-12-29T12:00:00Z",
  trechos: [
    {
      pedaco: 0,
      posicao: 0,
      ms: 0,
      ate_ms: 9000,
      lutadores: [0, 1],
      perdidos: [false, false],
      cobertos: [false, false],
      situacao: "concluido",
      lados,
      conferido: false,
    },
  ],
  ...extra,
});
const golpe = (ms: number, extra: Record<string, unknown> = {}) => ({
  id: `m${String(ms)}`,
  ms,
  resposta: "ippon",
  lutador: 1,
  lado: "aka",
  tecnica: "MEN",
  ...extra,
});
/** As sugestões nos instantes pedidos, uma de cada lutador. */
const lance = (id: string, instantes: number[], extra: Record<string, unknown> = {}, comLado = true) => ({
  id,
  extracao_id: "e1",
  sugestoes: instantes.map((ms, i) => ({
    sugestao_id: `${id}-${String(ms)}`,
    impacto_ms: ms,
    lutador: 1 + (i % 2),
    lado: comLado ? (i % 2 === 0 ? "aka" : "shiro") : null,
    resposta: null as string | null,
    treina: null,
  })),
  golpes: [],
  respondido: false,
  conferir: false,
  motivos: [],
  ...extra,
});
const fila = (lances: unknown[], extra: Record<string, unknown> = {}) => ({
  lances,
  faltam: lances.length,
  respondidos: 0,
  guardados: 0,
  ultimos: [],
  peso: 2,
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
  [`GET ${LAB}/acompanhamentos`]: ok([acompanhamento()]),
  [`POST ${LAB}/curadoria/marcas`]: ok([{ extracao_id: "e1", golpes: [], assistido: false, resumo: null }]),
  [`GET ${LAB}/extracoes/e1/quadros`]: ok({
    pedaco: 0,
    proximo_ms: null,
    quadros: Array.from({ length: 90 }, (_, i) => ({
      ms: i * 100,
      pessoas: [
        [0.1, 0.2, 0.2, 0.8],
        [0.4, 0.2, 0.5, 0.8],
      ],
      lutadores: [0, 1],
      duvida: [false, false],
      troncos: [null, null],
    })),
  }),
};

async function abrir(rotas: Parameters<typeof montarSistema>[0]) {
  const usuario = userEvent.setup();
  const sistema = await montarSistema({ ...base, ...rotas }, { historico: ["/admin/laboratorio"] });
  const arquivo = new File(["luta"], "1.mp4", { type: "video/mp4", lastModified: 1 });
  Object.defineProperty(arquivo, "webkitRelativePath", { value: "Lutas/1.mp4" });
  fireEvent.change(await screen.findByLabelText("Pasta dos vídeos, com as subpastas"), {
    target: { files: [arquivo] },
  });
  await screen.findByRole("button", { name: "Abrir os lutadores de Lutas/1.mp4" });
  const passo = await screen.findByRole("region", { name: /Revisar os golpes/ });
  return { ...sistema, usuario, passo, dentro: within(passo) };
}
const elemento = () => screen.getByLabelText<HTMLVideoElement>(/^Lance em/);
const salvar = "Salvar e ir para o próximo";
/** As respostas de uma marca, pelo número. */
const marca = (passo: HTMLElement, n: number) =>
  within(within(passo).getByRole("group", { name: new RegExp(`^Marca ${String(n)}, em`) }));
const ditas = (id: string, respostas: Record<string, string>) =>
  Object.entries(respostas).map(([ms, resposta]) => ({ sugestao_id: `${id}-${ms}`, resposta }));
const corpos = (chamadas: readonly { caminho: string; corpo: unknown }[], fim: string) =>
  chamadas.filter(({ caminho }) => caminho.endsWith(fim)).map(({ corpo }) => corpo);

let tocar: MockInstance<() => Promise<void>>;
let parar: MockInstance<() => void>;
/** Os quadros da tela passam só quando o teste pede. */
function quadrosFalsos() {
  const quadros = new Map<number, FrameRequestCallback>();
  let ultimo = 0;
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((f) => {
    quadros.set(++ultimo, f);
    return ultimo;
  });
  vi.spyOn(window, "cancelAnimationFrame").mockImplementation((id) => void quadros.delete(id));
  return () => {
    act(() => {
      const agora = [...quadros.values()];
      quadros.clear();
      agora.forEach((f) => {
        f(0);
      });
    });
  };
}
const rolar = vi.fn();
beforeEach(() => {
  hashFalso.reiniciar();
  // O jsdom não rola a página.
  Element.prototype.scrollIntoView = rolar;
  rolar.mockClear();
  URL.createObjectURL = vi.fn(() => "blob:teste");
  URL.revokeObjectURL = vi.fn();
  parar = vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
  tocar = vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
});
afterEach(() => {
  vi.restoreAllMocks();
});

it("sem vídeo pronto ou sem os lados ditos, o passo explica e não pede a fila", async () => {
  const { chamadas, passo } = await abrir({ [`GET ${LAB}/acompanhamentos`]: ok([acompanhamento({}, null)]) });
  expect(passo).toHaveTextContent("Começa quando houver um vídeo com os lutadores acompanhados");
  expect(passo).not.toHaveAttribute("aria-current");
  expect(chamadas.some((c) => c.caminho.includes("curadoria"))).toBe(false);
});

it("um lance sem golpe é um clique só; os motivos da dúvida só aparecem depois", async () => {
  const { chamadas, usuario, passo, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [2000, 2600]), lance("b", [5000])], { guardados: 7 })),
    [RESPONDER]: [
      ok(lance("a", [2000, 2600], { respondido: true, motivos: ["golpes-simultaneos"] }), 201),
      ok(lance("b", [5000], { respondido: true }), 201),
    ],
  });
  expect(passo).toHaveAttribute("aria-current", "step");
  expect(await dentro.findByText(/Lances pouco prováveis, que ficam guardados sem perguntar: 7/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Começar a revisão" }));
  expect(corpos(chamadas, "/fila")).toEqual([{ extracoes: ["e1"] }]);
  expect(dentro.getByText("Lance 1 de 2")).toBeInTheDocument();
  // O trecho começa 2 s antes do primeiro golpe sugerido, tocando, com os dois lutadores.
  fireEvent.loadedMetadata(elemento());
  expect(elemento().currentTime).toBeCloseTo(0.001);
  expect(tocar).toHaveBeenCalled();
  expect(await dentro.findByText("Aka")).toBeInTheDocument();
  expect(dentro.getByText("Shiro")).toBeInTheDocument();
  expect(passo).not.toHaveTextContent("quase juntos");
  expect(dentro.queryByRole("button", { name: "Voltar ao anterior" })).toBeNull();

  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe no lance" }));
  expect(await dentro.findByText("Lance 2 de 2")).toBeInTheDocument();
  // O próximo lance aparece sem a pessoa subir a página.
  expect(rolar).toHaveBeenCalledTimes(1);
  expect(dentro.getByRole("status")).toHaveTextContent("Salvo: sem golpe confirmado. Os dois golpearam quase juntos.");
  expect(dentro.getByText("Lances que faltam: 1. Respondidos: 1.")).toBeInTheDocument();
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Não deu para ver" }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  expect(await dentro.findByText("Não há mais lances para revisar nestes vídeos.")).toBeInTheDocument();
  expect(corpos(chamadas, "/lances")).toEqual([
    { extracao_id: "e1", sugestoes: ditas("a", { 2000: "nao-golpe", 2600: "nao-golpe" }), golpes: [] },
    { extracao_id: "e1", sugestoes: ditas("b", { 5000: "descartar" }), golpes: [] },
  ]);
  await usuario.click(dentro.getByRole("button", { name: "Parar por agora" }));
  expect(dentro.getByRole("button", { name: "Continuar a revisão" })).toBeInTheDocument();
});

it("cada marca tem a sua resposta, e só salva com todas respondidas", async () => {
  const passar = quadrosFalsos();
  const { chamadas, usuario, passo, dentro } = await abrir({
    // 3,0 e 3,4 s são a mesma marca; 5,2 s é do Shiro.
    [FILA]: ok(fila([lance("a", [3000, 3400, 4200, 5200])])),
    [RESPONDER]: [
      problema(409, "golpe-ja-marcado"),
      ok(lance("a", [3000, 3400, 4200, 5200], { respondido: true, golpes: [golpe(3100)] }), 201),
    ],
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  await dentro.findByText("Aka");
  expect(dentro.getAllByRole("group", { name: /^Marca/ })).toHaveLength(3);
  expect(dentro.getByText("Falta responder a marca: 1, 2, 3.")).toBeInTheDocument();
  expect(dentro.getByRole("button", { name: salvar })).toBeDisabled();

  // Tocando, a pergunta é sobre a marca do botão, mesmo com outra mais perto.
  elemento().currentTime = 2.9;
  passar();
  await usuario.click(marca(passo, 2).getByRole("button", { name: "Não foi Ippon" }));
  expect(dentro.getByText("Marca 2, em 0:04,20: Não foi Ippon")).toBeInTheDocument();
  expect(dentro.queryByRole("radio", { checked: true })).toBeNull();
  await usuario.click(dentro.getByRole("button", { name: "Cancelar" }));
  expect(marca(passo, 2).queryByRole("button", { pressed: true })).toBeNull();

  // Parado perto da marca, vale o quadro da tela.
  const linha = dentro.getByRole("slider", { name: "Linha do tempo do lance" });
  fireEvent.change(linha, { target: { value: "3140" } });
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Foi Ippon" }));
  expect(dentro.getByText("Marca 1, em 0:03,10: Foi Ippon")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("radio", { name: "Aka" }));
  expect(dentro.queryByText("Valeu ponto?")).toBeNull();
  expect(dentro.getByRole("button", { name: "Guardar o golpe" })).toBeDisabled();
  await usuario.click(dentro.getByRole("radio", { name: "Men" }));
  await usuario.click(dentro.getByRole("button", { name: "Guardar o golpe" }));
  expect(marca(passo, 1).getByRole("button", { name: "Foi Ippon" })).toHaveAttribute("aria-pressed", "true");
  expect(dentro.getByText(/Aka, Men, foi Ippon/)).toHaveTextContent("0:03,10 Aka, Men, foi Ippon (novo)");
  expect(dentro.queryByRole("button", { name: "Não tem golpe no lance" })).toBeNull();
  expect(corpos(chamadas, "/lances")).toEqual([]);

  // Os dois golpearam juntos: outro golpe na mesma marca, e a tela avisa do que já está ali.
  fireEvent.change(linha, { target: { value: "3300" } });
  await usuario.click(dentro.getByRole("button", { name: "Teve outro golpe na marca 1" }));
  expect(dentro.getByText("Já marcado neste instante: Aka, Men, foi Ippon.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Não foi Ippon/ }));
  await usuario.click(dentro.getByRole("radio", { name: "Não deu para ver" }));
  await usuario.click(dentro.getByRole("button", { name: "Guardar o golpe" }));

  // Dois golpes na marca, um de cada: os dois botões ficam acesos, e nenhum troca nada.
  for (const name of ["Foi Ippon", "Não foi Ippon"]) {
    expect(marca(passo, 1).getByRole("button", { name, pressed: true })).toBeDisabled();
  }
  await usuario.click(marca(passo, 3).getByRole("button", { name: "Não deu para ver" }));
  expect(dentro.getByText("Falta responder a marca: 2.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "As outras não têm golpe" }));
  // A marca 2 é do Aka, a 1,1 s do golpe dele e a 0,9 s do golpe do Shiro: treina.
  expect(dentro.queryByText(/não entra no treino/)).toBeNull();
  expect(dentro.queryByText(/^Falta responder/)).toBeNull();
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  // A recusa não perde o que a pessoa já disse.
  expect(await dentro.findByText(/Já há um golpe deste lutador marcado/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  expect(await dentro.findByText(/Salvo: Aka, Men, foi Ippon\./)).toBeInTheDocument();
  expect(corpos(chamadas, "/lances").at(-1)).toEqual({
    extracao_id: "e1",
    sugestoes: ditas("a", { 3000: "golpe", 3400: "golpe", 4200: "nao-golpe", 5200: "descartar" }),
    golpes: [
      { ms: 3100, resposta: "ippon", lutador: 1, tecnica: "MEN" },
      { ms: 3300, resposta: "invalido", lutador: 2, tecnica: null },
    ],
  });
});

it("o golpe fora das marcas fica no quadro da tela e não responde a marca nenhuma", async () => {
  const passar = quadrosFalsos();
  const { chamadas, usuario, passo, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [3000], {}, false)])),
    [RESPONDER]: ok(lance("a", [3000], { respondido: true }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  await dentro.findAllByText("2", { selector: "div > span" });
  elemento().currentTime = 2.2;
  passar();
  const guardar = async () => {
    await usuario.click(dentro.getByRole("button", { name: "Golpe fora das marcas" }));
    expect(dentro.getByText("Golpe fora das marcas, em 0:02,20")).toBeInTheDocument();
    // Sem a fita vista, os lutadores são números.
    await usuario.click(dentro.getByRole("radio", { name: "Lutador 1" }));
    await usuario.click(dentro.getByRole("radio", { name: /^Foi Ippon/ }));
    await usuario.click(dentro.getByRole("radio", { name: "Kote" }));
    await usuario.click(dentro.getByRole("button", { name: "Guardar o golpe" }));
  };
  await guardar();
  expect(dentro.getByText("Falta responder a marca: 1.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Tirar o golpe de 0:02,20" }));
  expect(dentro.queryByText("Fora das marcas")).toBeNull();
  elemento().currentTime = 2.2;
  fireEvent.change(dentro.getByRole("slider", { name: "Linha do tempo do lance" }), { target: { value: "2200" } });
  await guardar();
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Não tem golpe" }));
  expect(dentro.getByText(/pode ser o mesmo golpe, e não entra no treino/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  await dentro.findByText("Não há mais lances para revisar nestes vídeos.");
  expect(corpos(chamadas, "/lances")).toEqual([
    {
      extracao_id: "e1",
      sugestoes: ditas("a", { 3000: "nao-golpe" }),
      golpes: [{ ms: 2200, resposta: "ippon", lutador: 1, tecnica: "KOTE" }],
    },
  ]);
});

it("no Ni-Waza, o golpe seguinte é procurado a partir do primeiro, e os dois são salvos", async () => {
  const passar = quadrosFalsos();
  const { chamadas, usuario, passo, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [3000])])),
    [RESPONDER]: ok(lance("a", [3000], { respondido: true }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  await dentro.findByText("Aka");
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Não foi Ippon" }));
  await usuario.click(dentro.getByRole("radio", { name: "Aka" }));
  await usuario.click(dentro.getByRole("radio", { name: "Kote" }));
  await usuario.click(dentro.getByRole("button", { name: "Guardar o golpe" }));

  const procurar = { name: "Incluir o golpe seguinte ao de 0:03,00 (Ni-Waza)" };
  await usuario.click(dentro.getByRole("button", procurar));
  await usuario.click(dentro.getByRole("button", { name: "Cancelar" }));
  await usuario.click(dentro.getByRole("button", { name: "Parar" }));
  tocar.mockClear();
  await usuario.click(dentro.getByRole("button", procurar));
  expect(elemento().currentTime).toBeCloseTo(3.001);
  expect(tocar).toHaveBeenCalled();
  // No mesmo quadro, não dá: é preciso andar com o vídeo. Quem golpeou já vem dito.
  await usuario.click(dentro.getByRole("button", { name: "O golpe seguinte é aqui" }));
  expect(dentro.getByRole("radio", { name: "Aka" })).toBeChecked();
  await usuario.click(dentro.getByRole("radio", { name: /^Não foi Ippon/ }));
  await usuario.click(dentro.getByRole("radio", { name: "Men" }));
  expect(dentro.getByText(/já tem um golpe neste quadro: Aka, Kote, não foi Ippon/)).toBeInTheDocument();
  expect(dentro.getByRole("button", { name: "Guardar o golpe" })).toBeDisabled();
  await usuario.click(dentro.getByRole("button", { name: "Quadro seguinte" }));
  expect(dentro.queryByText(/Se for outro golpe/)).toBeNull();
  await usuario.click(dentro.getByRole("button", { name: "Guardar o golpe" }));
  passar();
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  await dentro.findByText("Não há mais lances para revisar nestes vídeos.");
  expect(corpos(chamadas, "/lances")).toEqual([
    {
      extracao_id: "e1",
      sugestoes: ditas("a", { 3000: "golpe" }),
      golpes: [
        { ms: 3000, resposta: "invalido", lutador: 1, tecnica: "KOTE" },
        { ms: 3100, resposta: "invalido", lutador: 1, tecnica: "MEN" },
      ],
    },
  ]);
});

it("perto de outro do mesmo lutador, avisa e deixa guardar, ou muda o instante do que já existe", async () => {
  const marcas = { extracao_id: "e1", golpes: [golpe(2200)], assistido: false, resumo: null };
  const { chamadas, usuario, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [3000], { golpes: [golpe(2000)] })])),
    [`${MARCAS}/m2000/corrigir`]: ok(marcas, 201),
    [RESPONDER]: ok(lance("a", [3000], { respondido: true }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  await dentro.findByText("Aka");
  const linha = dentro.getByRole("slider", { name: "Linha do tempo do lance" });
  const perto = async (ms: string) => {
    fireEvent.change(linha, { target: { value: ms } });
    await usuario.click(dentro.getByRole("button", { name: "Golpe fora das marcas" }));
    await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
    expect(dentro.queryByText(/Se for outro golpe/)).toBeNull();
    await usuario.click(dentro.getByRole("radio", { name: "Aka" }));
    expect(dentro.getByText(/Se for outro golpe/)).toBeInTheDocument();
  };
  // O já salvo muda no servidor.
  await perto("2210");
  expect(dentro.getByText(/a 0,20 s daqui: Aka, Men, foi Ippon/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "É o mesmo: mudar o instante" }));
  expect(await dentro.findByText("(já salvo)")).toBeInTheDocument();
  expect(corpos(chamadas, "/corrigir")).toEqual([{ ms: 2200, resposta: "ippon", lutador: 1, tecnica: "MEN" }]);

  await perto("2400");
  await usuario.click(dentro.getByRole("radio", { name: /^Foi Ippon/ }));
  await usuario.click(dentro.getByRole("radio", { name: "Kote" }));
  const guardar = { name: "Guardar o golpe" };
  await usuario.click(dentro.getByRole("button", guardar));
  expect(dentro.getByText("(novo)")).toBeInTheDocument();
  // O novo muda só na tela.
  await perto("2600");
  await usuario.click(dentro.getByRole("button", { name: "É o mesmo: mudar o instante" }));
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe" }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  await dentro.findByText("Não há mais lances para revisar nestes vídeos.");
  expect(corpos(chamadas, "/lances")).toEqual([
    {
      extracao_id: "e1",
      sugestoes: ditas("a", { 3000: "nao-golpe" }),
      golpes: [{ ms: 2600, resposta: "ippon", lutador: 1, tecnica: "KOTE" }],
    },
  ]);
});

it("sem intervalo mínimo: só não cabe o mesmo lutador no mesmo quadro", async () => {
  const { chamadas, usuario, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [3000], { golpes: [golpe(2000)] })])),
    [RESPONDER]: ok(lance("a", [3000], { respondido: true }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  await dentro.findByText("Aka");
  const guardar = { name: "Guardar o golpe" };
  const marcar = async (ms: string, lutador: string) => {
    fireEvent.change(dentro.getByRole("slider", { name: "Linha do tempo do lance" }), { target: { value: ms } });
    await usuario.click(dentro.getByRole("button", { name: "Golpe fora das marcas" }));
    await usuario.click(dentro.getByRole("radio", { name: lutador }));
    await usuario.click(dentro.getByRole("radio", { name: /^Foi Ippon/ }));
    await usuario.click(dentro.getByRole("radio", { name: "Kote" }));
  };
  await marcar("2000", "Aka");
  expect(dentro.getByRole("button", guardar)).toBeDisabled();
  // O adversário cabe no mesmo quadro.
  await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
  await usuario.click(dentro.getByRole("button", guardar));
  await marcar("2100", "Aka");
  await usuario.click(dentro.getByRole("button", guardar));
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe" }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  await dentro.findByText("Não há mais lances para revisar nestes vídeos.");
  expect(corpos(chamadas, "/lances")).toMatchObject([
    {
      golpes: [
        { ms: 2000, lutador: 2 },
        { ms: 2100, lutador: 1 },
      ],
    },
  ]);
});

it("mudar de ideia troca se valeu ponto ou tira da marca o golpe ainda não salvo", async () => {
  const { chamadas, usuario, passo, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [3000])])),
    [RESPONDER]: ok(lance("a", [3000], { respondido: true }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Foi Ippon" }));
  await usuario.click(dentro.getByRole("radio", { name: "Aka" }));
  await usuario.click(dentro.getByRole("radio", { name: "Men" }));
  await usuario.click(dentro.getByRole("button", { name: "Guardar o golpe" }));
  // Ippon ou não, sem repetir quem golpeou e a técnica (RG3).
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Não foi Ippon" }));
  expect(dentro.getByText(/Aka, Men, não foi Ippon/)).toBeInTheDocument();
  expect(marca(passo, 1).getByRole("button", { pressed: true })).toHaveTextContent("Não foi Ippon");
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Foi Ippon" }));
  expect(dentro.getByText(/Aka, Men, foi Ippon/)).toBeInTheDocument();
  await usuario.click(marca(passo, 1).getByRole("button", { name: "Não tem golpe" }));
  expect(dentro.queryByText(/Aka, Men, foi Ippon/)).toBeNull();
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  await dentro.findByText("Não há mais lances para revisar nestes vídeos.");
  expect(corpos(chamadas, "/lances")).toEqual([
    { extracao_id: "e1", sugestoes: ditas("a", { 3000: "nao-golpe" }), golpes: [] },
  ]);
});

it("o lance da primeira versão volta preenchido, para conferir", async () => {
  const antigo = lance("a", [2000, 3000, 4000, 5000], {
    conferir: true,
    // O segundo golpe foi levado para longe da marca 4; o terceiro é ao lado de uma que não foi golpe.
    golpes: [golpe(2200), golpe(3100), golpe(5800, { lutador: 2, lado: "shiro" })],
  });
  antigo.sugestoes.forEach((s, i) => {
    s.resposta = ["golpe", "nao-golpe", null, "descartar"][i] ?? null;
  });
  const { chamadas, usuario, passo, dentro } = await abrir({
    [FILA]: ok(fila([antigo])),
    [RESPONDER]: ok(lance("a", [2000], { respondido: true }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  expect(dentro.getByText(/Você respondeu este lance na versão anterior/)).toBeInTheDocument();
  const apertado = (n: number) => marca(passo, n).queryByRole("button", { pressed: true })?.textContent;
  expect([1, 2, 3, 4].map(apertado)).toEqual(["Foi Ippon", "Não tem golpe", undefined, "Foi Ippon"]);
  // O golpe salvo só muda por ele mesmo.
  expect(marca(passo, 1).getByRole("button", { name: "Não tem golpe" })).toBeDisabled();
  expect(dentro.getByText("Fora das marcas")).toBeInTheDocument();
  expect(dentro.getAllByText("(já salvo)")).toHaveLength(3);
  await usuario.click(marca(passo, 2).getByRole("button", { name: /^Ir para a marca 2/ }));
  expect(elemento().currentTime).toBeCloseTo(3.001);
  await usuario.click(marca(passo, 3).getByRole("button", { name: "Não tem golpe" }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  await dentro.findByText("Não há mais lances para revisar nestes vídeos.");
  expect(corpos(chamadas, "/lances")).toEqual([
    {
      extracao_id: "e1",
      sugestoes: ditas("a", { 2000: "golpe", 3000: "nao-golpe", 4000: "nao-golpe", 5000: "golpe" }),
      golpes: [],
    },
  ]);
});

it("rever um lance corrige e apaga o golpe, e a fila segue de onde estava", async () => {
  const feito = lance("x", [2000], { respondido: true, golpes: [golpe(2000)] });
  const marcas = (golpes: unknown[]) => ({ extracao_id: "e1", golpes, assistido: false, resumo: null });
  const { chamadas, usuario, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [5000]), lance("b", [7000])], { respondidos: 1, ultimos: [feito] })),
    [RESPONDER]: [ok(lance("a", [5000], { respondido: true }), 201), ok(lance("x", [2000], { respondido: true }), 201)],
    // Um golpe de outra parte do vídeo não entra neste lance.
    [`${MARCAS}/m2000/corrigir`]: ok(marcas([golpe(2100, { lutador: 2, lado: "shiro" }), golpe(6000)]), 201),
    [`${MARCAS}/m2100/apagar`]: ok(marcas([golpe(6000)]), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Continuar a revisão" }));
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe no lance" }));
  await usuario.click(await dentro.findByRole("button", { name: "Voltar ao anterior" }));
  expect(dentro.getByText("Revendo o lance de 0:05")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Deixar como estava" }));
  expect(dentro.getByText("Lance 2 de 2")).toBeInTheDocument();

  await usuario.click(dentro.getByText("Últimos lances: 2"));
  expect(dentro.getByText("Em 0:02: Aka, Men, foi Ippon")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Rever o lance de 0:02" }));
  await usuario.click(dentro.getByRole("button", { name: "Corrigir o golpe de 0:02,00" }));
  expect(dentro.getByRole("radio", { name: "Aka" })).toBeChecked();
  expect(dentro.queryByText(/^Já marcado neste instante/)).toBeNull();
  await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
  await usuario.click(dentro.getByRole("button", { name: "Salvar a correção" }));
  expect(await dentro.findByRole("button", { name: "Corrigir o golpe de 0:02,10" })).toBeInTheDocument();
  expect(corpos(chamadas, "/corrigir")).toEqual([{ ms: 2000, resposta: "ippon", lutador: 2, tecnica: "MEN" }]);
  await usuario.click(dentro.getByRole("button", { name: "Corrigir o golpe de 0:02,10" }));
  await usuario.click(dentro.getByRole("button", { name: "Apagar a marca" }));
  expect(await dentro.findByText("Falta responder a marca: 1.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe no lance" }));
  expect(await dentro.findByText("Lance 2 de 2")).toBeInTheDocument();
  expect(dentro.getByText("Lances que faltam: 1. Respondidos: 2.")).toBeInTheDocument();
});

it("a decisão vem logo depois do vídeo, a confirmação vem por último, e as marcações seguem a proporção do vídeo", async () => {
  const { usuario, dentro } = await abrir({ [FILA]: ok(fila([lance("a", [2000])])) });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  const moldura = () => elemento().parentElement?.style.getPropertyValue("--proporcao");
  // Sem as medidas do arquivo, vale a proporção mais comum.
  fireEvent.loadedMetadata(elemento());
  expect(Number(moldura())).toBeCloseTo(16 / 9);
  Object.defineProperties(elemento(), { videoWidth: { value: 540 }, videoHeight: { value: 960 } });
  fireEvent.loadedMetadata(elemento());
  expect(Number(moldura())).toBeCloseTo(540 / 960);

  const depoisDe = (antes: Element, depois: Element) =>
    (antes.compareDocumentPosition(depois) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
  const decisao = dentro.getByRole("button", { name: "Não tem golpe no lance" });
  expect(depoisDe(elemento(), decisao)).toBe(true);
  expect(depoisDe(decisao, dentro.getByRole("status"))).toBe(true);
});

it("a rodada acaba e a seguinte é pedida; abaixo do 2º Dan, avisa", async () => {
  const { usuario, dentro } = await abrir({
    [FILA]: [
      ok(fila([lance("a", [2000])], { faltam: 2, peso: null })),
      ok(fila([lance("b", [5000], { extracao_id: "outra" })], { faltam: 1, respondidos: 1, peso: null })),
    ],
    [RESPONDER]: ok(lance("a", [2000], { respondido: true }), 201),
  });
  expect(await dentro.findByText(/só treina a resposta de quem tem 2º Dan ou mais/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Começar a revisão" }));
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe no lance" }));
  expect(await dentro.findByText("Rodada terminada.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Revisar mais lances" }));
  expect(await dentro.findByText("O vídeo deste lance não está na pasta aberta.")).toBeInTheDocument();
});

it("se o lance não vale mais, explica e lê a fila de novo", async () => {
  const { usuario, dentro } = await abrir({
    [FILA]: [ok(fila([lance("a", [2000])])), ok(fila([lance("b", [5000])]))],
    [RESPONDER]: problema(409, "sugestao-substituida"),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe no lance" }));
  expect(await dentro.findByText(/Este golpe não vale mais/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Ler a fila de novo" }));
  expect(await screen.findByLabelText("Lance em 0:05,0")).toBeInTheDocument();
});

it("o trecho se repete, para, anda quadro a quadro e fica mais lento", async () => {
  const passar = quadrosFalsos();
  const { usuario, dentro } = await abrir({ [FILA]: ok(fila([lance("a", [4000, 4400, 5000])])) });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  expect(elemento().currentTime).toBeCloseTo(2.001);
  // De sugestão em sugestão; as muito juntas contam como uma.
  const proxima = dentro.getByRole("button", { name: "Próxima marca" });
  await usuario.click(proxima);
  expect(elemento().currentTime).toBeCloseTo(4.001);
  await usuario.click(proxima);
  expect(elemento().currentTime).toBeCloseTo(5.001);
  await usuario.click(proxima);
  expect(elemento().currentTime).toBeCloseTo(4.001);
  await usuario.click(proxima);
  // Quem toca do último golpe em diante não espera outra pausa, e o trecho recomeça 2 s depois dele.
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  elemento().currentTime = 7.01;
  await waitFor(() => {
    passar();
    expect(elemento().currentTime).toBeCloseTo(2.001);
  });
  await usuario.click(dentro.getByRole("button", { name: "1/4" }));
  expect(elemento().playbackRate).toBe(0.25);
  await usuario.click(dentro.getByRole("button", { name: "Parar" }));
  await usuario.click(dentro.getByRole("button", { name: "Quadro seguinte" }));
  const depois = elemento().currentTime;
  await usuario.click(dentro.getByRole("button", { name: "Quadro anterior" }));
  expect(depois - elemento().currentTime).toBeCloseTo(0.1);
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  fireEvent.error(elemento());
  expect(await dentro.findByText("O navegador não conseguiu abrir este arquivo.")).toBeInTheDocument();
  // Sem ver o lance, não dá para dizer que teve golpe.
  expect(dentro.getByRole("button", { name: "Golpe fora das marcas" })).toBeDisabled();
});

it("em cada golpe sugerido, para por um instante", async () => {
  const passar = quadrosFalsos();
  const { usuario, dentro } = await abrir({ [FILA]: ok(fila([lance("a", [4000, 5000])])) });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  passar();
  expect(dentro.queryByTestId("impacto")).toBeNull();
  for (const ms of [4000, 5000]) {
    parar.mockClear();
    tocar.mockClear();
    elemento().currentTime = (ms + 30) / 1000;
    passar();
    // No quadro exato, parado, e sem sair dele enquanto a pausa dura.
    expect(parar).toHaveBeenCalledTimes(1);
    expect(elemento().currentTime).toBeCloseTo((ms + 1) / 1000);
    expect(dentro.getByTestId("impacto")).toHaveTextContent(ms === 4000 ? "Marca 1" : "Marca 2");
    passar();
    expect(tocar).not.toHaveBeenCalled();
    await waitFor(
      () => {
        expect(tocar).toHaveBeenCalledTimes(1);
      },
      { timeout: 2000 },
    );
    passar();
    expect(parar).toHaveBeenCalledTimes(1);
  }
});
