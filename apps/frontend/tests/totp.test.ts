import { describe, expect, it } from "vitest";

import { base32, passo, totp } from "../e2e/totp";

// RFC 6238, apêndice B: segredo ASCII "12345678901234567890" (em base32 abaixo), SHA-1; aqui os 6 últimos dígitos.
const SEGREDO = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ";

describe("totp do E2E", () => {
  it.each([
    [59, "287082"],
    [1111111109, "081804"],
    [1234567890, "005924"],
    [2000000000, "279037"],
  ])("vetor da RFC 6238 em T=%i", async (segundos, esperado) => {
    expect(await totp(SEGREDO, passo(segundos * 1000))).toBe(esperado);
  });

  it("base32 aceita espaços e minúsculas e recusa letra estranha", () => {
    expect([...base32("gezd gnbv")]).toEqual([...base32("GEZDGNBV")]);
    expect(() => base32("GEZ1")).toThrow("base32");
  });
});
