import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { Veredito } from "../../analise/documento";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useNomeGraduacao } from "../../graduacao";
import { AreaDeTexto } from "../ensino/area-de-texto";

const DECISOES = ["confirma", "discorda", "falso_positivo"] as const;
type Decisao = (typeof DECISOES)[number];
const VEREDITOS: Veredito[] = ["VALIDO", "INVALIDO", "INCONCLUSIVO"];

const chaveRevisoes = (dojoId: string, eventoId: string) => ["revisoes", dojoId, eventoId] as const;

/** Nova revisão do professor (decisão EE10): decisão, o veredito dele quando discorda e as notas, com prévia. */
function NovaRevisao({ dojoId, eventoId, original }: { dojoId: string; eventoId: string; original: Veredito }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const idVeredito = useId();
  const [decisao, setDecisao] = useState<Decisao>("confirma");
  const outros = VEREDITOS.filter((veredito) => veredito !== original);
  const [veredito, setVeredito] = useState<Veredito>(outros[0] ?? "INCONCLUSIVO");
  const [notas, setNotas] = useState("");
  const [enviada, setEnviada] = useState(false);
  const limpas = notas.trim();

  const previa = [
    t(`resultado.revisoes.previa.${decisao}`, {
      original: t(`resultado.vereditos.${original}`),
      veredito: t(`resultado.vereditos.${veredito}`),
    }),
    limpas === "" ? t("resultado.revisoes.sem_notas") : t("resultado.revisoes.com_notas", { notas: limpas }),
  ].join(" ");

  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-borda p-3">
      <legend className="px-1 font-medium">{t("resultado.revisoes.nova")}</legend>
      <div className="flex flex-wrap gap-3">
        {DECISOES.map((opcao) => (
          <label key={opcao} className="flex items-center gap-1">
            <input
              type="radio"
              name={`decisao-${eventoId}`}
              value={opcao}
              checked={decisao === opcao}
              onChange={() => {
                setDecisao(opcao);
                setEnviada(false);
              }}
            />
            {t(`resultado.revisoes.decisoes.${opcao}`)}
          </label>
        ))}
      </div>
      {decisao === "discorda" && (
        <div className="flex flex-col gap-1">
          <label htmlFor={idVeredito}>{t("resultado.revisoes.seu_veredito")}</label>
          <select
            id={idVeredito}
            value={veredito}
            onChange={(evento) => {
              setVeredito(evento.target.value as Veredito);
            }}
            className="h-9 rounded-md border border-borda bg-superficie px-2 text-texto"
          >
            {outros.map((opcao) => (
              <option key={opcao} value={opcao}>
                {t(`resultado.vereditos.${opcao}`)}
              </option>
            ))}
          </select>
        </div>
      )}
      <AreaDeTexto
        rotulo={t("resultado.revisoes.notas")}
        value={notas}
        maxLength={2000}
        onChange={(evento) => {
          setNotas(evento.target.value);
          setEnviada(false);
        }}
      />
      <p className="text-texto-suave">{previa}</p>
      {enviada && <p role="status">{t("resultado.revisoes.enviada")}</p>}
      <div>
        <Confirmar
          variante="primaria"
          rotulo={t("resultado.revisoes.enviar")}
          titulo={t("resultado.revisoes.confirmar_titulo")}
          texto={previa}
          acao={async () => {
            await exigir(
              cliente.POST("/api/v1/dojos/{dojo_id}/eventos/{evento_id}/revisoes", {
                params: { path: { dojo_id: dojoId, evento_id: eventoId } },
                body: {
                  decisao,
                  veredito: decisao === "discorda" ? veredito : null,
                  notas: limpas === "" ? null : limpas,
                },
              }),
            );
            setNotas("");
            setEnviada(true);
            await consultas.invalidateQueries({ queryKey: chaveRevisoes(dojoId, eventoId) });
          }}
        />
      </div>
      <p className="text-xs text-texto-suave">{t("resultado.revisoes.aviso")}</p>
    </fieldset>
  );
}

function Lista({ dojoId, eventoId }: { dojoId: string; eventoId: string }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const datas = useDatas();
  const nomeGraduacao = useNomeGraduacao();
  const revisoes = useQuery({
    queryKey: chaveRevisoes(dojoId, eventoId),
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/eventos/{evento_id}/revisoes", {
          params: { path: { dojo_id: dojoId, evento_id: eventoId } },
          signal,
        }),
      ),
  });
  if (revisoes.isPending) {
    return <Carregando />;
  }
  if (revisoes.isError) {
    return <FalhaAoCarregar erro={revisoes.error} tentar={() => void revisoes.refetch()} />;
  }
  if (revisoes.data.length === 0) {
    return <p className="text-texto-suave">{t("resultado.revisoes.nenhuma")}</p>;
  }
  return (
    <ul className="flex flex-col gap-1">
      {revisoes.data.map((revisao) => (
        <li key={revisao.id} className="border-l-2 border-secundaria pl-2">
          <p className="font-medium">
            {t("resultado.revisoes.item", {
              nome: revisao.revisor_nome,
              graduacao:
                revisao.graduacao_revisor === null
                  ? t("resultado.revisoes.sem_graduacao")
                  : nomeGraduacao(revisao.graduacao_revisor),
              data: datas.instante(revisao.criada_em),
            })}
          </p>
          <p>
            {revisao.veredito === null
              ? t(`resultado.revisoes.decisoes.${revisao.decisao}`)
              : t("resultado.revisoes.discordou", { veredito: t(`resultado.vereditos.${revisao.veredito}`) })}
          </p>
          {revisao.notas !== null && <p className="whitespace-pre-line">{revisao.notas}</p>}
        </li>
      ))}
    </ul>
  );
}

/**
 * Revisões de um golpe (F07-06c, #150; decisão EE10), abertas sob demanda: a lista para o titular e para quem tem o
 * compartilhamento; o formulário só para o professor. A avaliação original continua acima, como está.
 */
export function RevisoesDoGolpe({
  dojoId,
  eventoId,
  original,
  podeRevisar,
}: {
  dojoId: string;
  eventoId: string;
  original: Veredito;
  podeRevisar: boolean;
}) {
  const { t } = useTranslation();
  const [aberto, setAberto] = useState(false);
  return (
    <details
      className="flex flex-col gap-2"
      onToggle={(evento) => {
        setAberto(evento.currentTarget.open);
      }}
    >
      <summary className="cursor-pointer font-medium">{t("resultado.revisoes.titulo")}</summary>
      {aberto && (
        <div className="mt-2 flex flex-col gap-2">
          <Lista dojoId={dojoId} eventoId={eventoId} />
          {podeRevisar && <NovaRevisao dojoId={dojoId} eventoId={eventoId} original={original} />}
        </div>
      )}
    </details>
  );
}
