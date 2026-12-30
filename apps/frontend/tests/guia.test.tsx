import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { CHAVE_BOAS_VINDAS } from "../src/paginas/inicio";
import { montarSistema, PERFIL } from "./apoio";

const perfil = (extra: object = {}) => ({ status: 200, corpo: { ...PERFIL, ...extra } });

describe("guia de uso (/guia)", () => {
  it("abre pelo menu principal e permite navegar pelas quatro seções do tutorial", async () => {
    await montarSistema({ "GET /api/v1/me": perfil() });
    const menu = await screen.findByRole("navigation", { name: "Menu principal" });
    await userEvent.click(within(menu).getByRole("link", { name: "Guia de uso" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Guia de uso do sistema" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Como começar no SenpAI" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Gravação e enquadramento" }));
    expect(
      screen.getByRole("heading", { level: 2, name: "Boas práticas de gravação e enquadramento" }),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Lutas, ao vivo e treinos" }));
    expect(
      screen.getByRole("heading", { level: 2, name: "Escolha o modo certo para cada sessão" }),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Leitura de resultados" }));
    expect(
      screen.getByRole("heading", { level: 2, name: "Como interpretar medições, vereditos e confiança" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Linha tracejada + alerta âmbar")).toBeInTheDocument();
  });

  it("abre direto na seção pedida pela query string", async () => {
    await montarSistema({ "GET /api/v1/me": perfil() }, { historico: ["/guia?secao=resultados"] });
    expect(
      await screen.findByRole("heading", { level: 2, name: "Como interpretar medições, vereditos e confiança" }),
    ).toBeInTheDocument();
  });

  it("explica, em passos, como escolher a placa de vídeo no Windows", async () => {
    await montarSistema({ "GET /api/v1/me": perfil() }, { historico: ["/guia"] });
    const secao = await screen.findByRole("region", { name: "Escolha a placa de vídeo no Windows" });
    const passos = within(secao).getAllByRole("listitem");
    expect(passos).toHaveLength(4);
    expect(passos[0]).toHaveTextContent("Tela → Elementos gráficos");
    expect(passos[2]).toHaveTextContent("Alto desempenho");
    expect(passos[3]).toHaveTextContent("Feche todas as janelas do navegador");
  });

  it("cartão de boas-vindas no início pode ser ocultado e lembra a escolha", async () => {
    await montarSistema({ "GET /api/v1/me": perfil() });
    expect(
      await screen.findByRole("heading", { level: 2, name: "Novo por aqui? Conheça o fluxo completo do SenpAI." }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ocultar cartão de boas-vindas" }));
    expect(
      screen.queryByRole("heading", { level: 2, name: "Novo por aqui? Conheça o fluxo completo do SenpAI." }),
    ).toBeNull();
    expect(window.localStorage.getItem(CHAVE_BOAS_VINDAS)).toBe("1");
  });
});
