import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { dojosDoPerfil } from "../src/dojos";
import { guardarToken, lerToken, VALIDADE_MS } from "../src/link-guardado";
import { local, montarSistema, PERFIL, problema } from "./apoio";

const DOJO_A = "10000000-0000-0000-0000-00000000000a";
const DOJO_B = "10000000-0000-0000-0000-00000000000b";
const MENOR = "20000000-0000-0000-0000-000000000001";

const vinculo = (dojo: string, nome: string, papel: string) => ({
  id: `${dojo}-${papel}`,
  dojo_id: dojo,
  dojo_nome: nome,
  papel,
  desde: "2026-12-01T10:00:00Z",
});

const PERFIL_KENDOCA = { ...PERFIL, vinculos: [vinculo(DOJO_A, "Dojo Alfa", "kendoca")] };
const PERFIL_MISTO = {
  ...PERFIL,
  vinculos: [vinculo(DOJO_A, "Dojo Alfa", "kendoca"), vinculo(DOJO_B, "Dojo Beta", "professor")],
};

const TERMOS = [
  {
    chave: "servico",
    publico: "titular",
    versao: "v1",
    titulo: "Termo de serviço",
    texto: "Texto do serviço",
    rascunho: true,
  },
  {
    chave: "treino",
    publico: "titular",
    versao: "v1",
    titulo: "Termo de treino",
    texto: "Texto do treino",
    rascunho: true,
  },
  {
    chave: "servico",
    publico: "responsavel",
    versao: "v1",
    titulo: "Serviço do menor",
    texto: "Texto",
    rascunho: true,
  },
  { chave: "treino", publico: "responsavel", versao: "v1", titulo: "Treino do menor", texto: "Texto", rascunho: true },
];

const consentimento = (finalidade: string, extra: Record<string, unknown> = {}) => ({
  id: `c-${finalidade}`,
  dojo_id: DOJO_A,
  finalidade,
  versao_termo: "v1",
  pelo_responsavel: false,
  concedido_em: "2026-12-02T10:00:00Z",
  revogado_em: null,
  ...extra,
});

const ME = (perfil: unknown = PERFIL_KENDOCA) => ({ status: 200, corpo: perfil });
const SEM_MENORES = { status: 200, corpo: [] };

afterEach(() => {
  window.sessionStorage.clear();
});

describe("apoio da conta", () => {
  it("dojosDoPerfil junta os papéis por dojo e filtra", () => {
    const perfil = { ...PERFIL_MISTO, vinculos: [...PERFIL_MISTO.vinculos, vinculo(DOJO_A, "Dojo Alfa", "gestor")] };
    expect(dojosDoPerfil(perfil as never)).toEqual([
      { id: DOJO_A, nome: "Dojo Alfa", papeis: ["kendoca", "gestor"] },
      { id: DOJO_B, nome: "Dojo Beta", papeis: ["professor"] },
    ]);
    expect(dojosDoPerfil(perfil as never, ["professor"]).map((d) => d.id)).toEqual([DOJO_B]);
  });

  it("o token guardado vence em 30 minutos e some se estiver corrompido", () => {
    guardarToken("responsavel", "tok", 1000);
    expect(lerToken("responsavel", 1000 + VALIDADE_MS - 1)).toBe("tok");
    expect(lerToken("responsavel", 1000 + VALIDADE_MS)).toBeNull();
    expect(window.sessionStorage.getItem("senpai.link.responsavel")).toBeNull();
    window.sessionStorage.setItem("senpai.link.convite", "{quebrado");
    expect(lerToken("convite")).toBeNull();
    window.sessionStorage.setItem("senpai.link.convite", JSON.stringify({ token: 1, ate: "x" }));
    expect(lerToken("convite")).toBeNull();
    guardarToken("convite", "outro");
    guardarToken("convite", null);
    expect(lerToken("convite")).toBeNull();
  });
});

const CELULAR = "30000000-0000-4000-8000-000000000001";
const celular = (extra: Record<string, unknown> = {}) => ({
  id: CELULAR,
  nome: "Motorola Edge",
  criado_em: "2026-12-10T10:00:00Z",
  ultimo_uso_em: "2026-12-11T10:00:00Z",
  expira_em: "2027-01-09T10:00:00Z",
  ...extra,
});

