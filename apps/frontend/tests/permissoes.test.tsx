import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { montarSistema, PERFIL, permissoesPadrao, problema } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const ALUNO = "20000000-0000-0000-0000-000000000002";
const D = `/api/v1/dojos/${A}`;
const DESLIGADA = "Esta função está desligada para o seu perfil.";
const ok = (corpo: unknown) => ({ status: 200, corpo });

/** A pessoa com os papéis dados; `desligadas` tira as permissões do primeiro papel, e `outras`, as dos demais. */
const pessoa = (papeis: string[], desligadas: string[] = [], administrador = false, outras: string[] = desligadas) =>
  ok({
    ...PERFIL,
    administrador,
    vinculos: papeis.map((papel, indice) => ({
      id: `v-${papel}`,
      dojo_id: A,
      dojo_nome: "Dojo Alfa",
      papel,
      desde: "2026-12-01T10:00:00Z",
      permissoes: permissoesPadrao(papel).filter(
        (permissao) => !(indice === 0 ? desligadas : outras).includes(permissao),
      ),
    })),
  });
const base = (papeis: string[], desligadas: string[] = [], administrador = false) => ({
  "GET /api/v1/me": pessoa(papeis, desligadas, administrador) as Parameters<typeof montarSistema>[0][string],
  [`GET ${D}`]: ok({ id: A, nome: "Dojo Alfa", criado_em: "2026-11-01T10:00:00Z", meus_papeis: papeis }),
});
const em = (tela: string) => ({ historico: [`/dojo/${A}${tela}`] });
const MEMBRO = {
  nome: "Ana",
  papel: "kendoca",
  graduacao: null,
  desde: "2026-12-01T10:00:00Z",
  usuario_id: ALUNO,
  vinculo_id: "v1",
  conta_situacao: null,
};

