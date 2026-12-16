import { act, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { i18n } from "i18next";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { SeletorTema } from "../src/componentes/seletor-tema";
import { iniciarI18n } from "../src/i18n";
import { CHAVE_TEMA } from "../src/tema";
import { ProvedorTema, useTema } from "../src/tema-react";
import { midiaFalsa } from "./midia";

let instancia: i18n;

beforeAll(async () => {
  instancia = await iniciarI18n({ idioma: "pt-BR" });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function montar() {
  return render(
    <I18nextProvider i18n={instancia}>
      <ProvedorTema>
        <SeletorTema />
      </ProvedorTema>
    </I18nextProvider>,
  );
}

describe("SeletorTema", () => {
  it("começa no tema do sistema e segue a mudança do sistema", () => {
    const midia = midiaFalsa(false);
    vi.stubGlobal("matchMedia", midia.matchMedia);
    const { unmount } = montar();
    expect(screen.getByRole("group", { name: "Tema" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Do sistema" })).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement).not.toHaveClass("dark");
    act(() => {
      midia.mudar(true);
    });
    expect(document.documentElement).toHaveClass("dark");
    unmount();
    expect(midia.ouvintes.size).toBe(0);
  });

  it("a escolha vale sobre o sistema e fica só no navegador", async () => {
    vi.stubGlobal("matchMedia", midiaFalsa(true).matchMedia);
    montar();
    await userEvent.click(screen.getByRole("button", { name: "Claro" }));
    expect(screen.getByRole("button", { name: "Claro" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Do sistema" })).toHaveAttribute("aria-pressed", "false");
    expect(document.documentElement).not.toHaveClass("dark");
    expect(window.localStorage.getItem(CHAVE_TEMA)).toBe("claro");
    await userEvent.click(screen.getByRole("button", { name: "Escuro" }));
    expect(document.documentElement).toHaveClass("dark");
    await userEvent.click(screen.getByRole("button", { name: "Do sistema" }));
    expect(window.localStorage.getItem(CHAVE_TEMA)).toBeNull();
    expect(document.documentElement).toHaveClass("dark");
  });

  it("funciona sem matchMedia", () => {
    vi.stubGlobal("matchMedia", undefined);
    montar();
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("useTema fora do provedor é erro de programação", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => renderHook(() => useTema())).toThrow("ProvedorTema");
  });
});
