import { Botao } from "@senpai/ui";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useDojo } from "../dojo/layout";
import { caminhoResultado } from "./resultado";

const TAMANHO = 20;

/**
 * Lista simples das próprias análises (F07-06b, #150; decisão EE4), da mais nova para a mais antiga, pela API de
 * histórico. Filtros e o painel ficam para a F07-07.
 */
export function ListaAnalises() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo } = useDojo();
  const datas = useDatas();
  const lista = useInfiniteQuery({
    queryKey: ["historico", dojo.id],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/historico", {
          params: { path: { dojo_id: dojo.id }, query: { limite: TAMANHO, antes: pageParam } },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => (pagina.length < TAMANHO ? null : (pagina.at(-1)?.criada_em ?? null)),
  });
  if (lista.isPending) {
    return <Carregando />;
  }
  if (lista.isError) {
    return <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />;
  }
  const itens = lista.data.pages.flat();
  return (
    <div className="flex flex-col gap-3">
      <h2 className="text-lg font-bold">{t("resultado.lista.titulo")}</h2>
      {itens.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("resultado.lista.vazia")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {itens.map((item) => {
            const tipo = item.esquema === "match-analysis.v1" ? "luta" : "treino";
            return (
              <li key={item.analise_id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
                <Link to={caminhoResultado(dojo.id, item.analise_id)} className="font-medium underline">
                  {t(`resultado.lista.item_${tipo}`, { data: datas.instante(item.criada_em) })}
                </Link>
                {item.contagem !== null && (
                  <p>
                    {t("resultado.lista.contagem", {
                      validos: item.contagem.VALIDO,
                      invalidos: item.contagem.INVALIDO,
                      inconclusivos: item.contagem.INCONCLUSIVO,
                    })}
                  </p>
                )}
                {item.avisos.length > 0 && (
                  <p className="text-texto-suave">
                    {t("resultado.lista.ressalvas", {
                      lista: item.avisos
                        .map((flag) => t(`analise.resumo.flags.${flag}`, { defaultValue: flag }))
                        .join(" "),
                    })}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {lista.hasNextPage && (
        <div>
          <Botao
            type="button"
            variante="contorno"
            disabled={lista.isFetchingNextPage}
            onClick={() => void lista.fetchNextPage()}
          >
            {t("dojo.auditoria.mais")}
          </Botao>
        </div>
      )}
    </div>
  );
}
