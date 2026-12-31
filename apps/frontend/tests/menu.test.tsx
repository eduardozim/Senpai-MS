import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { components } from "../src/api/esquema";
import { CHAVE_MENU } from "../src/componentes/estrutura";
import { CHAVE_DOJO } from "../src/dojo-atual";
import pt from "../src/locales/pt-BR/sistema.json";
import { dojoDoMenu, grupoAtivo, gruposDoMenu } from "../src/menu";
import { montarSistema, PERFIL, permissoesPadrao } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const B = "10000000-0000-0000-0000-00000000000b";
type Perfil = components["schemas"]["Perfil"];

const vinculo = (dojo: string, papel: string, desligadas: string[] = []) => ({
  id: `v-${dojo}-${papel}`,
  dojo_id: dojo,
  dojo_nome: dojo === A ? "Dojo Alfa" : "Dojo Beta",
  papel,
  desde: "2026-12-01T10:00:00Z",
  permissoes: permissoesPadrao(papel).filter((permissao) => !desligadas.includes(permissao)),
});
const pessoa = (papeis: string[], administrador = false, desligadas: string[] = []) =>
  ({ ...PERFIL, administrador, vinculos: papeis.map((p) => vinculo(A, p, desligadas)) }) as unknown as Perfil;

function texto(chave: string): string {
  const valor = chave.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown>)[k], pt);
  expect(typeof valor, chave).toBe("string");
  return valor as string;
}
const menu = (perfil: Perfil, dojo: string | null = A, menores = false) =>
  Object.fromEntries(
    gruposDoMenu(perfil, dojo, menores).map((g) => [texto(g.chave), g.itens.map((i) => texto(i.chave))]),
  );

const CONTA = ["Perfil", "Consentimentos", "Compartilhamentos", "Dados e exclusão"];
const ENSINO = ["Atividades", "Metas", "Pareceres"];
const TREINAMENTO = ["Treinamento de IA", "Motor de análise"];
const CONTAS_ADMIN = ["Contas", "Lista de dojos"];
const PLATAFORMA = ["Auditoria", "Perfis de usuários", "Configurações"];
const DOJO = ["Visão geral", "Membros", "Convites"];
const NOVAS = ["Nova luta gravada", "Luta ao vivo", "Novo treino"];
const LEITURA = ["Análises", "Desempenho"];

