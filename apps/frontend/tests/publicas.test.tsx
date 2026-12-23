import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { local, montarSistema, problema } from "./apoio";

describe("cadastro", () => {
  async function preencher(usuario: ReturnType<typeof userEvent.setup>, responsavel = "") {
    await usuario.type(screen.getByLabelText("Nome"), " Pessoa Nova ");
    await usuario.type(screen.getByLabelText("E-mail"), "nova@exemplo.invalid");
    await usuario.type(screen.getByLabelText("Senha"), "uma senha longa o bastante");
    await usuario.type(screen.getByLabelText("Data de nascimento"), "2001-02-03");
    if (responsavel !== "") {
      await usuario.type(screen.getByLabelText("E-mail do responsável (para menores de idade)"), responsavel);
    }
    await usuario.click(screen.getByRole("button", { name: "Criar conta" }));
  }

  it("adulto: manda os dados sem o responsável e pede para conferir o e-mail", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      { "POST /api/v1/auth/cadastro": { status: 202, corpo: { status: "verifique-o-email" } } },
      { historico: ["/cadastro"] },
    );
    await preencher(usuario);
    expect(await screen.findByRole("status")).toHaveTextContent("Confira seu e-mail");
    expect(screen.queryByText(/confirmação do responsável/)).toBeNull();
    expect(chamadas[0]?.corpo).toEqual({
      nome: "Pessoa Nova",
      email: "nova@exemplo.invalid",
      senha: "uma senha longa o bastante",
      data_nascimento: "2001-02-03",
    });
  });

  it("menor: manda o responsável e avisa da confirmação dele", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      { "POST /api/v1/auth/cadastro": { status: 202, corpo: { status: "verifique-o-email" } } },
      { historico: ["/cadastro"] },
    );
    await preencher(usuario, "resp@exemplo.invalid");
    expect(await screen.findByText(/confirmação do responsável/)).toBeInTheDocument();
    expect(chamadas[0]?.corpo).toMatchObject({ responsavel_email: "resp@exemplo.invalid" });
  });

  it.each([
    ["menor-requer-responsavel", 403, "Cadastro de menor exige o e-mail do responsável."],
    ["senha-fraca", 422, "Senha fora da política."],
    ["muitas-tentativas", 429, "Muitas tentativas."],
  ])("recusa %s mostra o motivo", async (codigo, status, texto) => {
    const usuario = userEvent.setup();
    await montarSistema({ "POST /api/v1/auth/cadastro": problema(status, codigo) }, { historico: ["/cadastro"] });
    await preencher(usuario);
    expect(await screen.findByRole("alert")).toHaveTextContent(texto);
  });

  it("aviso de privacidade (#189): completo no cadastro, curto no login, sem caixa de marcar", async () => {
    const usuario = userEvent.setup();
    await montarSistema({}, { historico: ["/entrar"] });
    expect(
      screen.getByText(/^Privacidade por padrão: contas de menores dependem de um responsável/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Privacidade por padrão" })).toBeNull();
    await usuario.click(screen.getByRole("link", { name: "Criar conta" }));
    const aviso = screen.getByRole("complementary", { name: "Privacidade por padrão" });
    expect(aviso.querySelectorAll("li")).toHaveLength(4);
    expect(aviso).toHaveTextContent("Contas de menores de idade dependem da confirmação de um responsável.");
    expect(aviso).toHaveTextContent("Os dados não são usados para treinar modelos sem autorização específica.");
    expect(aviso.querySelector("input")).toBeNull();
  });

  it("a tela de acesso leva ao cadastro e de volta", async () => {
    const usuario = userEvent.setup();
    const { roteador } = await montarSistema({}, { historico: ["/entrar"] });
    await usuario.click(screen.getByRole("link", { name: "Criar conta" }));
    expect(roteador.state.location.pathname).toBe("/cadastro");
    await usuario.click(screen.getByRole("link", { name: "Já tenho conta" }));
    expect(roteador.state.location.pathname).toBe("/entrar");
  });
});

