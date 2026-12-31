import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import ACOES from "../src/acoes-da-auditoria.json";
import type { components } from "../src/api/esquema";
import pt from "../src/locales/pt-BR/sistema.json";
import { type Chamada, local, montarSistema, PERFIL, problema } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const B = "10000000-0000-0000-0000-00000000000b";
const PESSOA = "20000000-0000-0000-0000-000000000001";
const TRILHA = "/api/v1/admin/auditoria";
const ok = (corpo: unknown) => ({ status: 200, corpo });
const ADMIN = ok({ ...PERFIL, administrador: true });
type Registro = components["schemas"]["AuditoriaPlataformaSaida"];

const registro = (n: number, extra: Partial<Registro> = {}): Registro => ({
  id: `00000000-0000-0000-0000-${String(n).padStart(12, "0")}`,
  em: new Date(Date.UTC(2026, 11, 10, 12, 0, 0) - n * 60_000).toISOString(),
  acao: "convite.criado",
  ator_id: PESSOA,
  ator_nome: "Ana",
  dojo_id: A,
  dojo_nome: "Dojo Alfa",
  alvo_tipo: "convite",
  alvo_id: null,
  alvo_nome: null,
  ...extra,
});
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
  chamadas.filter((c) => c.caminho === TRILHA).map((c) => Object.fromEntries(new URLSearchParams(c.consulta)));

async function abrir(
  trilha: Parameters<typeof montarSistema>[0][string],
  endereco = "/admin/auditoria",
  dojos: typeof trilha = DOJOS,
) {
  const usuario = userEvent.setup();
  const tela = await montarSistema(
    { "GET /api/v1/me": ADMIN, "GET /api/v1/admin/dojos": dojos, [`GET ${TRILHA}`]: trilha },
    { historico: [endereco] },
  );
  return { usuario, ...tela };
}

