/**
 * Os segundos de cada vídeo que a pessoa já viu, lembrados só neste navegador (LW6), para parar e continuar depois. A
 * chave é o ID da extração: nenhum nome de arquivo fica guardado. Sem `localStorage`, vale só até fechar a página.
 */
const CHAVE = "senpai.laboratorio.visto";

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

export function lerVisto(extracaoId: string): ReadonlySet<number> {
  const segundos = ler()[extracaoId];
  return new Set(Array.isArray(segundos) ? segundos.filter((s): s is number => Number.isInteger(s)) : []);
}

export function guardarVisto(extracaoId: string, segundos: ReadonlySet<number>): void {
  try {
    localStorage.setItem(CHAVE, JSON.stringify({ ...ler(), [extracaoId]: [...segundos] }));
  } catch {
    // Sem espaço ou bloqueado: só não lembra.
  }
}

/** Os segundos do trecho analisado que ainda não foram vistos, em ordem. */
export function faltaVer(visto: ReadonlySet<number>, inicioMs: number, fimMs: number): number[] {
  const primeiro = Math.floor(inicioMs / 1000);
  const ultimo = Math.max(primeiro, Math.ceil(fimMs / 1000) - 1);
  return Array.from({ length: ultimo - primeiro + 1 }, (_, i) => primeiro + i).filter((s) => !visto.has(s));
}
