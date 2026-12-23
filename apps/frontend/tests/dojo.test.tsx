import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { CHAVE_DOJO } from "../src/dojo-atual";
import { guardarToken, lerToken } from "../src/link-guardado";
import { local, montarSistema, PERFIL, problema } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const B = "10000000-0000-0000-0000-00000000000b";

const vinculo = (dojo: string, nome: string, papel: string) => ({
  id: `v-${dojo}-${papel}`,
  dojo_id: dojo,
  dojo_nome: nome,
  papel,
  desde: "2026-12-01T10:00:00Z",
});

const perfilCom = (...vinculos: ReturnType<typeof vinculo>[]) => ({ ...PERFIL, vinculos });
const ME = (perfil: unknown) => ({ status: 200, corpo: perfil });
const dojo = (id: string, nome: string, meus_papeis: string[]) => ({
  status: 200,
  corpo: { id, nome, criado_em: "2026-11-01T10:00:00Z", meus_papeis },
});

const GESTOR = perfilCom(vinculo(A, "Dojo Alfa", "gestor"), vinculo(B, "Dojo Beta", "kendoca"));

afterEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});

describe("navegação do dojo", () => {
  it("sem vínculo, o menu não mostra Dojo e /dojo avisa", async () => {
    await montarSistema({ "GET /api/v1/me": ME(PERFIL) }, { historico: ["/dojo"] });
    expect(await screen.findByText("Você ainda não tem vínculo com um dojo.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Dojo" })).toBeNull();
    expect(screen.queryByLabelText("Dojo atual")).toBeNull();
  });

  it("/dojo vai para o último dojo guardado e o seletor troca mantendo a aba", async () => {
    const usuario = userEvent.setup();
    window.localStorage.setItem(CHAVE_DOJO, B);
    const { roteador } = await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${B}`]: dojo(B, "Dojo Beta", ["kendoca"]),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/membros`]: { status: 200, corpo: [] },
      },
      { historico: ["/"] },
    );
    await usuario.click(await screen.findByRole("link", { name: "Dojo" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe(`/dojo/${B}`);
    });
    expect(await screen.findByRole("heading", { name: "Dojo Beta" })).toBeInTheDocument();
    const secoes = screen.getByRole("navigation", { name: "Seções do dojo" });
    expect(within(secoes).getByRole("link", { name: "Atividades" })).toBeInTheDocument();
    expect(within(secoes).queryByRole("link", { name: "Membros" })).toBeNull();

    await usuario.selectOptions(screen.getByLabelText("Dojo atual"), A);
    expect(await screen.findByRole("heading", { name: "Dojo Alfa" })).toBeInTheDocument();
    expect(window.localStorage.getItem(CHAVE_DOJO)).toBe(A);
    await usuario.click(screen.getByRole("link", { name: "Membros" }));
    await usuario.selectOptions(screen.getByLabelText("Dojo atual"), B);
    expect(roteador.state.location.pathname).toBe(`/dojo/${B}/membros`);
  });

  it("guardado inválido vai para o primeiro; fora de /dojo o seletor mostra o guardado", async () => {
    window.localStorage.setItem(CHAVE_DOJO, "outro");
    const { roteador } = await montarSistema(
      { "GET /api/v1/me": ME(GESTOR), [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]) },
      { historico: ["/dojo"] },
    );
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe(`/dojo/${A}`);
    });
    expect(await screen.findByRole("navigation", { name: "Seções do dojo" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Auditoria" })).toBeInTheDocument();
  });

  it("dojo sem vínculo mostra sem acesso, sem chamar a API; o administrador entra", async () => {
    const { chamadas } = await montarSistema({ "GET /api/v1/me": ME(GESTOR) }, { historico: ["/dojo/estranho"] });
    expect(await screen.findByText("Sem acesso a este dojo")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.caminho.startsWith("/api/v1/dojos"))).toEqual([]);
    expect(screen.getByLabelText("Dojo atual")).toHaveValue("");
  });

  it("o administrador sem vínculo gerencia pelo endereço; falha ao abrir o dojo", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME({ ...PERFIL, administrador: true }),
        "GET /api/v1/dojos/outro": [problema(503, "banco-nao-configurado"), dojo("outro", "Dojo Outro", [])],
      },
      { historico: ["/dojo/outro"] },
    );
    await userEvent.setup().click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByRole("heading", { name: "Dojo Outro" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Auditoria" })).toBeInTheDocument();
  });
});

