import { afterEach, describe, expect, it, vi } from "vitest";

import {
  aplicarTema,
  aplicarTemaInicial,
  armazenamento,
  CHAVE_TEMA,
  gravarTema,
  lerTema,
  sistemaEscuro,
  temaEfetivo,
} from "../src/tema";
import { midiaFalsa } from "./midia";

const quebrado = {
  getItem: () => {
    throw new Error("negado");
  },
  setItem: () => {
    throw new Error("negado");
  },
  removeItem: () => {
    throw new Error("negado");
  },
} as unknown as Storage;

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("tema guardado", () => {
  it("sem escolha, vale o do sistema", () => {
    expect(lerTema(window.localStorage)).toBe("sistema");
    expect(lerTema(null)).toBe("sistema");
  });

  it("guarda claro e escuro; sistema apaga a escolha", () => {
    gravarTema(window.localStorage, "escuro");
    expect(window.localStorage.getItem(CHAVE_TEMA)).toBe("escuro");
    expect(lerTema(window.localStorage)).toBe("escuro");
    gravarTema(window.localStorage, "sistema");
    expect(window.localStorage.getItem(CHAVE_TEMA)).toBeNull();
  });

  it("ignora valor desconhecido", () => {
    window.localStorage.setItem(CHAVE_TEMA, "roxo");
    expect(lerTema(window.localStorage)).toBe("sistema");
  });

  it("armazenamento recusado não quebra a página", () => {
    expect(lerTema(quebrado)).toBe("sistema");
    expect(() => {
      gravarTema(quebrado, "claro");
    }).not.toThrow();
    const janela = {
      get localStorage(): Storage {
        throw new Error("SecurityError");
      },
    } as unknown as Window;
    expect(armazenamento(janela)).toBeNull();
  });
});

describe("tema efetivo", () => {
  it("sistema segue prefers-color-scheme; claro e escuro valem sempre", () => {
    expect(temaEfetivo("sistema", true)).toBe("escuro");
    expect(temaEfetivo("sistema", false)).toBe("claro");
    expect(temaEfetivo("claro", true)).toBe("claro");
    expect(temaEfetivo("escuro", false)).toBe("escuro");
  });

  it("sem matchMedia, o sistema é claro", () => {
    expect(sistemaEscuro({} as Window)).toBe(false);
  });

  it("aplica e tira a classe dark", () => {
    const raiz = document.documentElement;
    aplicarTema(raiz, "escuro");
    expect(raiz).toHaveClass("dark");
    aplicarTema(raiz, "claro");
    expect(raiz).not.toHaveClass("dark");
  });

  it("aplica o tema guardado antes do React", () => {
    vi.stubGlobal("matchMedia", midiaFalsa(true).matchMedia);
    expect(aplicarTemaInicial(window)).toBe("escuro");
    expect(document.documentElement).toHaveClass("dark");
    window.localStorage.setItem(CHAVE_TEMA, "claro");
    expect(aplicarTemaInicial(window)).toBe("claro");
    expect(document.documentElement).not.toHaveClass("dark");
  });
});
