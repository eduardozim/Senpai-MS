import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { montarSistema, PERFIL, problema } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const ADMIN = { ...PERFIL, administrador: true };
const ME = (perfil: unknown) => ({ status: 200, corpo: perfil });

const dojoPlataforma = (i: number) => ({
  id: `20000000-0000-0000-0000-${String(i).padStart(12, "0")}`,
  nome: `Dojo ${String(i)}`,
  criado_em: new Date(Date.UTC(2026, 11, 1) - i * 60_000).toISOString(),
  gestores: 1,
  professores: 2,
  kendocas: i,
  convites_pendentes: 0,
});

describe("administração: acesso", () => {
  it("o menu mostra Administração só ao administrador", async () => {
    const usuario = userEvent.setup();
    const { roteador } = await montarSistema(
      { "GET /api/v1/me": ME(ADMIN), "GET /api/v1/admin/dojos": { status: 200, corpo: [] } },
      { historico: ["/"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Administração" }));
    await usuario.click(screen.getByRole("link", { name: "Lista de dojos" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/admin/dojos");
    });
    expect(await screen.findByText("Nenhum dojo cadastrado.")).toBeInTheDocument();
  });

  it("quem não é administrador não vê o item e, pelo endereço, vê sem acesso sem chamar a API", async () => {
    const { chamadas } = await montarSistema({ "GET /api/v1/me": ME(PERFIL) }, { historico: ["/admin/dojos"] });
    expect(await screen.findByRole("heading", { name: "Sem acesso à administração" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Administração" })).toBeNull();
    expect(chamadas.some((c) => c.caminho.startsWith("/api/v1/admin"))).toBe(false);
  });
});

describe("administração: dojos", () => {
  it("lista com as contagens e pagina pelo cursor", async () => {
    const usuario = userEvent.setup();
    const pagina1 = Array.from({ length: 50 }, (_, i) => dojoPlataforma(i + 1));
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(ADMIN),
        "GET /api/v1/admin/dojos": [
          { status: 200, corpo: pagina1 },
          { status: 200, corpo: [dojoPlataforma(51)] },
        ],
      },
      { historico: ["/admin/dojos"] },
    );
    const tabela = await screen.findByRole("table");
    expect(within(tabela).getAllByRole("row")).toHaveLength(51);
    const linha = within(tabela).getByRole("row", { name: /Dojo 7\b/ });
    expect(within(linha).getByRole("link", { name: "Dojo 7" })).toHaveAttribute("href", `/dojo/${pagina1[6].id}`);
    expect(
      within(linha)
        .getAllByRole("cell")
        .map((c) => c.textContent),
    ).toEqual(expect.arrayContaining(["1", "2", "7", "0"]));
    await usuario.click(screen.getByRole("button", { name: "Mais antigos" }));
    expect(await screen.findByRole("link", { name: "Dojo 51" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mais antigos" })).toBeNull();
    const consultas = chamadas.filter((c) => c.caminho === "/api/v1/admin/dojos").map((c) => c.consulta);
    expect(new URLSearchParams(consultas[0]).get("limite")).toBe("50");
    const segunda = new URLSearchParams(consultas[1]);
    expect(segunda.get("antes")).toBe(pagina1[49].criado_em);
    expect(segunda.get("antes_id")).toBe(pagina1[49].id);
  });

  it("falha ao carregar e tenta de novo", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME(ADMIN),
        "GET /api/v1/admin/dojos": [problema(503, "banco-nao-configurado"), { status: 200, corpo: [] }],
      },
      { historico: ["/admin/dojos"] },
    );
    await userEvent.setup().click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhum dojo cadastrado.")).toBeInTheDocument();
  });

  it("cria o dojo depois de confirmar, com a recusa no diálogo e o link do dojo criado", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(ADMIN),
        "GET /api/v1/admin/dojos": [
          { status: 200, corpo: [] },
          { status: 200, corpo: [dojoPlataforma(1)] },
        ],
        "POST /api/v1/dojos": [
          problema(422, "email-invalido"),
          { status: 201, corpo: { id: A, nome: "Dojo Novo", criado_em: "2026-12-21T10:00:00Z", meus_papeis: [] } },
        ],
      },
      { historico: ["/admin/dojos"] },
    );
    const criar = await screen.findByRole("button", { name: "Criar dojo" });
    expect(criar).toBeDisabled();
    await usuario.type(screen.getByLabelText("Nome do dojo"), "  Dojo Novo ");
    await usuario.type(screen.getByLabelText("E-mail do primeiro gestor"), "gestora@exemplo.invalid");
    await usuario.click(criar);
    const dialogo = screen.getByRole("dialog", {
      name: "Criar o dojo Dojo Novo e convidar gestora@exemplo.invalid como gestor?",
    });
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar dojo" }));
    expect(await within(dialogo).findByRole("alert")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar dojo" }));
    expect(await screen.findByText("Dojo Dojo Novo criado; convite enviado a gestora@exemplo.invalid.")).toBeVisible();
    expect(screen.getByRole("link", { name: "Abrir o dojo" })).toHaveAttribute("href", `/dojo/${A}`);
    expect(screen.getByLabelText("Nome do dojo")).toHaveValue("");
    expect(await screen.findByRole("link", { name: "Dojo 1" })).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { nome: "Dojo Novo", gestor_email: "gestora@exemplo.invalid" },
      { nome: "Dojo Novo", gestor_email: "gestora@exemplo.invalid" },
    ]);
  });
});

describe("administração: suspender e reativar na página de membros", () => {
  const membro = (nome: string, papel: string, extra: Record<string, unknown> = {}) => ({
    nome,
    graduacao: null,
    papel,
    vinculo_id: `vm-${nome}-${papel}`,
    usuario_id: `u-${nome}`,
    desde: "2026-12-01T10:00:00Z",
    conta_situacao: "ativa",
    ...extra,
  });
  const dojoSemVinculo = {
    status: 200,
    corpo: { id: A, nome: "Dojo Alfa", criado_em: "2026-11-01T10:00:00Z", meus_papeis: [] },
  };

  it("suspende com o motivo escolhido, mostra a recusa no diálogo e reativa a conta suspensa", async () => {
    const usuario = userEvent.setup();
    const ana = [membro("Ana", "kendoca"), membro("Ana", "professor")];
    const lista = {
      status: 200,
      corpo: [
        ...ana,
        membro("Bia", "kendoca", { conta_situacao: "suspensa" }),
        membro("Eu", "gestor", { usuario_id: PERFIL.id }),
        membro("Caio", "kendoca", { conta_situacao: "exclusao_pendente" }),
      ],
    };
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(ADMIN),
        [`GET /api/v1/dojos/${A}`]: dojoSemVinculo,
        [`GET /api/v1/dojos/${A}/membros`]: [lista, lista, { status: 200, corpo: [] }],
        "POST /api/v1/admin/usuarios/u-Ana/suspender": [
          problema(403, "sem-permissao"),
          { status: 200, corpo: { id: "u-Ana", situacao: "suspensa" } },
        ],
        "POST /api/v1/admin/usuarios/u-Bia/reativar": { status: 200, corpo: { id: "u-Bia", situacao: "ativa" } },
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    // Ana tem dois papéis: um só conjunto de ações da conta. "Eu" não tem; Caio, com outra situação, só o aviso.
    expect(await screen.findAllByRole("button", { name: "Suspender a conta" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Reativar a conta" })).toHaveLength(1);
    expect(screen.getByText("Conta: suspensa pela administração")).toBeInTheDocument();
    expect(screen.getByText("Conta: exclusão agendada")).toBeInTheDocument();
    expect(screen.queryByLabelText("Motivo da suspensão de Eu")).toBeNull();

    await usuario.selectOptions(screen.getByLabelText("Motivo da suspensão de Ana"), "uso_indevido");
    await usuario.click(screen.getByRole("button", { name: "Suspender a conta" }));
    const dialogo = screen.getByRole("dialog", { name: "Suspender a conta de Ana (motivo: Uso indevido)?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Suspender a conta" }));
    expect(await within(dialogo).findByText("Sem permissão para esta ação.")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Suspender a conta" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });

    await usuario.click(screen.getByRole("button", { name: "Reativar a conta" }));
    const reativar = screen.getByRole("dialog", { name: "Reativar a conta de Bia?" });
    await usuario.click(within(reativar).getByRole("button", { name: "Reativar a conta" }));
    await waitFor(() => {
      expect(chamadas.some((c) => c.caminho.endsWith("/reativar"))).toBe(true);
    });
    expect(chamadas.filter((c) => c.caminho.endsWith("/suspender")).map((c) => c.corpo)).toEqual([
      { motivo: "uso_indevido" },
      { motivo: "uso_indevido" },
    ]);
    expect(await screen.findByText("Nenhum membro ativo.")).toBeInTheDocument();
  });

  it("reinicia o MFA de um membro ativo, com a recusa no diálogo e o aviso depois (#164)", async () => {
    const usuario = userEvent.setup();
    const lista = {
      status: 200,
      corpo: [membro("Ana", "kendoca"), membro("Bia", "kendoca", { conta_situacao: "suspensa" })],
    };
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(ADMIN),
        [`GET /api/v1/dojos/${A}`]: dojoSemVinculo,
        [`GET /api/v1/dojos/${A}/membros`]: lista,
        "POST /api/v1/admin/usuarios/u-Ana/mfa/reiniciar": [problema(409, "mfa-nao-configurado"), { status: 204 }],
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    // Só na conta ativa: a suspensa tem só a reativação.
    expect(await screen.findAllByRole("button", { name: "Reiniciar a verificação" })).toHaveLength(1);
    await usuario.click(screen.getByRole("button", { name: "Reiniciar a verificação" }));
    const dialogo = screen.getByRole("dialog", { name: "Reiniciar a verificação em duas etapas de Ana?" });
    expect(within(dialogo).getByText(/confirmar a identidade da pessoa/)).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Reiniciar a verificação" }));
    expect(
      await within(dialogo).findByText("A verificação em duas etapas não está ativa nesta conta."),
    ).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Reiniciar a verificação" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(screen.getByRole("status")).toHaveTextContent("A verificação em duas etapas de Ana foi reiniciada.");
    expect(chamadas.filter((c) => c.caminho.endsWith("/mfa/reiniciar"))).toHaveLength(2);
  });

  it("o gestor não vê as ações da conta", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME({
          ...PERFIL,
          vinculos: [{ id: "v", dojo_id: A, dojo_nome: "Dojo Alfa", papel: "gestor", desde: "2026-12-01T10:00:00Z" }],
        }),
        [`GET /api/v1/dojos/${A}`]: { ...dojoSemVinculo, corpo: { ...dojoSemVinculo.corpo, meus_papeis: ["gestor"] } },
        [`GET /api/v1/dojos/${A}/membros`]: {
          status: 200,
          corpo: [membro("Ana", "kendoca", { conta_situacao: null })],
        },
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    expect(await screen.findByRole("button", { name: "Encerrar o vínculo" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Suspender a conta" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Reiniciar a verificação" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Lista de dojos" })).toBeNull();
  });
});
