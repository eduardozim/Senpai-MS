import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { components } from "../src/api/esquema";
import pt from "../src/locales/pt-BR/sistema.json";
import PERFIS from "../src/perfis-de-usuario.json";
import { montarSistema, PERFIL, permissoesPadrao, problema } from "./apoio";

const ok = (corpo: unknown) => ({ status: 200, corpo });
const historico = ["/admin/perfis"];
const PERFIS_API = "/api/v1/admin/perfis";

type Perfil = components["schemas"]["PerfilAcessoSaida"];
type Papel = "professor" | "gestor";
const IDS: Record<Papel, string> = {
  professor: "00000000-0000-4000-8000-000000000011",
  gestor: "00000000-0000-4000-8000-000000000012",
};
const EXIGE: Partial<Record<string, string>> = {
  escrever_metas: "ver_analises",
  revisar_golpes: "ver_analises",
  gerir_membros: "ver_membros",
  ver_email: "ver_membros",
};
/** O perfil como o servidor o devolve, com as permissões dadas desligadas. */
const perfil = (papel: Papel, ...desligadas: string[]) =>
  ({
    id: IDS[papel],
    nome: papel === "professor" ? "Sensei" : "Gestor",
    papel_base: papel,
    sistema: true,
    pessoas: 1,
    convites: 0,
    permissoes: permissoesPadrao(papel)
      .sort()
      .map((permissao) => {
        const exige = EXIGE[permissao] ?? null;
        const ligada = !desligadas.includes(permissao);
        return {
          permissao,
          ligada,
          vale: ligada && (exige === null || !desligadas.includes(exige)),
          exige,
          alterada_em: ligada ? null : "2026-12-27T15:00:00Z",
        };
      }),
  }) as Perfil;

async function abrir(professor: string[] = [], gestor: string[] = [], rotas: Parameters<typeof montarSistema>[0] = {}) {
  const usuario = userEvent.setup();
  const tela = await montarSistema(
    {
      "GET /api/v1/me": ok({ ...PERFIL, administrador: true }),
      [`GET ${PERFIS_API}`]: ok([perfil("professor", ...professor), perfil("gestor", ...gestor)]),
      ...rotas,
    },
    { historico },
  );
  await screen.findByRole("table", { name: "Permissões: Dojo" });
  return { usuario, ...tela };
}
const interruptor = (nome: string) => screen.getByRole("switch", { name: nome });
const dialogo = () => within(screen.getByRole("dialog"));
const resumo = () => within(screen.getByRole("region", { name: "Resumo das permissões" }));
const celulas = (tabela: string, acao: string) =>
  within(
    within(screen.getByRole("table", { name: `Permissões: ${tabela}` })).getByRole("row", { name: new RegExp(acao) }),
  )
    .getAllByRole("cell")
    .map((celula) => {
      // Sem o rótulo do cartão e sem o diálogo de confirmação, que fica fechado dentro da célula.
      const copia = celula.cloneNode(true) as HTMLElement;
      copia.querySelector("dialog")?.remove();
      return copia.textContent.replace(/^[^:]*:/, "");
    });
const mudanca = (papel: Papel, permissao: string) => `PUT ${PERFIS_API}/${IDS[papel]}/permissoes/${permissao}`;

