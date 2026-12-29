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
import { AjustesDaBusca } from "./ajustes-da-busca";
import { Canais } from "./canais";
import { buscaAberta, useBuscas, useColetor } from "./consultas";

function SituacaoDoColetor({ emUso, buscando }: { emUso: boolean; buscando: boolean }) {
  const { t } = useTranslation();
  const coletor = useColetor(emUso, buscando);
  if (coletor.isPending) {
    return <Carregando />;
  }
  if (coletor.isError) {
    return <FalhaAoCarregar erro={coletor.error} tentar={() => void coletor.refetch()} />;
  }
  const situacao = !coletor.data.tem_chave
    ? "sem_chave"
    : coletorLigado(coletor.data, coletor.dataUpdatedAt)
      ? "ligado"
      : "desligado";
  return (
    <div className="flex max-w-prose flex-col gap-1 text-sm">
      <p role="status">
        <Estado tipo={situacao === "ligado" ? "sucesso" : "atencao"}>{t(`laboratorio.coletor.${situacao}`)}</Estado>
      </p>
      {situacao !== "ligado" && <p className="text-texto-suave">{t(`laboratorio.coletor.${situacao}_texto`)}</p>}
    </div>
  );
}

const TIPO = {
  pedida: "processamento",
  andando: "processamento",
  concluida: "sucesso",
  interrompida: "atencao",
  cancelada: "atencao",
} as const;

function UltimaBusca({ busca }: { busca: Busca }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const { situacao, aviso } = busca;
  return (
    <div className="flex max-w-prose flex-col gap-1 text-sm">
      <p role="status">
        <Estado tipo={TIPO[situacao]}>
          {t(`laboratorio.busca.${situacao}`, { data: datas.instante(busca.encerrada_em) })}
        </Estado>
      </p>
      {aviso !== null && <p>{t(`laboratorio.avisos.${aviso}`)}</p>}
      {situacao !== "pedida" && (
        <p className="text-texto-suave">
          {t("laboratorio.busca.contagem", { canais: busca.canais_novos, videos: busca.videos_novos })}
        </p>
      )}
    </div>
  );
}

/** Busca de vídeos na internet (LM1 a LM8): o coletor, o botão, os canais e os ajustes. */
export function BuscarNaInternet() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const emUso = useEmUso();
  const buscas = useBuscas(emUso);
  const { erro, enviando, executar } = useEnvio();
  const [chaveNova, setChaveNova] = useState(false);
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

  return (
    <section aria-labelledby={id} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="text-lg font-bold">
          {t("laboratorio.busca.titulo")}
        </h2>
        <p className="max-w-prose text-sm text-texto-suave">{t("laboratorio.busca.texto")}</p>
      </div>
      <SituacaoDoColetor emUso={emUso} buscando={aberta !== undefined} />
      {buscas.isPending ? (
        <Carregando />
      ) : buscas.isError ? (
        <FalhaAoCarregar erro={buscas.error} tentar={() => void buscas.refetch()} />
      ) : (
        <>
          <Alerta>{erro}</Alerta>
          <div>
            {aberta === undefined ? (
              <Botao
                type="button"
                disabled={enviando || coletor.data?.tem_chave !== true}
                onClick={() =>
                  void executar(async () => {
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
            )}
          </div>
          {ultima !== undefined && <UltimaBusca busca={ultima} />}
        </>
      )}
      <Canais emUso={emUso} buscando={aberta !== undefined} />
      {coletor.data !== undefined && (
        <AjustesDaBusca
          temChave={coletor.data.tem_chave}
          abrir={!coletor.data.tem_chave || chaveNova}
          aoCriarChave={setChaveNova}
        />
      )}
    </section>
  );
}
