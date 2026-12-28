/** Hash de um arquivo do computador, em segundo plano e em partes (F09-03b, #299; LE3 e LF4). */
import type { RespostaHash } from "./calcular";
import { criarWorkerDoHash } from "./worker";

export class ArquivoIlegivel extends Error {
  constructor() {
    super("arquivo ilegível");
    this.name = "ArquivoIlegivel";
  }
}

export class LeituraParada extends Error {
  constructor() {
    super("leitura parada");
    this.name = "LeituraParada";
  }
}

interface Opcoes {
  aoAndar?: (bytes: number) => void;
  sinal?: AbortSignal;
}

export function sha256EmPartes(arquivo: Blob, { aoAndar, sinal }: Opcoes = {}): Promise<string> {
  return new Promise((pronto, falha) => {
    if (sinal?.aborted === true) {
      falha(new LeituraParada());
      return;
    }
    const worker = criarWorkerDoHash();
    const encerrar = () => {
      worker.terminate();
      sinal?.removeEventListener("abort", parar);
    };
    const parar = () => {
      encerrar();
      falha(new LeituraParada());
    };
    sinal?.addEventListener("abort", parar);
    worker.onmessage = ({ data }: MessageEvent<RespostaHash>) => {
      if ("bytes" in data) {
        aoAndar?.(data.bytes);
        return;
      }
      encerrar();
      if ("sha256" in data) {
        pronto(data.sha256);
      } else {
        falha(new ArquivoIlegivel());
      }
    };
    worker.onerror = () => {
      encerrar();
      falha(new ArquivoIlegivel());
    };
    worker.postMessage(arquivo);
  });
}
