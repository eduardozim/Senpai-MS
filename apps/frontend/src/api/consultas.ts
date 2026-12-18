import { useQuery } from "@tanstack/react-query";

import { exigir } from "./cliente";
import { useSistema } from "./contexto";

export const CHAVE_PERFIL = ["perfil"] as const;

/** O perfil da conta autenticada (`GET /api/v1/me`). */
export function usePerfil() {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: CHAVE_PERFIL,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/me", { signal })),
  });
}
