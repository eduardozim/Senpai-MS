import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { medidos, montarPainel, topoDoEixo, trechos, type ItemHistorico } from "../src/analise/painel";
import { montarSistema, PERFIL, problema, type Chamada } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const ALUNO = "90000000-0000-0000-0000-000000000001";
const PAINEL = `/dojo/${A}/desempenho`;

const id = (n: number) => `60000000-0000-0000-0000-0000000000${String(n).padStart(2, "0")}`;
const quando = (n: number) => `2026-12-${String(n).padStart(2, "0")}T10:00:00Z`;

function luta(n: number, contagem = { VALIDO: 2, INVALIDO: 1, INCONCLUSIVO: 0, INDETERMINADO: 1 }): ItemHistorico {
  return {
    analise_id: id(n),
    sessao_id: "s",
    esquema: "match-analysis.v1",
    perfil: null,
    criada_em: quando(n),
    avisos: [],
    contagem,
    lado: null,
    contagem_por_lado: null,
    treino: null,
  };
}

const nota = (overall: number | null, movimentacao: number | null = 50) => ({
  kenshi_id: "k1",
  overall,
  pilares: { movimentacao, precisao: 60, constancia: null },
});

function treino(n: number, notas: ReturnType<typeof nota>[] | null = [nota(70)]): ItemHistorico {
  return {
    analise_id: id(n),
    sessao_id: "s",
    esquema: "training-analysis.v1",
    perfil: null,
    criada_em: quando(n),
    avisos: [],
    contagem: null,
    lado: null,
    contagem_por_lado: null,
    treino: notas,
  };
}

/** A API devolve da mais nova para a mais antiga. */
const historico = (...itens: ItemHistorico[]) => itens.sort((a, b) => b.criada_em.localeCompare(a.criada_em));

const base = (papeis: string[] = ["kendoca"]) => ({
  "GET /api/v1/me": {
    status: 200,
    corpo: {
      ...PERFIL,
      vinculos: papeis.map((papel, i) => ({
        id: `v${String(i)}`,
        dojo_id: A,
        dojo_nome: "Dojo Alfa",
        papel,
        desde: "2026-12-01T10:00:00Z",
      })),
    },
  },
  [`GET /api/v1/dojos/${A}`]: {
    status: 200,
    corpo: { id: A, nome: "Dojo Alfa", criado_em: "2026-11-01T10:00:00Z", meus_papeis: papeis },
  },
});

const consultas = (chamadas: Chamada[]) =>
  chamadas.filter((c) => c.caminho.endsWith("/historico")).map((c) => c.consulta ?? "");