describe("perfil", () => {
  const rotas = (extra: Record<string, unknown> = {}) => ({
    "GET /api/v1/me": ME(),
    "GET /api/v1/responsaveis/menores": SEM_MENORES,
    "GET /api/v1/me/celulares": { status: 200, corpo: [] },
    "GET /api/v1/auth/sessoes": {
      status: 200,
      corpo: [
        {
          id: "s1",
          criada_em: "2026-12-10T10:00:00Z",
          ultimo_uso_em: "2026-12-10T11:00:00Z",
          expira_em: "2026-12-11T10:00:00Z",
          atual: true,
        },
        {
          id: "s2",
          criada_em: "2026-12-09T10:00:00Z",
          ultimo_uso_em: "2026-12-09T11:00:00Z",
          expira_em: "2026-12-10T10:00:00Z",
          atual: false,
        },
      ],
    },
    ...extra,
  });

  it("o menu leva à conta, que mostra os dados e as sessões", async () => {
    const usuario = userEvent.setup();
    const { roteador } = await montarSistema(rotas());
    await usuario.click(await screen.findByRole("button", { name: "Conta" }));
    await usuario.click(screen.getByRole("link", { name: "Perfil" }));
    expect(roteador.state.location.pathname).toBe("/conta");
    expect(await screen.findByText("pessoa@exemplo.invalid")).toBeInTheDocument();
    expect(screen.getByText("Ativa")).toBeInTheDocument();
    expect(await screen.findAllByRole("listitem", { name: "" })).not.toHaveLength(0);
    expect(screen.getByText("esta sessão")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Menores" })).toBeNull();
  });

  it("salva o nome; a graduação só aparece, atribuída pelo gestor (#173)", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      rotas({
        "PATCH /api/v1/me": [
          problema(422, "entrada-invalida"),
          { status: 200, corpo: { ...PERFIL_KENDOCA, nome: "Novo Nome" } },
        ],
      }),
      { historico: ["/conta"] },
    );
    const nome = await screen.findByLabelText("Nome");
    await usuario.clear(nome);
    await usuario.type(nome, " Novo Nome ");
    await usuario.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Confira os dados informados.");
    expect(screen.queryByRole("textbox", { name: "Graduação" })).toBeNull();
    expect(screen.getByText("Não informada")).toBeInTheDocument();
    expect(screen.getByText("Atribuída pelo gestor do dojo ou pela administração.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText("Perfil salvo.")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "PATCH").map((c) => c.corpo)).toEqual([
      { nome: "Novo Nome" },
      { nome: "Novo Nome" },
    ]);
    expect(screen.getByText("Novo Nome")).toBeInTheDocument();
  });

  it("mostra o nome da graduação atribuída", async () => {
    await montarSistema(rotas({ "GET /api/v1/me": { status: 200, corpo: { ...PERFIL_KENDOCA, graduacao: "dan2" } } }), {
      historico: ["/conta"],
    });
    expect(await screen.findByText("2º Dan")).toBeInTheDocument();
  });

  it("a aba Menores aparece para o responsável", async () => {
    await montarSistema(
      rotas({
        "GET /api/v1/responsaveis/menores": {
          status: 200,
          corpo: [{ id: MENOR, nome: "Menor", data_nascimento: "2014-05-05", situacao: "ativa" }],
        },
      }),
      { historico: ["/conta"] },
    );
    expect(await screen.findByRole("link", { name: "Menores" })).toHaveAttribute("href", "/conta/menores");
  });

  it("reinicia o MFA com a senha e o código, mostra a recusa e vai para a entrada com o aviso (#164)", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      rotas({
        "POST /api/v1/me/mfa/reiniciar": [problema(403, "reautenticacao-invalida"), { status: 204 }],
      }),
      { historico: ["/conta"] },
    );
    const secao = await screen.findByRole("region", { name: "Reiniciar a verificação em duas etapas" });
    await usuario.type(within(secao).getByLabelText("Senha"), "uma senha");
    await usuario.type(within(secao).getByLabelText("Código do aplicativo ou de recuperação"), "123 456");
    await usuario.click(within(secao).getByRole("button", { name: "Reiniciar a verificação" }));
    expect(await within(secao).findByText("Senha ou código de verificação incorretos.")).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe("/conta");

    await usuario.click(within(secao).getByRole("button", { name: "Reiniciar a verificação" }));
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe("/entrar");
    expect(roteador.state.location.search).toBe("");
    expect(screen.getByRole("status")).toHaveTextContent("A verificação em duas etapas foi reiniciada");
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { senha: "uma senha", codigo: "123456" },
      { senha: "uma senha", codigo: "123456" },
    ]);
  });

  it("com o MFA inativo, não oferece o reinício", async () => {
    await montarSistema(rotas({ "GET /api/v1/me": ME({ ...PERFIL_KENDOCA, mfa_ativo: false }) }), {
      historico: ["/conta"],
    });
    expect(await screen.findByText("Inativa")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Reiniciar a verificação em duas etapas" })).toBeNull();
  });

  it("falha ao listar as sessões mostra o motivo", async () => {
    await montarSistema(rotas({ "GET /api/v1/auth/sessoes": problema(503, "banco-nao-configurado") }), {
      historico: ["/conta"],
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar esta tela.");
  });

  const secaoCelulares = () => screen.findByRole("region", { name: "Celulares confiáveis" });

  it("lista os celulares confiáveis, com e sem uso da digital (CL2)", async () => {
    await montarSistema(
      rotas({
        "GET /api/v1/me/celulares": {
          status: 200,
          corpo: [celular(), celular({ id: "outro", nome: "Pixel", ultimo_uso_em: null })],
        },
      }),
      { historico: ["/conta"] },
    );
    const secao = await secaoCelulares();
    const [primeiro, segundo] = await within(secao).findAllByRole("listitem");
    expect(primeiro).toHaveTextContent("Motorola Edge");
    expect(primeiro).toHaveTextContent(/Registrado em 10 de dez. de 2026.*Vence em 9 de jan. de 2027/);
    expect(primeiro).toHaveTextContent(/Último uso da digital: 11 de dez. de 2026/);
    expect(segundo).toHaveTextContent("A digital ainda não foi usada para entrar.");
    expect(secao).toHaveTextContent("Se perder um celular ou se ele for roubado");
  });

  it("sem celulares, explica como registrar no app (CL3)", async () => {
    await montarSistema(rotas(), { historico: ["/conta"] });
    const secao = await secaoCelulares();
    expect(await within(secao).findByText(/Nenhum celular registrado/)).toBeInTheDocument();
    expect(within(secao).queryByRole("button")).toBeNull();
  });

  it("falha ao listar os celulares mostra o motivo e tenta de novo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      rotas({
        "GET /api/v1/me/celulares": [problema(503, "banco-nao-configurado"), { status: 200, corpo: [celular()] }],
      }),
      { historico: ["/conta"] },
    );
    const secao = await secaoCelulares();
    expect(await within(secao).findByRole("alert")).toHaveTextContent("Não foi possível carregar esta tela.");
    await usuario.click(within(secao).getByRole("button"));
    expect(await within(secao).findByText("Motorola Edge")).toBeInTheDocument();
  });

  it("remove o celular só depois da confirmação e relê as sessões (CL4)", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      rotas({
        "GET /api/v1/me/celulares": [
          { status: 200, corpo: [celular()] },
          { status: 200, corpo: [] },
        ],
        [`DELETE /api/v1/me/celulares/${CELULAR}`]: [problema(500, "erro-interno"), { status: 204 }],
      }),
      { historico: ["/conta"] },
    );
    const remocoes = () => chamadas.filter((c) => c.metodo === "DELETE").length;
    const leituras = () => chamadas.filter((c) => c.caminho === "/api/v1/auth/sessoes").length;
    const secao = await secaoCelulares();
    await usuario.click(await within(secao).findByRole("button", { name: "Remover" }));
    let dialogo = await screen.findByRole("dialog", { name: "Remover Motorola Edge?" });
    expect(dialogo).toHaveTextContent("volta a pedir o código do autenticador");
    await usuario.click(within(dialogo).getByRole("button", { name: "Voltar" }));
    expect(remocoes()).toBe(0);

    await usuario.click(within(secao).getByRole("button", { name: "Remover" }));
    dialogo = await screen.findByRole("dialog", { name: "Remover Motorola Edge?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Remover" }));
    expect(await within(dialogo).findByRole("alert")).toBeInTheDocument();
    expect(within(secao).queryByRole("status")).toBeNull();

    const antes = leituras();
    await usuario.click(within(dialogo).getByRole("button", { name: "Remover" }));
    expect(await within(secao).findByText("Motorola Edge foi removido.")).toBeInTheDocument();
    expect(await within(secao).findByText(/Nenhum celular registrado/)).toBeInTheDocument();
    await waitFor(() => {
      expect(leituras()).toBe(antes + 1);
    });
  });

  it("celular já removido pelo app: avisa e atualiza a lista", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      rotas({
        "GET /api/v1/me/celulares": [
          { status: 200, corpo: [celular()] },
          { status: 200, corpo: [] },
        ],
        [`DELETE /api/v1/me/celulares/${CELULAR}`]: problema(404, "celular-nao-encontrado"),
      }),
      { historico: ["/conta"] },
    );
    const secao = await secaoCelulares();
    await usuario.click(await within(secao).findByRole("button", { name: "Remover" }));
    await usuario.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Remover" }));
    expect(await within(secao).findByText(/já tinha sido removido ou venceu/)).toBeInTheDocument();
    expect(await within(secao).findByText(/Nenhum celular registrado/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it.each([
    [{ status: 204 }, "Sessão encerrada."],
    [problema(404, "sessao-nao-encontrada"), "Essa sessão já tinha terminado. A lista foi atualizada."],
  ])("encerra outra sessão, nunca a atual (CL5): %#", async (resposta, texto) => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(rotas({ "DELETE /api/v1/auth/sessoes/s2": resposta }), {
      historico: ["/conta"],
    });
    const secao = await screen.findByRole("region", { name: "Sessões ativas" });
    const [atual, outra] = await within(secao).findAllByRole("listitem");
    expect(within(atual).queryByRole("button")).toBeNull();
    await usuario.click(within(outra).getByRole("button", { name: "Encerrar" }));
    const dialogo = await screen.findByRole("dialog", { name: /Encerrar a sessão aberta em 9 de dez. de 2026/ });
    await usuario.click(within(dialogo).getByRole("button", { name: "Encerrar" }));
    expect(await within(secao).findByText(texto)).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "DELETE").map((c) => c.caminho)).toEqual(["/api/v1/auth/sessoes/s2"]);
    await waitFor(() => {
      expect(chamadas.filter((c) => c.metodo === "GET" && c.caminho === "/api/v1/auth/sessoes")).toHaveLength(2);
    });
  });

  it("falha ao encerrar a sessão fica no diálogo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(rotas({ "DELETE /api/v1/auth/sessoes/s2": "rede" }), { historico: ["/conta"] });
    const secao = await screen.findByRole("region", { name: "Sessões ativas" });
    await usuario.click(await within(secao).findByRole("button", { name: "Encerrar" }));
    const dialogo = await screen.findByRole("dialog");
    await usuario.click(within(dialogo).getByRole("button", { name: "Encerrar" }));
    expect(await within(dialogo).findByRole("alert")).toBeInTheDocument();
  });
});