describe("função desligada (#281, etapa 4b; PT5 a PT7)", () => {
  it.each([
    ["convidar", "/convites"],
    ["ver_membros", "/membros"],
    ["ver_membros", "/contas"],
    ["ver_analises", "/analises"],
    ["ver_analises", "/desempenho"],
    ["ver_analises", "/metas"],
    ["ver_analises", "/pareceres"],
  ])("sem %s, o gestor que abre %s pelo endereço vê o aviso, sem chamar a API", async (permissao, tela) => {
    const { chamadas } = await montarSistema(base(["gestor"], [permissao]), em(tela));
    expect(await screen.findByText(DESLIGADA)).toBeInTheDocument();
    expect(chamadas.map((c) => c.caminho).filter((c) => c !== "/api/v1/me" && c !== D)).toEqual([]);
  });

  it("quem nunca teve a função vê outro aviso", async () => {
    await montarSistema(base(["kendoca"]), em("/convites"));
    expect(await screen.findByText("O seu perfil não tem acesso a esta função.")).toBeInTheDocument();
    expect(screen.queryByText(DESLIGADA)).toBeNull();
  });

  it("o gestor sem convidar que também é professor convida só kendocas, sem a lista", async () => {
    const perfil = pessoa(["gestor", "professor"], ["convidar"], false, []);
    const { chamadas } = await montarSistema(
      { ...base(["gestor", "professor"]), "GET /api/v1/me": perfil },
      em("/convites"),
    );
    const papel = await screen.findByLabelText("Perfil");
    expect(
      within(papel)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Kendoca"]);
    expect(chamadas.some((c) => c.caminho.endsWith("/convites"))).toBe(false);
  });

  it("sem gerir membros, a lista é só leitura; o administrador não depende das permissões", async () => {
    const rotas = { [`GET ${D}/membros`]: ok([MEMBRO]) };
    const { unmount } = await montarSistema({ ...base(["gestor"], ["gerir_membros"]), ...rotas }, em("/membros"));
    expect(await screen.findByText("Ana")).toBeInTheDocument();
    expect(within(screen.getByRole("main")).queryByRole("combobox")).toBeNull();
    unmount();
    await montarSistema({ ...base(["gestor"], permissoesPadrao("gestor"), true), ...rotas }, em("/membros"));
    expect(await screen.findByRole("button", { name: "Encerrar o vínculo" })).toBeInTheDocument();
  });

  it("sem ver e-mail, as contas explicam por que ele não aparece", async () => {
    const conta = {
      usuario_id: ALUNO,
      nome: "Ana",
      email: null,
      menor: false,
      papeis: ["kendoca"],
      perfis: [],
      graduacao: null,
      desde: "2026-12-01T10:00:00Z",
    };
    await montarSistema({ ...base(["gestor"], ["ver_email"]), [`GET ${D}/contas`]: ok([conta]) }, em("/contas"));
    expect(await screen.findByText("E-mail oculto")).toBeInTheDocument();
    expect(screen.getByText(/a permissão de ver e-mail está desligada/)).toBeInTheDocument();
  });

  it("sem renomear, a visão geral perde o formulário", async () => {
    await montarSistema(base(["gestor"], ["renomear_dojo"]), em(""));
    expect(await screen.findByRole("button", { name: "Sair do dojo" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Renomear o dojo" })).toBeNull();
  });

  it("sem criar atividades, o sensei não cria, mas ainda cancela a que criou", async () => {
    const atividade = {
      id: "x",
      titulo: "Treino de kata",
      descricao: null,
      data: null,
      criada_por: PERFIL.id,
      autor_nome: "Pessoa Teste",
      criada_em: "2026-12-10T10:00:00Z",
      cancelada_em: null,
    };
    await montarSistema(
      { ...base(["professor"], ["criar_atividades"]), [`GET ${D}/atividades`]: ok([atividade]) },
      em("/atividades"),
    );
    expect(await screen.findByRole("button", { name: "Cancelar" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Criar a atividade" })).toBeNull();
  });

  it.each([
    ["/metas", "metas", "Nova meta"],
    ["/pareceres", "pareceres", "Novo parecer"],
  ])("sem escrever, o sensei só lê %s do aluno", async (tela, rota, formulario) => {
    const usuario = userEvent.setup();
    const recebido = {
      id: "c1",
      pessoa: { id: ALUNO, nome: "Ana", graduacao: null },
      videos: false,
      concedido_em: "2026-12-10T10:00:00Z",
      revogado_em: null,
    };
    await montarSistema(
      {
        ...base(["professor"], ["escrever_metas"]),
        [`GET ${D}/compartilhamentos/recebidos`]: ok([recebido]),
        [`GET ${D}/${rota}`]: ok([]),
      },
      em(tela),
    );
    await usuario.selectOptions(await screen.findByLabelText("Aluno"), ALUNO);
    expect(await screen.findByText(/^Nenhum/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: formulario })).toBeNull();
  });

  it("sem ver análises, o sensei que também é kendoca fica com o próprio, sem a escolha do aluno", async () => {
    const papeis = ["professor", "kendoca"];
    const rotas = {
      ...base(papeis, ["ver_analises"]),
      [`GET ${D}/historico`]: ok([]),
      [`GET ${D}/metas`]: ok([]),
      [`GET ${D}/pareceres`]: ok([]),
    };
    for (const [tela, pronto] of [
      ["/analises", /Nenhuma análise ainda/],
      ["/desempenho", /Nenhuma análise no período/],
      ["/metas", /^Nenhuma meta/],
      ["/pareceres", /^Nenhum parecer/],
    ] as const) {
      const { chamadas, unmount } = await montarSistema(rotas, em(tela));
      expect(await screen.findByText(pronto)).toBeInTheDocument();
      expect(chamadas.some((c) => c.caminho.endsWith("/recebidos"))).toBe(false);
      expect(screen.queryByText(DESLIGADA)).toBeNull();
      unmount();
    }
    // O endereço com o aluno, guardado de antes, não chega à API.
    const { chamadas } = await montarSistema(rotas, em(`/analises?aluno=${ALUNO}`));
    expect(await screen.findByText(DESLIGADA)).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho.endsWith("/historico"))).toBe(false);
  });

  it("o endereço de uma análise, recusado pelo servidor, também diz que a função está desligada", async () => {
    const analise = `${D}/analises/${ALUNO}`;
    const recusa = { [`GET ${analise}`]: problema(403, "sem-permissao") };
    const tela = em(`/analises/${ALUNO}`);
    const { unmount } = await montarSistema({ ...base(["professor"], ["ver_analises"]), ...recusa }, tela);
    expect(await screen.findByText(DESLIGADA)).toBeInTheDocument();
    unmount();
    await montarSistema({ ...base(["professor"]), ...recusa }, tela);
    expect(await screen.findByText("Sem permissão para esta ação.")).toBeInTheDocument();
    expect(screen.queryByText(DESLIGADA)).toBeNull();
  });

  it("início e compartilhamentos recebidos acompanham", async () => {
    const { unmount } = await montarSistema(base(["professor"], ["ver_analises"]));
    const abrir = await screen.findByRole("link", { name: "Abrir dojo" });
    expect(abrir).toBeInTheDocument();
    expect(within(screen.getByRole("main")).queryByRole("link", { name: "Desempenho" })).toBeNull();
    unmount();
    const { chamadas } = await montarSistema(
      { ...base(["professor"], ["ver_analises"]), "GET /api/v1/responsaveis/menores": ok([]) },
      { historico: ["/conta/compartilhamentos"] },
    );
    expect(await screen.findByText(DESLIGADA)).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho.endsWith("/recebidos"))).toBe(false);
  });

  it("desligada com a tela aberta: a recusa atualiza o menu e a tela, ao agir e ao consultar (PT7)", async () => {
    const usuario = userEvent.setup();
    // O administrador desliga a função só no momento da ação: até ali, o perfil ainda a mostra ligada.
    let desligou = false;
    const recusar = () => {
      desligou = true;
      return problema(403, "sem-permissao");
    };
    const { unmount } = await montarSistema(
      {
        ...base(["professor"]),
        "GET /api/v1/me": () => pessoa(["professor"], desligou ? ["convidar"] : []),
        [`POST ${D}/convites`]: recusar,
      },
      em("/convites"),
    );
    await usuario.type(await screen.findByLabelText("E-mail"), "ana@exemplo.invalid");
    await usuario.click(screen.getByRole("button", { name: "Enviar o convite" }));
    expect(await screen.findByText(DESLIGADA)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Convites" })).toBeNull();
    unmount();

    desligou = false;
    const { chamadas } = await montarSistema(
      {
        ...base(["gestor"]),
        "GET /api/v1/me": () => pessoa(["gestor"], desligou ? ["ver_membros"] : []),
        [`GET ${D}/membros`]: recusar,
      },
      em("/membros"),
    );
    expect(await screen.findByText(DESLIGADA)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "Membros" })).toBeNull();
    });
    // Uma recusa só: a tela não fica consultando de novo.
    expect(chamadas.filter((c) => c.caminho.endsWith("/membros"))).toHaveLength(1);
  });
});
