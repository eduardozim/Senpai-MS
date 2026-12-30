import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useEmUso } from "../../em-uso";
import { useEnvio } from "../../formulario";
import { CHAVE_LAB, coletorLigado, type Busca } from "../../laboratorio";
import { Consultas, Regulamentos } from "./ajustes-da-busca";
import { Canais } from "./canais";
import { ChaveNova, TrocarChave } from "./chave";
import { buscaAberta, useBuscas, useCanais, useColetor } from "./consultas";
import { Passo } from "./passo";

type SituacaoDoColetor = "sem_chave" | "ligado" | "desligado";

const TIPO = {
  pedida: "processamento",
  andando: "processamento",
  concluida: "sucesso",
  interrompida: "atencao",
  cancelada: "atencao",
} as const;

/** Por que a última busca parou e o que ela achou. */
function Contagem({ busca: { situacao, aviso, canais_novos: canais, videos_novos: videos } }: { busca: Busca }) {
  const { t } = useTranslation();
  if (situacao === "pedida") {
    return null;
  }
  return (
    <div className="flex max-w-prose flex-col gap-1 text-sm">
      {aviso !== null && <p>{t(`laboratorio.avisos.${aviso}`)}</p>}
      <p className="text-texto-suave">{t("laboratorio.busca.contagem", { canais, videos })}</p>
    </div>
  );
}

/** Busca de vídeos na internet (LM1 a LM8), em passos (LN2 a LN6): coletor, busca, canais e download. */
export function BuscarNaInternet() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const id = useId();
  const emUso = useEmUso();
  const buscas = useBuscas(emUso);
  const canais = useCanais();
  const buscar = useEnvio();
  const criacao = useEnvio();
  // A chave recém-criada fica onde foi pedida: no passo 1 ou na troca, no fim. Só na memória desta página.
  const [nova, setNova] = useState<{ chave: string; troca: boolean } | null>(null);
  const aberta = buscaAberta(buscas.data);
  const ultima = buscas.data?.at(0);
  const coletor = useColetor(emUso, aberta !== undefined);
  const atualizar = () => consultas.invalidateQueries({ queryKey: CHAVE_LAB });

  // Quando a busca termina, os últimos canais aparecem na hora, sem esperar o ritmo lento.
  const buscava = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (buscava.current !== undefined && aberta === undefined) {
      void consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "canais"] });
    }
    buscava.current = aberta?.id;
  }, [aberta, consultas]);

  const criar = async (troca: boolean) => {
    const { chave } = await exigir(cliente.POST("/api/v1/admin/laboratorio/coletor/chave"));
    setNova({ chave, troca });
    await atualizar();
  };
  const esconder = () => {
    setNova(null);
  };

  const situacao: SituacaoDoColetor | undefined =
    coletor.data === undefined
      ? undefined
      : !coletor.data.tem_chave
        ? "sem_chave"
        : coletorLigado(coletor.data, coletor.dataUpdatedAt)
          ? "ligado"
          : "desligado";
  const chaveNoPasso = nova !== null && !nova.troca ? nova.chave : null;
  const esperando = canais.data?.some((c) => c.situacao === "aguardando") === true;
  // O próximo passo a fazer (LN4); enquanto o coletor não responde, nenhum.
  const passo =
    situacao === undefined
      ? 0
      : situacao !== "ligado" || chaveNoPasso !== null
        ? 1
        : aberta === undefined && esperando
          ? 3
          : 2;

  return (
    <section aria-labelledby={id} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="text-lg font-bold">
          {t("laboratorio.caminhos.internet")}
        </h2>
        <p className="max-w-prose text-sm text-texto-suave">{t("laboratorio.busca.texto")}</p>
      </div>
      <Passo
        n={1}
        titulo={t("laboratorio.coletor.titulo")}
        atual={passo === 1}
        situacao={
          situacao !== undefined && (
            <p role="status">
              <Estado tipo={situacao === "ligado" ? "sucesso" : "atencao"}>
                {t(`laboratorio.coletor.${situacao}`)}
              </Estado>
            </p>
          )
        }
        acao={
          situacao === "sem_chave" &&
          chaveNoPasso === null && (
            <Botao type="button" disabled={criacao.enviando} onClick={() => void criacao.executar(() => criar(false))}>
              {t("laboratorio.chave.criar")}
            </Botao>
          )
        }
      >
        {coletor.isPending && <Carregando />}
        {coletor.isError && <FalhaAoCarregar erro={coletor.error} tentar={() => void coletor.refetch()} />}
        {chaveNoPasso !== null ? (
          <ChaveNova chave={chaveNoPasso} aoGuardar={esconder} />
        ) : (
          situacao !== undefined &&
          situacao !== "ligado" && (
            <p className="max-w-prose text-sm text-texto-suave">{t(`laboratorio.coletor.${situacao}_texto`)}</p>
          )
        )}
        {criacao.erro !== null && <Alerta>{criacao.erro}</Alerta>}
      </Passo>
      <Passo
        n={2}
        titulo={t("laboratorio.busca.titulo")}
        atual={passo === 2}
        motivo={situacao === "sem_chave" ? t("laboratorio.busca.antes") : undefined}
        situacao={
          ultima !== undefined && (
            <p role="status">
              <Estado tipo={TIPO[ultima.situacao]}>
                {t(`laboratorio.busca.${ultima.situacao}`, { data: datas.instante(ultima.encerrada_em) })}
              </Estado>
            </p>
          )
        }
        acao={
          buscas.data !== undefined &&
          (aberta === undefined ? (
            <Botao
              type="button"
              variante={passo === 2 ? "primaria" : "contorno"}
              disabled={buscar.enviando || coletor.data?.tem_chave !== true}
              onClick={() =>
                void buscar.executar(async () => {
                  await exigir(cliente.POST("/api/v1/admin/laboratorio/buscas"));
                  await atualizar();
                })
              }
            >
              {t("laboratorio.busca.buscar")}
            </Botao>
          ) : (
            <Confirmar
              rotulo={t("laboratorio.busca.cancelar")}
              titulo={t("laboratorio.busca.cancelar_titulo")}
              texto={t("laboratorio.busca.cancelar_texto")}
              acao={async () => {
                await exigir(
                  cliente.POST("/api/v1/admin/laboratorio/buscas/{busca_id}/cancelar", {
                    params: { path: { busca_id: aberta.id } },
                  }),
                );
                await atualizar();
              }}
            />
          ))
        }
      >
        {buscas.isPending && <Carregando />}
        {buscas.isError && <FalhaAoCarregar erro={buscas.error} tentar={() => void buscas.refetch()} />}
        {ultima !== undefined && <Contagem busca={ultima} />}
        <Consultas />
        {buscar.erro !== null && <Alerta>{buscar.erro}</Alerta>}
      </Passo>
      <Canais emUso={emUso} buscando={aberta !== undefined} atual={passo === 3} />
      <Passo
        n={4}
        titulo={t("laboratorio.baixar.titulo")}
        motivo={t("laboratorio.baixar.texto")}
        situacao={<Estado tipo="neutro">{t("laboratorio.baixar.indisponivel")}</Estado>}
      />
      <Regulamentos />
      {coletor.data?.tem_chave === true && (
        <TrocarChave
          nova={nova?.troca === true ? nova.chave : null}
          criar={() => criar(true)}
          aoGuardar={esconder}
          aoCancelar={async () => {
            esconder();
            await atualizar();
          }}
        />
      )}
    </section>
  );
}