describe("consentimentos", () => {
  const base = {
    "GET /api/v1/me": ME(),
    "GET /api/v1/responsaveis/menores": SEM_MENORES,
    "GET /api/v1/termos": { status: 200, corpo: TERMOS },
  };

  it("concede com a versão vigente e revoga depois de confirmar", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base,
        [`GET /api/v1/dojos/${DOJO_A}/consentimentos`]: [
          { status: 200, corpo: [consentimento("treino", { id: "velho", revogado_em: "2026-12-03T10:00:00Z" })] },
          { status: 200, corpo: [consentimento("servico")] },
          { status: 200, corpo: [] },
        ],
        [`POST /api/v1/dojos/${DOJO_A}/consentimentos`]: { status: 201, corpo: consentimento("servico") },
        [`DELETE /api/v1/dojos/${DOJO_A}/consentimentos/c-servico`]: { status: 204 },
      },
      { historico: ["/conta/consentimentos"] },
    );
    const dojo = await screen.findByRole("region", { name: "Dojo Alfa" });
    expect(screen.getByText("Os termos são rascunho, sem validação jurídica.")).toBeInTheDocument();
    expect(within(dojo).getByText("Consentimentos revogados")).toBeInTheDocument();
    await usuario.click(within(dojo).getAllByRole("button", { name: "Conceder" })[0]);
    expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({ finalidade: "servico", versao_termo: "v1" });

    await usuario.click(await within(dojo).findByRole("button", { name: "Revogar" }));
    const dialogo = screen.getByRole("dialog", { name: "Revogar o consentimento?" });
    expect(dialogo).toHaveTextContent("vale para os envios seguintes");
    await usuario.click(within(dialogo).getByRole("button", { name: "Revogar" }));
    await waitFor(() => {
      expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(true);
    });
    expect(await within(dojo).findAllByRole("button", { name: "Conceder" })).toHaveLength(2);
  });

  it("recusa do servidor aparece no painel e no diálogo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base,
        [`GET /api/v1/dojos/${DOJO_A}/consentimentos`]: {
          status: 200,
          corpo: [consentimento("servico", { pelo_responsavel: true })],
        },
        [`POST /api/v1/dojos/${DOJO_A}/consentimentos`]: problema(409, "termo-desatualizado"),
        [`DELETE /api/v1/dojos/${DOJO_A}/consentimentos/c-servico`]: problema(409, "consentimento-do-responsavel"),
      },
      { historico: ["/conta/consentimentos"] },
    );
    const dojo = await screen.findByRole("region", { name: "Dojo Alfa" });
    expect(within(dojo).getByText(/Concedido pelo responsável/)).toBeInTheDocument();
    await usuario.click(within(dojo).getByRole("button", { name: "Conceder" }));
    expect(await within(dojo).findByRole("alert")).toHaveTextContent("A versão do termo não é a vigente.");
    await usuario.click(within(dojo).getByRole("button", { name: "Revogar" }));
    const dialogo = screen.getByRole("dialog");
    await usuario.click(within(dialogo).getByRole("button", { name: "Revogar" }));
    expect(await within(dialogo).findByRole("alert")).toHaveTextContent("Consentimentos do menor só pelo responsável.");
    await usuario.click(within(dialogo).getByRole("button", { name: "Voltar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("sem vínculo de kendoca, avisa", async () => {
    await montarSistema(
      { ...base, "GET /api/v1/me": ME({ ...PERFIL, vinculos: [vinculo(DOJO_B, "Dojo Beta", "professor")] }) },
      { historico: ["/conta/consentimentos"] },
    );
    expect(await screen.findByText("Você não tem vínculo de kendoca com um dojo.")).toBeInTheDocument();
  });

  it("falha ao listar mostra o motivo", async () => {
    await montarSistema(
      { ...base, [`GET /api/v1/dojos/${DOJO_A}/consentimentos`]: problema(403, "sem-permissao") },
      { historico: ["/conta/consentimentos"] },
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar esta tela.");
  });
});

