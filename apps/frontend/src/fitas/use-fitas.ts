import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { exigir } from "../api/cliente";
import { useSistema } from "../api/contexto";
import { CHAVE_LAB, type Acompanhamento } from "../laboratorio";
import { lerFitas } from "./leitor";
import { acharTrocas, type QuadroDoVideo } from "./trocas";

/**
 * Confere os nomes pela cor das fitas quando o acompanhamento acaba (LR3 e LR4, #320). As posições vêm do servidor; o
 * vídeo é lido aqui, do arquivo da pasta. Cada acompanhamento novo é conferido de novo.
 */
export function useFitas(arquivo: File, acompanhamento: Acompanhamento | undefined, ligado: boolean) {
  const { cliente } = useSistema();
  const [ateMs, setAteMs] = useState(0);
  const extracaoId = acompanhamento?.extracao_id ?? "";
  const pronto = acompanhamento?.situacao === "concluido" && acompanhamento.sugestoes_em !== null;
  const comFita = acompanhamento?.trechos.some(({ lados }) => lados === "fita") ?? false;
  const consulta = useQuery({
    queryKey: [...CHAVE_LAB, "fitas", extracaoId, acompanhamento?.sugestoes_em],
    enabled: ligado && pronto && comFita,
    retry: false,
    staleTime: Infinity,
    queryFn: async ({ signal }) => {
      setAteMs(0);
      const quadros: QuadroDoVideo[] = [];
      let ms: number | null = 0;
      while (ms !== null) {
        const lido: Awaited<ReturnType<typeof pedaco>> = await pedaco(ms, signal);
        quadros.push(...lido.quadros.map((quadro, posicao) => ({ ...quadro, pedaco: lido.pedaco, posicao })));
        ms = lido.proximo_ms;
      }
      const leituras = await lerFitas(arquivo, quadros, signal, setAteMs);
      return acharTrocas(acompanhamento?.trechos ?? [], leituras, quadros);
    },
  });
  const pedaco = (ms: number, signal: AbortSignal) =>
    exigir(
      cliente.GET("/api/v1/admin/laboratorio/extracoes/{extracao_id}/quadros", {
        params: { path: { extracao_id: extracaoId }, query: { ms } },
        signal,
      }),
    );
  return { trocas: consulta.data, lendo: consulta.isFetching, falhou: consulta.isError, ateMs };
}
