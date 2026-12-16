/** `matchMedia` falso para o jsdom, que não tem um; `mudar` dispara o evento "change" como o navegador. */
export function midiaFalsa(escuroInicial: boolean) {
  let escuro = escuroInicial;
  const ouvintes = new Set<(evento: MediaQueryListEvent) => void>();
  const matchMedia = (consulta: string) =>
    ({
      get matches() {
        return escuro;
      },
      media: consulta,
      addEventListener: (_tipo: string, ouvinte: (evento: MediaQueryListEvent) => void) => {
        ouvintes.add(ouvinte);
      },
      removeEventListener: (_tipo: string, ouvinte: (evento: MediaQueryListEvent) => void) => {
        ouvintes.delete(ouvinte);
      },
    }) as unknown as MediaQueryList;
  return {
    matchMedia,
    ouvintes,
    mudar(novo: boolean) {
      escuro = novo;
      for (const ouvinte of ouvintes) {
        ouvinte({ matches: novo } as MediaQueryListEvent);
      }
    },
  };
}
