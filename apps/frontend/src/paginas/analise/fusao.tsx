import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { lerFundido, type DocumentoFundido } from "../../analise/documento";
import { pedirFusao } from "../../analise/envio";
import { abrirSocket, acompanharTarefa, type SocketLike } from "../../analise/tarefa";
import { mensagemErro } from "../../erros";
import { caminhoResultado } from "./caminhos";

type VideoSaida = components["schemas"]["VideoSaida"];
type AnaliseDaSessao = components["schemas"]["AnaliseDaSessaoSaida"];

export const ESQUEMA_FUNDIDO = "fused-match-analysis.v1";

/** A análise fundida vigente da sessão: a mais recente que nenhuma outra fundida substituiu (F08-05a, F2). */
export function fundidaVigente(analises: readonly AnaliseDaSessao[]): AnaliseDaSessao | undefined {
  const substituidas = new Set(analises.map((analise) => analise.substitui_id).filter((id) => id !== null));
  return analises.filter((analise) => analise.esquema === ESQUEMA_FUNDIDO && !substituidas.has(analise.id)).at(-1);
}

/**
 * A fundida não reflete mais a grade (R3): os ângulos com análise, a análise vigente de algum deles ou o deslocamento
 * salvo de algum vídeo mudou depois do pedido. Compara com o retrato que o documento guardou (F3).
 */
export function fundidaDesatualizada(
  documento: DocumentoFundido,
  vigentes: ReadonlyMap<string, AnaliseDaSessao>,
  videos: readonly VideoSaida[],
): boolean {
  const deslocamentos = new Map(videos.map((video) => [video.id, video.deslocamento_ms]));
  if (documento.cameras.length !== vigentes.size) {
    return true;
  }
  return documento.cameras.some(
    (camera) =>
      vigentes.get(camera.camera_id)?.id !== camera.analysis_id ||
      deslocamentos.get(camera.camera_id) !== camera.offset_ms,
  );
}

type Etapa =
  | { fase: "livre" }
  | { fase: "pedindo" }
  | { fase: "analisando"; tarefaId: string; progresso: number; total: number | null }
  | { fase: "concluida" }
  | { fase: "falha"; mensagem: string };

interface Props {
  dojoId: string;
  sessaoId: string;
  titular: boolean;
  /** A análise aberta na tela. */
  atual: string | null;
  analises: readonly AnaliseDaSessao[];
  /** Todos os vídeos da sessão: o deslocamento salvo de cada um entra na comparação (R3). */
  videos: readonly VideoSaida[];
  vigentes: ReadonlyMap<string, AnaliseDaSessao>;
}

/**
 * A análise fundida na grade da luta (F08-05b, #221; R1 e R3): o link para a vigente, o aviso quando ela não reflete
 * mais a grade e, para o titular, o pedido de uma nova, acompanhado como as outras tarefas. Nada muda nas regras.
 */
export function FusaoDaLuta({ dojoId, sessaoId, titular, atual, analises, videos, vigentes }: Props) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const [etapa, setEtapa] = useState<Etapa>({ fase: "livre" });
  const vigente = fundidaVigente(analises);
  const detalhe = useQuery({
    queryKey: ["analise", dojoId, vigente?.id],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/analises/{analise_id}", {
          params: { path: { dojo_id: dojoId, analise_id: vigente?.id ?? "" } },
          signal,
        }),
      ),
    enabled: vigente !== undefined,
  });
  const documento = detalhe.data === undefined ? null : lerFundido(detalhe.data.documento);
  const desatualizada = documento !== null && fundidaDesatualizada(documento, vigentes, videos);
  const tarefaId = etapa.fase === "analisando" ? etapa.tarefaId : null;

  useEffect(() => {
    if (tarefaId === null) {
      return;
    }
    let vivo = true;
    const parar = acompanharTarefa({
      dojoId,
      tarefaId,
      abrir: (): SocketLike => abrirSocket(),
      consultar: () =>
        exigir(
          cliente.GET("/api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}", {
            params: { path: { dojo_id: dojoId, tarefa_id: tarefaId } },
          }),
        ),
      aoMudar: (tarefa) => {
        if (!vivo) {
          return;
        }
        if (tarefa.situacao === "concluida") {
          setEtapa({ fase: "concluida" });
          void consultas.invalidateQueries({ queryKey: ["sessao", dojoId, sessaoId] });
        } else if (tarefa.situacao === "falhou") {
          const codigo = tarefa.erro ?? "erro-interno";
          setEtapa({
            fase: "falha",
            mensagem: t(`analise.erros_tarefa.${codigo}`, { defaultValue: t("analise.erros_tarefa.generico") }),
          });
        } else if (tarefa.situacao === "cancelada") {
          setEtapa({ fase: "falha", mensagem: t("analise.cancelada") });
        } else {
          setEtapa({ fase: "analisando", tarefaId, progresso: tarefa.progresso, total: tarefa.total });
        }
      },
      aoFalhar: (erro) => {
        if (vivo) {
          setEtapa({ fase: "falha", mensagem: mensagemErro(t, erro) });
        }
      },
    });
    return () => {
      vivo = false;
      parar();
    };
    // A tarefa é acompanhada uma vez por id.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tarefaId, dojoId, cliente]);

  const pedir = async () => {
    setEtapa({ fase: "pedindo" });
    try {
      const tarefa = await pedirFusao(cliente, dojoId, sessaoId, crypto.randomUUID());
      setEtapa({ fase: "analisando", tarefaId: tarefa.id, progresso: tarefa.progresso, total: tarefa.total });
    } catch (erro) {
      setEtapa({ fase: "falha", mensagem: mensagemErro(t, erro) });
    }
  };

  if (vigentes.size < 2 && vigente === undefined) {
    return null;
  }
  const ocupado = etapa.fase === "pedindo" || etapa.fase === "analisando";
  const podePedir = titular && vigentes.size >= 2 && (vigente === undefined || desatualizada);
  return (
    <div className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
      {vigentes.size >= 2 && <p className="text-xs">{t("resultado.angulo.painel")}</p>}
      {vigente !== undefined &&
        (vigente.id === atual ? (
          <p className="text-texto-suave">{t("resultado.fundida.esta")}</p>
        ) : (
          <Link className="underline" to={caminhoResultado(dojoId, vigente.id)}>
            {t("resultado.fundida.ver")}
          </Link>
        ))}
      {desatualizada && <p role="note">{t("resultado.fundida.desatualizada")}</p>}
      {podePedir && (
        <>
          <p className="text-texto-suave">{t("resultado.fundida.analisar_texto")}</p>
          <div>
            <Botao type="button" disabled={ocupado} onClick={() => void pedir()}>
              {vigente === undefined ? t("resultado.fundida.analisar") : t("resultado.fundida.analisar_de_novo")}
            </Botao>
          </div>
        </>
      )}
      {etapa.fase === "analisando" && (
        <p role="status">
          {etapa.total === null
            ? t("analise.tarefa.executando")
            : t("analise.tarefa.progresso", { progresso: etapa.progresso, total: etapa.total })}
        </p>
      )}
      {etapa.fase === "concluida" && <p role="status">{t("resultado.fundida.concluida")}</p>}
      {etapa.fase === "falha" && <p role="alert">{etapa.mensagem}</p>}
    </div>
  );
}
