/** O último dojo escolhido (decisão BB2): só o id, no navegador. */
export const CHAVE_DOJO = "senpai.dojo";

export function lerDojoAtual(): string | null {
  try {
    return window.localStorage.getItem(CHAVE_DOJO);
  } catch {
    return null;
  }
}

export function gravarDojoAtual(id: string): void {
  try {
    window.localStorage.setItem(CHAVE_DOJO, id);
  } catch {
    // Sem armazenamento, a escolha vale só nesta página.
  }
}
