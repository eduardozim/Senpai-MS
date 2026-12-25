import { describe, expect, it } from "vitest";

import { CHAVE_IDIOMA, iniciarI18n, normalizarIdioma } from "../src/i18n";

describe("normalizarIdioma", () => {
  it.each([
    ["pt-BR", "pt-BR"],
    ["pt-PT", "pt-BR"],
    ["pt", "pt-BR"],
    ["en-US", "en"],
    ["EN", "en"],
    ["en_GB", "en"],
    ["ja-JP", "ja"],
    ["ja", "ja"],
    ["fr-FR", "pt-BR"],
    ["", "pt-BR"],
  ])("%s → %s", (entrada, esperado) => {
    expect(normalizarIdioma(entrada)).toBe(esperado);
  });
});

describe("iniciarI18n", () => {
  it("PT-BR fixo traduz e marca o <html lang>", async () => {
    const i18n = await iniciarI18n({ idioma: "pt-BR" });
    expect(i18n.t("tema.escuro")).toBe("Escuro");
    expect(document.documentElement.lang).toBe("pt-BR");
  });

  it("EN e JA traduzem os rótulos comuns e chaves em branco caem no português", async () => {
    const i18n = await iniciarI18n({
      idioma: "ja",
      namespace: "app",
      recursos: { "pt-BR": { app: { aviso: "Texto padrão" } }, ja: { app: { aviso: "" } } },
    });
    expect(i18n.language).toBe("ja");
    expect(i18n.t("tema.escuro", { ns: "comum" })).toBe("ダーク");
    expect(i18n.t("aviso")).toBe("Texto padrão");
    expect(document.documentElement.lang).toBe("ja");
  });

  it("junta os dicionários do app aos comuns", async () => {
    const i18n = await iniciarI18n({
      idioma: "en",
      namespace: "app",
      recursos: { "pt-BR": { app: { ola: "Olá" } }, en: { app: { ola: "Hello" } } },
    });
    expect(i18n.t("ola")).toBe("Hello");
    expect(i18n.t("tema.claro", { ns: "comum" })).toBe("Light");
  });

  it("detecta pelo navegador quando não há escolha guardada", async () => {
    // O jsdom anuncia en-US.
    const i18n = await iniciarI18n();
    expect(i18n.language).toBe("en");
  });

  it("a escolha guardada vale sobre o navegador e é atualizada ao trocar", async () => {
    window.localStorage.setItem(CHAVE_IDIOMA, "ja");
    const i18n = await iniciarI18n();
    expect(i18n.language).toBe("ja");
    await i18n.changeLanguage("pt-BR");
    expect(window.localStorage.getItem(CHAVE_IDIOMA)).toBe("pt-BR");
    expect(document.documentElement.lang).toBe("pt-BR");
  });

  it("escolha guardada estranha vira PT-BR", async () => {
    window.localStorage.setItem(CHAVE_IDIOMA, "pt-PT");
    const i18n = await iniciarI18n();
    expect(i18n.language).toBe("pt-BR");
  });
});