describe("compartilhamentos", () => {
  const concedido = {
    id: "comp1",
    pessoa: { id: "p1", nome: "Sensei", graduacao: "dan5" },
    videos: false,
    concedido_em: "2026-12-02T10:00:00Z",
    revogado_em: null,
  };

  it("o kendoca compartilha, com vídeos se marcar, e revoga; o professor vê os recebidos", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(PERFIL_MISTO),
        "GET /api/v1/responsaveis/menores": SEM_MENORES,
        [`GET /api/v1/dojos/${DOJO_A}/compartilhamentos`]: [
          { status: 200, corpo: [] },
          { status: 200, corpo: [concedido] },
          { status: 200, corpo: [{ ...concedido, revogado_em: "2026-12-04T10:00:00Z" }] },
        ],
        [`POST /api/v1/dojos/${DOJO_A}/compartilhamentos`]: [
          problema(422, "destinatario-invalido"),
          { status: 201, corpo: concedido },
        ],
        [`DELETE /api/v1/dojos/${DOJO_A}/compartilhamentos/comp1`]: { status: 204 },
        [`GET /api/v1/dojos/${DOJO_B}/compartilhamentos/recebidos`]: {
          status: 200,
          corpo: [{ ...concedido, id: "r1", pessoa: { id: "p2", nome: "Aluno", graduacao: null }, videos: true }],
        },
      },
      { historico: ["/conta/compartilhamentos"] },
    );
    const alfa = await screen.findByRole("region", { name: "Dojo Alfa" });
    expect(await within(alfa).findByText("Nenhum compartilhamento neste dojo.")).toBeInTheDocument();
    await usuario.type(within(alfa).getByLabelText("E-mail do sensei ou gestor"), "sensei@exemplo.invalid");
    await usuario.click(within(alfa).getByRole("button", { name: "Compartilhar" }));
    expect(await within(alfa).findByRole("alert")).toHaveTextContent(
      "A pessoa não é sensei nem gestor ativo deste dojo, ou o perfil dela não permite ver análises.",
    );
    await usuario.click(within(alfa).getByLabelText("Incluir os vídeos"));
    await usuario.click(within(alfa).getByRole("button", { name: "Compartilhar" }));
    expect(await within(alfa).findByText("Sensei (5º Dan)")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { destinatario_email: "sensei@exemplo.invalid", videos: false },
      { destinatario_email: "sensei@exemplo.invalid", videos: true },
    ]);
    expect(within(alfa).getByLabelText("E-mail do sensei ou gestor")).toHaveValue("");

    await usuario.click(within(alfa).getByRole("button", { name: "Revogar" }));
    await usuario.click(
      within(screen.getByRole("dialog", { name: /Sensei/ })).getByRole("button", { name: "Revogar" }),
    );
    expect(await within(alfa).findByText(/Revogado em/)).toBeInTheDocument();

    const beta = screen.getByRole("region", { name: "Dojo Beta" });
    expect(await within(beta).findByText("Aluno")).toBeInTheDocument();
    expect(within(beta).getByText(/Análises e vídeos/)).toBeInTheDocument();
  });

  it("sem dojo, avisa; recebidos vazios e com falha", async () => {
    await montarSistema(
      { "GET /api/v1/me": ME(PERFIL), "GET /api/v1/responsaveis/menores": SEM_MENORES },
      { historico: ["/conta/compartilhamentos"] },
    );
    expect(await screen.findByText("Você não tem vínculo com um dojo.")).toBeInTheDocument();
  });

  it("recebidos vazios e falha na lista do kendoca", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME(PERFIL_MISTO),
        "GET /api/v1/responsaveis/menores": SEM_MENORES,
        [`GET /api/v1/dojos/${DOJO_A}/compartilhamentos`]: problema(503, "banco-nao-configurado"),
        [`GET /api/v1/dojos/${DOJO_B}/compartilhamentos/recebidos`]: { status: 200, corpo: [] },
      },
      { historico: ["/conta/compartilhamentos"] },
    );
    expect(await screen.findByText("Ninguém compartilhou com você neste dojo.")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});