describe("perfis de usuários (#281, etapas 4a e 4b)", () => {
  it("um perfil criado não entra na tabela nem no resumo, mas conta em quem ainda tem a função (etapa 4c-1)", async () => {
    const criado = { ...perfil("professor", "ver_membros"), id: "c", nome: "Auxiliar", sistema: false };
    const convidar = [perfil("professor", "convidar"), perfil("gestor", "convidar"), criado];
    await abrir([], [], { [`GET ${PERFIS_API}`]: ok(convidar) });
    expect(resumo().getAllByRole("listitem")).toHaveLength(2);
    expect(within(screen.getByRole("table", { name: "Permissões: Dojo" })).queryByText(/Auxiliar/)).toBeNull();
    expect(resumo().queryByText(/Auxiliar/)).toBeNull();
    expect(resumo().queryByText(pt.perfis.ninguem.convidar)).not.toBeInTheDocument();
  });

  it("todo grupo, ação e resposta da tabela tem texto, sem sobras no dicionário", () => {
    const linhas = Object.values(PERFIS).flat();
    expect(Object.keys(pt.perfis.grupos).sort()).toEqual(Object.keys(PERFIS).sort());
    expect(Object.keys(pt.perfis.acoes).sort()).toEqual(linhas.map((linha) => linha.id).sort());
    const respostas = new Set(linhas.flatMap((linha) => Object.values(linha.respostas)));
    expect(Object.keys(pt.perfis.respostas).sort()).toEqual([...respostas].sort());
  });

  it("quem não é administrador vê sem acesso", async () => {
    await montarSistema({ "GET /api/v1/me": ok(PERFIL) }, { historico });
    expect(await screen.findByRole("heading", { name: "Sem acesso à administração" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("toda permissão tem o efeito escrito nos dois sentidos, e só elas", () => {
    for (const sentido of ["desligar", "ligar"] as const) {
      for (const papel of ["professor", "gestor"] as const) {
        expect(Object.keys(pt.perfis.efeitos[sentido][papel]).sort()).toEqual(permissoesPadrao(papel).sort());
      }
    }
  });

  it("mostra o que cada perfil pode, com interruptor só no que se configura (PT1 e PT4)", async () => {
    await abrir();
    const colunas = within(screen.getByRole("table", { name: "Permissões: Dojo" })).getAllByRole("columnheader");
    expect(colunas.map((c) => c.textContent)).toEqual([
      "Ação",
      "Kendoca",
      "Sensei",
      "Gestor",
      "Responsável",
      "Administrador",
    ]);
    expect(celulas("Dojo", "Convidar pessoas")).toEqual(["Não", "Só kendocas", "Sim", "Não", "Sim"]);
    expect(celulas("Conta e privacidade", "Exportar os dados do menor")).toEqual([
      "Não",
      "Não",
      "Não",
      "Só do menor",
      "Não",
    ]);
    const todos = screen.getAllByRole("switch");
    expect(todos.filter((i) => i.getAttribute("aria-label")?.startsWith("Sensei: "))).toHaveLength(6);
    expect(todos.filter((i) => i.getAttribute("aria-label")?.startsWith("Gestor: "))).toHaveLength(7);
    expect(todos).toHaveLength(13);
    for (const item of todos) {
      expect(item).toBeChecked();
    }
    expect(resumo().getByText("Todos os perfis estão no padrão.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir a lista de dojos" })).toHaveAttribute("href", "/admin/dojos");
    expect(screen.getByRole("link", { name: "Ver as mudanças na auditoria" })).toHaveAttribute(
      "href",
      "/admin/auditoria",
    );
  });

  it("desligar pede confirmação, com o efeito e o que para junto; voltar não muda nada (PT2 e PT3)", async () => {
    const { usuario, chamadas } = await abrir([], [], {
      [mudanca("professor", "ver_analises")]: ok(perfil("professor", "ver_analises")),
    });
    const mudancas = () => chamadas.filter((c) => c.metodo === "PUT");
    const nome = "Sensei: Ver análises e desempenho";
    await usuario.click(interruptor(nome));
    expect(dialogo().getByRole("heading", { name: "Sensei: desligar “Ver análises e desempenho”?" })).toBeVisible();
    expect(
      dialogo().getByText(
        /^Os senseis de todos os dojos deixam de ver as análises.* Também param de valer: Criar metas e escrever pareceres; Revisar golpes\.$/,
      ),
    ).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Voltar" }));
    expect(mudancas()).toEqual([]);
    expect(interruptor(nome)).toBeChecked();

    const perfisLidos = chamadas.filter((c) => c.caminho === "/api/v1/me").length;
    await usuario.click(interruptor(nome));
    await usuario.click(dialogo().getByRole("button", { name: "Desligar" }));
    await waitFor(() => {
      expect(interruptor(nome)).not.toBeChecked();
    });
    expect(mudancas().map((c) => c.corpo)).toEqual([{ ligada: false }]);
    // O menu do próprio administrador, que pode ser sensei, é lido de novo.
    await waitFor(() => {
      expect(chamadas.filter((c) => c.caminho === "/api/v1/me").length).toBeGreaterThan(perfisLidos);
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(resumo().getByText("1 permissão desligada, em todos os dojos:")).toBeInTheDocument();
    expect(resumo().getByText(/^Sensei: Ver análises e desempenho \(desde /)).toBeInTheDocument();
    // As dependentes continuam ligadas, sem efeito, e a linha que segue a permissão também muda.
    expect(interruptor("Sensei: Revisar golpes")).toBeChecked();
    expect(celulas("Análise", "Revisar golpes")[1]).toBe("NãoSem efeito: exige “Ver análises e desempenho”.");
    expect(celulas("Ensino", "Ver metas e pareceres").slice(1, 3)).toEqual(["Não", "Só o que compartilharem"]);
  });

  it("ligar também confirma e diz o que volta ou o que ainda falta", async () => {
    const { usuario, chamadas } = await abrir(["ver_analises", "revisar_golpes"], ["convidar"], {
      [mudanca("gestor", "convidar")]: ok(perfil("gestor")),
    });
    expect(resumo().getByText("3 permissões desligadas, em todos os dojos:")).toBeInTheDocument();
    await usuario.click(interruptor("Sensei: Ver análises e desempenho"));
    expect(dialogo().getByText(/Também voltam a valer: Criar metas e escrever pareceres\.$/)).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Voltar" }));
    await usuario.click(interruptor("Sensei: Revisar golpes"));
    expect(
      dialogo().getByText(/Só terá efeito quando “Ver análises e desempenho” também estiver valendo\.$/),
    ).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Voltar" }));
    await usuario.click(interruptor("Gestor: Convidar pessoas"));
    await usuario.click(dialogo().getByRole("button", { name: "Ligar" }));
    await waitFor(() => {
      expect(interruptor("Gestor: Convidar pessoas")).toBeChecked();
    });
    expect(chamadas.filter((c) => c.metodo === "PUT").map((c) => c.corpo)).toEqual([{ ligada: true }]);
  });

  it("avisa, sem impedir, quando nem o Sensei nem o Gestor ficam com a função (PT8)", async () => {
    const { usuario } = await abrir(["criar_atividades"], []);
    const aviso = /Nem senseis nem gestores podem criar atividades/;
    expect(resumo().queryByText(aviso)).toBeNull();
    await usuario.click(interruptor("Gestor: Criar atividades do dojo"));
    expect(dialogo().getByText(aviso)).toBeVisible();
    expect(dialogo().getByRole("button", { name: "Desligar" })).toBeEnabled();
  });

  it("com a função parada em todos, o aviso fica no resumo", async () => {
    await abrir(["convidar"], ["convidar"]);
    expect(resumo().getByText(/^Nem senseis nem gestores podem convidar/)).toBeInTheDocument();
  });

  it("a recusa aparece no diálogo e o interruptor não muda; a falha ao carregar deixa tentar de novo", async () => {
    const { usuario, unmount } = await abrir([], [], {
      [mudanca("gestor", "renomear_dojo")]: problema(500, "erro-interno"),
    });
    await usuario.click(interruptor("Gestor: Renomear o dojo"));
    await usuario.click(dialogo().getByRole("button", { name: "Desligar" }));
    expect(await dialogo().findByRole("alert")).toBeVisible();
    expect(interruptor("Gestor: Renomear o dojo")).toBeChecked();
    unmount();

    await montarSistema(
      {
        "GET /api/v1/me": ok({ ...PERFIL, administrador: true }),
        [`GET ${PERFIS_API}`]: [problema(500, "erro-interno"), ok([perfil("professor"), perfil("gestor")])],
      },
      { historico },
    );
    const tentar = await screen.findByRole("button", { name: "Tentar de novo" });
    expect(screen.queryByRole("table")).toBeNull();
    await usuario.click(tentar);
    expect(await screen.findByRole("table", { name: "Permissões: Dojo" })).toBeInTheDocument();
  });
});
