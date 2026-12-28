import { beforeEach, describe, expect, it, vi } from "vitest";

import { calcular } from "../src/importacao/calcular";
import { ArquivoIlegivel, LeituraParada, sha256EmPartes } from "../src/importacao/hash";
import { esquecer, haLembrados, lembrado, lembrar } from "../src/importacao/lembrados";
import { ehVideo } from "../src/importacao/pasta";
import { Sha256 } from "../src/importacao/sha256";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

const trabalhador = vi.hoisted(() => ({ criar: null as (() => unknown) | null }));
vi.mock("../src/importacao/worker", () => ({
  criarWorkerDoHash: () => trabalhador.criar?.() ?? new WorkerDoHashFalso(),
}));

const hex = (bytes: ArrayBuffer) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
const doNavegador = async (dados: Uint8Array<ArrayBuffer>) => hex(await crypto.subtle.digest("SHA-256", dados));

function bytes(n: number): Uint8Array<ArrayBuffer> {
  return Uint8Array.from({ length: n }, (_, i) => (i * 31 + (i >> 8) * 17 + n) & 255);
}

function arquivo(caminho: string, conteudo = caminho, tipo = "video/mp4"): File {
  const novo = new File([conteudo], caminho.split("/").at(-1) ?? "", { type: tipo, lastModified: 1 });
  return Object.defineProperty(novo, "webkitRelativePath", { value: caminho });
}

beforeEach(() => {
  hashFalso.reiniciar();
  trabalhador.criar = null;
});

describe("hash em partes", () => {
  it("confere com o do navegador em todos os tamanhos em volta dos blocos", async () => {
    for (let n = 0; n <= 200; n += 1) {
      const dados = bytes(n);
      expect(new Sha256().acrescentar(dados).fim(), String(n)).toBe(await doNavegador(dados));
    }
  });

  it("não depende de como o arquivo é partido", async () => {
    const dados = bytes(100_003);
    const esperado = await doNavegador(dados);
    for (const parte of [1, 63, 64, 65, 4096, 200_000]) {
      const andamentos: number[] = [];
      expect(await calcular(new Blob([dados]), (n) => andamentos.push(n), parte)).toBe(esperado);
      expect(andamentos.at(-1)).toBe(dados.length);
      if (parte > 1000) {
        continue;
      }
      expect(andamentos).toHaveLength(Math.ceil(dados.length / parte));
    }
  }, 30_000);

  it("falha do worker, arquivo ilegível e parada antes ou durante a leitura", async () => {
    const ruim = arquivo("a/ruim.mp4");
    hashFalso.ilegiveis.add("ruim.mp4");
    await expect(sha256EmPartes(ruim)).rejects.toBeInstanceOf(ArquivoIlegivel);
    trabalhador.criar = () => {
      const worker = new WorkerDoHashFalso();
      worker.postMessage = () => {
        queueMicrotask(() => worker.onerror?.());
      };
      return worker;
    };
    await expect(sha256EmPartes(ruim)).rejects.toBeInstanceOf(ArquivoIlegivel);
    trabalhador.criar = null;

    await expect(sha256EmPartes(ruim, { sinal: AbortSignal.abort() })).rejects.toBeInstanceOf(LeituraParada);
    hashFalso.presos.add("preso.mp4");
    const controle = new AbortController();
    const leitura = sha256EmPartes(arquivo("a/preso.mp4"), { sinal: controle.signal });
    const antes = hashFalso.encerrados;
    controle.abort();
    await expect(leitura).rejects.toBeInstanceOf(LeituraParada);
    expect(hashFalso.encerrados).toBe(antes + 1);
  });
});

describe("arquivos da pasta", () => {
  it("reconhece vídeo pela extensão ou pelo tipo", () => {
    expect(ehVideo(arquivo("a/x.MKV", "x", ""))).toBe(true);
    expect(ehVideo(arquivo("a/x.ogv", "x", "video/ogg"))).toBe(true);
    expect(ehVideo(arquivo("a/legenda.srt", "x", ""))).toBe(false);
  });

  it("lembra o hash sem guardar o nome, e esquece", () => {
    const um = arquivo("Pasta/luta secreta.mp4");
    expect([lembrado(um), haLembrados()]).toEqual([null, false]);
    lembrar(um, "ab".repeat(32));
    expect([lembrado(um), haLembrados()]).toEqual(["ab".repeat(32), true]);
    expect(localStorage.getItem("senpai.laboratorio.hashes")).not.toContain("secreta");
    // Outro caminho ou outra data: não é o mesmo arquivo.
    expect(lembrado(arquivo("Outra/luta secreta.mp4"))).toBeNull();
    const mudado = new File(["x"], "luta secreta.mp4", { lastModified: 2 });
    expect(lembrado(mudado)).toBeNull();
    lembrar(um, "não é um hash");
    expect(lembrado(um)).toBeNull();
    esquecer();
    expect(haLembrados()).toBe(false);
  });

  it.each(["[1]", "{", "null"])("ignora o que não entende no navegador: %s", (texto) => {
    localStorage.setItem("senpai.laboratorio.hashes", texto);
    expect([haLembrados(), lembrado(arquivo("a/x.mp4"))]).toEqual([false, null]);
  });

  it("sem armazenamento no navegador, só não lembra", () => {
    const negar = () => {
      throw new DOMException("x", "SecurityError");
    };
    vi.stubGlobal("localStorage", { getItem: negar, setItem: negar, removeItem: negar });
    lembrar(arquivo("a/x.mp4"), "ab".repeat(32));
    esquecer();
    expect([haLembrados(), lembrado(arquivo("a/x.mp4"))]).toEqual([false, null]);
  });
});
