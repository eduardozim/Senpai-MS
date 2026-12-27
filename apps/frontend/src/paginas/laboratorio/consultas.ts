import { useQuery } from "@tanstack/react-query";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { CHAVE_LAB } from "../../laboratorio";

export function useFontes() {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "fontes"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/fontes", { signal })),
  });
}

export function useManifesto() {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "manifesto"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/manifesto", { signal })),
  });
}

export function useLicencas(fonteId: string) {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "licencas", fonteId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/laboratorio/fontes/{fonte_id}/licencas", {
          params: { path: { fonte_id: fonteId } },
          signal,
        }),
      ),
  });
}
