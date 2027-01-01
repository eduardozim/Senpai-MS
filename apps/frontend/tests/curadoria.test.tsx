/** Revisão dos golpes por lances (F09 entrega 3, #322 e #334), com a API e o vídeo falsos. */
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
  })),
  golpes: [],
  respondido: false,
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

  await usuario.click(dentro.getByRole("button", { name: "Não teve golpe" }));
  expect(await dentro.findByText("Lance 2 de 2")).toBeInTheDocument();
  // O próximo lance aparece sem a pessoa subir a página.
  expect(rolar).toHaveBeenCalledTimes(1);
  expect(dentro.getByRole("status")).toHaveTextContent("Salvo: sem golpe confirmado. Os dois golpearam quase juntos.");
  expect(dentro.getByText("Lances que faltam: 1. Respondidos: 1.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Não dá para saber" }));
  expect(await dentro.findByText("Não há mais lances para revisar nestes vídeos.")).toBeInTheDocument();
  expect(corpos(chamadas, "/lances")).toEqual([
    { extracao_id: "e1", sugestoes: ["a-2000", "a-2600"], golpes: [], resto: "nao-golpe" },
    { extracao_id: "e1", sugestoes: ["b-5000"], golpes: [], resto: "descartar" },
  ]);
  await usuario.click(dentro.getByRole("button", { name: "Parar por agora" }));
  expect(dentro.getByRole("button", { name: "Continuar a revisão" })).toBeInTheDocument();
});

it("teve golpe: diz quem, se valeu e a técnica; e inclui outro no mesmo lance", async () => {
  const passar = quadrosFalsos();
  const { chamadas, usuario, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [3000, 4000])])),
    [RESPONDER]: [
      problema(409, "golpe-ja-marcado"),
      ok(lance("a", [3000, 4000], { respondido: true, golpes: [golpe(3000)] }), 201),
    ],
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  fireEvent.loadedMetadata(elemento());
  await dentro.findByText("Aka");
  // Tocando, vale o golpe sugerido mais perto.
  elemento().currentTime = 2.9;
  passar();
  await usuario.click(dentro.getByRole("button", { name: "Teve golpe" }));
  expect(dentro.getByText("Golpe em 0:03,0")).toBeInTheDocument();
  expect(dentro.queryByRole("radio", { checked: true })).toBeNull();
  await usuario.click(dentro.getByRole("button", { name: "Cancelar" }));
  await usuario.click(dentro.getByRole("button", { name: "Teve golpe" }));
  await usuario.click(dentro.getByRole("radio", { name: "Aka" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Ippon/ }));
  expect(dentro.getByRole("button", { name: salvar })).toBeDisabled();
  expect(dentro.getByRole("button", { name: "Salvar e incluir outro" })).toBeDisabled();
  await usuario.click(dentro.getByRole("radio", { name: "Men" }));
  await usuario.click(dentro.getByRole("button", { name: "Salvar e incluir outro" }));
  expect(dentro.getByText(/Aka, Men, Ippon/)).toHaveTextContent("0:03,0");
  expect(dentro.getByText("Teve outro golpe neste lance?")).toBeInTheDocument();
  expect(dentro.queryByRole("button", { name: "Não dá para saber" })).toBeNull();

  // Parado, vale o quadro que está na tela; e a tela avisa do golpe que já está ali.
  fireEvent.change(dentro.getByRole("slider", { name: "Linha do tempo do lance" }), { target: { value: "3140" } });
  await usuario.click(dentro.getByRole("button", { name: "Teve outro golpe" }));
  expect(dentro.getByText("Golpe em 0:03,1")).toBeInTheDocument();
  expect(dentro.getByText("Já marcado neste instante: Aka, Men, Ippon.")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Golpe inválido/ }));
  await usuario.click(dentro.getByRole("radio", { name: "Não deu para ver" }));
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  // A recusa não perde o que a pessoa já disse.
  expect(await dentro.findByText(/Já há um golpe deste lutador marcado/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: salvar }));
  expect(await dentro.findByText(/Salvo: Aka, Men, Ippon\./)).toBeInTheDocument();
  expect(corpos(chamadas, "/lances").at(-1)).toEqual({
    extracao_id: "e1",
    sugestoes: ["a-3000", "a-4000"],
    golpes: [
      { ms: 3000, resposta: "ippon", lutador: 1, tecnica: "MEN" },
      { ms: 3100, resposta: "invalido", lutador: 2, tecnica: null },
    ],
    resto: "nao-golpe",
  });
});

it("o golpe incluído pode ser tirado antes de salvar", async () => {
  const { chamadas, usuario, dentro } = await abrir({
    [FILA]: ok(fila([lance("a", [3000], {}, false)])),
    [RESPONDER]: ok(lance("a", [3000], { respondido: true }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: "Começar a revisão" }));
  await usuario.click(dentro.getByRole("button", { name: "Teve golpe" }));
  // Sem a fita vista, os lutadores são números.
  await usuario.click(dentro.getByRole("radio", { name: "Lutador 2" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Ippon/ }));
  await usuario.click(dentro.getByRole("radio", { name: "Kote" }));
  await usuario.click(dentro.getByRole("button", { name: "Salvar e incluir outro" }));
  await usuario.click(dentro.getByRole("button", { name: "Tirar o golpe de 0:03,0" }));
  await usuario.click(dentro.getByRole("button", { name: "Não teve golpe" }));
  await dentro.findByText("Não há mais lances para revisar nestes vídeos.");
  expect(corpos(chamadas, "/lances")).toEqual([
    { extracao_id: "e1", sugestoes: ["a-3000"], golpes: [], resto: "nao-golpe" },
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
  await usuario.click(dentro.getByRole("button", { name: "Não teve golpe" }));
  await usuario.click(await dentro.findByRole("button", { name: "Voltar ao anterior" }));
  expect(dentro.getByText("Revendo o lance de 0:05")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Deixar como estava" }));
  expect(dentro.getByText("Lance 2 de 2")).toBeInTheDocument();

  await usuario.click(dentro.getByText("Últimos lances: 2"));
  expect(dentro.getByText("Em 0:02: Aka, Men, Ippon")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Rever o lance de 0:02" }));
  await usuario.click(dentro.getByRole("button", { name: "Corrigir o golpe de 0:02,0" }));
  expect(dentro.getByRole("radio", { name: "Aka" })).toBeChecked();
  expect(dentro.queryByText(/^Já marcado neste instante/)).toBeNull();
  await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
  await usuario.click(dentro.getByRole("button", { name: "Salvar a correção" }));
  expect(await dentro.findByText("Golpes deste lance: 1")).toBeInTheDocument();
  expect(corpos(chamadas, "/corrigir")).toEqual([{ ms: 2000, resposta: "ippon", lutador: 2, tecnica: "MEN" }]);
  await usuario.click(dentro.getByRole("button", { name: "Corrigir o golpe de 0:02,1" }));
  await usuario.click(dentro.getByRole("button", { name: "Apagar a marca" }));
  expect(await dentro.findByText("Teve golpe neste lance?")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Não teve golpe" }));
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
  const decisao = dentro.getByRole("button", { name: "Não teve golpe" });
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
  await usuario.click(dentro.getByRole("button", { name: "Não teve golpe" }));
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
  await usuario.click(dentro.getByRole("button", { name: "Não teve golpe" }));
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
  const proxima = dentro.getByRole("button", { name: "Próxima sugestão" });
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
  expect(dentro.getByRole("button", { name: "Teve golpe" })).toBeDisabled();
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
    expect(dentro.getByTestId("impacto")).toBeInTheDocument();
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
