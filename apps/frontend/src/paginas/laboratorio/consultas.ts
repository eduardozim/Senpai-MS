import { useQuery } from "@tanstack/react-query";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { CHAVE_LAB, type Busca } from "../../laboratorio";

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

export const chaveAcompanhamentos = [...CHAVE_LAB, "acompanhamentos"] as const;

/** `ligado` falso não pede nada: ainda não há vídeo com poses. */
export function useAcompanhamentos(ligado = true) {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: chaveAcompanhamentos,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/acompanhamentos", { signal })),
    enabled: ligado,
  });
}

/** Os golpes marcados nos vídeos prontos da pasta (3b-4, #332). */
export const chaveMarcas = (extracoes: readonly string[]) => [...CHAVE_LAB, "marcas", ...extracoes];

export function useMarcas(extracoes: string[]) {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: chaveMarcas(extracoes),
    queryFn: ({ signal }) =>
      exigir(cliente.POST("/api/v1/admin/laboratorio/curadoria/marcas", { body: { extracoes }, signal })),
    enabled: extracoes.length > 0,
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

/** A cada 5 segundos durante uma busca e a cada 30 fora dela; parada quando ninguém usa a página (LM6). */
const ritmo = (emUso: boolean, buscando: boolean) => ({
  refetchInterval: emUso ? (buscando ? 5_000 : 30_000) : (false as const),
  refetchIntervalInBackground: false,
});

/** A busca que ainda não terminou; o servidor só aceita uma por vez. */
export const buscaAberta = (buscas: readonly Busca[] | undefined): Busca | undefined =>
  buscas?.find(({ situacao }) => situacao === "pedida" || situacao === "andando");

export function useBuscas(emUso: boolean) {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "buscas"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/buscas", { signal })),
    ...ritmo(emUso, false),
    refetchInterval: ({ state }) => ritmo(emUso, buscaAberta(state.data) !== undefined).refetchInterval,
  });
}

/** Sem argumentos, só lê: quem marca o ritmo é o bloco da busca. */
export function useCanais(emUso = false, buscando = false) {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "canais"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/canais", { signal })),
    ...ritmo(emUso, buscando),
  });
}

export function useColetor(emUso: boolean, buscando: boolean) {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "coletor"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/coletor", { signal })),
    ...ritmo(emUso, buscando),
  });
}

export function useAjustes() {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "ajustes"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/ajustes", { signal })),
  });
}

export function useRegulamentos() {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: [...CHAVE_LAB, "regulamentos"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/laboratorio/regulamentos", { signal })),
  });
}