describe("dados do painel", () => {
  it("ordena do mais antigo, soma os lados e separa os treinos com um praticante", () => {
    const dados = montarPainel(
      historico(
        luta(3),
        luta(1, { VALIDO: 0, INVALIDO: 0, INCONCLUSIVO: 3, INDETERMINADO: 0 }),
        treino(2),
        treino(4, [nota(null, null)]),
        treino(5, [nota(10), nota(20)]),
        treino(6, []),
        treino(7, null),
        { ...luta(8), contagem: null },
      ),
    );
    expect(dados.lutas.map((l) => l.analiseId)).toEqual([id(1), id(3), id(8)]);
    expect(dados.lutas[1]?.total).toBe(4);
    expect(dados.lutas[2]?.total).toBe(0);
    expect(dados.golpesAvaliados).toBe(6);
    expect(dados.totalTreinos).toBe(5);
    expect(dados.treinosComUm).toBe(2);
    expect(dados.treinosFora).toBe(3);
    expect(dados.treinos.geral.map((p) => p.valor)).toEqual([70, null]);
    expect(dados.treinos.movimentacao.map((p) => p.valor)).toEqual([50, null]);
    expect(dados.treinos.precisao.map((p) => p.valor)).toEqual([60, 60]);
    expect(dados.treinos.constancia.map((p) => p.valor)).toEqual([null, null]);
    expect(dados.talvezMais).toBe(false);
    expect(montarPainel(Array.from({ length: 100 }, (_, i) => luta(i % 28))).talvezMais).toBe(true);
  });

  it("com o lado informado, conta só os golpes desse lado (#194)", () => {
    const porLado = {
      AKA: { VALIDO: 3, INVALIDO: 0, INCONCLUSIVO: 1, INDETERMINADO: 0 },
      SHIRO: { VALIDO: 0, INVALIDO: 2, INCONCLUSIVO: 0, INDETERMINADO: 1 },
    };
    const dados = montarPainel(
      historico(
        { ...luta(1), lado: "AKA", contagem_por_lado: porLado },
        { ...luta(2), lado: "SHIRO", contagem_por_lado: porLado },
        // Sem a contagem por lado, soma os dois, mesmo com o lado.
        { ...luta(3), lado: "AKA", contagem_por_lado: null },
        luta(4),
      ),
    );
    expect(dados.lutas.map((l) => l.lado)).toEqual(["AKA", "SHIRO", null, null]);
    expect(dados.lutas.map((l) => l.total)).toEqual([4, 3, 4, 4]);
    expect(dados.lutas[0]?.contagem).toEqual(porLado.AKA);
    expect(dados.lutas[1]?.contagem).toEqual(porLado.SHIRO);
    expect(dados.lutasComLado).toBe(2);
    expect(dados.golpesAvaliados).toBe(4 + 2 + 3 + 3);
  });

  it("a análise fundida conta como luta, com a contagem do lado (F08-05b, R4)", () => {
    const porLado = {
      AKA: { VALIDO: 1, INVALIDO: 0, INCONCLUSIVO: 2, INDETERMINADO: 0 },
      SHIRO: { VALIDO: 0, INVALIDO: 1, INCONCLUSIVO: 0, INDETERMINADO: 0 },
    };
    const fundida = { ...luta(1), esquema: "fused-match-analysis.v1" as const, angulos: 2 };
    const dados = montarPainel(historico({ ...fundida, lado: "AKA", contagem_por_lado: porLado }, luta(2)));
    expect(dados.lutas.map((l) => l.analiseId)).toEqual([id(1), id(2)]);
    expect(dados.lutas[0]?.contagem).toEqual(porLado.AKA);
    expect(dados.lutasComLado).toBe(1);
  });

  it("trechos param no ponto sem medida; eixo com número redondo", () => {
    const serie = [70, null, 50, 60, null].map((valor, i) => ({ analiseId: id(i), criadaEm: quando(i + 1), valor }));
    expect(trechos(serie)).toEqual([
      [{ indice: 0, valor: 70 }],
      [
        { indice: 2, valor: 50 },
        { indice: 3, valor: 60 },
      ],
    ]);
    expect(trechos([])).toEqual([]);
    expect(medidos(serie)).toBe(3);
    expect([0, 1, 2, 3, 7, 11, 51, 120].map(topoDoEixo)).toEqual([1, 1, 2, 5, 10, 20, 100, 200]);
  });
});

