import { act, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ErroApi } from "../src/api/cliente";
import { CHAVE_PERFIL } from "../src/api/consultas";
import { useSistema } from "../src/api/contexto";
import { CHAVE_MENU } from "../src/componentes/estrutura";
import { CONFIG_DEV, local, montarSistema, PERFIL, problema } from "./apoio";

const perfil = (extra: object = {}) => ({ status: 200, corpo: { ...PERFIL, ...extra } });

describe("faixa do ambiente", () => {
  it("aparece fora de produção, também na tela de acesso", async () => {
    await montarSistema({}, { historico: ["/entrar"] });
    expect(screen.getByRole("note")).toHaveTextContent(
      "Ambiente de Desenvolvimento. Este não é o sistema de produção.",
    );
  });

  it("some em produção", async () => {
    await montarSistema({}, { historico: ["/entrar"], config: { ...CONFIG_DEV, ambiente: "prod" } });
    expect(screen.queryByRole("note")).toBeNull();
  });
});

describe("rota protegida", () => {
  it("sem sessão, vai para /entrar guardando o destino", async () => {
    const { roteador } = await montarSistema(
      { "GET /api/v1/me": problema(401, "nao-autenticado") },
      { historico: ["/?aba=1"] },
    );
    await waitFor(() => {
      expect(local(roteador)).toBe("/entrar?volta=%2F%3Faba%3D1");
    });
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();
  });

  it("falha do servidor mostra o motivo e deixa tentar de novo", async () => {
    await montarSistema({ "GET /api/v1/me": [problema(503, "servidor-ocupado"), perfil()] });
    expect(await screen.findByRole("alert")).toHaveTextContent("O servidor está ocupado.");
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByRole("heading", { name: "Olá, Pessoa Teste" })).toBeInTheDocument();
  });

  it("enquanto carrega, avisa", async () => {
    await montarSistema({ "GET /api/v1/me": perfil() });
    expect(screen.getByRole("status")).toHaveTextContent("Carregando");
    await screen.findByRole("heading", { name: "Olá, Pessoa Teste" });
  });

  it("sessão que vence no meio do uso leva a /entrar", async () => {
    const { roteador, consultas } = await montarSistema({
      "GET /api/v1/me": [perfil(), problema(401, "sessao-expirada")],
    });
    await screen.findByRole("heading", { name: "Olá, Pessoa Teste" });
    await act(async () => {
      await consultas.refetchQueries({ queryKey: CHAVE_PERFIL });
    });
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/entrar");
    });
  });

  it("um 401 já em /entrar não redireciona de novo", async () => {
    const { roteador, consultas } = await montarSistema({}, { historico: ["/entrar?volta=%2Fx"] });
    await act(async () => {
      await consultas
        .query({ queryKey: ["x"], queryFn: () => Promise.reject(new ErroApi(401, "sessao-expirada")) })
        .catch(() => undefined);
    });
    expect(local(roteador)).toBe("/entrar?volta=%2Fx");
  });
});

describe("início", () => {
  it("mostra o nome e os vínculos com papel e data", async () => {
    await montarSistema({
      "GET /api/v1/me": perfil({
        vinculos: [
          { id: "v1", dojo_id: "d1", dojo_nome: "Dojo Exemplo", papel: "professor", desde: "2026-03-05T12:00:00Z" },
        ],
      }),
    });
    expect(await screen.findByRole("heading", { name: "Olá, Pessoa Teste" })).toBeInTheDocument();
    expect(within(screen.getByRole("main")).getByText("Dojo Exemplo")).toBeInTheDocument();
    expect(screen.getByText(/^Professor desde 5 de março de 2026$/)).toBeInTheDocument();
  });

  it("sem vínculo, diz isso", async () => {
    await montarSistema({ "GET /api/v1/me": perfil() });
    expect(await screen.findByText("Você ainda não tem vínculo com um dojo.")).toBeInTheDocument();
  });
});

describe("estrutura", () => {
  it("recolhe e expande o menu, guardando a escolha", async () => {
    await montarSistema({ "GET /api/v1/me": perfil() });
    const botao = await screen.findByRole("button", { name: "Recolher o menu" });
    expect(botao).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("navigation", { name: "Menu principal" })).toBeInTheDocument();
    await userEvent.click(botao);
    expect(screen.getByRole("button", { name: "Expandir o menu" })).toHaveAttribute("aria-expanded", "false");
    expect(window.localStorage.getItem(CHAVE_MENU)).toBe("recolhido");
    expect(screen.getByRole("link", { name: "Início" })).toHaveAttribute("title", "Início");
    await userEvent.click(screen.getByRole("button", { name: "Expandir o menu" }));
    expect(window.localStorage.getItem(CHAVE_MENU)).toBeNull();
  });

  it("começa recolhido se a escolha estava guardada", async () => {
    window.localStorage.setItem(CHAVE_MENU, "recolhido");
    await montarSistema({ "GET /api/v1/me": perfil() });
    expect(await screen.findByRole("button", { name: "Expandir o menu" })).toBeInTheDocument();
  });

  it("Sair encerra a sessão na API e volta a /entrar", async () => {
    const { roteador, chamadas } = await montarSistema({
      "GET /api/v1/me": perfil(),
      "POST /api/v1/auth/logout": { status: 204 },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Sair" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/entrar");
    });
    expect(chamadas.map((c) => `${c.metodo} ${c.caminho}`)).toContain("POST /api/v1/auth/logout");
  });

  it("Sair sem conexão ainda volta a /entrar", async () => {
    const { roteador } = await montarSistema({ "GET /api/v1/me": perfil(), "POST /api/v1/auth/logout": "rede" });
    await userEvent.click(await screen.findByRole("button", { name: "Sair" }));
    await waitFor(() => {
      expect(roteador.state.location.pathname).toBe("/entrar");
    });
  });
});

describe("contexto", () => {
  it("useSistema fora do provedor é erro de programação", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => renderHook(() => useSistema())).toThrow("ProvedorSistema");
  });
});

describe("página não encontrada", () => {
  it("tem link para o início", async () => {
    await montarSistema({}, { historico: ["/nao-existe"] });
    expect(screen.getByRole("heading", { name: "Página não encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir para o início" })).toHaveAttribute("href", "/");
  });
});
