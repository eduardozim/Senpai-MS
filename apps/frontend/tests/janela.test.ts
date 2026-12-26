import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useJanelaEscondida } from "../src/analise/janela";

let relogio = 0;
let escondida = false;

function mudar(esconder: boolean) {
  act(() => {
    escondida = esconder;
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

describe("tempo com a janela escondida (#250; J3)", () => {
  beforeEach(() => {
    relogio = 1000;
    escondida = false;
    vi.spyOn(performance, "now").mockImplementation(() => relogio);
    vi.spyOn(document, "hidden", "get").mockImplementation(() => escondida);
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("soma todas as vezes e só conta quando a janela volta", () => {
    const { result } = renderHook(() => useJanelaEscondida(true));
    mudar(true);
    relogio += 5000;
    expect(result.current).toBe(0);
    mudar(false);
    expect(result.current).toBe(5);
    relogio += 60_000;
    mudar(true);
    relogio += 2000;
    mudar(false);
    expect(result.current).toBe(7);
  });

  it("conta desde o começo, se a luta começou com a janela já escondida", () => {
    escondida = true;
    const { result } = renderHook(() => useJanelaEscondida(true));
    relogio += 3000;
    mudar(false);
    expect(result.current).toBe(3);
  });

  it("fora da luta não conta, e o total continua no fim", () => {
    const { result, rerender } = renderHook(({ ativo }) => useJanelaEscondida(ativo), {
      initialProps: { ativo: false },
    });
    mudar(true);
    relogio += 4000;
    mudar(false);
    expect(result.current).toBe(0);
    rerender({ ativo: true });
    mudar(true);
    relogio += 4000;
    mudar(false);
    rerender({ ativo: false });
    expect(result.current).toBe(4);
  });
});