describe("visão geral", () => {
  it("o gestor renomeia; a recusa aparece", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`PATCH /api/v1/dojos/${A}`]: [problema(403, "sem-permissao"), dojo(A, "Dojo Novo", ["gestor"])],
      },
      { historico: [`/dojo/${A}`] },
    );
    const nome = await screen.findByLabelText("Nome");
    await usuario.clear(nome);
    await usuario.type(nome, " Dojo Novo ");
    await usuario.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText("Nome salvo.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Dojo Novo" })).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PATCH")?.corpo).toEqual({ nome: "Dojo Novo" });
  });

  it("sair do dojo encerra o próprio vínculo depois de confirmar", async () => {
    const usuario = userEvent.setup();
    let saiu = false;
    const { chamadas, roteador } = await montarSistema(
      {
        "GET /api/v1/me": () => ME(saiu ? perfilCom(vinculo(A, "Dojo Alfa", "gestor")) : GESTOR),
        [`GET /api/v1/dojos/${B}`]: dojo(B, "Dojo Beta", ["kendoca"]),
        [`DELETE /api/v1/dojos/${B}/vinculos/v-${B}-kendoca`]: () => {
          saiu = true;
          return { status: 204 };
        },
      },
      { historico: [`/dojo/${B}`] },
    );
    expect(await screen.findByRole("heading", { name: "Dojo Beta" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Salvar" })).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Sair do dojo" }));
    const dialogo = screen.getByRole("dialog", { name: "Encerrar o seu vínculo de Kendoca?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Sair do dojo" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/");
    });
    expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(true);
  });
});

