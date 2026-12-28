/**
 * Worker do hash para o jsdom, que não roda workers: o mesmo cálculo, na própria página. `ilegiveis` faz a leitura de
 * um arquivo falhar, e `presos` a deixa parada até ser cancelada.
 */
import { calcular, type RespostaHash } from "../src/importacao/calcular";

export const hashFalso = {
  lidos: [] as string[],
  ilegiveis: new Set<string>(),
  presos: new Set<string>(),
  encerrados: 0,
  reiniciar() {
    this.lidos = [];
    this.ilegiveis.clear();
    this.presos.clear();
    this.encerrados = 0;
  },
};

export class WorkerDoHashFalso {
  onmessage: ((evento: { data: RespostaHash }) => void) | null = null;
  onerror: (() => void) | null = null;

  postMessage(arquivo: File) {
    hashFalso.lidos.push(arquivo.name);
    if (hashFalso.presos.has(arquivo.name)) {
      return;
    }
    if (hashFalso.ilegiveis.has(arquivo.name)) {
      queueMicrotask(() => this.onmessage?.({ data: { falha: true } }));
      return;
    }
    void calcular(arquivo, (bytes) => this.onmessage?.({ data: { bytes } })).then((sha256) =>
      this.onmessage?.({ data: { sha256 } }),
    );
  }

  terminate() {
    this.onmessage = null;
    hashFalso.encerrados += 1;
  }
}
