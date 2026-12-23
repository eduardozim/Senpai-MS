import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Ambiente } from "../src/config";
import { Ambientes } from "../src/paginas/ambientes";
import { Inicio } from "../src/paginas/inicio";
import { renderizar } from "./apoio";

const nunca = () => new Promise<never>(() => undefined);

describe("homepage", () => {
  it("tem as seções, o aviso dos shinpans e Entrar levando à produção", async () => {
    await renderizar(<Inicio carregarEntrada={() => Promise.resolve("https://app.exemplo/entrar")} />);
    expect(await screen.findByRole("link", { name: "Entrar" })).toHaveAttribute("href", "https://app.exemplo/entrar");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Seu Kendo, visto em detalhes.");
    expect(screen.getByText("Evolua no seu tempo.")).toBeInTheDocument();
    expect(screen.getByText(/mostra o que foi medido e o que não deu para medir/)).toBeInTheDocument();
    for (const titulo of ["O que o SenpAI faz", "Como funciona", "Privacidade por padrão"]) {
      expect(screen.getByRole("heading", { level: 2, name: titulo })).toBeInTheDocument();
    }
    expect(screen.getAllByRole("listitem").length).toBeGreaterThanOrEqual(10);
    expect(screen.getByRole("img", { name: /dojo tradicional com um kendoka em chudan-no-kamae/ })).toBeInTheDocument();
    expect(screen.getByText("01 / SenpAI Training")).toBeInTheDocument();
    // Começar agora leva ao cadastro do mesmo sistema do Entrar.
    expect(screen.getByRole("link", { name: "Começar agora" })).toHaveAttribute("href", "https://app.exemplo/cadastro");
    // O cartão de telemetria é exemplo e diz isso na tela (handoff v2.1; ADR 0015, decisão 9).
    const cartao = screen.getByRole("figure", { name: "SenpAI Vision · Telemetria" });
    expect(cartao).toHaveTextContent("Exemplo ilustrativo");
    expect(cartao).toHaveTextContent("94,2%");
    expect(cartao).toHaveTextContent("-33 ms");
    expect(screen.getByText("O SenpAI apoia o treino e não substitui a decisão dos shinpans.")).toBeInTheDocument();
    expect(document.title).toBe("SenpAI: análise de técnica de kendo");
  });

  it("não tem link para a subpágina de ambientes", async () => {
    await renderizar(<Inicio carregarEntrada={() => Promise.resolve("https://app.exemplo/entrar")} />);
    await screen.findByRole("link", { name: "Entrar" });
    for (const link of screen.getAllByRole("link")) {
      expect(link.getAttribute("href")).not.toMatch(/ambientes/);
    }
  });

  it("enquanto carrega, Entrar fica desligado e ocupado", async () => {
    await renderizar(<Inicio carregarEntrada={nunca} />);
    const botao = screen.getByRole("button", { name: "Entrar" });
    expect(botao).toBeDisabled();
    expect(botao).toHaveAttribute("aria-busy", "true");
    expect(botao).toHaveAttribute("title", "Carregando o acesso ao sistema");
  });

  it("sem configuração, Entrar fica desligado com aviso", async () => {
    await renderizar(<Inicio carregarEntrada={() => Promise.resolve(null)} />);
    expect(await screen.findByRole("status")).toHaveTextContent("indisponível");
    const botao = screen.getByRole("button", { name: "Entrar" });
    expect(botao).toBeDisabled();
    expect(botao).toHaveAttribute("aria-busy", "false");
    expect(screen.queryByRole("link", { name: "Entrar" })).toBeNull();
  });

  it("ignora a configuração que chega depois de sair da página", async () => {
    let liberar: (valor: string) => void = () => undefined;
    const atrasado = () =>
      new Promise<string>((resolver) => {
        liberar = resolver;
      });
    const { unmount } = await renderizar(<Inicio carregarEntrada={atrasado} />);
    unmount();
    await act(async () => {
      liberar("https://app.exemplo/entrar");
      await Promise.resolve();
    });
    expect(screen.queryByRole("link", { name: "Entrar" })).toBeNull();
  });

  it("trocar o idioma mantém o texto em português enquanto EN e JA estão em branco", async () => {
    await renderizar(<Inicio carregarEntrada={() => Promise.resolve(null)} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Idioma" }), "en");
    expect(document.documentElement.lang).toBe("en");
    expect(screen.getByRole("heading", { level: 2, name: "Como funciona" })).toBeInTheDocument();
    // O separador decimal segue o idioma.
    expect(screen.getByRole("figure")).toHaveTextContent("94.2%");
  });

  it("sem configuração, Começar agora não aparece", async () => {
    await renderizar(<Inicio carregarEntrada={() => Promise.resolve(null)} />);
    await screen.findByRole("status");
    expect(screen.queryByRole("link", { name: "Começar agora" })).toBeNull();
  });
});

describe("subpágina de ambientes", () => {
  it("lista os ambientes com nome traduzido e endereço", async () => {
    const lista: Ambiente[] = [
      { id: "dev", url: "http://localhost:5173/" },
      { id: "homologacao", url: "https://homologacao.exemplo/" },
    ];
    await renderizar(<Ambientes carregar={() => Promise.resolve(lista)} />);
    expect(await screen.findByRole("link", { name: /Desenvolvimento/ })).toHaveAttribute(
      "href",
      "http://localhost:5173/",
    );
    expect(screen.getByRole("link", { name: /Homologação/ })).toHaveAttribute("href", "https://homologacao.exemplo/");
    expect(screen.getByRole("link", { name: "Voltar à página inicial" })).toHaveAttribute("href", "/");
    expect(document.title).toBe("Ambientes");
  });

  it("mostra carregando e depois lista vazia", async () => {
    let liberar: (valor: Ambiente[]) => void = () => undefined;
    const atrasado = () =>
      new Promise<Ambiente[]>((resolver) => {
        liberar = resolver;
      });
    await renderizar(<Ambientes carregar={atrasado} />);
    expect(screen.getByRole("status")).toHaveTextContent("Carregando os ambientes");
    await act(async () => {
      liberar([]);
      await Promise.resolve();
    });
    expect(screen.getByRole("status")).toHaveTextContent("Nenhum ambiente disponível no momento.");
  });

  it("ignora a lista que chega depois de sair da página", async () => {
    let liberar: (valor: Ambiente[]) => void = () => undefined;
    const atrasado = () =>
      new Promise<Ambiente[]>((resolver) => {
        liberar = resolver;
      });
    const { unmount } = await renderizar(<Ambientes carregar={atrasado} />);
    unmount();
    await act(async () => {
      liberar([{ id: "test", url: "https://teste.exemplo/" }]);
      await Promise.resolve();
    });
    expect(screen.queryByRole("link", { name: /Teste/ })).toBeNull();
  });
});