describe("dados e exclusão", () => {
  const exportacao = (extra: Record<string, unknown> = {}) => ({
    id: "e1",
    situacao: "concluida",
    erro: null,
    incluir_midia: false,
    criada_em: "2026-12-05T10:00:00Z",
    concluida_em: "2026-12-05T10:05:00Z",
    expira_em: "2026-12-12T10:05:00Z",
    tamanho_bytes: 100,
    sha256: "x",
    disponivel: true,
    ...extra,
  });
  const base = { "GET /api/v1/me": ME(), "GET /api/v1/responsaveis/menores": SEM_MENORES };

  it("pede a exportação (mídia só se marcar), gera o link e mostra para baixar", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base,
        "GET /api/v1/me/exportacoes": [
          { status: 200, corpo: [] },
          { status: 200, corpo: [exportacao({ situacao: "pendente", disponivel: false })] },
          { status: 200, corpo: [exportacao()] },
        ],
        "POST /api/v1/me/exportacao": [{ status: 202, corpo: exportacao() }, problema(409, "exportacao-em-andamento")],
        "GET /api/v1/me/exportacoes/e1/url": {
          status: 200,
          corpo: { url: "/api/v1/objetos/tok-download", metodo: "GET", expira_em: "2026-12-05T10:10:00Z" },
        },
      },
      { historico: ["/conta/dados"] },
    );
    expect(await screen.findByText("Nenhuma exportação pedida.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Pedir a exportação" }));
    expect(await screen.findByText(/na fila/)).toBeInTheDocument();
    await usuario.click(screen.getByLabelText("Incluir os vídeos e os keypoints"));
    await usuario.click(screen.getByRole("button", { name: "Pedir a exportação" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Já há uma exportação em andamento.");
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { incluir_midia: false },
      { incluir_midia: true },
    ]);
    await usuario.click(screen.getByRole("button", { name: "Atualizar" }));
    await usuario.click(await screen.findByRole("button", { name: "Gerar o link de download" }));
    expect(await screen.findByRole("link", { name: /Baixar o arquivo/ })).toHaveAttribute(
      "href",
      "/api/v1/objetos/tok-download",
    );
  });

  it("a exclusão confere a frase, mostra a recusa e, agendada, sai do sistema", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      {
        ...base,
        "GET /api/v1/me/exportacoes": problema(503, "banco-nao-configurado"),
        "POST /api/v1/me/exclusao": [
          problema(401, "reautenticacao-invalida"),
          { status: 202, corpo: { status: "exclusao-agendada", executar_em: "2026-12-25T10:00:00Z" } },
        ],
      },
      { historico: ["/conta/dados"] },
    );
    await usuario.type(await screen.findByLabelText("Senha"), "senha errada");
    await usuario.type(screen.getByLabelText("Código do aplicativo ou de recuperação"), "123 456");
    await usuario.type(screen.getByLabelText(/Digite/), "excluir");
    await usuario.click(screen.getByRole("button", { name: "Agendar a exclusão" }));
    expect(await screen.findByText("A frase de confirmação não confere.")).toBeInTheDocument();
    expect(chamadas.some((c) => c.metodo === "POST")).toBe(false);

    await usuario.type(screen.getByLabelText(/Digite/), " a conta");
    await usuario.click(screen.getByRole("button", { name: "Agendar a exclusão" }));
    expect(await screen.findByText("Senha ou código de verificação incorretos.")).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe("/conta/dados");

    await usuario.click(screen.getByRole("button", { name: "Agendar a exclusão" }));
    expect(await screen.findByRole("heading", { name: "Exclusão agendada" })).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe("/exclusao-agendada");
    expect(screen.getByText(/A conta será excluída em/)).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "POST").at(-1)?.corpo).toEqual({
      senha: "senha errada",
      codigo: "123456",
    });
  });

  it("a tela de exclusão agendada sem data só mostra o aviso", async () => {
    await montarSistema({}, { historico: ["/exclusao-agendada"] });
    expect(screen.getByRole("heading", { name: "Exclusão agendada" })).toBeInTheDocument();
    expect(screen.queryByText(/A conta será excluída em/)).toBeNull();
  });
});

