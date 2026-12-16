import { describe, expect, it, vi } from "vitest";

import { carregarAmbientes, carregarEntrada, enderecoSeguro } from "../src/config";
import { resposta } from "./apoio";

describe("enderecoSeguro", () => {
  it.each([
    ["https://app.exemplo", "https://app.exemplo/"],
    ["http://localhost:5173", "http://localhost:5173/"],
    ["javascript:alert(1)", null],
    ["ftp://exemplo", null],
    ["/relativo", null],
    ["", null],
    [42, null],
    [null, null],
  ])("%s → %s", (entrada, esperado) => {
    expect(enderecoSeguro(entrada)).toBe(esperado);
  });
});

describe("carregarEntrada", () => {
  it("leva a /entrar do sistema de produção, lendo /config.json", async () => {
    const buscar = vi.fn(() => Promise.resolve(resposta({ sistema: "https://app.exemplo" })));
    expect(await carregarEntrada(buscar)).toBe("https://app.exemplo/entrar");
    expect(buscar).toHaveBeenCalledWith("/config.json");
  });

  it("respeita um caminho base", async () => {
    const buscar = () => Promise.resolve(resposta({ sistema: "https://exemplo/senpai/" }));
    expect(await carregarEntrada(buscar)).toBe("https://exemplo/senpai/entrar");
  });

  it.each([
    ["arquivo ausente", () => Promise.resolve(resposta(null, false))],
    ["falha de rede", () => Promise.reject(new Error("rede"))],
    ["JSON inválido", () => Promise.resolve(resposta(new SyntaxError("json")))],
    ["sem o campo", () => Promise.resolve(resposta({}))],
    ["lista em vez de objeto", () => Promise.resolve(resposta([]))],
    ["endereço perigoso", () => Promise.resolve(resposta({ sistema: "javascript:alert(1)" }))],
  ])("%s → null", async (_caso, buscar) => {
    expect(await carregarEntrada(buscar)).toBeNull();
  });
});

describe("carregarAmbientes", () => {
  it("lê /ambientes.json e só aceita ids conhecidos com endereço válido", async () => {
    const buscar = vi.fn(() =>
      Promise.resolve(
        resposta({
          ambientes: [
            { id: "dev", url: "http://localhost:5173" },
            { id: "test", url: "https://teste.exemplo" },
            { id: "prod", url: "https://app.exemplo" },
            { id: "homologacao", url: "javascript:alert(1)" },
            "lixo",
            null,
          ],
        }),
      ),
    );
    expect(await carregarAmbientes(buscar)).toEqual([
      { id: "dev", url: "http://localhost:5173/" },
      { id: "test", url: "https://teste.exemplo/" },
    ]);
    expect(buscar).toHaveBeenCalledWith("/ambientes.json");
  });

  it.each([
    ["arquivo ausente", () => Promise.resolve(resposta(null, false))],
    ["sem lista", () => Promise.resolve(resposta({ ambientes: {} }))],
    ["não é objeto", () => Promise.resolve(resposta("x"))],
  ])("%s → lista vazia", async (_caso, buscar) => {
    expect(await carregarAmbientes(buscar)).toEqual([]);
  });

  it("usa o fetch do navegador por padrão", async () => {
    const buscar = vi.fn(() => Promise.resolve(resposta({ ambientes: [] })));
    vi.stubGlobal("fetch", buscar);
    expect(await carregarAmbientes()).toEqual([]);
    expect(await carregarEntrada()).toBeNull();
    expect(buscar).toHaveBeenCalledTimes(2);
  });
});