describe("tela do painel", () => {
  it("o kendoca vê indicadores, gráficos com legenda e tabelas, e a descrição ao passar o mouse", async () => {
    const { chamadas } = await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/historico`]: {
          status: 200,
          corpo: historico(
            luta(1),
            luta(2),
            luta(3),
            treino(4),
            treino(5, [nota(80, null)]),
            treino(6, [nota(1), nota(2)]),
          ),
        },
      },
      { historico: [`${PAINEL}?tipo=luta&desde=2026-12-01`] },
    );
    expect(await screen.findByRole("heading", { name: "Desempenho" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Desempenho" })).toHaveAttribute("href", PAINEL);
    // O painel não filtra por tipo: o parâmetro é ignorado.
    expect(screen.queryByLabelText("Tipo")).toBeNull();
    expect(consultas(chamadas)).toEqual([
      `limite=100&sem_substituidas=true&desde=${encodeURIComponent(new Date(2026, 11, 1).toISOString())}`,
    ]);

    const indicadores = await screen.findByText("Lutas analisadas");
    expect(indicadores.nextElementSibling).toHaveTextContent("3");
    expect(screen.getByText("Treinos analisados").nextElementSibling).toHaveTextContent("3");
    expect(screen.getByText("Golpes avaliados nas lutas").nextElementSibling).toHaveTextContent("9");

    const lutas = screen.getByRole("region", { name: "Golpes por luta, por veredito" });
    expect(within(lutas).getByText(/nenhuma luta do período tem o lado do kendoca informado/)).toBeInTheDocument();
    expect(within(lutas).getByText(/não uma decisão de arbitragem/)).toBeInTheDocument();
    const legenda = within(lutas).getByRole("list", { name: "Legenda" });
    expect(
      within(legenda)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Válido", "Inválido", "Inconclusivo", "Sem tipo determinado"]);
    const grafico = within(lutas).getByRole("img", { name: "Golpes por luta, por veredito" });
    // 3 segmentos visíveis por luta (o inconclusivo é zero e não desenha).
    expect(grafico.querySelectorAll("path")).toHaveLength(9);
    const colunas = within(grafico).getAllByLabelText(/^Luta de/);
    expect(colunas).toHaveLength(3);
    fireEvent.mouseEnter(colunas[0]);
    expect(
      within(lutas).getAllByText(
        /\(os dois lados somados\): 2 válidos, 1 inválidos, 0 inconclusivos e 1 sem tipo determinado/,
      ),
    ).toHaveLength(1);
    fireEvent.mouseLeave(grafico);
    fireEvent.focus(colunas[2]);
    fireEvent.blur(colunas[2]);
    const tabelaLutas = within(lutas).getByRole("table");
    expect(within(tabelaLutas).getAllByRole("row")).toHaveLength(4);
    expect(within(tabelaLutas).getAllByRole("link")[0]).toHaveAttribute("href", `/dojo/${A}/analises/${id(1)}`);

    const treinos = screen.getByRole("region", { name: "Notas dos treinos" });
    expect(within(treinos).getByText(/1 treino com mais de um praticante/)).toBeInTheDocument();
    const geral = within(treinos).getByRole("img", { name: "Geral" });
    expect(geral.querySelectorAll("circle")).toHaveLength(2);
    expect(geral.querySelectorAll("polyline")).toHaveLength(1);
    const pontos = within(geral).getAllByLabelText(/^Geral no treino de/);
    fireEvent.focus(pontos[1]);
    expect(within(treinos).getByText(/Geral no treino de .*: 80$/)).toBeInTheDocument();
    fireEvent.mouseEnter(pontos[0]);
    fireEvent.mouseLeave(geral);
    fireEvent.blur(pontos[1]);
    // Movimentação só tem uma medida, e Constância nenhuma: dados insuficientes.
    expect(within(treinos).getAllByText("Dados insuficientes: são precisas ao menos 2 medidas.")).toHaveLength(2);
    const tabelaTreinos = within(treinos).getByRole("table");
    expect(within(tabelaTreinos).getAllByRole("row")).toHaveLength(3);
    expect(within(tabelaTreinos).getAllByText("sem medida")).toHaveLength(3);
  });

  it("diz quantas lutas contam só o lado do kendoca e pede o histórico sem as substituídas (#194)", async () => {
    const porLado = {
      AKA: { VALIDO: 1, INVALIDO: 0, INCONCLUSIVO: 0, INDETERMINADO: 0 },
      SHIRO: { VALIDO: 0, INVALIDO: 1, INCONCLUSIVO: 0, INDETERMINADO: 0 },
    };
    const comLado = (n: number): ItemHistorico => ({ ...luta(n), lado: "AKA", contagem_por_lado: porLado });
    const misto = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: historico(comLado(1), luta(2)) } },
      { historico: [PAINEL] },
    );
    expect(
      await screen.findByText(
        "1 de 2 lutas contam só os golpes do kendoca; nas outras, sem o lado informado, os dois lados somados.",
      ),
    ).toBeInTheDocument();
    const colunas = screen.getAllByLabelText(/^Luta de/);
    expect(colunas[0]).toHaveAccessibleName(/\(golpes do kendoca, como Aka\): 1 válidos, 0 inválidos/);
    expect(colunas[1]).toHaveAccessibleName(/\(os dois lados somados\): 2 válidos/);
    expect(consultas(misto.chamadas)).toEqual(["limite=100&sem_substituidas=true"]);
    misto.unmount();

    await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: historico(comLado(1), comLado(2)) } },
      { historico: [PAINEL] },
    );
    expect(await screen.findByText("Só os golpes do kendoca, pelo lado informado em cada luta.")).toBeInTheDocument();
    expect(screen.getByText("Golpes avaliados nas lutas").nextElementSibling).toHaveTextContent("2");
  });

  it("dados insuficientes, nenhum treino com um praticante e aviso de página cheia", async () => {
    const cheia = Array.from({ length: 100 }, (_, i) => treino(i % 28, [nota(1), nota(2)]));
    await montarSistema(
      {
        ...base(),
        [`GET /api/v1/dojos/${A}/historico`]: [
          { status: 200, corpo: historico(luta(1), treino(2, [nota(1), nota(2)]), treino(3, [nota(1), nota(2)])) },
          { status: 200, corpo: [...cheia, luta(1)] },
        ],
      },
      { historico: [PAINEL] },
    );
    expect(
      await screen.findByText("Dados insuficientes para uma tendência: são precisas ao menos 2 lutas."),
    ).toBeInTheDocument();
    expect(screen.getByText(/2 treinos com mais de um praticante/)).toBeInTheDocument();
    expect(screen.getByText("Nenhum treino com um só praticante no período.")).toBeInTheDocument();
    // Com uma luta só, o gráfico não aparece, mas a tabela continua.
    expect(screen.queryByRole("img", { name: "Golpes por luta, por veredito" })).toBeNull();
    expect(screen.getAllByRole("table")).toHaveLength(1);

    fireEvent.change(screen.getByLabelText("De", { exact: true }), { target: { value: "2026-12-01" } });
    expect(await screen.findByText(/mostra as 100 análises mais recentes do período/)).toBeInTheDocument();
  });

  it("período vazio, falha, período invertido e o professor que escolhe o aluno", async () => {
    const usuario = userEvent.setup();
    const vazio = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: [] } },
      { historico: [PAINEL] },
    );
    expect(await screen.findByText("Nenhuma análise no período.")).toBeInTheDocument();
    vazio.unmount();

    const falha = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: problema(500, "erro-interno") },
      { historico: [PAINEL] },
    );
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
    falha.unmount();

    const invertido = await montarSistema(
      { ...base(), [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: [] } },
      { historico: [`${PAINEL}?desde=2026-12-10&ate=2026-12-01`] },
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("A data inicial é depois da data final.");
    expect(consultas(invertido.chamadas)).toEqual([]);
    await usuario.click(screen.getByRole("button", { name: "Limpar os filtros" }));
    expect(await screen.findByText("Nenhuma análise no período.")).toBeInTheDocument();
    invertido.unmount();

    const { chamadas } = await montarSistema(
      {
        ...base(["professor"]),
        [`GET /api/v1/dojos/${A}/compartilhamentos/recebidos`]: {
          status: 200,
          corpo: [
            {
              id: "c1",
              pessoa: { id: ALUNO, nome: "Aluno Um" },
              videos: false,
              concedido_em: "2026-12-01T10:00:00Z",
              revogado_em: null,
            },
          ],
        },
        [`GET /api/v1/dojos/${A}/historico`]: { status: 200, corpo: historico(luta(1), luta(2)) },
      },
      { historico: [PAINEL] },
    );
    const escolha = await screen.findByLabelText("Análises de");
    expect(consultas(chamadas)).toEqual([]);
    await usuario.selectOptions(escolha, ALUNO);
    expect(await screen.findByRole("img", { name: "Golpes por luta, por veredito" })).toBeInTheDocument();
    expect(consultas(chamadas)).toEqual([`limite=100&sem_substituidas=true&kendoca_id=${ALUNO}`]);
  });
});
