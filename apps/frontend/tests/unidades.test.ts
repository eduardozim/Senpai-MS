import { describe, expect, it, vi } from "vitest";

import { criarCliente, ErroApi, exigir, semSessao } from "../src/api/cliente";
import { carregarConfig, ehProducao, validarConfig } from "../src/config";
import { mensagemErro } from "../src/erros";
import { iniciarI18nSistema } from "../src/i18n";
import { AVISO_MFA_REINICIADO, avisoDaEntrada, destinoSeguro, enderecoEntrar } from "../src/navegacao";
import { agrupar } from "../src/paginas/entrar";
import { apiFalsa, json, problema } from "./apoio";

describe("validarConfig", () => {
  it("aceita os quatro ambientes com o endereço do site", () => {
    for (const ambiente of ["dev", "test", "homologacao", "prod"]) {
      expect(validarConfig({ ambiente, site: "https://site.exemplo" })).toEqual({
        ambiente,
        site: "https://site.exemplo/",
      });
    }
  });

  it.each([
    ["ambiente desconhecido", { ambiente: "treino", site: "https://s" }],
    ["sem site", { ambiente: "dev" }],
    ["site perigoso", { ambiente: "dev", site: "javascript:alert(1)" }],
    ["site relativo", { ambiente: "dev", site: "/site" }],
    ["site que não é texto", { ambiente: "dev", site: 1 }],
    ["lista", []],
    ["nulo", null],
  ])("recusa %s", (_caso, dados) => {
    expect(validarConfig(dados)).toBeNull();
  });

  it("só prod é produção", () => {
    expect(ehProducao({ ambiente: "prod", site: "x" })).toBe(true);
    expect(ehProducao({ ambiente: "homologacao", site: "x" })).toBe(false);
  });
});

describe("carregarConfig", () => {
  it("lê /config.json", async () => {
    const buscar = vi.fn(() => Promise.resolve(json(200, { ambiente: "test", site: "https://s.exemplo" })));
    expect(await carregarConfig(buscar)).toEqual({ ambiente: "test", site: "https://s.exemplo/" });
    expect(buscar).toHaveBeenCalledWith("/config.json");
  });

  it.each([
    ["ausente", () => Promise.resolve(json(404))],
    ["sem rede", () => Promise.reject(new TypeError("rede"))],
    ["JSON inválido", () => Promise.resolve(new Response("{", { status: 200 }))],
  ])("%s → null", async (_caso, buscar) => {
    expect(await carregarConfig(buscar)).toBeNull();
  });

  it("usa o fetch do navegador por padrão", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(json(404)));
    expect(await carregarConfig()).toBeNull();
  });
});

describe("cliente", () => {
  it("devolve os dados e manda o corpo em JSON", async () => {
    const api = apiFalsa({ "POST /api/v1/auth/login": { status: 200, corpo: { etapa: "verificar_mfa" } } });
    const cliente = criarCliente(api.buscar, "http://localhost");
    const dados = await exigir(cliente.POST("/api/v1/auth/login", { body: { email: "a@b.invalid", senha: "x" } }));
    expect(dados).toEqual({ etapa: "verificar_mfa" });
    expect(api.chamadas).toEqual([
      { metodo: "POST", caminho: "/api/v1/auth/login", corpo: { email: "a@b.invalid", senha: "x" } },
    ]);
  });

  it("problema RFC 9457 vira ErroApi com o código", async () => {
    const api = apiFalsa({ "GET /api/v1/me": problema(401, "sessao-expirada") });
    const cliente = criarCliente(api.buscar, "http://localhost");
    const erro = await exigir(cliente.GET("/api/v1/me")).catch((e: unknown) => e);
    expect(erro).toBeInstanceOf(ErroApi);
    expect(erro).toMatchObject({ status: 401, codigo: "sessao-expirada", requestId: "req-teste" });
    expect(semSessao(erro)).toBe(true);
  });

  it("erro sem corpo de problema vira erro-http", async () => {
    const api = apiFalsa({ "GET /api/v1/me": { status: 502 } });
    const erro = await exigir(criarCliente(api.buscar, "http://localhost").GET("/api/v1/me")).catch((e: unknown) => e);
    expect(erro).toMatchObject({ status: 502, codigo: "erro-http", requestId: null });
  });

  it("falha de rede vira sem-conexao", async () => {
    const api = apiFalsa({ "GET /api/v1/me": "rede" });
    const erro = await exigir(criarCliente(api.buscar, "http://localhost").GET("/api/v1/me")).catch((e: unknown) => e);
    expect(erro).toMatchObject({ status: 0, codigo: "sem-conexao" });
  });

  it("usa a origem da página e o fetch global por padrão", async () => {
    const buscar = vi.fn((pedido: Request) => Promise.resolve(json(200, { ok: true, url: pedido.url })));
    vi.stubGlobal("fetch", buscar);
    const dados = await exigir(criarCliente().GET("/api/v1/health"));
    expect(dados).toMatchObject({ url: `${window.location.origin}/api/v1/health` });
  });

  it("semSessao não confunde código errado do MFA nem outros erros", () => {
    expect(semSessao(new ErroApi(401, "codigo-mfa-invalido"))).toBe(false);
    expect(semSessao(new ErroApi(403, "sem-permissao"))).toBe(false);
    expect(semSessao(new Error("x"))).toBe(false);
  });
});

describe("mensagemErro", () => {
  it("traduz pelo código e cai na mensagem genérica", async () => {
    const i18n = await iniciarI18nSistema("pt-BR");
    const t = i18n.getFixedT("pt-BR", "sistema");
    expect(mensagemErro(t, new ErroApi(401, "credenciais-invalidas"))).toBe("E-mail ou senha incorretos.");
    expect(mensagemErro(t, new ErroApi(0, "sem-conexao"))).toMatch(/Sem conexão/);
    expect(mensagemErro(t, new ErroApi(418, "codigo-novo"))).toBe("Não foi possível concluir. Tente de novo.");
    expect(mensagemErro(t, new Error("x"))).toBe("Não foi possível concluir. Tente de novo.");
  });
});

describe("navegação", () => {
  it.each([
    [null, "/"],
    ["/historico?aba=1", "/historico?aba=1"],
    ["https://outro.exemplo", "/"],
    ["//outro.exemplo", "/"],
    ["/\\outro.exemplo", "/"],
    ["relativo", "/"],
  ])("destinoSeguro(%s) → %s", (volta, esperado) => {
    expect(destinoSeguro(volta)).toBe(esperado);
  });

  it("enderecoEntrar só leva volta fora do início", () => {
    expect(enderecoEntrar("/")).toBe("/entrar");
    expect(enderecoEntrar("/a?b=1")).toBe("/entrar?volta=%2Fa%3Fb%3D1");
  });

  it("avisoDaEntrada só aceita o aviso conhecido (#164)", () => {
    expect(avisoDaEntrada({ aviso: AVISO_MFA_REINICIADO })).toBe(AVISO_MFA_REINICIADO);
    for (const estado of [null, undefined, "mfa-reiniciado", {}, { aviso: "outro" }]) {
      expect(avisoDaEntrada(estado)).toBeNull();
    }
  });

  it("agrupa o segredo de 4 em 4", () => {
    expect(agrupar("ABCDEFGHIJ")).toBe("ABCD EFGH IJ");
    expect(agrupar("ABCD")).toBe("ABCD");
  });
});
