/** O cálculo do hash em si, que roda dentro do worker: lê o arquivo aos pedaços e avisa quanto já leu. */
import { Sha256 } from "./sha256";

const PEDACO = 4 * 1024 ** 2;

export async function calcular(arquivo: Blob, aoAndar: (bytes: number) => void, pedaco = PEDACO): Promise<string> {
  const sha = new Sha256();
  for (let inicio = 0; inicio < arquivo.size; inicio += pedaco) {
    const parte = new Uint8Array(await arquivo.slice(inicio, inicio + pedaco).arrayBuffer());
    sha.acrescentar(parte);
    aoAndar(inicio + parte.length);
  }
  return sha.fim();
}

/** Mensagens do worker para a página. */
export type RespostaHash = { bytes: number } | { sha256: string } | { falha: true };
