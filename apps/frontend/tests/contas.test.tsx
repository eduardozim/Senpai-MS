import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { components } from "../src/api/esquema";
import { type Chamada, local, montarSistema, PERFIL, problema } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const ADMIN = { status: 200, corpo: { ...PERFIL, administrador: true } };
const LISTA = "/api/v1/admin/contas";
type Conta = components["schemas"]["ContaPlataformaSaida"];

const conta = (nome: string, extra: Partial<Conta> = {}): Conta => ({
  id: `u-${nome}`,
  nome,
  email: `${nome.toLowerCase()}@exemplo.invalid`,
  menor: false,
  situacao: "ativa",
  graduacao: null,
  criado_em: "2026-12-02T12:00:00Z",
  mfa_ativo: true,
  administrador: false,
  dojos: [],
  ...extra,
});
const ok = (corpo: unknown) => ({ status: 200, corpo });
const DOJOS = ok([
  {
    id: A,
    nome: "Dojo Alfa",
    criado_em: "2026-12-01T10:00:00Z",
    gestores: 1,
    professores: 0,
    kendocas: 0,
    convites_pendentes: 0,
  },
]);
const consultas = (chamadas: Chamada[]) =>
  chamadas.filter((c) => c.caminho === LISTA).map((c) => Object.fromEntries(new URLSearchParams(c.consulta)));

async function abrir(contas: Parameters<typeof montarSistema>[0][string], rotas = {}, dojos: typeof contas = DOJOS) {
  const usuario = userEvent.setup();
  const tela = await montarSistema(
    { "GET /api/v1/me": ADMIN, "GET /api/v1/admin/dojos": dojos, [`GET ${LISTA}`]: contas, ...rotas },
    { historico: ["/admin/contas"] },
  );
  return { usuario, ...tela };
}

