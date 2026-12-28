/** Perfis criados pelo administrador nas telas (#281, etapa 4c-2; PN1 a PN9). */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { components } from "../src/api/esquema";
import { type Chamada, montarSistema, PERFIL, permissoesPadrao, problema } from "./apoio";

type Perfil = components["schemas"]["PerfilAcessoSaida"];
const A = "10000000-0000-0000-0000-00000000000a";
const API = "/api/v1/admin/perfis";
const DOJO = `/api/v1/dojos/${A}`;
const EXIGE: Partial<Record<string, string>> = { revisar_golpes: "ver_analises", escrever_metas: "ver_analises" };
const ok = (corpo: unknown) => ({ status: 200, corpo });

const perfil = (id: string, nome: string, papel: "professor" | "gestor", extra: Partial<Perfil> = {}) =>
  ({
    id,
    nome,
    papel_base: papel,
    sistema: false,
    pessoas: 0,
    convites: 0,
    permissoes: permissoesPadrao(papel)
      .sort()
      .map((permissao) => ({
        permissao,
        ligada: true,
        vale: true,
        exige: EXIGE[permissao] ?? null,
        alterada_em: null,
      })),
    ...extra,
  }) as Perfil;
const ORIGINAIS = [
  perfil("s", "Sensei", "professor", { sistema: true }),
  perfil("g", "Gestor", "gestor", { sistema: true }),
];
const AUXILIAR = perfil("aux", "Sensei auxiliar", "professor");
const resumo = ({ id, nome, papel_base }: Perfil) => ({ id, nome, papel_base });

const dialogo = () => within(screen.getByRole("dialog"));
const corpos = (chamadas: Chamada[], metodo: string) => chamadas.filter((c) => c.metodo === metodo).map((c) => c.corpo);

