/** Só aceita destino interno do sistema ("/algo"), para o `?volta=` não virar um redirecionamento aberto. */
export function destinoSeguro(volta: string | null): string {
  if (volta === null || !volta.startsWith("/") || volta.startsWith("//") || volta.startsWith("/\\")) {
    return "/";
  }
  return volta;
}

export function enderecoEntrar(destino: string): string {
  return destino === "/" ? "/entrar" : `/entrar?volta=${encodeURIComponent(destino)}`;
}
