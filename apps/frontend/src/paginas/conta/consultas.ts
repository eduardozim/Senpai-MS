import { useQuery } from "@tanstack/react-query";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";

export const CHAVE_MENORES = ["menores"] as const;
export const CHAVE_SESSOES = ["sessoes"] as const;
export const CHAVE_CELULARES = ["celulares-confiaveis"] as const;

/** Os menores de quem a conta é responsável. Sem permissão, a lista fica vazia (a área não aparece; decisão BB3). */
export function useMenores(ligado = true) {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: CHAVE_MENORES,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/responsaveis/menores", { signal })),
    enabled: ligado,
  });
}
