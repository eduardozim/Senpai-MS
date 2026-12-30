import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Ambiente } from "../src/config";
import { Ambientes } from "../src/paginas/ambientes";
import { Dojo } from "../src/paginas/dojo";
import { Inicio } from "../src/paginas/inicio";
import { Metodologia } from "../src/paginas/metodologia";
import { Perguntas } from "../src/paginas/perguntas";
import { Recursos } from "../src/paginas/recursos";
import { Tecnologia } from "../src/paginas/tecnologia";
import { renderizar } from "./apoio";

const nunca = () => new Promise<never>(() => undefined);

describe("homepage", () => {
  it("tem as seções, o aviso dos shinpans e Entrar levando à produção", async () => {
    await renderizar(<Inicio carregarEntrada={() => Promise.resolve("https://app.exemplo/entrar")} />);
    expect(await screen.findByRole("link", { name: "Entrar" })).toHaveAttribute("href", "https://app.exemplo/entrar");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Seu Kendo, visto em detalhes.");
    expect(screen.getAllByText("Evolua no seu tempo.").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/mostra o que foi medido e o que não deu para medir/)).toBeInTheDocument();
    for (const titulo of ["O que o SenpAI faz", "Como funciona", "Privacidade por padrão"]) {
      expect(screen.getByRole("heading", { level: 2, name: titulo })).toBeInTheDocument();
    }
    expect(screen.getAllByRole("listitem").length).toBeGreaterThanOrEqual(10);
    expect(screen.getByRole("img", { name: /dojo tradicional com um kendoka em chudan-no-kamae/ })).toBeInTheDocument();
    expect(screen.getByText("01 / SenpAI Training")).toBeInTheDocument();
    // Começar agora leva ao cadastro do mesmo sistema do Entrar (aparece na abertura e na chamada final).
    for (const link of screen.getAllByRole("link", { name: "Começar agora" })) {
      expect(link).toHaveAttribute("href", "https://app.exemplo/cadastro");
    }
    // O cartão de telemetria é exemplo e diz isso na tela (handoff v2.1; ADR 0015, decisão 9).
    const cartao = screen.getByRole("figure", { name: "SenpAI Vision · Telemetria" });
    expect(cartao).toHaveTextContent("Exemplo ilustrativo");
    expect(cartao).toHaveTextContent("94,2%");
    expect(cartao).toHaveTextContent("-33 ms");
    // Prévia interativa do player desktop alterna entre golpe válido e trecho de baixa confiança.
    const playerDesktop = screen.getByRole("region", { name: /Revise cada golpe quadro a quadro/ });
    expect(playerDesktop).toHaveClass("dark");
    expect(within(playerDesktop).getByText("Exemplo ilustrativo")).toBeInTheDocument();
    await userEvent.click(within(playerDesktop).getByRole("button", { name: /Kote · Shiro/ }));
    expect(within(playerDesktop).getByText("Baixa confiança nas pernas")).toBeInTheDocument();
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

  it("trocar o idioma traduz a página para inglês e japonês e adapta o separador decimal", async () => {
    await renderizar(<Inicio carregarEntrada={() => Promise.resolve(null)} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Idioma" }), "en");
    expect(document.documentElement.lang).toBe("en");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("See your Kendo in detail.");
    expect(screen.getByRole("heading", { level: 2, name: "How it works" })).toBeInTheDocument();
    // O separador decimal segue o idioma.
    expect(screen.getByRole("figure")).toHaveTextContent("94.2%");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Language" }), "ja");
    expect(document.documentElement.lang).toBe("ja");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("あなたの剣道を、細部まで。");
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

describe("páginas do handoff v2.1 (#184)", () => {
  const entrada = () => Promise.resolve("https://app.exemplo/entrar");

  it("a navegação leva às cinco páginas e marca a aberta", async () => {
    await renderizar(<Tecnologia carregarEntrada={entrada} />);
    const nav = screen.getByRole("navigation", { name: "Páginas do site" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      "/recursos/",
      "/tecnologia/",
      "/metodologia/",
      "/dojo/",
      "/perguntas/",
    ]);
    expect(within(nav).getByRole("link", { name: "Tecnologia" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Dojo" })).not.toHaveAttribute("aria-current");
    expect(await screen.findByRole("link", { name: "Entrar" })).toHaveAttribute("href", "https://app.exemplo/entrar");
  });

  it("na homepage, nenhuma página fica marcada", async () => {
    await renderizar(<Inicio carregarEntrada={entrada} />);
    const nav = screen.getByRole("navigation", { name: "Páginas do site" });
    for (const link of within(nav).getAllByRole("link")) {
      expect(link).not.toHaveAttribute("aria-current");
    }
  });

  it("Tecnologia: player escuro com medição, avaliação e confiança separadas, marcado como exemplo", async () => {
    await renderizar(<Tecnologia carregarEntrada={entrada} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Pose no navegador");
    expect(screen.getByText("02 / Tecnologia")).toBeInTheDocument();
    const player = screen.getByRole("region", { name: "Como um golpe aparece no player" });
    expect(player).toHaveClass("dark");
    expect(within(player).getByText("Exemplo ilustrativo")).toBeInTheDocument();
    for (const titulo of ["Medição", "Avaliação", "Confiança", "Dica do SenpAI"]) {
      expect(within(player).getByText(titulo)).toBeInTheDocument();
    }
    expect(player).toHaveTextContent("-33 ms");
    expect(player).toHaveTextContent("O pé chegou 33 ms antes da mão.");
    expect(within(player).getByText("Válido").closest("[data-estado]")).toHaveAttribute("data-estado", "sucesso");
    expect(within(player).getByText("Baixa nas pernas").closest("[data-estado]")).toHaveAttribute(
      "data-estado",
      "atencao",
    );
    // Baixa confiança: as pernas saem tracejadas (só ilustração; no player real é a proposta C).
    const ilustracao = within(player).getByRole("img", { name: /linha tracejada/ });
    expect(ilustracao.querySelectorAll('line[stroke-dasharray="12 8"]').length).toBe(8);
    expect(screen.getByRole("heading", { level: 2, name: "Por dentro" })).toBeInTheDocument();
    expect(screen.getByText(/YOLO26 Pose roda no navegador/)).toBeInTheDocument();
    expect(document.title).toBe("Tecnologia · SenpAI");
  });

  it("a ilustração da homepage não tem trecho tracejado", async () => {
    await renderizar(<Inicio carregarEntrada={entrada} />);
    const ilustracao = screen.getByRole("img", { name: /dojo tradicional/ });
    expect(ilustracao.querySelectorAll("line[stroke-dasharray]").length).toBe(0);
  });

  it("Metodologia: critérios avaliados de um lado, o papel do sensei e do dojo do outro", async () => {
    await renderizar(<Metodologia carregarEntrada={entrada} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("O SenpAI apoia. O sensei ensina.");
    const senpai = screen.getByRole("region", { name: "Onde o SenpAI ajuda" });
    for (const criterio of [
      "Impacto no alvo",
      "Sincronia do fumikomi",
      "Postura",
      "Zanshin físico",
      "Hasuji",
      "Seme",
    ]) {
      expect(within(senpai).getByText(criterio)).toBeInTheDocument();
    }
    const dojo = screen.getByRole("region", { name: "O que fica com o sensei e o dojo" });
    expect(dojo).toHaveClass("dark");
    for (const item of ["Maai", "Kiai", "Etiqueta", "Zanshin mental", "A decisão dos shinpans"]) {
      expect(within(dojo).getByText(item)).toBeInTheDocument();
    }
    const dica = screen.getByRole("figure", { name: "Como o SenpAI fala" });
    expect(dica).toHaveTextContent("Exemplo ilustrativo");
    expect(document.title).toBe("Metodologia · SenpAI");
  });

  it("Dojo: resumo e gráfico marcados como exemplo, tabela para leitor de tela e faixa de privacidade", async () => {
    await renderizar(<Dojo carregarEntrada={entrada} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("A evolução do dojo");
    const resumo = screen.getByRole("region", { name: "Resumo do mês" });
    expect(resumo).toHaveTextContent("Exemplo ilustrativo");
    expect(resumo).toHaveTextContent("318");
    expect(resumo).toHaveTextContent("71%");
    expect(resumo).toHaveTextContent("9%");
    const grafico = screen.getByRole("figure", { name: "Golpes com postura válida, por semana" });
    expect(grafico).toHaveTextContent("Exemplo ilustrativo");
    expect(within(grafico).getByRole("img", { name: /de 58% na semana 1 para 78% na semana 8/ })).toBeInTheDocument();
    const tabela = within(grafico).getByRole("table");
    expect(within(tabela).getAllByRole("row")).toHaveLength(9);
    expect(within(tabela).getByRole("rowheader", { name: "S8" })).toBeInTheDocument();
    const privacidade = screen.getByRole("region", { name: "Gravação no dojo e menores de idade" });
    expect(within(privacidade).getAllByRole("listitem")).toHaveLength(4);
    expect(document.title).toBe("Dojo · SenpAI");
  });

  it("Dojo em inglês: números com o formato do idioma", async () => {
    await renderizar(<Dojo carregarEntrada={entrada} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Idioma" }), "en");
    expect(screen.getByRole("region", { name: "Monthly summary" })).toHaveTextContent("318");
    expect(screen.getByRole("figure", { name: "Strikes with valid posture, by week" })).toHaveTextContent("78%");
  });

  it("Recursos: apresenta lutas, keiko, ensino e seção escura de 4 câmeras", async () => {
    await renderizar(<Recursos carregarEntrada={entrada} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Do keiko individual à luta com quatro câmeras.",
    );
    expect(screen.getByText("05 / Recursos")).toBeInTheDocument();
    const multi = screen.getByRole("region", { name: /Até quatro ângulos sincronizados/ });
    expect(multi).toHaveClass("dark");
    expect(within(multi).getByText("Exemplo ilustrativo")).toBeInTheDocument();
    expect(within(multi).getAllByRole("listitem")).toHaveLength(4);
    expect(document.title).toBe("Recursos · SenpAI");
  });

  it("Perguntas: exibe acordeões acessíveis agrupados por tema", async () => {
    await renderizar(<Perguntas carregarEntrada={entrada} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Dúvidas comuns sobre o SenpAI.");
    expect(screen.getByText("06 / Perguntas Frequentes")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Sistema e equipamentos" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Kendo e metodologia" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Privacidade, LGPD e menores" })).toBeInTheDocument();
    expect(screen.getByText("O SenpAI substitui o sensei?")).toBeInTheDocument();
    const perguntas = screen.getAllByRole("group").map((grupo) => grupo.querySelector("summary")?.textContent);
    const placa = perguntas.indexOf("Preciso de uma placa de vídeo cara para usar?");
    expect(perguntas[placa + 1]).toBe("Meu computador tem duas placas de vídeo. Como escolho qual usar?");
    expect(screen.getByText(/Tela → Elementos gráficos/)).toBeInTheDocument();
    expect(document.title).toBe("Perguntas frequentes · SenpAI");
  });
});
