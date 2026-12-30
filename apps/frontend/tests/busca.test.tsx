/** Busca de vídeos na internet (F09-2c, #299): coletor, busca, canais, chave, ajustes e regulamentos. */
import { act, fireEvent, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useEmUso } from "../src/em-uso";
import { coletorLigado, enderecoDoCanal } from "../src/laboratorio";
import { BUSCA_VAZIA, montarSistema, PERFIL, problema } from "./apoio";

const LAB = "/api/v1/admin/laboratorio";
const C = "40000000-0000-0000-0000-00000000000c";
const B = "50000000-0000-0000-0000-00000000000b";
const F = "10000000-0000-0000-0000-00000000000f";
const ok = (corpo: unknown, status = 200) => ({ status, corpo });

const coletor = (extra: Record<string, unknown> = {}) => ({
  tem_chave: true,
  criada_em: "2026-12-28T12:00:00Z",
  usada_em: new Date().toISOString(),
  ...extra,
});
const canal = (extra: Record<string, unknown> = {}) => ({
  id: C,
  youtube_id: "UCficticio0000000000000A",
  apelido: "@canalteste",
  nome: "Canal Teste",
  situacao: "aguardando",
  fonte_id: null,
  encontrado_em: "2026-12-28T12:00:00Z",
  decidido_em: null,
  pode_baixar: false,
  vale_ate: null,
  exemplos: [
    { youtube_id: "ficticio001", titulo: "Luta um", duracao_s: 90 },
    { youtube_id: "ficticio002", titulo: "Luta dois", duracao_s: null },
  ],
  novos: 2,
  baixados: 0,
  ...extra,
});
const autorizado = (extra: Record<string, unknown> = {}) =>
  canal({ situacao: "autorizado", decidido_em: "2026-12-28T13:00:00Z", pode_baixar: true, fonte_id: F, ...extra });
const busca = (extra: Record<string, unknown> = {}) => ({
  id: B,
  situacao: "pedida",
  aviso: null,
  canais_novos: 0,
  videos_novos: 0,
  baixados: 0,
  pedida_em: "2026-12-28T12:00:00Z",
  iniciada_em: null,
  encerrada_em: null,
  ...extra,
});

async function abrir(rotas: Parameters<typeof montarSistema>[0] = {}) {
  const sistema = await montarSistema(
    {
      "GET /api/v1/me": ok({ ...PERFIL, administrador: true }),
      [`GET ${LAB}/fontes`]: ok([]),
      [`GET ${LAB}/manifesto`]: ok({ versao: "x", gerado_em: "2026-12-28T12:00:00Z", videos: [] }),
      [`GET ${LAB}/videos`]: ok([]),
      ...BUSCA_VAZIA,
      [`GET ${LAB}/coletor`]: ok(coletor()),
      ...rotas,
    },
    { historico: ["/admin/laboratorio?origem=internet"] },
  );
  await screen.findByRole("heading", { name: "Da internet" });
  return sistema;
}
const pedidos = (chamadas: { metodo: string; caminho: string; corpo: unknown }[]) =>
  chamadas.filter((c) => c.metodo !== "GET").map(({ metodo, caminho, corpo }) => [metodo, caminho, corpo]);

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("contas da busca", () => {
  it("o coletor está ligado se falou há no máximo um minuto", () => {
    const usada = "2026-12-28T12:00:00Z";
    const em = (s: number) => coletorLigado(coletor({ usada_em: usada }), Date.parse(usada) + s * 1000);
    expect([em(0), em(60), em(61)]).toEqual([true, true, false]);
    expect(coletorLigado(coletor({ usada_em: null }), Date.now())).toBe(false);
  });

  it("o endereço do canal usa o ID e, sem ele, o apelido", () => {
    expect(enderecoDoCanal({ youtube_id: "UC1", apelido: "@x" })).toBe("https://www.youtube.com/channel/UC1");
    expect(enderecoDoCanal({ youtube_id: null, apelido: "@x" })).toBe("https://www.youtube.com/@x");
    expect(enderecoDoCanal({ youtube_id: null, apelido: "剣道" })).toBe(
      `https://www.youtube.com/@${encodeURIComponent("剣道")}`,
    );
  });

  it("a página deixa de estar em uso depois do prazo e volta com um clique ou uma tecla", () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => useEmUso(1000));
    expect(result.current).toBe(true);
    act(() => void vi.advanceTimersByTime(900));
    fireEvent.keyDown(window);
    act(() => void vi.advanceTimersByTime(900));
    expect(result.current).toBe(true);
    act(() => void vi.advanceTimersByTime(100));
    expect(result.current).toBe(false);
    fireEvent.pointerDown(window);
    expect(result.current).toBe(true);
  });
});