describe("membros", () => {
  const membro = (nome: string, papel: string, extra: Record<string, unknown> = {}) => ({
    nome,
    graduacao: null,
    papel,
    vinculo_id: `vm-${nome}`,
    usuario_id: `u-${nome}`,
    desde: "2026-12-01T10:00:00Z",
    ...extra,
  });

  it("o professor vê nome e graduação, sem ações", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME(perfilCom(vinculo(A, "Dojo Alfa", "professor"))),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["professor"]),
        [`GET /api/v1/dojos/${A}/membros`]: {
          status: 200,
          corpo: [membro("Aluno", "kendoca", { vinculo_id: null, usuario_id: null, desde: null, graduacao: "kyu1" })],
        },
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    expect(await screen.findByText("Aluno (1º Kyu)")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Trocar o papel" })).toBeNull();
    expect(screen.queryByLabelText("Graduação de Aluno")).toBeNull();
    expect(screen.queryByRole("link", { name: "Auditoria" })).toBeNull();
  });

  it("o gestor troca o papel e encerra o vínculo, com a recusa no diálogo", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/membros`]: { status: 200, corpo: [membro("Ana", "kendoca")] },
        [`PATCH /api/v1/dojos/${A}/vinculos/vm-Ana`]: [
          problema(409, "kendoca-ja-vinculado"),
          { status: 200, corpo: {} },
        ],
        [`DELETE /api/v1/dojos/${A}/vinculos/vm-Ana`]: { status: 204 },
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    const trocar = await screen.findByRole("button", { name: "Trocar o papel" });
    expect(trocar).toBeDisabled();
    await usuario.selectOptions(screen.getByLabelText("Novo papel de Ana"), "professor");
    await usuario.click(trocar);
    let dialogo = screen.getByRole("dialog", { name: "Trocar o papel de Ana para Professor?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Trocar o papel" }));
    expect(await within(dialogo).findByRole("alert")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Trocar o papel" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await usuario.click(screen.getByRole("button", { name: "Encerrar o vínculo" }));
    dialogo = screen.getByRole("dialog", { name: "Encerrar o vínculo de Ana?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Encerrar o vínculo" }));
    await waitFor(() => {
      expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(true);
    });
    expect(chamadas.filter((c) => c.metodo === "PATCH").map((c) => c.corpo)).toEqual([
      { papel: "professor" },
      { papel: "professor" },
    ]);
  });

  it("o gestor atribui a graduação, inclusive a própria, com a recusa e a volta para não informada (#173)", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/membros`]: {
          status: 200,
          corpo: [
            membro("Ana", "kendoca"),
            membro("Gil", "gestor", { usuario_id: "u-Gil", graduacao: "dan2" }),
            membro("Gil", "professor", { vinculo_id: "vm-Gil-2", usuario_id: "u-Gil", graduacao: "dan2" }),
          ],
        },
        [`PUT /api/v1/dojos/${A}/membros/u-Ana/graduacao`]: [
          problema(403, "sem-permissao"),
          { status: 200, corpo: { usuario_id: "u-Ana", graduacao: "dan3" } },
        ],
        [`PUT /api/v1/dojos/${A}/membros/u-Gil/graduacao`]: {
          status: 200,
          corpo: { usuario_id: "u-Gil", graduacao: null },
        },
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    const ana = await screen.findByLabelText("Graduação de Ana");
    // A lista fechada: não informada, sem graduação, 6º a 1º Kyu e 1º a 10º Dan.
    expect(
      within(ana)
        .getAllByRole("option")
        .map((opcao) => opcao.textContent),
    ).toEqual([
      "Não informada",
      "Sem graduação",
      "6º Kyu",
      "5º Kyu",
      "4º Kyu",
      "3º Kyu",
      "2º Kyu",
      "1º Kyu",
      "1º Dan",
      "2º Dan",
      "3º Dan",
      "4º Dan",
      "5º Dan",
      "6º Dan",
      "7º Dan",
      "8º Dan",
      "9º Dan",
      "10º Dan",
    ]);
    // Uma pessoa com dois papéis tem um seletor só.
    expect(screen.getAllByLabelText("Graduação de Gil")).toHaveLength(1);
    expect(screen.getAllByText("Gil (2º Dan)")).toHaveLength(2);
    const [salvarAna, salvarGil] = screen.getAllByRole("button", { name: "Salvar a graduação" });
    expect(salvarAna).toBeDisabled();
    await usuario.selectOptions(ana, "dan3");
    await usuario.click(salvarAna);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.click(salvarAna);
    expect(await screen.findByText("Graduação de Ana salva.")).toBeInTheDocument();
    await usuario.selectOptions(screen.getByLabelText("Graduação de Gil"), "");
    await usuario.click(salvarGil);
    expect(await screen.findByText("Graduação de Gil salva.")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "PUT").map((c) => c.corpo)).toEqual([
      { graduacao: "dan3" },
      { graduacao: "dan3" },
      { graduacao: null },
    ]);
  });

  it("lista vazia e falha", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/membros`]: [problema(503, "banco-nao-configurado"), { status: 200, corpo: [] }],
      },
      { historico: [`/dojo/${A}/membros`] },
    );
    await userEvent.setup().click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhum membro ativo.")).toBeInTheDocument();
  });
});

describe("convites", () => {
  const convite = (situacao: string) => ({
    id: `c-${situacao}`,
    email: `${situacao}@exemplo.invalid`,
    papel: "kendoca",
    situacao,
    criado_em: "2026-12-01T10:00:00Z",
    expira_em: "2026-12-08T10:00:00Z",
  });

  it("o professor só convida kendocas e não vê a lista", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(perfilCom(vinculo(A, "Dojo Alfa", "professor"))),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["professor"]),
        [`POST /api/v1/dojos/${A}/convites`]: { status: 202, corpo: { id: "c1", status: "convite-enviado" } },
      },
      { historico: [`/dojo/${A}/convites`] },
    );
    const papel = await screen.findByLabelText("Papel");
    expect(
      within(papel)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Kendoca"]);
    expect(screen.queryByText("Convites do dojo")).toBeNull();
    await usuario.type(screen.getByLabelText("E-mail"), " aluno@exemplo.invalid ");
    await usuario.click(screen.getByRole("button", { name: "Enviar o convite" }));
    expect(await screen.findByText("Convite enviado para aluno@exemplo.invalid.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({
      email: "aluno@exemplo.invalid",
      papel: "kendoca",
    });
    expect(screen.getByLabelText("E-mail")).toHaveValue("");
  });

  it("o gestor convida qualquer papel, lista e revoga o pendente", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/convites`]: [
          { status: 200, corpo: [] },
          { status: 200, corpo: [convite("pendente"), convite("aceito"), convite("expirado")] },
          { status: 200, corpo: [convite("revogado")] },
        ],
        [`POST /api/v1/dojos/${A}/convites`]: [
          problema(429, "limite-convites"),
          { status: 202, corpo: { id: "c", status: "ok" } },
        ],
        [`DELETE /api/v1/dojos/${A}/convites/c-pendente`]: { status: 204 },
      },
      { historico: [`/dojo/${A}/convites`] },
    );
    expect(await screen.findByText("Nenhum convite.")).toBeInTheDocument();
    await usuario.type(screen.getByLabelText("E-mail"), "prof@exemplo.invalid");
    await usuario.selectOptions(screen.getByLabelText("Papel"), "professor");
    await usuario.click(screen.getByRole("button", { name: "Enviar o convite" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Enviar o convite" }));
    expect(await screen.findByText("pendente@exemplo.invalid")).toBeInTheDocument();
    expect(screen.getByText(/Kendoca, expirado/)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Revogar" })).toHaveLength(1);
    await usuario.click(screen.getByRole("button", { name: "Revogar" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Revogar" }));
    expect(await screen.findByText(/Kendoca, revogado/)).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { email: "prof@exemplo.invalid", papel: "professor" },
      { email: "prof@exemplo.invalid", papel: "professor" },
    ]);
  });

  it("falha ao listar os convites", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/convites`]: problema(503, "banco-nao-configurado"),
      },
      { historico: [`/dojo/${A}/convites`] },
    );
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });
});

describe("auditoria", () => {
  const registro = (n: number, acao = "convite.criado") => ({
    id: `00000000-0000-0000-0000-${String(n).padStart(12, "0")}`,
    acao,
    ator_id: null,
    alvo_tipo: "convite",
    alvo_id: null,
    em: new Date(Date.UTC(2026, 11, 10, 12, 0, 0) - n * 60_000).toISOString(),
  });

  it("lista, pagina pelo cursor e filtra por período e ação", async () => {
    const usuario = userEvent.setup();
    const pagina1 = Array.from({ length: 50 }, (_, i) => registro(i + 1));
    const { chamadas } = await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/auditoria`]: [
          { status: 200, corpo: pagina1 },
          { status: 200, corpo: [registro(51, "acao.desconhecida")] },
          { status: 200, corpo: [] },
        ],
      },
      { historico: [`/dojo/${A}/auditoria`] },
    );
    await screen.findByRole("button", { name: "Carregar mais" });
    expect(screen.getAllByText("Convite enviado", { selector: "span" })).toHaveLength(50);
    await usuario.click(screen.getByRole("button", { name: "Carregar mais" }));
    expect(await screen.findByText("acao.desconhecida")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Carregar mais" })).toBeNull();
    const ultimo = pagina1[49];
    const segunda = new URLSearchParams(chamadas.filter((c) => c.caminho.endsWith("/auditoria"))[1]?.consulta);
    expect(segunda.get("antes")).toBe(ultimo.em);
    expect(segunda.get("antes_id")).toBe(ultimo.id);
    expect(segunda.get("limite")).toBe("50");

    await usuario.type(screen.getByLabelText("Desde"), "2026-12-01");
    await usuario.type(screen.getByLabelText("Até"), "2026-12-10");
    await usuario.selectOptions(screen.getByLabelText("Ação"), "vinculo.criado");
    await usuario.click(screen.getByRole("button", { name: "Filtrar" }));
    expect(await screen.findByText("Nenhum registro no período.")).toBeInTheDocument();
    const filtrada = new URLSearchParams(chamadas.filter((c) => c.caminho.endsWith("/auditoria")).at(-1)?.consulta);
    expect(filtrada.get("acao")).toBe("vinculo.criado");
    expect(filtrada.get("desde")).toBe(new Date("2026-12-01T00:00:00").toISOString());
    expect(filtrada.get("ate")).toBe(new Date("2026-12-11T00:00:00").toISOString());
    expect(filtrada.has("antes")).toBe(false);
  });

  it("falha ao carregar a auditoria", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": ME(GESTOR),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["gestor"]),
        [`GET /api/v1/dojos/${A}/auditoria`]: problema(403, "sem-permissao"),
      },
      { historico: [`/dojo/${A}/auditoria`] },
    );
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });
});