describe("esqueci a senha", () => {
  it("pede o link e não diz se a conta existe", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      { "POST /api/v1/auth/recuperacao": { status: 202, corpo: { status: "verifique-o-email" } } },
      { historico: ["/entrar"] },
    );
    await usuario.click(screen.getByRole("link", { name: "Esqueci a senha" }));
    expect(roteador.state.location.pathname).toBe("/recuperar");
    await usuario.type(screen.getByLabelText("E-mail"), " pessoa@exemplo.invalid ");
    await usuario.click(screen.getByRole("button", { name: "Enviar o link" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Se houver conta com este e-mail");
    expect(chamadas[0]?.corpo).toEqual({ email: "pessoa@exemplo.invalid" });
    expect(screen.getByRole("link", { name: "Voltar para entrar" })).toHaveAttribute("href", "/entrar");
  });

  it("muitas tentativas mostram o motivo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      { "POST /api/v1/auth/recuperacao": problema(429, "muitas-tentativas") },
      { historico: ["/recuperar"] },
    );
    await usuario.type(screen.getByLabelText("E-mail"), "pessoa@exemplo.invalid");
    await usuario.click(screen.getByRole("button", { name: "Enviar o link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Muitas tentativas.");
  });
});

describe("links dos e-mails", () => {
  it("confirmar e-mail: tira o token da barra, só envia com o clique e confirma", async () => {
    const usuario = userEvent.setup();
    const { roteador, chamadas } = await montarSistema(
      { "POST /api/v1/auth/email/confirmar": { status: 200, corpo: { status: "email-confirmado" } } },
      { historico: ["/confirmar-email?token=abc_123-x"] },
    );
    await waitFor(() => {
      expect(local(roteador)).toBe("/confirmar-email");
    });
    expect(chamadas).toEqual([]);
    await usuario.click(screen.getByRole("button", { name: "Confirmar e-mail" }));
    expect(await screen.findByRole("status")).toHaveTextContent("E-mail confirmado");
    expect(chamadas).toEqual([
      { metodo: "POST", caminho: "/api/v1/auth/email/confirmar", corpo: { token: "abc_123-x" } },
    ]);
    expect(screen.getByRole("link", { name: "Entrar" })).toHaveAttribute("href", "/entrar");
  });

  it("link usado ou vencido mostra o motivo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      { "POST /api/v1/auth/email/confirmar": problema(400, "token-invalido") },
      { historico: ["/confirmar-email?token=velho"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Confirmar e-mail" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Link inválido, usado ou expirado.");
  });

  it.each(["/confirmar-email", "/cancelar-exclusao?token=", "/recuperar-senha?token=%20"])(
    "sem token (%s), avisa e não mostra a ação",
    async (endereco) => {
      await montarSistema({}, { historico: [endereco] });
      expect(screen.getByRole("alert")).toHaveTextContent("Link inválido, usado ou expirado.");
      expect(screen.queryByRole("button", { name: /Confirmar|Cancelar|Definir/ })).toBeNull();
    },
  );

  it("cancelar exclusão: cancela com o clique", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      { "POST /api/v1/auth/exclusao/cancelar": { status: 200, corpo: { status: "exclusao-cancelada" } } },
      { historico: ["/cancelar-exclusao?token=tok"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Cancelar a exclusão" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Exclusão cancelada");
    expect(chamadas[0]?.corpo).toEqual({ token: "tok" });
  });

  it("cancelar exclusão que já começou mostra o motivo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      { "POST /api/v1/auth/exclusao/cancelar": problema(409, "exclusao-em-execucao") },
      { historico: ["/cancelar-exclusao?token=tok"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Cancelar a exclusão" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A exclusão já começou");
  });

  it("nova senha: confere a repetição, manda token e senha e avisa do fim das sessões", async () => {
    const usuario = userEvent.setup();
    const { roteador, chamadas } = await montarSistema(
      {
        "POST /api/v1/auth/recuperacao/concluir": [
          problema(422, "senha-fraca"),
          { status: 200, corpo: { status: "senha-redefinida" } },
        ],
      },
      { historico: ["/recuperar-senha?token=rec"] },
    );
    await waitFor(() => {
      expect(local(roteador)).toBe("/recuperar-senha");
    });
    await usuario.type(screen.getByLabelText("Nova senha"), "nova senha bem longa");
    await usuario.type(screen.getByLabelText("Repita a nova senha"), "outra senha bem longa");
    await usuario.click(screen.getByRole("button", { name: "Definir a nova senha" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("As duas senhas não são iguais.");
    expect(chamadas).toEqual([]);

    await usuario.clear(screen.getByLabelText("Repita a nova senha"));
    await usuario.type(screen.getByLabelText("Repita a nova senha"), "nova senha bem longa");
    await usuario.click(screen.getByRole("button", { name: "Definir a nova senha" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Senha fora da política.");

    await act(async () => {
      await usuario.click(screen.getByRole("button", { name: "Definir a nova senha" }));
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Todas as sessões da conta foram encerradas.");
    expect(chamadas.at(-1)?.corpo).toEqual({ token: "rec", nova_senha: "nova senha bem longa" });
  });
});