describe("administrar os perfis criados", () => {
  async function abrir(criados: Perfil[], rotas: Parameters<typeof montarSistema>[0] = {}) {
    const usuario = userEvent.setup();
    const tela = await montarSistema(
      {
        "GET /api/v1/me": ok({ ...PERFIL, administrador: true }),
        [`GET ${API}`]: ok([...ORIGINAIS, ...criados]),
        ...rotas,
      },
      { historico: ["/admin/perfis"] },
    );
    await screen.findByRole("heading", { name: "Perfis criados" });
    return { usuario, ...tela };
  }
  const cartao = (nome: string) =>
    within(screen.getByText(nome, { selector: "summary span" }).closest<HTMLElement>("details") ?? document.body);

  it("cria com tudo desligado, avisa a dependência e confirma antes de enviar (PN2 e PN3)", async () => {
    const { usuario, chamadas } = await abrir([], {
      [`POST ${API}`]: [problema(409, "nome-de-perfil-indisponivel"), { status: 201, corpo: AUXILIAR }],
    });
    expect(screen.getByText("Nenhum perfil criado.")).toBeInTheDocument();
    const criar = screen.getByRole("button", { name: "Criar o perfil" });
    expect(criar).toBeDisabled();
    const caixas = () => screen.getAllByRole("checkbox");
    expect(caixas()).toHaveLength(6);
    for (const caixa of caixas()) {
      expect(caixa).not.toBeChecked();
    }
    // Trocar a origem desmarca tudo.
    await usuario.click(screen.getByRole("checkbox", { name: "Convidar pessoas" }));
    await usuario.selectOptions(screen.getByLabelText("Origem"), "gestor");
    expect(caixas()).toHaveLength(7);
    expect(screen.getByRole("checkbox", { name: "Convidar pessoas" })).not.toBeChecked();
    await usuario.selectOptions(screen.getByLabelText("Origem"), "professor");

    await usuario.click(screen.getByRole("checkbox", { name: "Revisar golpes" }));
    expect(screen.getByText("Sem efeito: exige “Ver análises e desempenho”.")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Ver análises e desempenho" })).not.toBeChecked();
    await usuario.click(screen.getByRole("checkbox", { name: "Ver análises e desempenho" }));
    expect(screen.queryByText("Sem efeito: exige “Ver análises e desempenho”.")).toBeNull();

    await usuario.type(screen.getByLabelText("Nome do perfil"), " Sensei auxiliar ");
    await usuario.click(criar);
    expect(dialogo().getByRole("heading", { name: "Criar o perfil “Sensei auxiliar”?" })).toBeVisible();
    expect(
      dialogo().getByText(/^Permissões ligadas: Revisar golpes; Ver análises e desempenho\. Ninguém recebe/),
    ).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Criar o perfil" }));
    expect(await dialogo().findByText(/Já existe um perfil com este nome/)).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Criar o perfil" }));
    expect(await screen.findByText("Perfil “Sensei auxiliar” criado.")).toBeInTheDocument();
    expect(corpos(chamadas, "POST").at(-1)).toEqual({
      nome: "Sensei auxiliar",
      papel_base: "professor",
      permissoes: ["revisar_golpes", "ver_analises"],
    });
    expect(screen.queryByText("Nenhum perfil criado.")).toBeNull();
    expect(screen.getByText("Origem: Sensei; nenhuma pessoa, nenhum convite pendente.")).toBeInTheDocument();
    expect(screen.getByLabelText("Nome do perfil")).toHaveValue("");
  });

  it("sem nenhuma permissão, a confirmação diz isso", async () => {
    const { usuario } = await abrir([]);
    await usuario.type(screen.getByLabelText("Nome do perfil"), "Vazio");
    await usuario.click(screen.getByRole("button", { name: "Criar o perfil" }));
    expect(dialogo().getByText(/^Ele começa sem nenhuma permissão\./)).toBeVisible();
  });

  it("desliga uma permissão só do perfil criado, com o texto dele", async () => {
    const mudado = {
      ...AUXILIAR,
      permissoes: AUXILIAR.permissoes.map((p) =>
        p.permissao === "convidar" ? { ...p, ligada: false, vale: false } : p,
      ),
    };
    const { usuario, chamadas } = await abrir([AUXILIAR], {
      [`PUT ${API}/aux/permissoes/convidar`]: ok(mudado),
    });
    await usuario.click(screen.getByText("Sensei auxiliar"));
    const nome = "Sensei auxiliar: Convidar pessoas";
    expect(cartao("Sensei auxiliar").getAllByText("Só kendocas")).toHaveLength(1);
    await usuario.click(screen.getByRole("switch", { name: nome }));
    expect(dialogo().getByText(/^Quem tem o perfil “Sensei auxiliar” perde esta permissão/)).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Desligar" }));
    await waitFor(() => {
      expect(screen.getByRole("switch", { name: nome })).not.toBeChecked();
    });
    expect(screen.getByRole("switch", { name: "Sensei: Convidar pessoas" })).toBeChecked();
    expect(corpos(chamadas, "PUT")).toEqual([{ ligada: false }]);
  });

  it("renomeia e exclui com confirmação", async () => {
    const { usuario, chamadas } = await abrir([AUXILIAR], {
      [`PATCH ${API}/aux`]: ok({ ...AUXILIAR, nome: "Assistente" }),
      [`DELETE ${API}/aux`]: { status: 204 },
    });
    await usuario.click(screen.getByText("Sensei auxiliar"));
    const renomear = screen.getByRole("button", { name: "Renomear" });
    expect(renomear).toBeDisabled();
    const campo = screen.getByLabelText("Novo nome de Sensei auxiliar");
    await usuario.clear(campo);
    expect(renomear).toBeDisabled();
    await usuario.type(campo, "Assistente");
    await usuario.click(renomear);
    expect(dialogo().getByRole("heading", { name: "Renomear “Sensei auxiliar” para “Assistente”?" })).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Renomear" }));
    expect(await screen.findByText("Assistente")).toBeInTheDocument();
    expect(corpos(chamadas, "PATCH")).toEqual([{ nome: "Assistente" }]);

    await usuario.click(screen.getByRole("button", { name: "Excluir o perfil" }));
    await usuario.click(dialogo().getByRole("button", { name: "Excluir o perfil" }));
    expect(await screen.findByText("Nenhum perfil criado.")).toBeInTheDocument();
  });

  it("em uso, não exclui e diz por quê; se passou a ter uso com a tela aberta, relê as contagens (PN4)", async () => {
    const usado = perfil("sec", "Secretaria", "gestor", { pessoas: 1, convites: 2 });
    const { usuario } = await abrir([], {
      [`GET ${API}`]: [ok([...ORIGINAIS, AUXILIAR, usado]), ok([...ORIGINAIS, { ...AUXILIAR, pessoas: 1 }, usado])],
      [`DELETE ${API}/aux`]: problema(409, "perfil-em-uso"),
    });
    await usuario.click(screen.getByText("Secretaria"));
    await usuario.click(screen.getByText("Sensei auxiliar"));
    expect(screen.getByText("Origem: Gestor; 1 pessoa, 2 convites pendentes.")).toBeInTheDocument();
    expect(cartao("Secretaria").getByRole("button", { name: "Excluir o perfil" })).toBeDisabled();
    expect(cartao("Secretaria").getByText(/^Para excluir, troque antes/)).toBeInTheDocument();
    await usuario.click(cartao("Sensei auxiliar").getByRole("button", { name: "Excluir o perfil" }));
    await usuario.click(dialogo().getByRole("button", { name: "Excluir o perfil" }));
    expect(await dialogo().findByRole("alert")).toHaveTextContent(/Há pessoas ou convites pendentes/);
    expect(await screen.findByText("Origem: Sensei; 1 pessoa, nenhum convite pendente.")).toBeInTheDocument();
  });
});

describe("atribuir no dojo (PN5 a PN7 e PN9)", () => {
  const vinculo = (papel: string, derivado: Perfil | null = null) => ({
    id: `v-${papel}`,
    dojo_id: A,
    dojo_nome: "Dojo Alfa",
    papel,
    perfil: derivado === null ? null : resumo(derivado),
    desde: "2026-12-01T10:00:00Z",
  });
  const rotasDe = (...vinculos: ReturnType<typeof vinculo>[]) => ({
    "GET /api/v1/me": ok({ ...PERFIL, vinculos }),
    [`GET ${DOJO}`]: ok({
      id: A,
      nome: "Dojo Alfa",
      criado_em: "2026-11-01T10:00:00Z",
      meus_papeis: vinculos.map((v) => v.papel),
    }),
  });
  const membro = (nome: string, papel: string, derivado: Perfil | null = null, usuario = `u-${nome}`) => ({
    nome,
    graduacao: null,
    papel,
    perfil: derivado === null ? null : resumo(derivado),
    vinculo_id: `vm-${nome}`,
    usuario_id: usuario,
    desde: "2026-12-01T10:00:00Z",
  });
  const SECRETARIA = perfil("sec", "Secretaria", "gestor");
  const atribuivel = (p: Perfil) => ({ ...resumo(p), sistema: p.sistema });
  const opcoes = (campo: HTMLElement) =>
    within(campo)
      .getAllByRole("option")
      .map((o) => o.textContent);
  const item = (nome: string) => within(screen.getByText(nome).closest<HTMLElement>("li") ?? document.body);

  it("convida com o perfil criado; o que saiu da lista precisa ser escolhido de novo", async () => {
    const usuario = userEvent.setup();
    const lista = [...ORIGINAIS, AUXILIAR].map(atribuivel);
    const { chamadas } = await montarSistema(
      {
        ...rotasDe(vinculo("gestor")),
        [`GET ${DOJO}/perfis`]: [ok(lista), ok(lista.slice(0, 2))],
        [`GET ${DOJO}/convites`]: ok([]),
        [`POST ${DOJO}/convites`]: [
          { status: 202, corpo: { id: "c", status: "ok" } },
          problema(422, "perfil-invalido"),
        ],
      },
      { historico: [`/dojo/${A}/convites`] },
    );
    const campo = await screen.findByLabelText("Perfil");
    const derivado = "Sensei auxiliar (origem: Sensei)";
    await waitFor(() => {
      expect(opcoes(campo)).toEqual(["Kendoca", "Sensei", "Gestor", derivado]);
    });
    const convidar = async () => {
      // O user-event guarda o valor de antes do reset() do formulário.
      await usuario.clear(screen.getByLabelText("E-mail"));
      await usuario.type(screen.getByLabelText("E-mail"), "ana@exemplo.invalid");
      await usuario.selectOptions(campo, derivado);
      await usuario.click(screen.getByRole("button", { name: "Enviar o convite" }));
    };
    await convidar();
    expect(await screen.findByText("Convite enviado para ana@exemplo.invalid.")).toBeInTheDocument();
    expect(campo).toHaveValue("kendoca");
    expect(screen.getByLabelText("E-mail")).toHaveValue("");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Enviar o convite" })).toBeEnabled();
    });
    await convidar();
    expect(await screen.findByText(/não existe mais ou não serve/)).toBeInTheDocument();
    await waitFor(() => {
      expect(opcoes(campo)).toEqual(["Escolha um perfil", "Kendoca", "Sensei", "Gestor"]);
    });
    expect(campo).toHaveValue("");
    await usuario.click(screen.getByRole("button", { name: "Enviar o convite" }));
    const corpo = { email: "ana@exemplo.invalid", papel: "professor", perfil_id: "aux" };
    expect(corpos(chamadas, "POST")).toEqual([corpo, corpo]);
  });

  it("a lista de convites mostra o perfil, e só tem Revogar no que a pessoa pode cancelar (PN9)", async () => {
    const convite = (id: string, papel: string, derivado: Perfil | null, pode_revogar: boolean) => ({
      id,
      email: `${id}@exemplo.invalid`,
      papel,
      perfil: derivado === null ? null : resumo(derivado),
      situacao: "pendente",
      criado_em: "2026-12-01T10:00:00Z",
      expira_em: "2026-12-08T10:00:00Z",
      pode_revogar,
    });
    await montarSistema(
      {
        ...rotasDe(vinculo("gestor", SECRETARIA)),
        [`GET ${DOJO}/convites`]: ok([
          convite("um", "gestor", null, false),
          convite("dois", "professor", AUXILIAR, true),
        ]),
      },
      { historico: [`/dojo/${A}/convites`] },
    );
    expect(await screen.findByText(/^Gestor, pendente\./)).toBeInTheDocument();
    expect(screen.getByText(/^Sensei auxiliar \(origem: Sensei\), pendente\./)).toBeInTheDocument();
    expect(item("um@exemplo.invalid").queryByRole("button", { name: "Revogar" })).toBeNull();
    expect(item("dois@exemplo.invalid").getByRole("button", { name: "Revogar" })).toBeInTheDocument();
    // O nome do próprio perfil aparece no cabeçalho do dojo.
    expect(screen.getByText("Secretaria (origem: Gestor)")).toBeInTheDocument();
  });

  it("troca pelo perfil criado; sem poder atribuir o de alguém, não há ações nele, salvo o próprio (PN6)", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotasDe(vinculo("gestor", SECRETARIA)),
        [`GET ${DOJO}/perfis`]: ok([AUXILIAR, SECRETARIA].map(atribuivel)),
        [`GET ${DOJO}/membros`]: ok([
          membro("Ana", "professor", AUXILIAR),
          membro("Bia", "gestor"),
          membro("Eu", "professor", null, PERFIL.id),
        ]),
        [`PATCH ${DOJO}/vinculos/vm-Ana`]: ok({}),
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    const campo = await screen.findByLabelText("Novo perfil de Ana");
    expect(opcoes(campo)).toEqual(["Kendoca", "Sensei auxiliar (origem: Sensei)", "Secretaria (origem: Gestor)"]);
    expect(campo).toHaveValue("aux");
    expect(item("Ana").getByRole("button", { name: "Trocar o perfil" })).toBeDisabled();
    expect(item("Bia").queryByRole("button", { name: "Trocar o perfil" })).toBeNull();
    expect(item("Bia").queryByRole("button", { name: "Encerrar o vínculo" })).toBeNull();
    expect(item("Eu").queryByRole("button", { name: "Trocar o perfil" })).toBeNull();
    expect(item("Eu").getByRole("button", { name: "Encerrar o vínculo" })).toBeInTheDocument();

    await usuario.selectOptions(campo, "sec");
    await usuario.click(item("Ana").getByRole("button", { name: "Trocar o perfil" }));
    expect(
      dialogo().getByRole("heading", { name: "Trocar o perfil de Ana para Secretaria (origem: Gestor)?" }),
    ).toBeVisible();
    await usuario.click(dialogo().getByRole("button", { name: "Trocar o perfil" }));
    await waitFor(() => {
      expect(corpos(chamadas, "PATCH")).toEqual([{ papel: "gestor", perfil_id: "sec" }]);
    });
  });

  it("sem a lista de perfis, os membros aparecem, sem as trocas, com nova tentativa", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...rotasDe(vinculo("gestor")),
        [`GET ${DOJO}/perfis`]: [problema(503, "banco-nao-configurado"), ok(ORIGINAIS.map(atribuivel))],
        [`GET ${DOJO}/membros`]: ok([membro("Ana", "kendoca")]),
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    const tentar = await screen.findByRole("button", { name: "Tentar de novo" });
    expect(await screen.findByText("Ana")).toBeInTheDocument();
    expect(screen.queryByLabelText("Novo perfil de Ana")).toBeNull();
    await usuario.click(tentar);
    expect(await screen.findByLabelText("Novo perfil de Ana")).toBeInTheDocument();
  });

  it("início e contas dizem o perfil criado (PN7)", async () => {
    await montarSistema(rotasDe(vinculo("professor", AUXILIAR)));
    expect(await screen.findByText("Sensei auxiliar (origem: Sensei) desde 1 de dezembro de 2026")).toBeInTheDocument();
  });

  it("as contas do dojo juntam os papéis e os perfis", async () => {
    await montarSistema(
      {
        ...rotasDe(vinculo("gestor")),
        [`GET ${DOJO}/contas`]: ok([
          {
            usuario_id: "u",
            nome: "Ana",
            email: null,
            menor: false,
            graduacao: null,
            papeis: ["kendoca", "professor"],
            perfis: [resumo(AUXILIAR)],
            desde: "2026-12-01T10:00:00Z",
          },
        ]),
      },
      { historico: [`/dojo/${A}/contas`] },
    );
    expect(await screen.findByText("Kendoca, Sensei auxiliar (origem: Sensei)")).toBeInTheDocument();
  });
});
