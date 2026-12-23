/** Só aceita destino interno do sistema ("/algo"), para o `?volta=` não virar um redirecionamento aberto. */
export function destinoSeguro(volta: string | null): string {
  if (volta === null || !volta.startsWith("/") || volta.startsWith("//") || volta.startsWith("/\\")) {
    return "/";
  }
  return volta;
}

/** Estado da navegação para a entrada depois do reinício do próprio MFA (MFA-2, #164): a tela mostra um aviso. */
export const AVISO_MFA_REINICIADO = "mfa-reiniciado";

export function avisoDaEntrada(estado: unknown): string | null {
  if (typeof estado !== "object" || estado === null || !("aviso" in estado)) {
    return null;
  }
  return estado.aviso === AVISO_MFA_REINICIADO ? AVISO_MFA_REINICIADO : null;
}

export function enderecoEntrar(destino: string): string {
  return destino === "/" ? "/entrar" : `/entrar?volta=${encodeURIComponent(destino)}`;
}
