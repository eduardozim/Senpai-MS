import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { local, montarSistema, PERFIL, problema } from "./apoio";

const URI = "otpauth://totp/SenpAI:pessoa%40exemplo.invalid?secret=JBSWY3DPEHPK3PXP&issuer=SenpAI";

async function preencherCredenciais(usuario: ReturnType<typeof userEvent.setup>) {
  await usuario.type(screen.getByLabelText("E-mail"), " pessoa@exemplo.invalid ");
  await usuario.type(screen.getByLabelText("Senha"), " senha com espaço ");
  await usuario.click(screen.getByRole("button", { name: "Entrar" }));
}

describe("tela de acesso", () => {
  it("e-mail ou senha errados mostram o motivo", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      { "POST /api/v1/auth/login": problema(401, "credenciais-invalidas") },
      { historico: ["/entrar"] },
    );
    await preencherCredenciais(usuario);
    expect(await screen.findByRole("alert")).toHaveTextContent("E-mail ou senha incorretos.");
    // O e-mail vai sem espaços nas pontas; a senha vai exatamente como foi digitada.
    expect(chamadas[0]?.corpo).toEqual({ email: "pessoa@exemplo.invalid", senha: " senha com espaço " });
  });

  it("sem conexão, avisa", async () => {
    const usuario = userEvent.setup();
    await montarSistema({ "POST /api/v1/auth/login": "rede" }, { historico: ["/entrar"] });
    await preencherCredenciais(usuario);
    expect(await screen.findByRole("alert")).toHaveTextContent("Sem conexão com o servidor.");
  });

  it("primeiro acesso: QR code, segredo, ativação, códigos de recuperação e destino", async () => {
    const usuario = userEvent.setup();
    const { roteador, chamadas } = await montarSistema(
      {
        "POST /api/v1/auth/login": { status: 200, corpo: { etapa: "configurar_mfa", validade_mfa_h: 24 } },
        "POST /api/v1/auth/mfa/configurar": { status: 200, corpo: { uri: URI, segredo: "JBSWY3DPEHPK3PXP" } },
        "POST /api/v1/auth/mfa/ativar": [
          problema(401, "codigo-mfa-invalido"),
          { status: 200, corpo: { codigos: ["aaaa-1111", "bbbb-2222"] } },
        ],
        "GET /api/v1/me": { status: 200, corpo: PERFIL },
      },
      { historico: ["/entrar?volta=%2F%3Faba%3D2"] },
    );
    await preencherCredenciais(usuario);

    expect(await screen.findByRole("heading", { name: "Configure a verificação em duas etapas" })).toBeInTheDocument();
    const qr = await screen.findByRole("img", { name: "QR code para o aplicativo autenticador" });
    expect(qr.getAttribute("src")).toMatch(/^data:image\/svg\+xml;charset=utf-8,%3Csvg/);
    expect(screen.getByText("JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();

    await usuario.type(screen.getByLabelText("Código"), "000000");
    await usuario.click(screen.getByRole("button", { name: "Ativar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Código incorreto.");
    // Um código errado no MFA não é perda de sessão: a pessoa continua na tela.
    expect(roteador.state.location.pathname).toBe("/entrar");

    await usuario.clear(screen.getByLabelText("Código"));
    await usuario.type(screen.getByLabelText("Código"), " 123456 ");
    await usuario.click(screen.getByRole("button", { name: "Ativar" }));
    expect(await screen.findByRole("heading", { name: "Códigos de recuperação" })).toBeInTheDocument();
    expect(chamadas.at(-1)?.corpo).toEqual({ codigo: "123456", lembrar: true });
    expect(screen.getByText("aaaa-1111")).toBeInTheDocument();

    const continuar = screen.getByRole("button", { name: "Continuar" });
    expect(continuar).toBeDisabled();
    await usuario.click(screen.getByRole("button", { name: "Copiar os códigos" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Códigos copiados.");
    expect(await navigator.clipboard.readText()).toBe("aaaa-1111\nbbbb-2222");
    await usuario.click(screen.getByRole("checkbox", { name: "Guardei os códigos num lugar seguro" }));
    await usuario.click(continuar);

    await waitFor(() => {
      expect(local(roteador)).toBe("/?aba=2");
    });
    expect(await screen.findByRole("heading", { name: "Olá, Pessoa Teste" })).toBeInTheDocument();
  });

  it("acesso seguinte: verificação do código e destino externo recusado", async () => {
    const usuario = userEvent.setup();
    const { roteador } = await montarSistema(
      {
        "POST /api/v1/auth/login": { status: 200, corpo: { etapa: "verificar_mfa" } },
        "POST /api/v1/auth/mfa/verificar": { status: 200, corpo: { status: "autenticado" } },
        "GET /api/v1/me": { status: 200, corpo: PERFIL },
      },
      { historico: ["/entrar?volta=https%3A%2F%2Foutro.exemplo"] },
    );
    await preencherCredenciais(usuario);
    expect(await screen.findByRole("heading", { name: "Verificação em duas etapas" })).toBeInTheDocument();
    await usuario.type(screen.getByLabelText("Código"), "abcd-1234");
    await usuario.click(screen.getByRole("button", { name: "Verificar" }));
    await waitFor(() => {
      expect(local(roteador)).toBe("/");
    });
  });

  it("a opção de não pedir o código vem marcada, com o prazo do servidor, e a escolha vai no pedido (#316)", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        "POST /api/v1/auth/login": { status: 200, corpo: { etapa: "verificar_mfa", validade_mfa_h: 48 } },
        "POST /api/v1/auth/mfa/verificar": problema(401, "codigo-mfa-invalido"),
      },
      { historico: ["/entrar"] },
    );
    await preencherCredenciais(usuario);
    const opcao = await screen.findByRole("checkbox", { name: "Não pedir o código neste navegador por 48 horas" });
    expect(opcao).toBeChecked();
    expect(opcao).toHaveAccessibleDescription(/A senha continua sendo pedida/);
    await usuario.click(opcao);
    await usuario.type(screen.getByLabelText("Código"), "123456");
    await usuario.click(screen.getByRole("button", { name: "Verificar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Código incorreto.");
    expect(chamadas.at(-1)?.corpo).toEqual({ codigo: "123456", lembrar: false });
    expect(opcao).not.toBeChecked();
  });

  it("com a validade em zero, a opção não aparece", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      { "POST /api/v1/auth/login": { status: 200, corpo: { etapa: "verificar_mfa", validade_mfa_h: 0 } } },
      { historico: ["/entrar"] },
    );
    await preencherCredenciais(usuario);
    await screen.findByLabelText("Código");
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("código ainda válido no navegador, ou MFA opcional em teste local: a sessão já vem completa e vai direto ao destino", async () => {
    const usuario = userEvent.setup();
    const { roteador, chamadas } = await montarSistema(
      {
        "POST /api/v1/auth/login": { status: 200, corpo: { etapa: "concluido" } },
        "GET /api/v1/me": { status: 200, corpo: PERFIL },
      },
      { historico: ["/entrar"] },
    );
    await preencherCredenciais(usuario);
    await waitFor(() => {
      expect(local(roteador)).toBe("/");
    });
    expect(chamadas.some((c) => c.caminho.includes("/mfa/"))).toBe(false);
  });

  it("muitas tentativas no código mostram o motivo, e dá para começar de novo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        "POST /api/v1/auth/login": { status: 200, corpo: { etapa: "verificar_mfa" } },
        "POST /api/v1/auth/mfa/verificar": problema(429, "muitas-tentativas"),
      },
      { historico: ["/entrar"] },
    );
    await preencherCredenciais(usuario);
    await usuario.type(await screen.findByLabelText("Código"), "111111");
    await usuario.click(screen.getByRole("button", { name: "Verificar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Muitas tentativas.");
    await usuario.click(screen.getByRole("button", { name: "Começar de novo" }));
    expect(screen.getByRole("heading", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("tem link de volta ao site institucional", async () => {
    await montarSistema({}, { historico: ["/entrar"] });
    expect(screen.getByRole("link", { name: "Voltar ao site" })).toHaveAttribute("href", "https://site.exemplo/");
  });
});
