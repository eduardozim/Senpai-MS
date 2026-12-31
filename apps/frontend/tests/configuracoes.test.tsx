import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { montarSistema, PERFIL, problema } from "./apoio";

const API = "/api/v1/admin/configuracoes";
const ok = (corpo: unknown) => ({ status: 200, corpo });
const historico = ["/admin/configuracoes"];
const admin = { "GET /api/v1/me": ok({ ...PERFIL, administrador: true }) };

async function preencher(usuario: ReturnType<typeof userEvent.setup>, horas: string) {
  const prazo = await screen.findByLabelText("Prazo em horas");
  await usuario.clear(prazo);
  await usuario.type(prazo, horas);
  await usuario.type(screen.getByLabelText("Sua senha"), "senha de teste");
  await usuario.type(screen.getByLabelText("Código do aplicativo ou de recuperação"), "123 456");
  await usuario.click(screen.getByRole("button", { name: "Salvar o prazo" }));
}

describe("configurações da plataforma (#316)", () => {
  it("mostra o prazo atual, salva o novo e limpa a senha e o código", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...admin,
        [`GET ${API}`]: ok({ validade_mfa_h: 24, alterado_em: null }),
        [`PUT ${API}`]: ok({ validade_mfa_h: 1, alterado_em: "2026-12-31T15:00:00Z" }),
      },
      { historico },
    );
    expect(await screen.findByText("Hoje: 24 horas.")).toBeInTheDocument();
    expect(screen.queryByText(/Última mudança/)).toBeNull();
    expect(screen.getByRole("link", { name: "Configurações" })).toHaveAttribute("href", "/admin/configuracoes");

    await preencher(usuario, "1");
    expect(await screen.findByRole("status")).toHaveTextContent("Prazo salvo.");
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({
      validade_mfa_h: 1,
      senha: "senha de teste",
      codigo: "123456",
    });
    expect(screen.getByText("Hoje: 1 hora.")).toBeInTheDocument();
    expect(screen.getByText(/Última mudança: 31 de dez\. de 2026/)).toBeInTheDocument();
    expect(screen.getByLabelText("Sua senha")).toHaveValue("");
    expect(screen.getByLabelText("Código do aplicativo ou de recuperação")).toHaveValue("");
  });

  it("senha ou código errados: mostra o motivo e o prazo não muda", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...admin,
        [`GET ${API}`]: ok({ validade_mfa_h: 0, alterado_em: null }),
        [`PUT ${API}`]: problema(403, "reautenticacao-invalida"),
      },
      { historico },
    );
    expect(await screen.findByText("Hoje: o código é pedido sempre.")).toBeInTheDocument();
    await preencher(usuario, "72");
    expect(await screen.findByRole("alert")).toHaveTextContent("Senha ou código de verificação incorretos.");
    expect(screen.getByText("Hoje: o código é pedido sempre.")).toBeInTheDocument();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("falha ao carregar: avisa e tenta de novo", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...admin,
        [`GET ${API}`]: [problema(403, "origem-recusada"), ok({ validade_mfa_h: 24, alterado_em: null })],
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Hoje: 24 horas.")).toBeInTheDocument();
  });

  it("quem não administra não vê a tela, nem o servidor é consultado", async () => {
    const { chamadas } = await montarSistema({ "GET /api/v1/me": ok(PERFIL) }, { historico });
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByLabelText("Prazo em horas")).toBeNull();
    expect(chamadas.some((c) => c.caminho.includes("configuracoes"))).toBe(false);
  });
});
