import { Botao } from "@senpai/ui";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useDojo } from "../dojo/layout";
import { caminhoResultado } from "./caminhos";

const TAMANHO = 20;
type Tipo = "luta" | "treino";
const DIA = /^\d{4}-\d{2}-\d{2}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Filtros lidos da query string; o que não tiver o formato esperado é ignorado. */
export interface Filtros {
  tipo: Tipo | null;
  /** Dias no calendário local, `AAAA-MM-DD`, os dois inclusive. */
  desde: string | null;
  ate: string | null;
  /** Kendoca que compartilhou; sem ele, as próprias análises. */
  aluno: string | null;
}

export function lerFiltros(busca: URLSearchParams): Filtros {
  const tipo = busca.get("tipo");
  const dia = (nome: string) => {
    const valor = busca.get(nome);
    return valor !== null && DIA.test(valor) ? valor : null;
  };
  const aluno = busca.get("aluno");
  return {
    tipo: tipo === "luta" || tipo === "treino" ? tipo : null,
    desde: dia("desde"),
    ate: dia("ate"),
    aluno: aluno !== null && UUID.test(aluno) ? aluno : null,
  };
}

/** O começo do dia local, em ISO; `fim` dá o começo do dia seguinte (o `ate` da API é exclusive). */
export function inicioDoDia(dia: string, fim = false): string {
  const [ano, mes, data] = dia.split("-").map(Number) as [number, number, number];
  return new Date(ano, mes - 1, data + (fim ? 1 : 0)).toISOString();
}

/** Troca um filtro na query string, sem criar entrada nova no histórico do navegador. */
export function useMudarFiltro() {
  const [busca, setBusca] = useSearchParams();
  return (nome: keyof Filtros, valor: string) => {
    const nova = new URLSearchParams(busca);
    if (valor === "") {
      nova.delete(nome);
    } else {
      nova.set(nome, valor);
    }
    setBusca(nova, { replace: true });
  };
}

interface Cursor {
  antes: string;
  antes_id: string;
}

/**
 * Histórico das análises (F07-06b, EE4; F07-07b, #154, FF5), da mais nova para a mais antiga: filtros de tipo e
 * período na query string e, para professor e gestor, o aluno que compartilhou. As páginas seguem o cursor composto
 * da API (`antes` e `antes_id`), que não pula análises do mesmo instante.
 */
