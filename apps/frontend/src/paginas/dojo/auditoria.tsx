import { Botao } from "@senpai/ui";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo } from "../../formulario";
import { useDojo } from "./layout";

/** Ações registradas na trilha do dojo, para o filtro e os textos (as desconhecidas aparecem pelo identificador). */
export const ACOES_AUDITORIA = [
  "vinculo.criado",
  "vinculo.encerrado",
  "vinculo.papel_alterado",
  "membro.graduacao_alterada",
  "convite.criado",
  "convite.aceito",
  "convite.revogado",
  "convite.limite",
  "dojo.criado",
  "dojo.alterado",
  "consentimento.concedido",
  "consentimento.revogado",
  "compartilhamento.concedido",
  "compartilhamento.revogado",
  "compartilhamento.lido",
  "atividade.criada",
  "atividade.cancelada",
  "meta.criada",
  "meta.alterada",
  "parecer.criado",
  "revisao.criada",
  "acesso.negado",
  "auditoria.consultada",
] as const;

const TAMANHO = 50;

interface Filtros {
  desde: string;
  ate: string;
  acao: string;
}

/** Início do dia local em ISO; `seguinte` dá o início do dia seguinte (o `ate` da API é exclusivo). */
function inicioDoDia(data: string, seguinte = false): string | null {
  if (data === "") {
    return null;
  }
  const dia = new Date(`${data}T00:00:00`);
  if (seguinte) {
    dia.setDate(dia.getDate() + 1);
  }
  return dia.toISOString();
}

/**
 * Auditoria do dojo (decisão BB10): só metadados (ação, tipo do alvo e instante), da mais nova para a mais antiga,
 * com filtro por período e ação e páginas de 50 pelo cursor `antes`/`antes_id` da API.
 */
export function AuditoriaDojo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const datas = useDatas();
  const { dojo } = useDojo();
  const id = useId();
  const [filtros, setFiltros] = useState<Filtros>({ desde: "", ate: "", acao: "" });
  const registros = useInfiniteQuery({
    queryKey: ["auditoria", dojo.id, filtros],
    initialPageParam: null as { antes: string; antes_id: string } | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/auditoria", {
          params: {
            path: { dojo_id: dojo.id },
            query: {
              limite: TAMANHO,
              desde: inicioDoDia(filtros.desde),
              ate: inicioDoDia(filtros.ate, true),
              acao: filtros.acao === "" ? null : filtros.acao,
              ...(pageParam ?? {}),
            },
          },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => {
      const ultimo = pagina.at(-1);
      return pagina.length < TAMANHO || ultimo === undefined ? null : { antes: ultimo.em, antes_id: ultimo.id };
    },
  });

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-texto-suave">{t("dojo.auditoria.texto")}</p>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(evento) => {
          evento.preventDefault();
          const dados = new FormData(evento.currentTarget);
          setFiltros({ desde: campo(dados, "desde"), ate: campo(dados, "ate"), acao: campo(dados, "acao") });
        }}
      >
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-desde`} className="text-sm font-medium">
            {t("dojo.auditoria.desde")}
          </label>
          <input
            id={`${id}-desde`}
            name="desde"
            type="date"
            className="h-10 rounded-md border border-borda bg-superficie px-3"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-ate`} className="text-sm font-medium">
            {t("dojo.auditoria.ate")}
          </label>
          <input
            id={`${id}-ate`}
            name="ate"
            type="date"
            className="h-10 rounded-md border border-borda bg-superficie px-3"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-acao`} className="text-sm font-medium">
            {t("dojo.auditoria.acao")}
          </label>
          <select
            id={`${id}-acao`}
            name="acao"
            defaultValue=""
            className="h-10 rounded-md border border-borda bg-superficie px-3"
          >
            <option value="">{t("dojo.auditoria.todas")}</option>
            {ACOES_AUDITORIA.map((acao) => (
              <option key={acao} value={acao}>
                {t(`dojo.auditoria.acoes.${acao}`)}
              </option>
            ))}
          </select>
        </div>
        <Botao type="submit" variante="contorno">
          {t("dojo.auditoria.filtrar")}
        </Botao>
      </form>
      {registros.isPending ? (
        <Carregando />
      ) : registros.isError ? (
        <FalhaAoCarregar erro={registros.error} tentar={() => void registros.refetch()} />
      ) : (
        <>
          {registros.data.pages.flat().length === 0 ? (
            <p className="text-sm text-texto-suave">{t("dojo.auditoria.vazio")}</p>
          ) : (
            <ul className="flex flex-col gap-1 text-sm">
              {registros.data.pages.flat().map((registro) => (
                <li key={registro.id} className="flex flex-wrap gap-x-3 border-b border-borda py-2">
                  <span className="text-texto-suave">{datas.instante(registro.em)}</span>
                  <span className="font-medium">
                    {t(`dojo.auditoria.acoes.${registro.acao}`, { defaultValue: registro.acao })}
                  </span>
                  {registro.alvo_tipo !== null && <span className="text-texto-suave">{registro.alvo_tipo}</span>}
                </li>
              ))}
            </ul>
          )}
          {registros.hasNextPage && (
            <div>
              <Botao
                type="button"
                variante="contorno"
                disabled={registros.isFetchingNextPage}
                onClick={() => void registros.fetchNextPage()}
              >
                {t("dojo.auditoria.mais")}
              </Botao>
            </div>
          )}
        </>
      )}
    </div>
  );
}
