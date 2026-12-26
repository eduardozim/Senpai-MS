import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { reconectar } from "../src/analise/reconexao";

describe("reconectar (#253; RC4 a RC7)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  function montar(tentar: (sinal: AbortSignal) => Promise<void>) {
    const falso = vi.fn(tentar);
    const aoVoltar = vi.fn();
    const aoDesistir = vi.fn();
    const cancelar = reconectar({
      tentar: falso,
      definitiva: (erro) => (erro as Error).message === "definitiva",
      aoVoltar,
      aoDesistir,
    });
    return { tentar: falso, aoVoltar, aoDesistir, cancelar };
  }

  it("tenta logo e, a cada falha, de novo 2 s depois; ao voltar, para", async () => {
    let faltam = 2;
    const r = montar(() => (faltam-- > 0 ? Promise.reject(new Error("503")) : Promise.resolve()));
    expect(r.tentar).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1_999);
    expect(r.tentar).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(r.tentar).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(2_000);
    expect(r.tentar).toHaveBeenCalledTimes(3);
    expect(r.aoVoltar).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(300_000);
    expect(r.tentar).toHaveBeenCalledTimes(3);
    expect(r.aoDesistir).not.toHaveBeenCalled();
  });

  it("desiste em 2 minutos, mesmo com uma tentativa em curso, que é abortada", async () => {
    let sinal: AbortSignal | undefined;
    let terminar: () => void = () => undefined;
    const r = montar((s) => {
      sinal = s;
      return new Promise((resolver) => {
        terminar = resolver;
      });
    });
    await vi.advanceTimersByTimeAsync(119_999);
    expect(r.aoDesistir).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(r.aoDesistir).toHaveBeenCalledTimes(1);
    expect(sinal?.aborted).toBe(true);
    terminar();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(r.aoVoltar).not.toHaveBeenCalled();
    expect(r.tentar).toHaveBeenCalledTimes(1);
  });

  it("falha definitiva desiste na hora", async () => {
    const r = montar(() => Promise.reject(new Error("definitiva")));
    await vi.advanceTimersByTimeAsync(0);
    expect(r.aoDesistir).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(300_000);
    expect(r.tentar).toHaveBeenCalledTimes(1);
    expect(r.aoDesistir).toHaveBeenCalledTimes(1);
  });

  it("cancelada, na espera ou durante a tentativa, não tenta nem avisa mais", async () => {
    const espera = montar(() => Promise.reject(new Error("503")));
    await vi.advanceTimersByTimeAsync(500);
    espera.cancelar();
    let falhar: (erro: Error) => void = () => undefined;
    const curso = montar(
      () =>
        new Promise((_, rejeitar) => {
          falhar = rejeitar;
        }),
    );
    curso.cancelar();
    falhar(new Error("abortada"));
    await vi.advanceTimersByTimeAsync(300_000);
    for (const r of [espera, curso]) {
      expect(r.tentar).toHaveBeenCalledTimes(1);
      expect(r.aoVoltar).not.toHaveBeenCalled();
      expect(r.aoDesistir).not.toHaveBeenCalled();
    }
  });
});