describe("contas da plataforma (#281)", () => {
  it("quem não é administrador vê sem acesso, sem chamar a API", async () => {
    const { chamadas } = await montarSistema({ "GET /api/v1/me": ok(PERFIL) }, { historico: ["/admin/contas"] });
    expect(await screen.findByRole("heading", { name: "Sem acesso à administração" })).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho.startsWith("/api/v1/admin"))).toBe(false);
  });

  it("mostra situação, dojos e papéis, graduação, menor e administrador, com as ações que cabem", async () => {
    await abrir(
      ok([
        conta("Ana", {
          graduacao: "dan2",
          dojos: [{ id: A, nome: "Dojo Alfa", papeis: ["professor", "kendoca"], perfis: [] }],
        }),
        conta("Bia", { menor: true, email: "b***@exemplo.invalid", mfa_ativo: false }),
        conta("Caio", { situacao: "suspensa" }),
        conta("Davi", { situacao: "pendente_email" }),
        conta("Eva", { administrador: true }),
      ]),
    );
    const linha = (nome: string) => within(screen.getByRole("row", { name: new RegExp(`^${nome}`) }));
    expect(await screen.findByText("Contas na lista: 5")).toBeInTheDocument();
    expect(linha("Ana").getByRole("link", { name: "Dojo Alfa" })).toHaveAttribute("href", `/dojo/${A}`);
    expect(linha("Ana").getByText("Sensei, Kendoca")).toBeInTheDocument();
    expect(linha("Ana").getByText("2º Dan")).toBeInTheDocument();
    expect(linha("Ana").getByRole("link", { name: "Ver na auditoria" })).toHaveAttribute(
      "href",
      "/admin/auditoria?pessoa=u-Ana",
    );
    expect(linha("Ana").getByRole("button", { name: "Suspender a conta" })).toBeInTheDocument();
    expect(linha("Ana").getByRole("button", { name: "Reiniciar a verificação" })).toBeInTheDocument();

    expect(linha("Bia").getByText("Menor")).toBeInTheDocument();
    expect(linha("Bia").getByText("b***@exemplo.invalid")).toBeInTheDocument();
    expect(linha("Bia").getByText("Sem dojo")).toBeInTheDocument();
    expect(linha("Bia").getByRole("button", { name: "Suspender a conta" })).toBeInTheDocument();
    // Sem a verificação ativa, não há o que reiniciar (CV5).
    expect(linha("Bia").queryByRole("button", { name: "Reiniciar a verificação" })).toBeNull();

    expect(linha("Caio").getAllByRole("button")).toHaveLength(1);
    expect(linha("Caio").getByRole("button", { name: "Reativar a conta" })).toBeInTheDocument();
    expect(linha("Davi").queryByRole("button")).toBeNull();
    // A própria conta e a de outro administrador não têm ações.
    expect(linha("Eva").getByText("Administrador")).toBeInTheDocument();
    expect(linha("Eva").queryByRole("button")).toBeNull();
  });

  it("só consulta ao buscar, com os filtros, e não os põe no endereço (CV3 e CV4)", async () => {
    const { usuario, chamadas, roteador } = await abrir(ok([conta("Ana")]));
    await screen.findByText("Contas na lista: 1");
    await screen.findByRole("option", { name: "Dojo Alfa" });
    expect(chamadas.find((c) => c.caminho === "/api/v1/admin/dojos")?.consulta).toBe("limite=100");
    expect(consultas(chamadas)).toEqual([{ limite: "50" }]);

    await usuario.type(screen.getByLabelText("Nome ou e-mail"), "  ana@exemplo ");
    await usuario.selectOptions(screen.getByLabelText("Situação"), "suspensa");
    await usuario.selectOptions(screen.getByLabelText("Dojo"), "Dojo Alfa");
    expect(consultas(chamadas)).toHaveLength(1);
    await usuario.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() => {
      expect(consultas(chamadas).at(-1)).toEqual({
        limite: "50",
        busca: "ana@exemplo",
        situacao: "suspensa",
        dojo_id: A,
      });
    });

    await usuario.selectOptions(screen.getByLabelText("Dojo"), "Sem dojo");
    await usuario.type(screen.getByLabelText("Nome ou e-mail"), "{Enter}");
    await waitFor(() => {
      expect(consultas(chamadas).at(-1)).toEqual({
        limite: "50",
        busca: "ana@exemplo",
        situacao: "suspensa",
        sem_dojo: "true",
      });
    });
    expect(local(roteador)).toBe("/admin/contas");

    await usuario.click(screen.getByRole("button", { name: "Limpar" }));
    expect(screen.getByLabelText("Nome ou e-mail")).toHaveValue("");
    expect(screen.getByLabelText("Dojo")).toHaveValue("");
    await screen.findByText("Contas na lista: 1");
  });

  it("carrega mais pelo cursor da última conta", async () => {
    const cheia = Array.from({ length: 50 }, (_, i) => conta(`P${String(i + 1)}`));
    const { usuario, chamadas } = await abrir([ok(cheia), ok([conta("Ultima")])]);
    expect(await screen.findByText("Contas na lista: 50. Há mais.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Carregar mais" }));
    expect(await screen.findByText("Contas na lista: 51")).toBeInTheDocument();
    expect(consultas(chamadas).at(-1)).toEqual({ limite: "50", antes: "2026-12-02T12:00:00Z", antes_id: "u-P50" });
    expect(screen.queryByRole("button", { name: "Carregar mais" })).toBeNull();
  });

  it("lista vazia, falha com nova tentativa e falha só na lista de dojos", async () => {
    const { usuario } = await abrir([problema(400, "requisicao-invalida"), ok([])], {}, problema(400, "outro"));
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhuma conta encontrada.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("Não foi possível carregar a lista de dojos deste filtro.")).toBeInTheDocument();
  });

  it("suspende, reativa e reinicia a verificação, e recarrega a lista", async () => {
    const { usuario, chamadas } = await abrir(
      [
        ok([conta("Ana")]),
        ok([conta("Ana", { situacao: "suspensa" })]),
        ok([conta("Ana")]),
        ok([conta("Ana", { mfa_ativo: false })]),
      ],
      {
        "POST /api/v1/admin/usuarios/u-Ana/suspender": { status: 204 },
        "POST /api/v1/admin/usuarios/u-Ana/reativar": { status: 204 },
        "POST /api/v1/admin/usuarios/u-Ana/mfa/reiniciar": { status: 204 },
      },
    );
    const confirmar = async (nome: string) => {
      await usuario.click(await screen.findByRole("button", { name: nome }));
      await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: nome }));
    };
    await usuario.selectOptions(await screen.findByLabelText(/^Motivo/), "uso_indevido");
    await confirmar("Suspender a conta");
    await confirmar("Reativar a conta");
    await confirmar("Reiniciar a verificação");
    expect(await screen.findByText("A verificação em duas etapas de Ana foi reiniciada.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Reiniciar a verificação" })).toBeNull();
    });
    expect(chamadas.find((c) => c.caminho.endsWith("/suspender"))?.corpo).toEqual({ motivo: "uso_indevido" });
    expect(consultas(chamadas)).toHaveLength(4);
  });
});