export function ListaAnalises() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo, papeis, pode, desligada } = useDojo();
  const datas = useDatas();
  const [busca, setBusca] = useSearchParams();
  const filtros = lerFiltros(busca);
  const kendoca = papeis.includes("kendoca");
  const ensina = pode("ver_analises");
  // Sem a permissão, o professor e o gestor ficam só com o próprio, se também forem kendocas (#281, etapa 4b).
  const semFuncao = desligada("ver_analises") && (!kendoca || filtros.aluno !== null);
  const periodoInvalido = filtros.desde !== null && filtros.ate !== null && filtros.desde > filtros.ate;
  // Sem o papel de kendoca, só existem as análises de quem compartilhou: espera a escolha do aluno.
  const pronto = !periodoInvalido && (kendoca || filtros.aluno !== null) && !semFuncao;

  const lista = useInfiniteQuery({
    queryKey: ["historico", dojo.id, filtros],
    initialPageParam: null as Cursor | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/historico", {
          params: {
            path: { dojo_id: dojo.id },
            query: {
              limite: TAMANHO,
              ...(pageParam ?? {}),
              // `tipo` junta a luta de um ângulo e a fundida (F08-05b, R4).
              ...(filtros.tipo === null ? {} : { tipo: filtros.tipo }),
              ...(filtros.desde === null ? {} : { desde: inicioDoDia(filtros.desde) }),
              ...(filtros.ate === null ? {} : { ate: inicioDoDia(filtros.ate, true) }),
              ...(filtros.aluno === null ? {} : { kendoca_id: filtros.aluno }),
            },
          },
          signal,
        }),
      ),
    getNextPageParam: (pagina): Cursor | null => {
      const ultimo = pagina.at(-1);
      return pagina.length < TAMANHO || ultimo === undefined
        ? null
        : { antes: ultimo.criada_em, antes_id: ultimo.analise_id };
    },
    enabled: pronto,
  });

  const mudar = useMudarFiltro();
  const semFiltro = filtros.tipo === null && filtros.desde === null && filtros.ate === null && filtros.aluno === null;

  if (semFuncao) {
    return <SemFuncao desligada />;
  }

  let conteudo = null;
  if (pronto && lista.isPending) {
    conteudo = <Carregando />;
  } else if (pronto && lista.isError) {
    conteudo = <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />;
  } else if (pronto && lista.isSuccess) {
    const itens = lista.data.pages.flat();
    conteudo = (
      <>
        {itens.length === 0 ? (
          <p className="text-sm text-texto-suave">
            {semFiltro ? t("resultado.lista.vazia") : t("resultado.lista.vazia_filtro")}
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {itens.map((item) => {
              const tipo =
                item.esquema === "fused-match-analysis.v1"
                  ? "fundida"
                  : item.esquema === "match-analysis.v1"
                    ? "luta"
                    : "treino";
              return (
                <li
                  key={item.analise_id}
                  className="flex flex-col gap-1.5 rounded-lg border border-borda bg-superficie p-4 text-sm shadow-xs transition-colors hover:border-secundaria"
                >
                  <Link
                    to={caminhoResultado(dojo.id, item.analise_id)}
                    className="font-titulo text-base font-semibold text-primaria underline-offset-4 hover:underline"
                  >
                    {t(`resultado.lista.item_${tipo}`, { data: datas.instante(item.criada_em), n: item.angulos ?? 0 })}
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
                  {item.treino !== null && item.treino.length > 0 && (
                    <p>
                      {item.treino
                        .map((nota, indice) =>
                          t("resultado.lista.nota_treino", {
                            n: indice + 1,
                            nota:
                              nota.overall === null
                                ? t("resultado.treino.sem_nota")
                                : `${String(Math.round(nota.overall))}/100`,
                          }),
                        )
                        .join("; ")}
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
              {t("acoes.carregar_mais")}
            </Botao>
          </div>
        )}
      </>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <h2 className="text-lg font-bold">{t("resultado.lista.titulo")}</h2>
      <FiltrosHistorico
        filtros={filtros}
        mudar={mudar}
        limpar={() => {
          setBusca(new URLSearchParams(), { replace: true });
        }}
        alunos={ensina}
        kendoca={kendoca}
      />
      {periodoInvalido && <p role="alert">{t("resultado.lista.periodo_invalido")}</p>}
      {conteudo}
    </div>
  );
}

const CAMPO = "h-10 rounded-md border border-borda bg-superficie px-3 text-texto";

/** Filtros do histórico, também usados pelo painel (F07-07c), que não filtra por tipo. */
export function FiltrosHistorico({
  filtros,
  mudar,
  limpar,
  alunos,
  kendoca,
  comTipo = true,
}: {
  filtros: Filtros;
  mudar: (nome: keyof Filtros, valor: string) => void;
  limpar: () => void;
  alunos: boolean;
  kendoca: boolean;
  comTipo?: boolean;
}) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <form
      className="flex flex-wrap items-end gap-3 rounded-lg border border-borda bg-superficie p-4 shadow-xs"
      aria-label={t("resultado.lista.filtros")}
      onSubmit={(evento) => {
        evento.preventDefault();
      }}
    >
      {alunos && (
        <EscolhaDoAluno
          valor={filtros.aluno ?? ""}
          mudar={(valor) => {
            mudar("aluno", valor);
          }}
          kendoca={kendoca}
        />
      )}
      {comTipo && (
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-tipo`} className="text-sm font-medium">
            {t("resultado.lista.tipo")}
          </label>
          <select
            id={`${id}-tipo`}
            value={filtros.tipo ?? ""}
            onChange={(evento) => {
              mudar("tipo", evento.target.value);
            }}
            className={CAMPO}
          >
            <option value="">{t("resultado.lista.tipos.todos")}</option>
            <option value="luta">{t("resultado.lista.tipos.luta")}</option>
            <option value="treino">{t("resultado.lista.tipos.treino")}</option>
          </select>
        </div>
      )}
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-desde`} className="text-sm font-medium">
          {t("resultado.lista.desde")}
        </label>
        <input
          id={`${id}-desde`}
          type="date"
          value={filtros.desde ?? ""}
          onChange={(evento) => {
            mudar("desde", evento.target.value);
          }}
          className={CAMPO}
        />
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-ate`} className="text-sm font-medium">
          {t("resultado.lista.ate")}
        </label>
        <input
          id={`${id}-ate`}
          type="date"
          value={filtros.ate ?? ""}
          onChange={(evento) => {
            mudar("ate", evento.target.value);
          }}
          className={CAMPO}
        />
      </div>
      <Botao type="button" variante="contorno" onClick={limpar}>
        {t("resultado.lista.limpar")}
      </Botao>
    </form>
  );
}

/** Professor e gestor escolhem de quem ver, entre os compartilhamentos vigentes recebidos (decisão FF5). */
function EscolhaDoAluno({
  valor,
  mudar,
  kendoca,
}: {
  valor: string;
  mudar: (valor: string) => void;
  kendoca: boolean;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo } = useDojo();
  const id = useId();
  const recebidos = useQuery({
    queryKey: ["compartilhamentos-recebidos", dojo.id],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/compartilhamentos/recebidos", {
          params: { path: { dojo_id: dojo.id } },
          signal,
        }),
      ),
  });
  if (recebidos.isPending) {
    return <Carregando />;
  }
  if (recebidos.isError) {
    return <FalhaAoCarregar erro={recebidos.error} tentar={() => void recebidos.refetch()} />;
  }
  if (recebidos.data.length === 0 && !kendoca) {
    return <p className="text-sm text-texto-suave">{t("ensino.sem_alunos")}</p>;
  }
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {t("resultado.lista.de_quem")}
      </label>
      <select
        id={id}
        value={valor}
        onChange={(evento) => {
          mudar(evento.target.value);
        }}
        className={CAMPO}
      >
        <option value="">{kendoca ? t("resultado.lista.minhas") : t("ensino.escolher_aluno")}</option>
        {recebidos.data.map((item) => (
          <option key={item.id} value={item.pessoa.id}>
            {item.pessoa.nome}
          </option>
        ))}
      </select>
    </div>
  );
}