describe("menu por papel (#281)", () => {
  it.each<[string, Perfil, Record<string, string[]>]>([
    ["kendoca", pessoa(["kendoca"]), { Análise: [...NOVAS, ...LEITURA], Conta: CONTA, "Meu acompanhamento": ENSINO }],
    [
      "sensei",
      pessoa(["professor"]),
      { Análise: LEITURA, Conta: CONTA, "Desempenho do Dojo": ENSINO, Administração: ["Membros", "Convites"] },
    ],
    [
      "gestor",
      pessoa(["gestor"]),
      { Análise: LEITURA, Conta: CONTA, "Desempenho do Dojo": ENSINO, Administração: ["Contas", ...DOJO] },
    ],
    [
      "sensei que também é kendoca",
      pessoa(["professor", "kendoca"]),
      {
        Análise: [...NOVAS, ...LEITURA],
        Conta: CONTA,
        "Desempenho do Dojo": ENSINO,
        Administração: ["Membros", "Convites"],
      },
    ],
    [
      "administrador e gestor",
      pessoa(["gestor"], true),
      {
        Análise: LEITURA,
        "Treinamento do Modelo": TREINAMENTO,
        Conta: CONTA,
        "Desempenho do Dojo": ENSINO,
        Administração: [...CONTAS_ADMIN, ...DOJO, ...PLATAFORMA],
      },
    ],
  ])("%s", (_, perfil, esperado) => {
    expect(menu(perfil)).toEqual(esperado);
  });

  it.each<[string, string[], string, Record<string, string[]>]>([
    ["convidar", ["professor"], "convidar", { Administração: ["Membros"] }],
    ["convidar", ["gestor"], "convidar", { Administração: ["Contas", "Visão geral", "Membros"] }],
    ["ver membros", ["professor"], "ver_membros", { Administração: ["Convites"] }],
    ["ver membros", ["gestor"], "ver_membros", { Administração: ["Visão geral", "Convites"] }],
    ["ver análises", ["professor"], "ver_analises", { Análise: [], "Desempenho do Dojo": ["Atividades"] }],
    ["ver análises", ["gestor"], "ver_analises", { Análise: [], "Desempenho do Dojo": ["Atividades"] }],
    // O próprio conteúdo do kendoca não depende do perfil de professor.
    ["ver análises", ["professor", "kendoca"], "ver_analises", { Análise: [...NOVAS, ...LEITURA] }],
  ])("sem %s, os itens somem (PT5): %s", (_, papeis, permissao, esperado) => {
    const visto = menu(pessoa(papeis, false, [permissao]));
    const normal = menu(pessoa(papeis));
    for (const [grupo, itens] of Object.entries({ ...normal, ...esperado })) {
      expect(visto[grupo] ?? [], grupo).toEqual(itens);
    }
  });

  it("com dois papéis, basta um deles ter a permissão, no alcance dele; o administrador não depende (PC11)", () => {
    const dois = (gestor: string[], professor: string[]) =>
      ({
        ...PERFIL,
        vinculos: [vinculo(A, "gestor", gestor), vinculo(A, "professor", professor)],
      }) as unknown as Perfil;
    expect(menu(dois(["ver_membros", "convidar"], [])).Administração).toEqual(DOJO);
    expect(menu(dois([], ["ver_membros", "convidar"])).Administração).toEqual(["Contas", ...DOJO]);
    expect(menu(pessoa(["gestor"], true, permissoesPadrao("gestor"))).Administração).toEqual([
      ...CONTAS_ADMIN,
      ...DOJO,
      ...PLATAFORMA,
    ]);
  });

  it("sem vínculo, só a conta; Menores só para o responsável", () => {
    expect(menu(pessoa([]), null)).toEqual({ Conta: CONTA });
    expect(menu(pessoa([]), null, true)).toEqual({ Conta: [...CONTA, "Menores"] });
  });

  it("o administrador sem vínculo só vê o dojo que abriu, e nunca o ensino nem as análises", () => {
    const base = { "Treinamento do Modelo": TREINAMENTO, Conta: CONTA };
    expect(menu(pessoa([], true), null)).toEqual({ ...base, Administração: [...CONTAS_ADMIN, ...PLATAFORMA] });
    expect(menu(pessoa([], true), B)).toEqual({ ...base, Administração: [...CONTAS_ADMIN, ...DOJO, ...PLATAFORMA] });
  });

  it("o dojo é o do endereço, depois o guardado, depois o primeiro", () => {
    const dois = { ...pessoa([]), vinculos: [vinculo(A, "gestor"), vinculo(B, "kendoca")] } as unknown as Perfil;
    expect(dojoDoMenu(dois, `/dojo/${B}/metas`, A)).toBe(B);
    expect(dojoDoMenu(dois, "/conta", B)).toBe(B);
    expect(dojoDoMenu(dois, "/conta", "outro")).toBe(A);
    expect(dojoDoMenu(dois, "/dojo/estranho", null)).toBe(A);
    expect(dojoDoMenu(pessoa([], true), "/dojo/estranho", null)).toBe("estranho");
    expect(dojoDoMenu(pessoa([]), "/", null)).toBeNull();
  });

  it("o grupo da tela aberta fica ativo, também nas telas internas", () => {
    const grupos = gruposDoMenu(pessoa(["gestor"], true), A, false);
    const ativo = (caminho: string) => grupos.filter((g) => grupoAtivo(g, caminho)).map((g) => g.id);
    expect(ativo("/")).toEqual([]);
    expect(ativo(`/dojo/${A}`)).toEqual(["admin"]);
    expect(ativo(`/dojo/${A}/analises/x`)).toEqual(["analise"]);
    expect(ativo(`/dojo/${A}/metas`)).toEqual(["ensino"]);
    expect(ativo("/admin/laboratorio/x")).toEqual(["treinamento"]);
    expect(ativo("/conta/responsavel")).toEqual(["conta"]);
  });
});