describe("auditoria da plataforma (#281, etapa 3b)", () => {
  it("a mudança de permissão diz qual e de que perfil, com o nome que veio do servidor (PT9)", async () => {
    const mudanca = (n: number, alvo_nome: string | null) =>
      registro(n, {
        acao: "plataforma.permissao_desligada",
        dojo_id: null,
        dojo_nome: null,
        alvo_tipo: "permissao_convidar",
        alvo_id: B,
        alvo_nome,
      });
    const criado = { acao: "plataforma.perfil_criado", alvo_tipo: "perfil_acesso", alvo_id: B, alvo_nome: "Auxiliar" };
    await abrir(ok([mudanca(1, "Sensei"), mudanca(2, "Sensei auxiliar"), mudanca(3, null), registro(4, criado)]));
    expect(await screen.findByText("Permissão: convidar (Sensei)")).toBeInTheDocument();
    expect(screen.getByText("Permissão: convidar (Sensei auxiliar)")).toBeInTheDocument();
    expect(screen.getByText("Permissão: convidar")).toBeInTheDocument();
    expect(screen.getByText("Auxiliar")).toBeInTheDocument();
  });

  it("toda ação da lista tem nome, e todo nome tem ação (AV6)", () => {
    expect(Object.keys(pt.auditoria.acoes).sort()).toEqual(Object.values(ACOES).flat().sort());
    expect(Object.keys(pt.auditoria.grupos).sort()).toEqual(Object.keys(ACOES).sort());
  });

  it("quem não é administrador vê sem acesso, sem chamar a API", async () => {
    const { chamadas } = await montarSistema({ "GET /api/v1/me": ok(PERFIL) }, { historico: ["/admin/auditoria"] });
    expect(await screen.findByRole("heading", { name: "Sem acesso à administração" })).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho.startsWith("/api/v1/admin"))).toBe(false);
  });

  it("mostra ação, quem fez, dojo e alvo, com textos neutros quando não há nome (AV3)", async () => {
    await abrir(
      ok([
        registro(1),
        registro(2, { acao: "plataforma.conta_suspensa", alvo_tipo: "usuario", alvo_id: B, alvo_nome: "Bia" }),
        registro(3, {
          acao: "identidade.login_recusado",
          ator_id: null,
          ator_nome: null,
          dojo_id: null,
          dojo_nome: null,
          alvo_tipo: null,
        }),
        registro(4, { acao: "acao.nova", alvo_tipo: "tipo_novo" }),
        registro(5, { acao: "privacidade.conta_excluida", alvo_tipo: "usuario", alvo_id: B }),
        registro(6, { acao: "plataforma.validade_mfa_alterada", alvo_tipo: "validade_mfa_48h" }),
      ]),
    );
    expect(await screen.findByText("Registros na lista: 6")).toBeInTheDocument();
    const linhas = within(screen.getByRole("table", { name: "Auditoria" }))
      .getAllByRole("row")
      .slice(1);
    const celula = (n: number) => within(linhas[n]);
    expect(celula(0).getByRole("rowheader", { name: "Convite enviado" })).toBeInTheDocument();
    expect(celula(0).getByText("Ana")).toBeInTheDocument();
    expect(celula(0).getByText("Dojo Alfa")).toBeInTheDocument();
    expect(celula(0).getByText("Convite")).toBeInTheDocument();
    expect(celula(1).getByText("Conta suspensa pela administração")).toBeInTheDocument();
    expect(celula(1).getByText("Bia")).toBeInTheDocument();
    expect(celula(2).getByText("Sistema ou conta não identificada")).toBeInTheDocument();
    expect(celula(2).getByText("Fora de um dojo")).toBeInTheDocument();
    expect(celula(2).getByText("Sem alvo")).toBeInTheDocument();
    // Uma ação ou um alvo que a tela não conhece aparece pelo identificador.
    expect(celula(3).getByText("acao.nova")).toBeInTheDocument();
    expect(celula(3).getByText("tipo_novo")).toBeInTheDocument();
    expect(celula(4).getByText("Conta não identificada")).toBeInTheDocument();
    expect(celula(5).getByText("Validade do código de verificação alterada")).toBeInTheDocument();
    expect(celula(5).getByText("Validade do código: 48 horas")).toBeInTheDocument();
  });

  it("só consulta ao filtrar; o grupo reduz as ações, e Limpar volta ao começo (AV4)", async () => {
    const { usuario, chamadas } = await abrir(ok([registro(1)]));
    await screen.findByText("Registros na lista: 1");
    await screen.findByRole("option", { name: "Dojo Alfa" });
    expect(consultas(chamadas)).toEqual([{ limite: "50" }]);

    await usuario.type(screen.getByLabelText("Desde"), "2026-12-01");
    await usuario.type(screen.getByLabelText("Até"), "2026-12-10");
    await usuario.selectOptions(screen.getByLabelText("Ação"), "vinculo.criado");
    await usuario.selectOptions(screen.getByLabelText("Grupo"), "dojos");
    // A ação é do grupo: continua escolhida.
    expect(screen.getByLabelText("Ação")).toHaveValue("vinculo.criado");
    expect(screen.queryByRole("option", { name: "Entrada na conta" })).toBeNull();
    await usuario.selectOptions(screen.getByLabelText("Dojo"), "Dojo Alfa");
    expect(consultas(chamadas)).toHaveLength(1);
    await usuario.click(screen.getByRole("button", { name: "Filtrar" }));
    await waitFor(() => {
      expect(consultas(chamadas).at(-1)).toEqual({
        limite: "50",
        desde: new Date("2026-12-01T00:00:00").toISOString(),
        ate: new Date("2026-12-11T00:00:00").toISOString(),
        grupo: "dojos",
        acao: "vinculo.criado",
        dojo_id: A,
      });
    });

    // De outro grupo, a ação sai do filtro.
    await usuario.selectOptions(screen.getByLabelText("Grupo"), "acesso");
    expect(screen.getByLabelText("Ação")).toHaveValue("");
    await usuario.clear(screen.getByLabelText("Desde"));
    await usuario.clear(screen.getByLabelText("Até"));
    await usuario.selectOptions(screen.getByLabelText("Dojo"), "Fora de um dojo");
    await usuario.click(screen.getByRole("button", { name: "Filtrar" }));
    await waitFor(() => {
      expect(consultas(chamadas).at(-1)).toEqual({ limite: "50", grupo: "acesso", sem_dojo: "true" });
    });

    await usuario.click(screen.getByRole("button", { name: "Limpar" }));
    expect(screen.getByLabelText("Grupo")).toHaveValue("");
    expect(screen.getByLabelText("Dojo")).toHaveValue("");
    expect(await screen.findByText("Registros na lista: 1")).toBeInTheDocument();
  });

  it("carrega mais pelo cursor do último registro", async () => {
    const cheia = Array.from({ length: 50 }, (_, i) => registro(i + 1));
    const { usuario, chamadas } = await abrir([ok(cheia), ok([registro(51)])]);
    expect(await screen.findByText("Registros na lista: 50. Há mais.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Carregar mais" }));
    expect(await screen.findByText("Registros na lista: 51")).toBeInTheDocument();
    expect(consultas(chamadas).at(-1)).toEqual({ limite: "50", antes: cheia[49]?.em, antes_id: cheia[49]?.id });
  });

  it("lista vazia, falha com nova tentativa e falha só na lista de dojos", async () => {
    const { usuario } = await abrir(
      [problema(400, "requisicao-invalida"), ok([])],
      "/admin/auditoria",
      problema(400, "outro"),
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhum registro encontrado.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("Não foi possível carregar a lista de dojos deste filtro.")).toBeInTheDocument();
  });

  it("o filtro de pessoa vem do endereço, mostra o nome e pode ser retirado (AV5)", async () => {
    const { usuario, chamadas, roteador } = await abrir(
      [ok([registro(1)]), ok([registro(1, { acao: "meta.criada" })]), ok([registro(1), registro(2)])],
      `/admin/auditoria?pessoa=${PESSOA}`,
    );
    expect(await screen.findByText("Só o que a conta de Ana fez e o que foi feito nela.")).toBeInTheDocument();
    expect(consultas(chamadas)).toEqual([{ limite: "50", pessoa_id: PESSOA }]);
    // Os outros filtros somam com o da pessoa.
    await usuario.selectOptions(screen.getByLabelText("Ação"), "meta.criada");
    await usuario.click(screen.getByRole("button", { name: "Filtrar" }));
    await screen.findByRole("rowheader", { name: "Meta criada" });
    expect(consultas(chamadas).at(-1)).toEqual({ limite: "50", acao: "meta.criada", pessoa_id: PESSOA });
    await usuario.click(screen.getByRole("button", { name: "Mostrar todas as pessoas" }));
    expect(await screen.findByText("Registros na lista: 2")).toBeInTheDocument();
    expect(consultas(chamadas).at(-1)).toEqual({ limite: "50", acao: "meta.criada" });
    expect(local(roteador)).toBe("/admin/auditoria");
  });

  it("o nome da pessoa também vem do alvo; sem ele, o aviso é neutro", async () => {
    const alvo = await abrir(
      ok([registro(1, { ator_id: null, ator_nome: null, alvo_tipo: "usuario", alvo_id: PESSOA, alvo_nome: "Bia" })]),
      `/admin/auditoria?pessoa=${PESSOA}`,
    );
    expect(await screen.findByText("Só o que a conta de Bia fez e o que foi feito nela.")).toBeInTheDocument();
    alvo.unmount();
    await abrir(ok([]), `/admin/auditoria?pessoa=${PESSOA}`);
    expect(await screen.findByText("Só o que a conta escolhida fez e o que foi feito nela.")).toBeInTheDocument();
  });

  it("um identificador inválido no endereço é ignorado", async () => {
    const { chamadas } = await abrir(ok([]), "/admin/auditoria?pessoa=ana@exemplo.invalid&dojo=x");
    await screen.findByText("Nenhum registro encontrado.");
    expect(consultas(chamadas)).toEqual([{ limite: "50" }]);
  });
});

