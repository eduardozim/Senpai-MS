import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { i18n } from "i18next";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it } from "vitest";

import { Botao, Estado, Marca, MARCA, SeletorIdioma, type TipoEstado } from "../src";
import { iniciarI18n } from "../src/i18n";

let instancia: i18n;

beforeEach(async () => {
  instancia = await iniciarI18n({ idioma: "pt-BR" });
});

function comI18n(filho: ReactNode) {
  return render(<I18nextProvider i18n={instancia}>{filho}</I18nextProvider>);
}

describe("Botao", () => {
  it("é um <button> com a variante padrão", () => {
    render(<Botao type="button">x</Botao>);
    const botao = screen.getByRole("button", { name: "x" });
    expect(botao.tagName).toBe("BUTTON");
    expect(botao).toHaveClass("bg-primaria");
  });

  it("asChild passa o estilo a um link", () => {
    render(
      <Botao asChild variante="contorno" tamanho="grande" className="extra">
        <a href="/destino">x</a>
      </Botao>,
    );
    const link = screen.getByRole("link", { name: "x" });
    expect(link).toHaveAttribute("href", "/destino");
    expect(link).toHaveClass("border", "h-12", "extra");
    expect(link).not.toHaveClass("bg-primaria");
  });
});

describe("Estado", () => {
  it.each<[TipoEstado, string]>([
    ["sucesso", "text-sucesso"],
    ["atencao", "text-atencao"],
    ["erro", "text-erro"],
    ["info", "text-info"],
    ["processamento", "text-processamento"],
    ["neutro", "text-neutro"],
  ])("%s tem cor, ícone decorativo e texto", (tipo, cor) => {
    const { container } = render(<Estado tipo={tipo}>Rótulo</Estado>);
    const estado = container.querySelector(`[data-estado="${tipo}"]`);
    expect(estado).toHaveClass(cor);
    expect(estado?.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByText("Rótulo")).toBeInTheDocument();
  });

  it("só o processamento gira, e só sem redução de movimento", () => {
    const { container } = render(
      <>
        <Estado tipo="processamento">a</Estado>
        <Estado tipo="info" className="extra">
          b
        </Estado>
      </>,
    );
    expect(container.querySelector('[data-estado="processamento"] svg')).toHaveClass("motion-safe:animate-spin");
    expect(container.querySelector('[data-estado="info"] svg')).not.toHaveClass("motion-safe:animate-spin");
    expect(container.querySelector('[data-estado="info"]')).toHaveClass("extra");
  });
});

describe("Marca", () => {
  it("sem link, mostra só o nome", () => {
    comI18n(<Marca />);
    const nome = document.querySelector('[data-marca="nome"]');
    expect(nome).toHaveTextContent(MARCA);
    // "AI" em Bambu (identidade visual v2.0): o nome inteiro continua sendo lido como "SenpAI".
    expect(screen.getByText("AI")).toHaveClass("text-secundaria");
    expect(document.querySelector('[data-marca="simbolo"]')).toHaveAttribute("aria-hidden", "true");
    expect(document.querySelector('[data-marca="simbolo"] g')).toHaveAttribute("fill", "var(--marca)");
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("com link, tem nome acessível traduzido", () => {
    comI18n(<Marca href="/" />);
    expect(screen.getByRole("link", { name: "SenpAI, página inicial" })).toHaveAttribute("href", "/");
  });
});

describe("Marca completa", () => {
  it("o cabeçalho do site usa a versão com a cruz e os nós; o padrão é a micro", () => {
    comI18n(
      <>
        <Marca completo />
        <Marca />
      </>,
    );
    const versoes = [...document.querySelectorAll('[data-marca="simbolo"]')].map((s) => s.getAttribute("data-versao"));
    expect(versoes).toEqual(["completa", "micro"]);
    expect(document.querySelectorAll('[data-versao="completa"] circle').length).toBeGreaterThan(
      document.querySelectorAll('[data-versao="micro"] circle').length,
    );
  });
});

describe("SeletorIdioma", () => {
  it("lista os idiomas pelo nome nativo e troca o idioma", async () => {
    comI18n(<SeletorIdioma />);
    const seletor = screen.getByRole("combobox", { name: "Idioma" });
    expect(seletor).toHaveValue("pt-BR");
    expect(screen.getAllByRole("option").map((opcao) => opcao.textContent)).toEqual(["Português", "English", "日本語"]);
    await userEvent.selectOptions(seletor, "ja");
    expect(instancia.language).toBe("ja");
    expect(document.documentElement.lang).toBe("ja");
    expect(seletor).toHaveValue("ja");
  });
});
