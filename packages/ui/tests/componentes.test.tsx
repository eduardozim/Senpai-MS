import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { i18n } from "i18next";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it } from "vitest";

import { Botao, Marca, MARCA, SeletorIdioma } from "../src";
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
    expect(botao).toHaveClass("bg-destaque");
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
    expect(link).not.toHaveClass("bg-destaque");
  });
});

describe("Marca", () => {
  it("sem link, mostra só o nome", () => {
    comI18n(<Marca />);
    expect(screen.getByText(MARCA)).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("com link, tem nome acessível traduzido", () => {
    comI18n(<Marca href="/" />);
    expect(screen.getByRole("link", { name: "SenpAI, página inicial" })).toHaveAttribute("href", "/");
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
