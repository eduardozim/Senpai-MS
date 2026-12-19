/**
 * Token de um link de e-mail que exige sessão (`/convite`, `/responsavel/confirmar`; decisão BB9). Fica só no
 * `sessionStorage` da aba, por no máximo 30 minutos, para sobreviver ao login; é apagado depois do uso ou do erro.
 * Nunca vai para o endereço (nem no `?volta=`), para logs ou para outros sites.
 */
export type LinkGuardado = "responsavel" | "convite";

export const VALIDADE_MS = 30 * 60 * 1000;

const chave = (tipo: LinkGuardado) => `senpai.link.${tipo}`;

export function guardarToken(tipo: LinkGuardado, token: string | null, agora = Date.now()): void {
  try {
    if (token === null) {
      window.sessionStorage.removeItem(chave(tipo));
    } else {
      window.sessionStorage.setItem(chave(tipo), JSON.stringify({ token, ate: agora + VALIDADE_MS }));
    }
  } catch {
    // Sem armazenamento: a tela pede para abrir o link de novo depois de entrar.
  }
}

export function lerToken(tipo: LinkGuardado, agora = Date.now()): string | null {
  try {
    const bruto = window.sessionStorage.getItem(chave(tipo));
    if (bruto === null) {
      return null;
    }
    const valor = JSON.parse(bruto) as { token?: unknown; ate?: unknown };
    if (typeof valor.token === "string" && typeof valor.ate === "number" && valor.ate > agora) {
      return valor.token;
    }
    window.sessionStorage.removeItem(chave(tipo));
    return null;
  } catch {
    return null;
  }
}

export function apagarToken(tipo: LinkGuardado): void {
  guardarToken(tipo, null);
}