describe("endereço antigo, dentro do dojo (AU9 e AV7)", () => {
  const dojo = (id: string, nome: string, papeis: string[]) => ({
    [`GET /api/v1/dojos/${id}`]: ok({ id, nome, criado_em: "2026-12-01T10:00:00Z", meus_papeis: papeis }),
  });

  it("leva o administrador à tela nova, filtrada pelo dojo, mesmo fora da lista do filtro", async () => {
    const { chamadas, roteador } = await montarSistema(
      {
        "GET /api/v1/me": ADMIN,
        "GET /api/v1/admin/dojos": DOJOS,
        [`GET ${TRILHA}`]: ok([]),
        ...dojo(B, "Dojo Beta", []),
      },
      { historico: [`/dojo/${B}/auditoria`] },
    );
    await screen.findByText("Nenhum registro encontrado.");
    expect(local(roteador)).toBe(`/admin/auditoria?dojo=${B}`);
    expect(consultas(chamadas)).toEqual([{ limite: "50", dojo_id: B }]);
    expect(screen.getByLabelText("Dojo")).toHaveValue(B);
    expect(screen.getByRole("option", { name: "Dojo selecionado" })).toBeInTheDocument();
  });

  it("o gestor vê sem acesso, sem o item no menu e sem chamar a API (AU2)", async () => {
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ok({
          ...PERFIL,
          vinculos: [{ id: "v", dojo_id: A, dojo_nome: "Dojo Alfa", papel: "gestor", desde: "2026-12-01T10:00:00Z" }],
        }),
        ...dojo(A, "Dojo Alfa", ["gestor"]),
      },
      { historico: [`/dojo/${A}/auditoria`] },
    );
    expect(await screen.findByRole("heading", { name: "Sem acesso à administração" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Auditoria" })).toBeNull();
    expect(chamadas.some((c) => c.caminho.includes("auditoria"))).toBe(false);
  });
});
