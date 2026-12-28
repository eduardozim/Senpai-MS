/**
 * Hashes já calculados, lembrados só neste navegador (LF4), para não reler a pasta inteira a cada dia. A chave é o
 * hash do caminho, do tamanho e da data do arquivo: o nome dele não fica guardado. Sem `localStorage`, nada é
 * lembrado, e os arquivos são lidos de novo.
 */
import { Sha256 } from "./sha256";

const CHAVE = "senpai.laboratorio.hashes";
const HASH = /^[0-9a-f]{64}$/;

function chaveDo(arquivo: File): string {
  const dados = [arquivo.webkitRelativePath || arquivo.name, arquivo.size, arquivo.lastModified];
  return new Sha256().acrescentar(new TextEncoder().encode(JSON.stringify(dados))).fim();
}

function ler(): Record<string, unknown> {
  try {
    const dados: unknown = JSON.parse(localStorage.getItem(CHAVE) ?? "{}");
    return typeof dados === "object" && dados !== null && !Array.isArray(dados)
      ? (dados as Record<string, unknown>)
      : {};
  } catch {
    return {};
  }
}

export function lembrado(arquivo: File): string | null {
  const hash = ler()[chaveDo(arquivo)];
  return typeof hash === "string" && HASH.test(hash) ? hash : null;
}

export function lembrar(arquivo: File, sha256: string): void {
  try {
    localStorage.setItem(CHAVE, JSON.stringify({ ...ler(), [chaveDo(arquivo)]: sha256 }));
  } catch {
    // Sem espaço ou bloqueado: só não lembra.
  }
}

export function haLembrados(): boolean {
  return Object.keys(ler()).length > 0;
}

export function esquecer(): void {
  try {
    localStorage.removeItem(CHAVE);
  } catch {
    // Bloqueado: não havia nada guardado.
  }
}