describe("responsável", () => {
  const menor = { id: MENOR, nome: "Menor Teste", data_nascimento: "2014-05-05", situacao: "ativa" };
  const detalhe = {
    ...menor,
    vinculos: [
      { id: "vm", dojo_id: DOJO_A, dojo_nome: "Dojo Alfa", papel: "kendoca", criado_em: "2026-12-01T10:00:00Z" },
    ],
    consentimentos: [consentimento("servico", { pelo_responsavel: true })],
  };

  it("lista os menores e abre o detalhe com consentimentos, exportação e exclusão", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(PERFIL),
        "GET /api/v1/responsaveis/menores": { status: 200, corpo: [menor] },
        "GET /api/v1/termos": { status: 200, corpo: TERMOS },
        [`GET /api/v1/responsaveis/menores/${MENOR}`]: [
          { status: 200, corpo: detalhe },
          { status: 200, corpo: { ...detalhe, consentimentos: [] } },
        ],
        [`DELETE /api/v1/responsaveis/menores/${MENOR}/dojos/${DOJO_A}/consentimentos/c-servico`]: { status: 204 },
        [`POST /api/v1/responsaveis/menores/${MENOR}/dojos/${DOJO_A}/consentimentos`]: {
          status: 201,
          corpo: consentimento("treino"),
        },
        [`GET /api/v1/responsaveis/menores/${MENOR}/exportacoes`]: { status: 200, corpo: [] },
        [`POST /api/v1/responsaveis/menores/${MENOR}/exportacao`]: { status: 202, corpo: {} },
        [`POST /api/v1/responsaveis/menores/${MENOR}/exclusao`]: {
          status: 202,
          corpo: { status: "exclusao-agendada", executar_em: "2026-12-25T10:00:00Z" },
        },
      },
      { historico: ["/conta/menores"] },
    );
    await usuario.click(await screen.findByRole("link", { name: "Menor Teste" }));
    const dojo = await screen.findByRole("region", { name: "Dojo Alfa" });
    await usuario.click(within(dojo).getByRole("button", { name: "Revogar" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("suspende a conta do menor");
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Revogar" }));
    await usuario.click((await within(dojo).findAllByRole("button", { name: "Conceder" }))[1]);
    await usuario.click(screen.getByRole("button", { name: "Pedir a exportação" }));

    await usuario.type(screen.getByLabelText("Senha"), "minha senha");
    await usuario.type(screen.getByLabelText("Código do aplicativo ou de recuperação"), "654321");
    await usuario.type(screen.getByLabelText(/Digite/), "excluir a conta");
    await usuario.click(screen.getByRole("button", { name: "Agendar a exclusão" }));
    expect(await screen.findByText(/A exclusão da conta de Menor Teste está agendada/)).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo !== "GET").map((c) => [c.metodo, c.corpo])).toEqual([
      ["DELETE", undefined],
      ["POST", { finalidade: "treino", versao_termo: "v1" }],
      ["POST", { incluir_midia: false }],
      ["POST", { senha: "minha senha", codigo: "654321" }],
    ]);
  });

  it("sem menores, a lista avisa; menor sem vínculo e falha ao abrir", async () => {
    await montarSistema(
      { "GET /api/v1/me": ME(PERFIL), "GET /api/v1/responsaveis/menores": SEM_MENORES },
      { historico: ["/conta/menores"] },
    );
    expect(await screen.findByText("Você não é responsável por nenhum menor.")).toBeInTheDocument();
  });

  it("menor sem vínculo e falha ao carregar o menor", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME(PERFIL),
        "GET /api/v1/responsaveis/menores": problema(403, "sem-permissao"),
        "GET /api/v1/termos": { status: 200, corpo: TERMOS },
        [`GET /api/v1/responsaveis/menores/${MENOR}`]: [
          problema(404, "nao-encontrado"),
          { status: 200, corpo: { ...detalhe, vinculos: [] } },
        ],
        [`GET /api/v1/responsaveis/menores/${MENOR}/exportacoes`]: { status: 200, corpo: [] },
      },
      { historico: [`/conta/menores/${MENOR}`] },
    );
    await userEvent.setup().click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("O menor ainda não tem vínculo com um dojo.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Menores" })).toBeNull();
  });

  it("o link do e-mail guarda o token na aba, tira do endereço e confirma com o clique", async () => {
    const usuario = userEvent.setup();
    const { roteador, chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(PERFIL),
        "GET /api/v1/responsaveis/menores": [SEM_MENORES, { status: 200, corpo: [menor] }],
        "POST /api/v1/responsaveis/confirmar": { status: 200, corpo: menor },
      },
      { historico: ["/responsavel/confirmar?token=tok-resp"] },
    );
    await waitFor(() => {
      expect(local(roteador)).toBe("/conta/responsavel");
    });
    expect(chamadas.some((c) => c.metodo === "POST")).toBe(false);
    await usuario.click(await screen.findByRole("button", { name: "Confirmar" }));
    expect(await screen.findByText("Agora você é responsável por Menor Teste.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({ token: "tok-resp" });
    expect(window.sessionStorage.getItem("senpai.link.responsavel")).toBeNull();
    expect(screen.getByRole("link", { name: "Ver o menor" })).toHaveAttribute("href", `/conta/menores/${MENOR}`);
    expect(await screen.findByRole("link", { name: "Menores" })).toBeInTheDocument();
  });

  it("sem sessão, vai para /entrar sem o token no endereço e o guarda na aba", async () => {
    const { roteador } = await montarSistema(
      { "GET /api/v1/me": problema(401, "nao-autenticado") },
      { historico: ["/responsavel/confirmar?token=tok-resp"] },
    );
    await waitFor(() => {
      expect(local(roteador)).toBe("/entrar?volta=%2Fconta%2Fresponsavel");
    });
    expect(lerToken("responsavel")).toBe("tok-resp");
  });

  it("recusa apaga o token; sem token, pede para abrir o link de novo", async () => {
    const usuario = userEvent.setup();
    guardarToken("responsavel", "tok-resp");
    await montarSistema(
      {
        "GET /api/v1/me": ME(PERFIL),
        "GET /api/v1/responsaveis/menores": SEM_MENORES,
        "POST /api/v1/responsaveis/confirmar": problema(403, "responsavel-outro-email"),
      },
      { historico: ["/conta/responsavel"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Confirmar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("O pedido de responsável é para outro e-mail.");
    expect(screen.getByRole("button", { name: "Confirmar" })).toBeDisabled();
    expect(lerToken("responsavel")).toBeNull();
  });

  it("link sem token apaga o guardado e avisa", async () => {
    guardarToken("responsavel", "antigo");
    await montarSistema(
      { "GET /api/v1/me": ME(PERFIL), "GET /api/v1/responsaveis/menores": SEM_MENORES },
      { historico: ["/responsavel/confirmar"] },
    );
    expect(await screen.findByText(/Abra de novo o link do e-mail/)).toBeInTheDocument();
    expect(lerToken("responsavel")).toBeNull();
  });
});

describe("diálogo de confirmação no navegador", () => {
  it("usa showModal e close quando existem, e fecha com Esc (evento close)", async () => {
    const usuario = userEvent.setup();
    const prototipo = HTMLDialogElement.prototype as unknown as Record<string, unknown>;
    const chamadas: string[] = [];
    prototipo.showModal = function (this: HTMLDialogElement) {
      chamadas.push("showModal");
      this.setAttribute("open", "");
    };
    prototipo.close = function (this: HTMLDialogElement) {
      chamadas.push("close");
      this.removeAttribute("open");
      this.dispatchEvent(new Event("close"));
    };
    try {
      await montarSistema(
        {
          "GET /api/v1/me": ME(),
          "GET /api/v1/responsaveis/menores": SEM_MENORES,
          "GET /api/v1/termos": { status: 200, corpo: TERMOS },
          [`GET /api/v1/dojos/${DOJO_A}/consentimentos`]: { status: 200, corpo: [consentimento("servico")] },
        },
        { historico: ["/conta/consentimentos"] },
      );
      await usuario.click(await screen.findByRole("button", { name: "Revogar" }));
      await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Voltar" }));
      expect(chamadas).toEqual(["showModal", "close"]);
      expect(screen.queryByRole("dialog")).toBeNull();

      await usuario.click(screen.getByRole("button", { name: "Revogar" }));
      screen.getByRole("dialog").dispatchEvent(new Event("close"));
      await waitFor(() => {
        expect(screen.queryByRole("dialog")).toBeNull();
      });
    } finally {
      delete prototipo.showModal;
      delete prototipo.close;
    }
  });
});