describe("a ordem dos passos", () => {
  const TITULOS = [
    "Passo 1: Ligar o coletor",
    "Passo 2: Buscar vídeos",
    "Passo 3: Decidir sobre os canais",
    "Passo 4: Baixar os vídeos",
  ];
  const semChave = coletor({ tem_chave: false, criada_em: null, usada_em: null });
  it.each([
    ["sem chave", { [`GET ${LAB}/coletor`]: ok(semChave) }, 1],
    ["desligado", { [`GET ${LAB}/coletor`]: ok(coletor({ usada_em: null })) }, 1],
    ["ligado, sem canais", {}, 2],
    ["buscando", { [`GET ${LAB}/buscas`]: ok([busca()]), [`GET ${LAB}/canais`]: ok([canal()]) }, 2],
    ["com canais esperando", { [`GET ${LAB}/canais`]: ok([canal()]) }, 3],
  ])("os passos ficam em sequência, com o próximo em destaque: %s", async (_caso, rotas, atual) => {
    await abrir(rotas);
    await waitFor(() => {
      expect(screen.getByRole("region", { name: TITULOS[atual - 1] })).toHaveAttribute("aria-current", "step");
    });
    const passos = screen.getAllByRole("region", { name: /^Passo/ });
    expect(passos.map((p) => p.querySelector("h3")?.textContent.slice(1))).toEqual(TITULOS);
    expect(passos.filter((p) => p.hasAttribute("aria-current"))).toHaveLength(1);
  });

  it("a chave é criada no passo 1; sem ela, o passo 2 diz o que falta", async () => {
    await abrir({ [`GET ${LAB}/coletor`]: ok(semChave) });
    const primeiro = within(screen.getByRole("region", { name: TITULOS[0] }));
    expect(await primeiro.findByRole("button", { name: "Criar a chave" })).toBeVisible();
    const segundo = within(screen.getByRole("region", { name: TITULOS[1] }));
    expect(segundo.getByText("Primeiro, ligue o coletor no passo 1.")).toBeVisible();
    expect(screen.queryByText("Trocar ou cancelar a chave do coletor")).toBeNull();
  });

  it("a recusa ao criar a chave aparece no passo 1", async () => {
    await abrir({
      [`GET ${LAB}/coletor`]: ok(semChave),
      [`POST ${LAB}/coletor/chave`]: problema(503, "banco-nao-configurado"),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Criar a chave" }));
    const primeiro = within(screen.getByRole("region", { name: TITULOS[0] }));
    expect(await primeiro.findByRole("alert")).toBeVisible();
  });

  it("trocar de caminho não perde a chave que está na tela", async () => {
    let tem = false;
    const { roteador } = await abrir({
      [`GET ${LAB}/coletor`]: () => ok(coletor({ tem_chave: tem, usada_em: null })),
      [`POST ${LAB}/coletor/chave`]: () => {
        tem = true;
        return ok({ chave: "chave-ficticia", criada_em: "2026-12-28T12:00:00Z" }, 201);
      },
    });
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Criar a chave" }));
    expect(await screen.findByText("chave-ficticia")).toBeVisible();
    await usuario.click(screen.getByRole("link", { name: /^Do meu computador/ }));
    expect(screen.getByRole("heading", { name: "Do meu computador" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Da internet" })).toBeNull();
    expect(screen.getByText("chave-ficticia")).not.toBeVisible();
    await act(() => roteador.navigate(-1));
    expect(roteador.state.location.search).toBe("?origem=internet");
    expect(screen.getByText("chave-ficticia")).toBeVisible();
  });
});

describe("coletor e busca", () => {
  it.each([
    [coletor(), "Coletor ligado", true],
    [coletor({ usada_em: "2026-12-28T00:00:00Z" }), "Coletor desligado", true],
    [coletor({ tem_chave: false, criada_em: null, usada_em: null }), "Falta a chave do coletor", false],
  ])("mostra a situação do coletor (%#)", async (corpo, texto, podeBuscar) => {
    await abrir({ [`GET ${LAB}/coletor`]: ok(corpo) });
    expect(await screen.findByText(texto)).toBeVisible();
    const botao = await screen.findByRole("button", { name: "Buscar vídeos" });
    expect(botao.hasAttribute("disabled")).toBe(!podeBuscar);
    expect(screen.getByText(/^Baixar os vídeos dos canais autorizados ainda não está disponível/)).toBeVisible();
  });

  it("pede a busca, mostra o andamento e cancela", async () => {
    let atual: unknown[] = [];
    const { chamadas } = await abrir({
      [`GET ${LAB}/buscas`]: () => ok(atual),
      [`POST ${LAB}/buscas`]: () => {
        atual = [busca({ situacao: "andando", canais_novos: 2, videos_novos: 5 })];
        return ok(atual[0], 201);
      },
      [`POST ${LAB}/buscas/${B}/cancelar`]: () => {
        atual = [busca({ situacao: "cancelada", encerrada_em: "2026-12-28T15:00:00Z" })];
        return ok(atual[0]);
      },
    });
    const usuario = userEvent.setup();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Buscar vídeos" })).toBeEnabled();
    });
    await usuario.click(screen.getByRole("button", { name: "Buscar vídeos" }));
    expect(await screen.findByText("Buscando vídeos")).toBeVisible();
    expect(screen.getByText("Canais novos: 2. Vídeos novos: 5.")).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Cancelar a busca" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancelar a busca" }));
    expect(await screen.findByText(/^Busca cancelada em/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Buscar vídeos" })).toBeEnabled();
    expect(pedidos(chamadas).map(([m, c]) => `${String(m)} ${String(c)}`)).toEqual([
      `POST ${LAB}/buscas`,
      `POST ${LAB}/buscas/${B}/cancelar`,
    ]);
  });

  it("diz por que a busca parou", async () => {
    await abrir({
      [`GET ${LAB}/buscas`]: ok([
        busca({ situacao: "interrompida", aviso: "youtube-recusou", encerrada_em: "2026-12-28T15:00:00Z" }),
      ]),
    });
    expect(await screen.findByText(/^A busca parou antes do fim, em/)).toBeVisible();
    expect(screen.getByText(/^O YouTube limitou o acesso/)).toBeVisible();
  });

  it("mostra a recusa do servidor ao pedir a busca", async () => {
    await abrir({ [`POST ${LAB}/buscas`]: problema(409, "busca-aberta") });
    const botao = await screen.findByRole("button", { name: "Buscar vídeos" });
    await waitFor(() => {
      expect(botao).toBeEnabled();
    });
    await userEvent.click(botao);
    expect(await screen.findByRole("alert")).toBeVisible();
  });

  it("atualiza sozinha durante a busca, mostra os canais no fim e para sem uso", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let fim = false;
    const { chamadas } = await abrir({
      [`GET ${LAB}/buscas`]: () =>
        ok([fim ? busca({ situacao: "concluida", encerrada_em: "2026-12-28T15:00:00Z" }) : busca()]),
      [`GET ${LAB}/canais`]: () => ok(fim ? [canal()] : []),
    });
    expect(await screen.findByText(/^Busca pedida/)).toBeVisible();
    fim = true;
    await act(() => vi.advanceTimersByTimeAsync(5_100));
    expect(await screen.findByText(/^Busca terminada em/)).toBeVisible();
    expect(await screen.findByRole("heading", { name: "Canal Teste" })).toBeVisible();
    await act(() => vi.advanceTimersByTimeAsync(11 * 60_000));
    const antes = chamadas.length;
    await act(() => vi.advanceTimersByTimeAsync(5 * 60_000));
    expect(chamadas.length).toBe(antes);
  });

  it("uma consulta que falha oferece tentar de novo", async () => {
    await abrir({
      [`GET ${LAB}/buscas`]: problema(403, "acesso-negado"),
      [`GET ${LAB}/canais`]: problema(403, "acesso-negado"),
      [`GET ${LAB}/coletor`]: problema(403, "acesso-negado"),
    });
    await waitFor(() => {
      expect(screen.getAllByRole("alert").length).toBeGreaterThanOrEqual(3);
    });
    expect(screen.queryByRole("button", { name: "Buscar vídeos" })).toBeNull();
  });
});

describe("canais", () => {
  it("autoriza só com as quatro confirmações e o lugar do documento", async () => {
    let atual = canal();
    const { chamadas } = await abrir({
      [`GET ${LAB}/canais`]: () => ok([atual]),
      [`POST ${LAB}/canais/${C}/autorizar`]: () => {
        atual = autorizado({ vale_ate: "2099-12-31" });
        return ok(atual);
      },
    });
    const usuario = userEvent.setup();
    const passo = await screen.findByRole("region", { name: "Passo 3: Decidir sobre os canais" });
    expect(await within(passo).findByText("Esperando a sua decisão: 1")).toBeVisible();
    expect(screen.getByRole("link", { name: "Luta um" })).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=ficticio001",
    );
    expect(screen.getByText("(1,5 min)")).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Autorizar" }));
    const formulario = screen.getByRole("form", { name: 'Autorizar o canal "Canal Teste"' });
    expect(within(formulario).getByRole("heading")).toHaveFocus();
    const confirmar = within(formulario).getByRole("button", { name: "Confirmar a autorização" });
    const caixas = within(formulario).getAllByRole("checkbox");
    expect(caixas).toHaveLength(4);
    for (const caixa of caixas) {
      expect(confirmar).toBeDisabled();
      await usuario.click(caixa);
    }
    expect(confirmar).toBeEnabled();
    await usuario.click(caixas[0]);
    expect(confirmar).toBeDisabled();
    await usuario.click(caixas[0]);
    await usuario.type(within(formulario).getByLabelText("Onde está o documento da autorização"), "pasta 1, item 2");
    fireEvent.change(within(formulario).getByLabelText(/^Vale até/), { target: { value: "2099-12-31" } });
    await usuario.click(confirmar);
    expect(await screen.findByText("Canais já decididos: 1")).toBeVisible();
    expect(screen.getByText(/^Autorizado até .*2099/)).toBeInTheDocument();
    expect(pedidos(chamadas)).toEqual([
      [
        "POST",
        `${LAB}/canais/${C}/autorizar`,
        {
          permite_treino: true,
          permite_comercial: true,
          sem_menores: true,
          filmados_autorizaram: true,
          vale_ate: "2099-12-31",
          referencia: "pasta 1, item 2",
        },
      ],
    ]);
  });

  it("sem data, a autorização vai sem prazo; a recusa aparece no formulário, e Voltar o fecha", async () => {
    const { chamadas } = await abrir({
      [`GET ${LAB}/canais`]: ok([canal({ situacao: "rejeitado", decidido_em: "2026-12-28T13:00:00Z" })]),
      [`POST ${LAB}/canais/${C}/autorizar`]: problema(409, "canal-nao-identificado"),
    });
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByText("Canais já decididos: 1"));
    expect(screen.getByText(/^Rejeitado em/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Rejeitar" })).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Autorizar" }));
    const formulario = screen.getByRole("form", { name: 'Autorizar o canal "Canal Teste"' });
    for (const caixa of within(formulario).getAllByRole("checkbox")) {
      await usuario.click(caixa);
    }
    await usuario.type(within(formulario).getByLabelText("Onde está o documento da autorização"), "item 2");
    await usuario.click(within(formulario).getByRole("button", { name: "Confirmar a autorização" }));
    expect(await within(formulario).findByRole("alert")).toHaveTextContent(/ainda não identificou este canal/);
    expect(pedidos(chamadas)[0]?.[2]).toMatchObject({ vale_ate: null });
    await usuario.click(within(formulario).getByRole("button", { name: "Voltar" }));
    expect(screen.queryByRole("form", { name: 'Autorizar o canal "Canal Teste"' })).toBeNull();
  });

  it("rejeitar pede confirmação", async () => {
    let atual = canal();
    const { chamadas } = await abrir({
      [`GET ${LAB}/canais`]: () => ok([atual]),
      [`POST ${LAB}/canais/${C}/rejeitar`]: () => {
        atual = canal({ situacao: "rejeitado", decidido_em: "2026-12-28T13:00:00Z", exemplos: [], novos: 0 });
        return ok(atual);
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Rejeitar" }));
    expect(pedidos(chamadas)).toEqual([]);
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Rejeitar" }));
    expect(await screen.findByText("Canais já decididos: 1")).toBeVisible();
    expect(pedidos(chamadas)).toHaveLength(1);
  });

  it("autorização vencida pede renovação; autorizada sem prazo mostra os vídeos encontrados", async () => {
    await abrir({
      [`GET ${LAB}/canais`]: ok([autorizado({ pode_baixar: false }), autorizado({ id: "c2", nome: "Outro" })]),
    });
    await userEvent.click(await screen.findByText("Canais já decididos: 2"));
    expect(screen.getByText(/^A autorização não vale hoje/)).toBeVisible();
    expect(screen.getByText("Autorizado, sem prazo")).toBeVisible();
    expect(screen.getAllByRole("button", { name: "Renovar a autorização" })).toHaveLength(2);
    expect(screen.getAllByText("Vídeos encontrados: 2")).toHaveLength(2);
  });

  it("inclui um canal pelo link; sem o ID, ele só pode ser rejeitado", async () => {
    const colado = canal({ youtube_id: null, nome: "@canalteste", exemplos: [], novos: 0 });
    let lista: unknown[] = [];
    const { chamadas } = await abrir({
      [`GET ${LAB}/canais`]: () => ok(lista),
      [`POST ${LAB}/canais`]: [
        problema(422, "canal-invalido"),
        () => {
          lista = [colado];
          return ok(colado, 201);
        },
      ],
    });
    const usuario = userEvent.setup();
    const campo = await screen.findByLabelText("Incluir um canal pelo link");
    await usuario.type(campo, "https://www.youtube.com/@canalteste");
    await usuario.click(screen.getByRole("button", { name: "Incluir o canal" }));
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(campo).toHaveValue("https://www.youtube.com/@canalteste");
    await usuario.click(screen.getByRole("button", { name: "Incluir o canal" }));
    expect(await screen.findByText(/incluído. Ele espera a sua decisão/)).toBeVisible();
    expect(campo).toHaveValue("");
    expect(await screen.findByText(/^Canal ainda não identificado/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Autorizar" })).toBeNull();
    expect(screen.getByRole("button", { name: "Rejeitar" })).toBeVisible();
    expect(pedidos(chamadas)[1]?.[2]).toEqual({ endereco: "https://www.youtube.com/@canalteste" });
  });

  it("mostra dez por vez, do mais antigo para o mais novo", async () => {
    const lista = Array.from({ length: 12 }, (_, n) => canal({ id: `c${String(n)}`, nome: `Canal ${String(12 - n)}` }));
    await abrir({ [`GET ${LAB}/canais`]: ok(lista) });
    expect(await screen.findByRole("heading", { name: "Canal 1" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Canal 11" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Mostrar mais canais" }));
    expect(screen.getByRole("heading", { name: "Canal 12" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Mostrar mais canais" })).toBeNull();
  });

  it("a licença de um canal não aparece entre as pastas confirmadas", async () => {
    const fonte = { id: F, tipo: "canal", nome: "Canal Teste", endereco: null, criada_em: "2026-12-28T12:00:00Z" };
    await abrir({ [`GET ${LAB}/canais`]: ok([autorizado()]), [`GET ${LAB}/fontes`]: ok([fonte]) });
    expect(await screen.findByText("Canais já decididos: 1")).toBeVisible();
    await waitFor(() => {
      expect(screen.queryByText(/^Pastas já confirmadas/)).toBeNull();
    });
  });
});

describe("ajustes da busca", () => {
  const CHAVE = "chave-ficticia-de-teste";

  it("cria a chave, mostra uma vez, copia e esconde", async () => {
    let tem = false;
    await abrir({
      [`GET ${LAB}/coletor`]: () => ok(coletor({ tem_chave: tem, usada_em: null })),
      [`POST ${LAB}/coletor/chave`]: () => {
        tem = true;
        return ok({ chave: CHAVE, criada_em: "2026-12-28T12:00:00Z" }, 201);
      },
    });
    const usuario = userEvent.setup();
    const copiar = vi.spyOn(navigator.clipboard, "writeText");
    await usuario.click(await screen.findByRole("button", { name: "Criar a chave" }));
    expect(await screen.findByText(CHAVE)).toBeVisible();
    expect(await screen.findByText("Coletor desligado")).toBeVisible();
    expect(screen.getByText(CHAVE)).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Copiar a chave" }));
    expect(copiar).toHaveBeenCalledWith(CHAVE);
    expect(await screen.findByText("Chave copiada.")).toBeVisible();
    copiar.mockRejectedValueOnce(new Error("sem permissão"));
    await usuario.click(screen.getByRole("button", { name: "Copiar a chave" }));
    expect(await screen.findByText(/^O navegador não deixou copiar/)).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Já guardei a chave" }));
    expect(screen.queryByText(CHAVE)).toBeNull();
    await usuario.click(screen.getByText("Trocar ou cancelar a chave do coletor"));
    expect(screen.queryByText(CHAVE)).toBeNull();
    expect(screen.getByRole("button", { name: "Trocar a chave" })).toBeVisible();
  });

  it("trocar e cancelar a chave pedem confirmação", async () => {
    let tem = true;
    const { chamadas } = await abrir({
      [`GET ${LAB}/coletor`]: () => ok(coletor({ tem_chave: tem })),
      [`POST ${LAB}/coletor/chave`]: ok({ chave: CHAVE, criada_em: "2026-12-28T12:00:00Z" }, 201),
      [`DELETE ${LAB}/coletor/chave`]: () => {
        tem = false;
        return { status: 204 };
      },
    });
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByText("Trocar ou cancelar a chave do coletor"));
    await usuario.click(screen.getByRole("button", { name: "Trocar a chave" }));
    expect(pedidos(chamadas)).toEqual([]);
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Trocar a chave" }));
    expect(await screen.findByText(CHAVE)).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Cancelar a chave" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancelar a chave" }));
    expect(await screen.findByRole("button", { name: "Criar a chave" })).toBeVisible();
    expect(screen.queryByText(CHAVE)).toBeNull();
  });

  it("salva as buscas sem linhas vazias nem repetidas e mantém os limites do download", async () => {
    const { chamadas } = await abrir({
      [`PUT ${LAB}/ajustes`]: [problema(422, "dados-invalidos"), ({ corpo }) => ok(corpo)],
    });
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByText("Mudar o que procurar"));
    const texto = await screen.findByLabelText("Buscas a fazer, uma por linha");
    expect(texto).toHaveValue("kendo shiai\nkendo ippon");
    fireEvent.change(texto, { target: { value: " kendo men \n\nkendo men\nkendo do\n" } });
    fireEvent.change(screen.getByLabelText("Vídeos por busca (até 50)"), { target: { value: "20" } });
    await usuario.click(screen.getByRole("button", { name: "Salvar os ajustes" }));
    expect(await screen.findByRole("alert")).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: "Salvar os ajustes" }));
    expect(await screen.findByText(/^Ajustes salvos/)).toBeVisible();
    expect(pedidos(chamadas)[1]?.[2]).toEqual({
      consultas: ["kendo men", "kendo do"],
      resultados: 20,
      videos_por_rodada: 3,
      duracao_maxima_min: 20,
      limite_gb: 10,
      reserva_gb: 10,
    });
    fireEvent.change(texto, { target: { value: "kendo" } });
    expect(screen.queryByText(/^Ajustes salvos/)).toBeNull();
  });

  it("mostra a conferência dos regulamentos", async () => {
    const regulamento = (codigo: string, mudou_em: string | null) => ({
      codigo,
      sha256: "ab".repeat(32),
      tamanho_bytes: 1000,
      conferido_em: "2026-12-28T12:00:00Z",
      mudou_em,
    });
    await abrir({
      [`GET ${LAB}/regulamentos`]: ok([
        regulamento("fik-regras-2021", null),
        regulamento("fik-manual-2025", "2026-12-27T12:00:00Z"),
      ]),
    });
    await userEvent.click(await screen.findByText("Regulamentos oficiais"));
    expect(await screen.findByText("Regras e regulamentos (2021)")).toBeVisible();
    expect(screen.getByText(/^Sem mudança. Conferido em/)).toBeVisible();
    expect(screen.getByText(/^O arquivo mudou em/)).toBeVisible();
    expect(screen.getByText(/Nenhuma regra do sistema muda sozinha/)).toBeVisible();
  });
});
