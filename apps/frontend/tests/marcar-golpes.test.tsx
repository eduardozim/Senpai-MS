/** Marcar os golpes vendo a luta inteira (F09 entrega 3, 3b-4, #332), com a API e o vídeo falsos. */
import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi, type MockInstance } from "vitest";

import { Sha256 } from "../src/importacao/sha256";
import { BUSCA_VAZIA, montarSistema, PERFIL, problema } from "./apoio";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

vi.mock("../src/fitas/leitor", () => ({ lerFitas: () => Promise.resolve([]) }));
vi.mock("../src/importacao/worker", () => ({ criarWorkerDoHash: () => new WorkerDoHashFalso() }));

const LAB = "/api/v1/admin/laboratorio";
const LER = `POST ${LAB}/curadoria/marcas`;
const MARCAR = `POST ${LAB}/extracoes/e1/marcas`;
const ASSISTIDO = `POST ${LAB}/extracoes/e1/assistido`;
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
const marca = (n: number, extra: Record<string, unknown> = {}) => ({
  id: `m${String(n)}`,
  ms: n * 1000,
  resposta: "ippon",
  lutador: 1,
  lado: "aka",
  tecnica: "MEN",
  ...extra,
});
const marcas = (golpes: unknown[], extra: Record<string, unknown> = {}) => ({
  extracao_id: "e1",
  golpes,
  assistido: false,
  resumo: null,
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
  [LER]: ok([marcas([])]),
  [`POST ${LAB}/curadoria/fila`]: ok({ lances: [], faltam: 0, respondidos: 0, guardados: 0, ultimos: [], peso: 2 }),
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
  // É opcional, e fica recolhido (LX1).
  await usuario.click(await within(passo).findByText("Assistir a uma luta inteira (opcional)"));
  return { ...sistema, usuario, passo, dentro: within(passo) };
}
const elemento = () => screen.getByLabelText<HTMLVideoElement>("Luta inteira");
const AQUI = "Golpe aqui (tecla G)";
const ASSISTI = "Assisti até o fim";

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
beforeEach(() => {
  hashFalso.reiniciar();
  localStorage.clear();
  URL.createObjectURL = vi.fn(() => "blob:teste");
  URL.revokeObjectURL = vi.fn();
  parar = vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
  tocar = vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
});
afterEach(() => {
  vi.restoreAllMocks();
});

it("marca um golpe no quadro da tela, e a luta continua depois de salvar", async () => {
  const passar = quadrosFalsos();
  const { chamadas, usuario, dentro } = await abrir({ [MARCAR]: ok(marcas([marca(3)]), 201) });
  expect(await dentro.findByText("Falta ver até o fim. Golpes marcados: 0")).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Assistir e marcar Lutas/1.mp4" }));
  fireEvent.loadedMetadata(elemento());
  // Começa parado, com os dois lutadores.
  expect(tocar).not.toHaveBeenCalled();
  expect(await dentro.findByText("Aka")).toBeInTheDocument();
  expect(dentro.getByText("Shiro")).toBeInTheDocument();

  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  elemento().currentTime = 3.14;
  passar();
  parar.mockClear();
  await usuario.click(dentro.getByRole("button", { name: AQUI }));
  expect(parar).toHaveBeenCalled();
  expect(dentro.getByText("Golpe em 0:03,10")).toBeInTheDocument();
  expect(elemento().currentTime).toBeCloseTo(3.101);
  await usuario.click(dentro.getByRole("button", { name: "Quadro anterior" }));
  expect(dentro.getByText("Golpe em 0:03,00")).toBeInTheDocument();

  expect(dentro.queryByText(/^Já marcado neste instante/)).toBeNull();
  // Nada vem marcado, e só salva com as três respostas.
  expect(dentro.queryByRole("radio", { checked: true })).toBeNull();
  const salvar = dentro.getByRole("button", { name: "Salvar e continuar" });
  await usuario.click(dentro.getByRole("radio", { name: "Aka" }));
  await usuario.click(dentro.getByRole("radio", { name: /^Foi Ippon/ }));
  expect(salvar).toBeDisabled();
  await usuario.click(dentro.getByRole("radio", { name: "Men" }));
  tocar.mockClear();
  await usuario.click(salvar);
  expect(await dentro.findByText(/Aka, Men, foi Ippon/)).toHaveTextContent("0:03,00");
  expect(tocar).toHaveBeenCalled();
  expect(dentro.getAllByTestId("marca")).toHaveLength(1);
  expect(chamadas.find((c) => c.caminho.endsWith("/e1/marcas"))?.corpo).toEqual({
    ms: 3000,
    resposta: "ippon",
    lutador: 1,
    tecnica: "MEN",
  });
});

it("a tecla G marca, menos com o foco fora desta parte ou com outra tecla junto", async () => {
  const { usuario, dentro } = await abrir({});
  await usuario.click(await dentro.findByRole("button", { name: /^Assistir e marcar/ }));
  const fora = screen.getByRole("button", { name: "Abrir os lutadores de Lutas/1.mp4" });
  fora.focus();
  expect(fora).toHaveFocus();
  fireEvent.keyDown(window, { key: "g" });
  fora.blur();
  fireEvent.keyDown(window, { key: "g", ctrlKey: true });
  expect(dentro.queryByText(/^Golpe em/)).toBeNull();
  fireEvent.keyDown(window, { key: "G" });
  expect(dentro.getByText(/^Golpe em/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe" }));
  expect(dentro.getByRole("button", { name: AQUI })).toBeEnabled();
  // Logo depois de abrir, o foco ainda está no botão da lista.
  dentro.getByRole("button", { name: "Fechar Lutas/1.mp4" }).focus();
  fireEvent.keyDown(window, { key: "g" });
  expect(dentro.getByText(/^Golpe em/)).toBeInTheDocument();
});

it("os golpes já marcados podem ser corrigidos e apagados", async () => {
  const { chamadas, usuario, dentro } = await abrir({
    [LER]: ok([marcas([marca(2), marca(5, { lado: null, lutador: 2, tecnica: null, resposta: "invalido" })])]),
    [`${LER}/m2/corrigir`]: [
      problema(409, "golpe-ja-marcado"),
      ok(marcas([{ ...marca(2), id: "m9", lutador: 2, lado: "shiro", tecnica: null }, marca(5)]), 201),
    ],
    [`${LER}/m5/apagar`]: ok(marcas([marca(2)]), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: /^Assistir e marcar/ }));
  fireEvent.loadedMetadata(elemento());
  expect(dentro.getByRole("heading", { name: "Golpes marcados: 2" })).toBeInTheDocument();
  expect(dentro.getByText(/Lutador 2, técnica não vista, não foi Ippon/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Corrigir o golpe de 0:02,00" }));
  expect(elemento().currentTime).toBeCloseTo(2.001);
  expect(dentro.getByRole("radio", { name: "Aka" })).toBeChecked();
  expect(dentro.getByRole("radio", { name: "Men" })).toBeChecked();
  await usuario.click(dentro.getByRole("button", { name: "Deixar como estava" }));
  await usuario.click(dentro.getByRole("button", { name: "Corrigir o golpe de 0:02,00" }));
  await usuario.click(dentro.getByRole("radio", { name: "Shiro" }));
  await usuario.click(dentro.getByRole("radio", { name: "Não deu para ver" }));
  await usuario.click(dentro.getByRole("button", { name: "Salvar a correção" }));
  expect(await dentro.findByText(/Já há um golpe deste lutador marcado/)).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Salvar a correção" }));
  expect(await dentro.findByText(/Shiro, técnica não vista, foi Ippon/)).toBeInTheDocument();
  expect(chamadas.find((c) => c.caminho.endsWith("/corrigir"))?.corpo).toEqual({
    ms: 2000,
    resposta: "ippon",
    lutador: 2,
    tecnica: null,
  });
  // A correção não põe o vídeo para tocar.
  expect(tocar).not.toHaveBeenCalled();
  await usuario.click(dentro.getByRole("button", { name: "Corrigir o golpe de 0:05,00" }));
  await usuario.click(dentro.getByRole("button", { name: "Apagar a marca" }));
  expect(await dentro.findByRole("heading", { name: "Golpes marcados: 1" })).toBeInTheDocument();
});

it("perto de outro do mesmo lutador, pode mudar o instante do que já está marcado", async () => {
  const { chamadas, usuario, dentro } = await abrir({
    [LER]: ok([marcas([marca(2)])]),
    [`${LER}/m2/corrigir`]: ok(marcas([marca(2, { ms: 2200 })]), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: /^Assistir e marcar/ }));
  fireEvent.loadedMetadata(elemento());
  await dentro.findByText("Aka");
  fireEvent.change(dentro.getByRole("slider", { name: "Linha do tempo da luta" }), { target: { value: "2200" } });
  await usuario.click(dentro.getByRole("button", { name: AQUI }));
  await usuario.click(dentro.getByRole("radio", { name: "Aka" }));
  await usuario.click(dentro.getByRole("button", { name: "É o mesmo: mudar o instante" }));
  expect(await dentro.findByText("0:02,20")).toBeInTheDocument();
  expect(chamadas.find((c) => c.caminho.endsWith("/corrigir"))?.corpo).toEqual({
    ms: 2200,
    resposta: "ippon",
    lutador: 1,
    tecnica: "MEN",
  });
});

it("só confirma depois de ver tudo tocando; pular não conta, e dá para continuar depois", async () => {
  const passar = quadrosFalsos();
  const { usuario, dentro } = await abrir({
    [ASSISTIDO]: ok(marcas([marca(3)], { assistido: true, resumo: { vistos: 1, perdidos: 0, falsos: 4 } }), 201),
  });
  await usuario.click(await dentro.findByRole("button", { name: /^Assistir e marcar/ }));
  fireEvent.loadedMetadata(elemento());
  const linha = dentro.getByRole("slider", { name: "Linha do tempo da luta" });
  fireEvent.change(linha, { target: { value: "8500" } });
  expect(dentro.getByText("Visto: 0%")).toBeInTheDocument();
  fireEvent.change(linha, { target: { value: "0" } });
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  const ver = (segundos: number[]) => {
    for (const s of segundos) {
      elemento().currentTime = s + 0.5;
      passar();
    }
  };
  ver([0, 1, 2, 3]);
  expect(dentro.getByText("Visto: 44%")).toBeInTheDocument();
  expect(dentro.getByRole("button", { name: ASSISTI })).toBeDisabled();

  // Fecha e abre de novo: volta de onde parou.
  await usuario.click(dentro.getByRole("button", { name: "Fechar Lutas/1.mp4" }));
  await usuario.click(dentro.getByRole("button", { name: /^Assistir e marcar/ }));
  fireEvent.loadedMetadata(elemento());
  expect(elemento().currentTime).toBeCloseTo(4.001);
  await usuario.click(dentro.getByRole("button", { name: "Voltar 3 s" }));
  expect(elemento().currentTime).toBeCloseTo(1.001);
  await usuario.click(dentro.getByRole("button", { name: "Ir para a parte que falta" }));
  expect(elemento().currentTime).toBeCloseTo(4.001);
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  ver([4, 5, 6, 7]);
  elemento().currentTime = 9;
  passar();
  expect(dentro.getByText("Você viu o vídeo inteiro.")).toBeInTheDocument();
  // No fim para sozinho; tocar de novo volta ao começo.
  await usuario.click(dentro.getByRole("button", { name: "Tocar" }));
  expect(elemento().currentTime).toBeCloseTo(0.001);

  await usuario.click(dentro.getByRole("button", { name: ASSISTI }));
  expect(await dentro.findByText("Visto até o fim. Golpes marcados: 1")).toBeInTheDocument();
  expect(dentro.getByText("Alarmes falsos do sistema").parentElement).toHaveTextContent("4");
  expect(dentro.queryByRole("button", { name: ASSISTI })).toBeNull();
});

it("sem a fita vista, os lutadores são números; sem abrir o arquivo, não marca", async () => {
  const { usuario, dentro } = await abrir({ [`GET ${LAB}/acompanhamentos`]: ok([acompanhamento({}, "numero")]) });
  await usuario.click(await dentro.findByRole("button", { name: /^Assistir e marcar/ }));
  Object.defineProperties(elemento(), { videoWidth: { value: 540 }, videoHeight: { value: 960 } });
  fireEvent.loadedMetadata(elemento());
  await usuario.click(dentro.getByRole("button", { name: "1/2" }));
  expect(elemento().playbackRate).toBe(0.5);
  await usuario.click(dentro.getByRole("button", { name: AQUI }));
  expect(dentro.getByRole("radio", { name: "Lutador 1" })).toBeInTheDocument();
  await usuario.click(dentro.getByRole("button", { name: "Não tem golpe" }));
  fireEvent.error(elemento());
  expect(await dentro.findByText("O navegador não conseguiu abrir este arquivo.")).toBeInTheDocument();
  expect(dentro.getByRole("button", { name: AQUI })).toBeDisabled();
});
