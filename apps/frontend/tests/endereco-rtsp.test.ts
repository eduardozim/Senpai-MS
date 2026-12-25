import { describe, expect, it } from "vitest";

import { montarEndereco, pareceEndereco, separarEndereco, type CamposRtsp } from "../src/analise/endereco-rtsp";

const CAMPOS: CamposRtsp = {
  ip: "192.168.50.20",
  porta: "8554",
  caminho: "/live",
  usuario: "teste",
  senha: "SenhaDeTeste",
};

describe("separar um endereço colado (F08-08e, #244)", () => {
  it.each([
    ["rtsp://teste:SenhaDeTeste@192.168.50.20:8554/live", CAMPOS],
    ["  RTSP://192.168.50.20\n", { ip: "192.168.50.20", porta: "554", caminho: "", usuario: "", senha: "" }],
    [
      "rtsp://192.168.50.20:554/cam/realmonitor?channel=1&subtype=0",
      { ip: "192.168.50.20", porta: "554", caminho: "/cam/realmonitor?channel=1&subtype=0", usuario: "", senha: "" },
    ],
    ["rtsp://teste:a%40b%3Ac@192.168.50.20:8554/live", { ...CAMPOS, senha: "a@b:c" }],
    ["rtsp://teste:a@b:c/d#e@192.168.50.20:8554/live", { ...CAMPOS, senha: "a@b:c/d#e" }],
    ["rtsp://teste:100%@192.168.50.20:8554/live", { ...CAMPOS, senha: "100%" }],
    ["rtsp://teste@192.168.50.20:8554/live", { ...CAMPOS, senha: "" }],
  ])("%s", (texto, campos) => {
    expect(pareceEndereco(texto)).toBe(true);
    expect(separarEndereco(texto)).toEqual(campos);
  });

  it("o que não dá para separar", () => {
    expect(pareceEndereco("http://192.168.50.20/live")).toBe(false);
    expect(pareceEndereco("192.168.50.20")).toBe(false);
    expect(separarEndereco("rtsp://")).toBeNull();
    expect(separarEndereco("rtsp://192.168.50.20:porta/live")).toBeNull();
  });
});

describe("montar o endereço para o backend", () => {
  it("com usuário e senha, e os símbolos codificados", () => {
    expect(montarEndereco(CAMPOS, false)).toEqual({
      endereco: "rtsp://teste:SenhaDeTeste@192.168.50.20:8554/live",
    });
    expect(montarEndereco({ ...CAMPOS, usuario: " teste ", senha: "s@nhá:/?#% !" }, false)).toEqual({
      endereco: "rtsp://teste:s%40nh%C3%A1%3A%2F%3F%23%25%20!@192.168.50.20:8554/live",
    });
  });

  it("sem usuário e senha, só com a escolha explícita", () => {
    expect(montarEndereco(CAMPOS, true)).toEqual({ endereco: "rtsp://192.168.50.20:8554/live" });
    for (const falta of [{ usuario: "" }, { senha: "" }, { usuario: " ", senha: "" }]) {
      expect(montarEndereco({ ...CAMPOS, ...falta }, false)).toEqual({ falha: "acesso" });
    }
  });

  it.each([
    ["", ""],
    ["live", "/live"],
    ["/Streaming/Channels/101", "/Streaming/Channels/101"],
    [" cam/realmonitor?channel=1&subtype=0 ", "/cam/realmonitor?channel=1&subtype=0"],
    ["?channel=1", "?channel=1"],
  ])("caminho %j", (caminho, esperado) => {
    expect(montarEndereco({ ...CAMPOS, caminho }, true)).toEqual({
      endereco: `rtsp://192.168.50.20:8554${esperado}`,
    });
  });

  it("aponta o campo a corrigir", () => {
    for (const ip of ["", "192.168.50", "192.168.50.256", "192.168.050.020", "camera.local", "rtsp://x:y"]) {
      expect(montarEndereco({ ...CAMPOS, ip }, false)).toEqual({ falha: "ip" });
    }
    for (const porta of ["", "0", "80", "1023", "65536", "porta"]) {
      expect(montarEndereco({ ...CAMPOS, porta }, false)).toEqual({ falha: "porta" });
    }
    for (const porta of ["554", "1024", "65535"]) {
      expect(montarEndereco({ ...CAMPOS, porta }, false)).toHaveProperty("endereco");
    }
    for (const caminho of ["/livé", "/a b", "/a?", "/a?b=1?c=2", "/a#b", `/${"a".repeat(200)}`]) {
      expect(montarEndereco({ ...CAMPOS, caminho }, false)).toEqual({ falha: "caminho" });
    }
  });
});