describe("convite pelo link do e-mail", () => {
  const aceito = (papel: string) => ({ status: 200, corpo: { ...vinculo(A, "Dojo Alfa", papel), id: "novo" } });

  it("guarda o token na aba, tira do endereço e, aceito como kendoca, vai aos consentimentos", async () => {
    const usuario = userEvent.setup();
    const { roteador, chamadas } = await montarSistema(
      {
        "GET /api/v1/me": [ME(PERFIL), ME(perfilCom(vinculo(A, "Dojo Alfa", "kendoca")))],
        "POST /api/v1/convites/aceitar": aceito("kendoca"),
        "GET /api/v1/responsaveis/menores": { status: 200, corpo: [] },
        "GET /api/v1/termos": { status: 200, corpo: [] },
        [`GET /api/v1/dojos/${A}/consentimentos`]: { status: 200, corpo: [] },
      },
      { historico: ["/convite?token=tok-conv"] },
    );
    await waitFor(() => {
      expect(local(roteador)).toBe("/convite/aceitar");
    });
    expect(chamadas.some((c) => c.metodo === "POST")).toBe(false);
    await usuario.click(await screen.findByRole("button", { name: "Aceitar o convite" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/conta/consentimentos");
    });
    expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({ token: "tok-conv" });
    expect(lerToken("convite")).toBeNull();
  });

  it("aceito como professor, vai para o dojo", async () => {
    const usuario = userEvent.setup();
    guardarToken("convite", "tok-conv");
    const { roteador } = await montarSistema(
      {
        "GET /api/v1/me": [ME(PERFIL), ME(perfilCom(vinculo(A, "Dojo Alfa", "professor")))],
        "POST /api/v1/convites/aceitar": aceito("professor"),
        [`GET /api/v1/dojos/${A}`]: dojo(A, "Dojo Alfa", ["professor"]),
      },
      { historico: ["/convite/aceitar"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Aceitar o convite" }));
    expect(await screen.findByRole("heading", { name: "Dojo Alfa" })).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe(`/dojo/${A}`);
  });

  it("recusa apaga o token; sem token, explica; sem sessão, passa por /entrar sem o token", async () => {
    const usuario = userEvent.setup();
    guardarToken("convite", "tok-conv");
    await montarSistema(
      { "GET /api/v1/me": ME(PERFIL), "POST /api/v1/convites/aceitar": problema(403, "convite-outro-email") },
      { historico: ["/convite/aceitar"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Aceitar o convite" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aceitar o convite" })).toBeDisabled();
    expect(lerToken("convite")).toBeNull();
  });

  it("sem token, explica como seguir", async () => {
    await montarSistema({ "GET /api/v1/me": ME(PERFIL) }, { historico: ["/convite/aceitar"] });
    expect(await screen.findByText(/crie uma com o e-mail do convite/)).toBeInTheDocument();
  });

  it("sem sessão, passa por /entrar sem o token no endereço", async () => {
    const { roteador } = await montarSistema(
      { "GET /api/v1/me": problema(401, "nao-autenticado") },
      { historico: ["/convite?token=tok-conv"] },
    );
    await waitFor(() => {
      expect(local(roteador)).toBe("/entrar?volta=%2Fconvite%2Faceitar");
    });
    expect(lerToken("convite")).toBe("tok-conv");
  });
});
