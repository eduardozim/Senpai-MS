import { describe, expect, it } from "vitest";

import { formatadorDecimal } from "../src/numeros";

describe("separador decimal pelo idioma (#189, D2)", () => {
  it("vírgula em português, ponto em inglês e japonês, com as casas pedidas", () => {
    expect(formatadorDecimal("pt-BR")(1.5, 2)).toBe("1,50");
    expect(formatadorDecimal("en")(1.5, 2)).toBe("1.50");
    expect(formatadorDecimal("ja")(1.5, 2)).toBe("1.50");
  });

  it("zero casas, negativos e milhar", () => {
    const pt = formatadorDecimal("pt-BR");
    const en = formatadorDecimal("en");
    expect(pt(-33, 0)).toBe("-33");
    expect(pt(12.6, 0)).toBe("13");
    expect(pt(1234.5, 1)).toBe("1.234,5");
    expect(en(1234.5, 1)).toBe("1,234.5");
  });

  // O Intl.NumberFormat sozinho daria 1.01 para 1.005 e 1.5 para 1.45; o toFixed dá 1.00 e 1.4.
  it("arredonda como o toFixed que substitui; só o separador muda", () => {
    const en = formatadorDecimal("en");
    for (const [valor, casas] of [
      [0.125, 2],
      [1.005, 2],
      [2.675, 2],
      [0.05, 1],
      [29.97, 1],
      [0.81, 2],
      [999.95, 1],
      [0.15, 1],
      [0.35, 1],
      [1.45, 1],
      [-0.04, 1],
      [-1234.5, 0],
    ] as const) {
      expect(en(valor, casas).replaceAll(",", ""), `${String(valor)} com ${String(casas)} casas`).toBe(
        valor.toFixed(casas),
      );
    }
  });
});
