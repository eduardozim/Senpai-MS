/** Fila de Curadoria (F09 entrega 3, 3b-1, #322), com a API e o vídeo falsos. */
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
const RESPONDER = `POST ${LAB}/curadoria/respostas`;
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
const golpe = (n: number, extra: Record<string, unknown> = {}) => ({
  sugestao_id: `g${String(n)}`,
  extracao_id: "e1",
  lutador: 1,
  lado: "aka",
  inicio_ms: n * 1000 - 300,
  impacto_ms: n * 1000,
  fim_ms: n * 1000 + 500,
  tecnica: "KOTE",
  ...extra,
});
const resposta = (n: number, extra: Record<string, unknown> = {}) => ({
  id: `r${String(n)}`,
  golpe: golpe(n),
  resposta: "ippon",
  lutador: 1,
  lado: "aka",
  tecnica: "MEN",
  treina: true,
  criada_em: "2026-12-31T12:00:00Z",
  motivos: [],
  ...extra,
});
const fila = (golpes: unknown[], extra: Record<string, unknown> = {}) => ({
  golpes,
  faltam: golpes.length,
  respondidos: 0,
  ultimas: [],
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
    alvos: [{ sugestao_id: "g4", x: 0.45, y: 0.25, raio: 0.03 }],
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
const elemento = () => screen.getByLabelText<HTMLVideoElement>(/^Golpe sugerido em/);
const salvar = "Salvar e ir para o próximo";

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

it("responde um por um; o que foi detectado aparece no vídeo, e os motivos da dúvida, só depois de salvar", async () => {
  const { chamadas, usuario, passo, dentro } = await abrir({
    [FILA]: ok(fila([golpe(2), golpe(5, { lutador: 2, lado: "shiro" })])),
    [RESPONDER]: [
      ok(resposta(2, { motivos: ["golpes-simultaneos"] }), 201),
      ok(
        resposta(5, {
          resposta: "nao-golpe",
          lutador: null,
          lado: null,
          tecnica: null,
          golpe: golpe(5, { tecnica: null }),
        }),
        201,
      ),
    ],
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  expect(passo).toHaveAttribute("aria-current", "step");
  expect(chamadas.find((c) => c.caminho.endsWith("/fila"))?.corpo).toEqual({ extracoes: ["e1"] });
  expect(dentro.getByText("Golpe 1 de 2")).toBeInTheDocument();
  // O trecho começa 2 s antes do impacto, tocando, só com a caixa do Aka.
  fireEvent.loadedMetadata(elemento());
  expect(elemento().currentTime).toBeCloseTo(0.001);
  expect(tocar).toHaveBeenCalled();
  expect(await within(passo).findAllByText("Aka")).toHaveLength(1);
  expect(passo).toHaveTextContent("O sistema detectou: Kote de Aka, em 0:02");
  expect(passo).not.toHaveTextContent("quase juntos");
  expect(dentro.queryByRole("group", { name: "Qual técnica?" })).toBeNull();
  expect(dentro.getByRole("button", { name: salvar })).toBeDisabled();
  expect(dentro.queryByRole("button", { name: "Voltar ao anterior" })).toBeNull();

  await usuario.click(dentro.getByRole("radio", { name: /^Ippon/ }));
  // Quem golpeou já vem marcado; a técnica, não.
  expect(dentro.getByRole("radio", { name: "Aka" })).toBeChecked();
  expect(
    within(dentro.getByRole("group", { name: "Qual técnica?" })).queryByRole("radio", { checked: true }),
  ).toBeNull();
  expect(dentro.getByRole("button", { name: salvar })).toBeDisabled();
  await usuario.click(dentro.getByRole("radio", { name: "Men" }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));

  expect(await dentro.findByText("Golpe 2 de 2")).toBeInTheDocument();
  // O próximo golpe aparece sem a pessoa subir a página.
  expect(rolar).toHaveBeenCalledTimes(1);
  expect(dentro.getByRole("status")).toHaveTextContent(
    "Salvo: Ippon, Aka, Men. O sistema tinha sugerido Kote. Os dois golpearam quase juntos.",
  );
  expect(dentro.getByText("Faltam 1. Respondidos: 1.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("radio", { name: /^Não tem golpe/ }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  expect(await dentro.findByText("Todos os golpes destes vídeos têm resposta.")).toBeInTheDocument();
  expect(chamadas.filter((c) => c.caminho.endsWith("/respostas")).map((c) => c.corpo)).toEqual([
    { sugestao_id: "g2", resposta: "ippon", lutador: 1, tecnica: "MEN" },
    { sugestao_id: "g5", resposta: "nao-golpe", lutador: null, tecnica: null },
  ]);
  await usuario.click(dentro.getByRole("button", { name: "Parar por agora" }));
  expect(dentro.getByRole("button", { name: "Continuar a revisão" })).toBeInTheDocument();
});

it("a decisão vem logo depois do vídeo, a confirmação vem por último, e as marcações seguem a proporção do vídeo", async () => {
  const { usuario, dentro } = await abrir({
    [FILA]: ok(fila([golpe(2), golpe(5)])),
    [RESPONDER]: ok(resposta(2), 201),
  });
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
  const decisao = dentro.getByRole("group", { name: "O que foi?" });
  expect(depoisDe(elemento(), decisao)).toBe(true);
  expect(depoisDe(decisao, dentro.getByRole("button", { name: salvar }))).toBe(true);
  expect(depoisDe(dentro.getByRole("button", { name: salvar }), dentro.getByRole("status"))).toBe(true);
});

it("voltar ao anterior corrige a resposta, e a fila segue de onde estava", async () => {
  const { chamadas, usuario, dentro } = await abrir({
    [FILA]: ok(fila([golpe(2), golpe(5)])),
    [RESPONDER]: ok(resposta(2, { resposta: "invalido", tecnica: null }), 201),
    [`${RESPONDER}/r2/corrigir`]: ok({ ...resposta(2, { lutador: 2, lado: "shiro" }), id: "r3" }, 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Golpe inválido/ }));
  await usuario.click(dentro.getByRole("radio", { name: "Não deu para ver" }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  await usuario.click(await dentro.findByRole("button", { name: "Voltar ao anterior" }));
  expect(dentro.getByText("Corrigindo o golpe de 0:02")).toBeInTheDocument();
  expect(dentro.getByRole("radio", { name: /^Golpe inválido/ })).toBeChecked();
  expect(dentro.getByRole("radio", { name: "Não deu para ver" })).toBeChecked();
  await usuario.click(dentro.getByRole("button", { name: "Deixar como estava" }));
  expect(dentro.getByText("Golpe 2 de 2")).toBeInTheDocument();

  await usuario.click(dentro.getByText("Últimas respostas: 1"));
  expect(dentro.getByText("Em 0:02: Golpe inválido, Aka, técnica não vista")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Corrigir a resposta de 0:02" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Ippon/ }));
  await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
  await usuario.click(dentro.getByRole("radio", { name: "Men" }));
  await usuario.click(dentro.getByRole("button", { name: "Salvar a correção" }));
  expect(await dentro.findByText("Em 0:02: Ippon, Shiro, Men")).toBeInTheDocument();
  expect(dentro.getByText("Últimas respostas: 1")).toBeInTheDocument();
  expect(dentro.getByText("Golpe 2 de 2")).toBeInTheDocument();
  expect(chamadas.at(-1)?.corpo).toEqual({ resposta: "ippon", lutador: 2, tecnica: "MEN" });
});

it("a rodada acaba e a seguinte é pedida; abaixo do 2º Dan, avisa", async () => {
  const { usuario, dentro } = await abrir({
    [FILA]: [
      ok(fila([golpe(2, { lado: null, tecnica: null })], { faltam: 2, peso: null })),
      ok(fila([golpe(5)], { faltam: 1, respondidos: 1, peso: null })),
    ],
    [RESPONDER]: ok(resposta(2, { resposta: "descartar", lutador: null, lado: null, tecnica: null }), 201),
  });
  expect(await dentro.findByText(/só treina a resposta de quem tem 2º Dan ou mais/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Começar a revisão" }));
  // Sem a fita vista, os lutadores são números; sem a técnica, é só "Golpe".
  expect(dentro.getByText("O sistema detectou: Golpe do lutador 1, em 0:02")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("radio", { name: /^Ippon/ }));
  expect(dentro.getByRole("radio", { name: "Lutador 1" })).toBeChecked();
  await usuario.click(dentro.getByRole("radio", { name: /^Descartar/ }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  expect(await dentro.findByText("Rodada terminada.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Revisar mais golpes" }));
  expect(await dentro.findByText("Golpe 1 de 1")).toBeInTheDocument();
});

it("se o golpe não vale mais, explica e lê a fila de novo", async () => {
  const { usuario, dentro } = await abrir({
    [FILA]: [ok(fila([golpe(2)])), ok(fila([golpe(5, { extracao_id: "outra" })]))],
    [RESPONDER]: problema(409, "sugestao-substituida"),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Não tem golpe/ }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  expect(await dentro.findByText(/Este golpe não vale mais/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Ler a fila de novo" }));
  expect(await dentro.findByText("O vídeo deste golpe não está na pasta aberta.")).toBeInTheDocument();
});

it("o trecho se repete, para, anda quadro a quadro e fica mais lento", async () => {
  const passar = quadrosFalsos();
  const { usuario, dentro } = await abrir({ [FILA]: ok(fila([golpe(4)])) });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  expect(elemento().currentTime).toBeCloseTo(2.001);
  // Quem toca do impacto em diante não espera a pausa.
  await usuario.click(dentro.getByRole("button", { name: "Ir para o impacto" }));
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  elemento().currentTime = 6.01;
  await waitFor(() => {
    passar();
    expect(elemento().currentTime).toBeCloseTo(2.001);
  });
  await usuario.click(dentro.getByRole("button", { name: "1/4" }));
  expect(elemento().playbackRate).toBe(0.25);
  expect(dentro.getByRole("button", { name: "1/4" })).toHaveAttribute("aria-pressed", "true");
  await usuario.click(dentro.getByRole("button", { name: "Parar" }));
  await usuario.click(dentro.getByRole("button", { name: "Quadro seguinte" }));
  const depois = elemento().currentTime;
  await usuario.click(dentro.getByRole("button", { name: "Quadro anterior" }));
  expect(depois - elemento().currentTime).toBeCloseTo(0.1);
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  expect(dentro.getByRole("button", { name: "Parar" })).toBeInTheDocument();
  fireEvent.error(elemento());
  expect(await dentro.findByText("O navegador não conseguiu abrir este arquivo.")).toBeInTheDocument();
});

it("no impacto, para por um instante com o nome e o local; a linha do tempo leva até ele", async () => {
  const passar = quadrosFalsos();
  const { usuario, dentro } = await abrir({ [FILA]: ok(fila([golpe(4)])) });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  passar();
  expect(dentro.getByText("Impacto em 2,0 s")).toBeInTheDocument();
  expect(dentro.queryByTestId("impacto")).toBeNull();
  parar.mockClear();
  tocar.mockClear();
  elemento().currentTime = 4.03;
  passar();
  // No quadro exato, parado, e sem sair dele enquanto a pausa dura.
  expect(parar).toHaveBeenCalledTimes(1);
  expect(elemento().currentTime).toBeCloseTo(4.001);
  expect(dentro.getByTestId("impacto")).toHaveTextContent("Kote");
  expect(await dentro.findByTestId("alvo")).toHaveStyle({ left: "45%", top: "25%", height: "6%" });
  passar();
  expect(tocar).not.toHaveBeenCalled();
  await waitFor(
    () => {
      expect(tocar).toHaveBeenCalledTimes(1);
    },
    { timeout: 2000 },
  );
  elemento().currentTime = 5;
  passar();
  expect(parar).toHaveBeenCalledTimes(1);
  expect(dentro.getByText("1,0 s depois do impacto")).toBeInTheDocument();
  expect(dentro.queryByTestId("alvo")).toBeNull();

  const linha = dentro.getByRole("slider", { name: "Linha do tempo do golpe" });
  fireEvent.change(linha, { target: { value: "3000" } });
  expect(dentro.getByRole("button", { name: "Tocar" })).toBeInTheDocument();
  expect(linha).toHaveAttribute("aria-valuetext", "Impacto em 1,0 s");
  await usuario.click(dentro.getByRole("button", { name: "Ir para o impacto" }));
  expect(elemento().currentTime).toBeCloseTo(4.001);
  expect(linha).toHaveAttribute("aria-valuetext", "Impacto");
  // Quem toca a partir do impacto não espera outra pausa.
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  parar.mockClear();
  passar();
  expect(parar).not.toHaveBeenCalled();
});
