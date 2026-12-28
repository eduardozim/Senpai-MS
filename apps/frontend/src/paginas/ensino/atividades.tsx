import { Botao } from "@senpai/ui";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { useDojo } from "../dojo/layout";
import { AreaDeTexto } from "./area-de-texto";

const TAMANHO = 50;

/**
 * Atividades do dojo (decisão BB11): os membros veem todas, canceladas inclusive; gestor e professor criam; cancela
 * quem criou ou um gestor. Criar depende da permissão "criar_atividades" (#281, etapa 4b); cancelar as que já existem,
 * não. Páginas de 50 pelo cursor `antes` da API.
 */
export function AtividadesDojo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const { dojo, papeis, pode } = useDojo();
  const { data: perfil } = usePerfil();
  const { erro, enviando, enviar } = useEnvio();
  const ensina = papeis.includes("gestor") || papeis.includes("professor");
  const chave = ["atividades", dojo.id];
  const lista = useInfiniteQuery({
    queryKey: chave,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/atividades", {
          params: { path: { dojo_id: dojo.id }, query: { limite: TAMANHO, antes: pageParam } },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => (pagina.length < TAMANHO ? null : (pagina.at(-1)?.criada_em ?? null)),
  });

  const criar = async (dados: FormData, formulario: HTMLFormElement) => {
    const descricao = campo(dados, "descricao").trim();
    const data = campo(dados, "data");
    await exigir(
      cliente.POST("/api/v1/dojos/{dojo_id}/atividades", {
        params: { path: { dojo_id: dojo.id } },
        body: {
          titulo: campo(dados, "titulo").trim(),
          descricao: descricao === "" ? null : descricao,
          data: data === "" ? null : data,
        },
      }),
    );
    formulario.reset();
    await consultas.invalidateQueries({ queryKey: chave });
  };

  return (
    <div className="flex flex-col gap-8">
      {pode("criar_atividades") && (
        <form
          className="flex max-w-md flex-col gap-3"
          onSubmit={(evento) => {
            const formulario = evento.currentTarget;
            enviar((dados) => criar(dados, formulario))(evento);
          }}
        >
          <h2 className="text-lg font-bold">{t("ensino.atividades.nova")}</h2>
          <Campo rotulo={t("ensino.titulo")} name="titulo" required maxLength={200} />
          <AreaDeTexto rotulo={t("ensino.descricao")} name="descricao" maxLength={4000} />
          <Campo rotulo={t("ensino.atividades.data")} name="data" type="date" />
          <Alerta>{erro}</Alerta>
          <div>
            <Botao type="submit" disabled={enviando}>
              {t("ensino.atividades.criar")}
            </Botao>
          </div>
        </form>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-bold">{t("ensino.atividades.titulo")}</h2>
        {lista.isPending ? (
          <Carregando />
        ) : lista.isError ? (
          <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />
        ) : lista.data.pages.flat().length === 0 ? (
          <p className="text-sm text-texto-suave">{t("ensino.atividades.vazio")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {lista.data.pages.flat().map((atividade) => {
              const podeCancelar =
                atividade.cancelada_em === null &&
                (papeis.includes("gestor") || (ensina && atividade.criada_por === perfil?.id));
              return (
                <li key={atividade.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
                  <p className="font-medium">{atividade.titulo}</p>
                  {atividade.descricao !== null && <p className="whitespace-pre-line">{atividade.descricao}</p>}
                  <p className="text-texto-suave">
                    {t(atividade.data === null ? "ensino.atividades.autor" : "ensino.atividades.autor_data", {
                      autor: atividade.autor_nome,
                      criada: datas.instante(atividade.criada_em),
                      data: atividade.data === null ? "" : datas.dia(`${atividade.data}T12:00:00`),
                    })}
                  </p>
                  {atividade.cancelada_em !== null && (
                    <p className="text-texto-suave">
                      {t("ensino.atividades.cancelada", { data: datas.instante(atividade.cancelada_em) })}
                    </p>
                  )}
                  {podeCancelar && (
                    <div>
                      <Confirmar
                        rotulo={t("ensino.atividades.cancelar")}
                        titulo={t("ensino.atividades.cancelar_titulo", { titulo: atividade.titulo })}
                        texto={t("ensino.atividades.cancelar_texto")}
                        acao={async () => {
                          await exigir(
                            cliente.DELETE("/api/v1/dojos/{dojo_id}/atividades/{atividade_id}", {
                              params: { path: { dojo_id: dojo.id, atividade_id: atividade.id } },
                            }),
                          );
                          await consultas.invalidateQueries({ queryKey: chave });
                        }}
                      />
                    </div>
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
              {t("acoes.carregar_mais")}
            </Botao>
          </div>
        )}
      </section>
    </div>
  );
}
