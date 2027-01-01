import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { CHAVE_LAB, type QuadrosDoVideo } from "../../laboratorio";

const cobre = (dados: QuadrosDoVideo, ms: number) =>
  (dados.pedaco === 0 || ms >= (dados.quadros.at(0)?.ms ?? 0)) && (dados.proximo_ms === null || ms < dados.proximo_ms);

/** Os quadros em volta do instante: um pedaço do vídeo por vez, pedido quando o instante sai do que já veio. */
export function useQuadros(extracaoId: string, tempoMs: number) {
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const [pedido, setPedido] = useState(tempoMs);
  const tempo = useRef(tempoMs);
  useEffect(() => {
    tempo.current = tempoMs;
  }, [tempoMs]);
  const consulta = useQuery({
    queryKey: [...CHAVE_LAB, "quadros", extracaoId, pedido],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/laboratorio/extracoes/{extracao_id}/quadros", {
          params: { path: { extracao_id: extracaoId }, query: { ms: pedido } },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    gcTime: 60_000,
  });
  const { data } = consulta;
  const coberto = data !== undefined && cobre(data, tempoMs);
  const segundo = Math.floor(tempoMs / 1000);
  useEffect(() => {
    if (data === undefined || coberto) {
      return;
    }
    // Uma espera curta, para arrastar a linha do tempo não pedir um pedaço por movimento.
    const espera = setTimeout(() => {
      // O trecho que se repete passa de um pedaço para outro: o que já veio não é pedido de novo.
      const guardado = consultas
        .getQueriesData<QuadrosDoVideo>({ queryKey: [...CHAVE_LAB, "quadros", extracaoId] })
        .find(([, pedaco]) => pedaco !== undefined && cobre(pedaco, tempo.current));
      setPedido(guardado === undefined ? tempo.current : Number(guardado[0].at(-1)));
    }, 150);
    return () => {
      clearTimeout(espera);
    };
  }, [data, coberto, segundo, consultas, extracaoId]);
  return { ...consulta, data: coberto ? data : undefined };
}