describe("menu na tela", () => {
  const rotas = (perfil: unknown) => ({
    "GET /api/v1/me": { status: 200, corpo: perfil },
    "GET /api/v1/responsaveis/menores": { status: 200, corpo: [] },
  });
  const noMenu = () => within(screen.getByRole("navigation", { name: pt.menu.rotulo }));
  const grupo = (nome: string) => screen.findByRole("button", { name: nome });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("os grupos abrem e fecham pelo teclado, e os menores só são consultados com Conta aberto", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(rotas(pessoa(["kendoca"])));
    expect(await grupo("Análise")).toHaveAttribute("aria-expanded", "true");
    // Sem dojo guardado, o seletor mostra o mesmo dojo a que o menu leva.
    expect(screen.getByLabelText("Dojo atual")).toHaveValue(A);
    expect(noMenu().getByRole("link", { name: "Nova luta gravada" })).toHaveAttribute("href", `/dojo/${A}/lutas/nova`);
    const conta = await grupo("Conta");
    expect(conta).toHaveAttribute("aria-expanded", "false");
    expect(noMenu().queryByRole("link", { name: "Consentimentos" })).toBeNull();
    expect(chamadas.some((c) => c.caminho.endsWith("/menores"))).toBe(false);

    conta.focus();
    await usuario.keyboard("{Enter}");
    expect(conta).toHaveAttribute("aria-expanded", "true");
    const lista = document.getElementById(conta.getAttribute("aria-controls") ?? "");
    expect(within(lista as HTMLElement).getByRole("link", { name: "Consentimentos" })).toBeInTheDocument();
    await waitFor(() => {
      expect(chamadas.some((c) => c.caminho.endsWith("/menores"))).toBe(true);
    });
    await usuario.keyboard(" ");
    expect(conta).toHaveAttribute("aria-expanded", "false");
  });

  it("recolhido, mostra só os ícones; clicar num grupo expande o menu e o abre", async () => {
    window.localStorage.setItem(CHAVE_MENU, "recolhido");
    const usuario = userEvent.setup();
    await montarSistema(rotas(pessoa(["kendoca"])));
    const conta = await grupo("Conta");
    expect(conta).toHaveAttribute("title", "Conta");
    expect(await grupo("Análise")).toHaveAttribute("aria-expanded", "false");
    expect(noMenu().queryByRole("link", { name: "Nova luta gravada" })).toBeNull();
    await usuario.click(conta);
    expect(noMenu().getByRole("link", { name: "Dados e exclusão" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Recolher o menu" })).toBeInTheDocument();
    expect(window.localStorage.getItem(CHAVE_MENU)).toBeNull();
  });

  it("em tela estreita, começa recolhido e se recolhe depois da escolha, sem mudar a preferência", async () => {
    vi.stubGlobal("matchMedia", (consulta: string) => ({
      matches: consulta.includes("max-width"),
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    const usuario = userEvent.setup();
    const { roteador } = await montarSistema(rotas(pessoa([])));
    await usuario.click(await screen.findByRole("button", { name: "Expandir o menu" }));
    expect(window.localStorage.getItem(CHAVE_MENU)).toBeNull();
    await usuario.click(noMenu().getByRole("link", { name: "Guia de uso" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/guia");
    });
    expect(screen.getByRole("button", { name: "Expandir o menu" })).toBeInTheDocument();
    expect(window.localStorage.getItem(CHAVE_MENU)).toBeNull();
  });

  it("com mais de um dojo, o menu segue o seletor, e a tela de luta é mantida na troca", async () => {
    const usuario = userEvent.setup();
    window.localStorage.setItem(CHAVE_DOJO, A);
    const dojo = (id: string) => ({
      status: 200,
      corpo: {
        id,
        nome: id === A ? "Dojo Alfa" : "Dojo Beta",
        criado_em: "2026-12-01T10:00:00Z",
        meus_papeis: ["professor"],
      },
    });
    const { roteador } = await montarSistema(
      {
        ...rotas({ ...pessoa([]), vinculos: [vinculo(A, "kendoca"), vinculo(B, "professor")] }),
        [`GET /api/v1/dojos/${A}`]: dojo(A),
        [`GET /api/v1/dojos/${B}`]: dojo(B),
      },
      { historico: [`/dojo/${A}/lutas/nova`] },
    );
    expect(await grupo("Meu acompanhamento")).toBeInTheDocument();
    expect(screen.getByLabelText("Dojo atual")).toHaveValue(A);
    await usuario.selectOptions(screen.getByLabelText("Dojo atual"), B);
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe(`/dojo/${B}/lutas/nova`);
    });
    expect(await grupo("Desempenho do Dojo")).toBeInTheDocument();
    expect(noMenu().queryByRole("link", { name: "Nova luta gravada" })).toBeNull();
    expect(noMenu().getByRole("link", { name: "Análises" })).toHaveAttribute("href", `/dojo/${B}/analises`);
  });

  it("o motor fica só para o administrador, e o Guia não leva os outros até ele", async () => {
    const comum = await montarSistema(rotas(pessoa(["kendoca"])), { historico: ["/motor"] });
    expect(await screen.findByRole("heading", { name: "Sem acesso ao motor de análise" })).toBeInTheDocument();
    comum.unmount();
    const guia = await montarSistema(rotas(pessoa(["kendoca"])), { historico: ["/guia"] });
    await screen.findByRole("heading", { name: "Guia de uso do sistema" });
    expect(guia.container.querySelector('a[href="/motor"]')).toBeNull();
    guia.unmount();
    const admin = await montarSistema(rotas(pessoa([], true)), { historico: ["/guia"] });
    await screen.findByRole("heading", { name: "Guia de uso do sistema" });
    expect(admin.container.querySelector('main a[href="/motor"]')).not.toBeNull();
  });
});
