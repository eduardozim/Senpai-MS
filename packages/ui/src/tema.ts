/**
 * Tema claro, escuro ou do sistema (F07-02, #136; decisão Z2).
 *
 * A escolha fica só no navegador (`localStorage`); "sistema" apaga a escolha e segue `prefers-color-scheme`. Se o
 * navegador recusar o armazenamento (modo privado, política), vale "sistema", sem erro.
 */

export const TEMAS = ["claro", "escuro", "sistema"] as const;
export type Tema = (typeof TEMAS)[number];
export type TemaEfetivo = Exclude<Tema, "sistema">;

export const CHAVE_TEMA = "senpai.tema";
export const CONSULTA_ESCURO = "(prefers-color-scheme: dark)";

function ehTema(valor: unknown): valor is Tema {
  return typeof valor === "string" && (TEMAS as readonly string[]).includes(valor);
}

export function armazenamento(janela: Window): Storage | null {
  try {
    return janela.localStorage;
  } catch {
    return null;
  }
}

export function lerTema(local: Storage | null): Tema {
  try {
    const valor = local?.getItem(CHAVE_TEMA);
    return ehTema(valor) ? valor : "sistema";
  } catch {
    return "sistema";
  }
}

export function gravarTema(local: Storage | null, tema: Tema): void {
  try {
    if (tema === "sistema") {
      local?.removeItem(CHAVE_TEMA);
    } else {
      local?.setItem(CHAVE_TEMA, tema);
    }
  } catch {
    // Sem armazenamento, a escolha vale só nesta página.
  }
}

export function sistemaEscuro(janela: Window): boolean {
  return typeof janela.matchMedia === "function" && janela.matchMedia(CONSULTA_ESCURO).matches;
}

export function temaEfetivo(tema: Tema, escuro: boolean): TemaEfetivo {
  if (tema === "sistema") {
    return escuro ? "escuro" : "claro";
  }
  return tema;
}

export function aplicarTema(raiz: HTMLElement, efetivo: TemaEfetivo): void {
  raiz.classList.toggle("dark", efetivo === "escuro");
}

/** Aplica o tema guardado antes de o React montar, para a página não piscar no tema errado. */
export function aplicarTemaInicial(janela: Window): TemaEfetivo {
  const efetivo = temaEfetivo(lerTema(armazenamento(janela)), sistemaEscuro(janela));
  aplicarTema(janela.document.documentElement, efetivo);
  return efetivo;
}