describe("contas do dojo (#281)", () => {
  const dojo = (papel: string) => ({
    "GET /api/v1/me": ok({
      ...PERFIL,
      vinculos: [{ id: "v", dojo_id: A, dojo_nome: "Dojo Alfa", papel, desde: "2026-12-01T10:00:00Z" }],
    }),
    [`GET /api/v1/dojos/${A}`]: ok({
      id: A,
      nome: "Dojo Alfa",
      criado_em: "2026-12-01T10:00:00Z",
      meus_papeis: [papel],
    }),
  });
  const pessoa = (nome: string, extra = {}) => ({
    usuario_id: `u-${nome}`,
    nome,
    email: `${nome.toLowerCase()}@exemplo.invalid`,
    menor: false,
    graduacao: null,
    papeis: ["kendoca"],
    perfis: [],
    desde: "2026-12-03T12:00:00Z",
    ...extra,
  });

  it("o gestor vê os adultos com e-mail e o menor sem, busca por nome e não tem ações", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...dojo("gestor"),
        [`GET /api/v1/dojos/${A}/contas`]: [
          ok([
            pessoa("Ana", { papeis: ["gestor", "professor"], graduacao: "dan3" }),
            pessoa("Bia", { menor: true, email: null }),
          ]),
          ok([]),
        ],
      },
      { historico: [`/dojo/${A}/contas`] },
    );
    const tabela = within(await screen.findByRole("table", { name: "Contas" }));
    const ana = within(tabela.getByRole("row", { name: /^Ana/ }));
    expect(ana.getByText("ana@exemplo.invalid")).toBeInTheDocument();
    expect(ana.getByText("Gestor, Sensei")).toBeInTheDocument();
    expect(ana.getByText("3º Dan")).toBeInTheDocument();
    const bia = within(tabela.getByRole("row", { name: /^Bia/ }));
    expect(bia.getByText("Menor")).toBeInTheDocument();
    expect(bia.getByText("E-mail oculto")).toBeInTheDocument();
    expect(tabela.queryByRole("button")).toBeNull();
    expect(screen.getByRole("link", { name: "abra Membros" })).toHaveAttribute("href", `/dojo/${A}/membros`);

    await usuario.type(screen.getByRole("searchbox", { name: "Nome" }), " bia {Enter}");
    expect(await screen.findByText("Nenhuma conta encontrada.")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.caminho.endsWith("/contas")).map((c) => c.consulta)).toEqual([
      undefined,
      "busca=bia",
    ]);
  });

  it("a falha aparece com nova tentativa", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...dojo("gestor"),
        [`GET /api/v1/dojos/${A}/contas`]: [problema(400, "requisicao-invalida"), ok([pessoa("Ana")])],
      },
      { historico: [`/dojo/${A}/contas`] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Contas na lista: 1")).toBeInTheDocument();
  });

  it.each(["professor", "kendoca"])("o %s, pelo endereço, vê sem acesso, sem chamar a API", async (papel) => {
    const { chamadas } = await montarSistema(dojo(papel), { historico: [`/dojo/${A}/contas`] });
    expect(await screen.findByText("Só o gestor do dojo vê as contas.")).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho.endsWith("/contas"))).toBe(false);
  });
});
