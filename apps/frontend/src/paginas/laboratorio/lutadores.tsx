import { Botao, Estado } from "@senpai/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { caminhoDo } from "../../importacao/pasta";
import { relogio, semLado, type Acompanhamento, type LabExtracao } from "../../laboratorio";
import { useAcompanhamentos } from "./consultas";
import { Marcador } from "./marcador";

export interface VideoPronto {
  arquivo: File;
  extracao: LabExtracao;
}

function Situacao({ acompanhamento }: { acompanhamento: Acompanhamento | undefined }) {
  const { t } = useTranslation();
  if (acompanhamento === undefined) {
    return <Estado tipo="atencao">{t("laboratorio.lutadores.falta")}</Estado>;
  }
  const tempo = relogio(acompanhamento.ate_ms);
  if (acompanhamento.situacao === "perdido") {
    return <Estado tipo="atencao">{t("laboratorio.lutadores.parou", { tempo })}</Estado>;
  }
  if (acompanhamento.situacao === "pergunta") {
    return <Estado tipo="atencao">{t("laboratorio.lutadores.parou_pergunta", { tempo })}</Estado>;
  }
  if (acompanhamento.situacao === "concluido" && semLado(acompanhamento).length > 0) {
    return <Estado tipo="atencao">{t("laboratorio.lutadores.falta_lado")}</Estado>;
  }
  return acompanhamento.situacao === "concluido" && acompanhamento.sugestoes_em !== null ? (
    <Estado tipo="sucesso">{t("laboratorio.lutadores.pronto")}</Estado>
  ) : (
    <Estado tipo="atencao">{t("laboratorio.lutadores.pela_metade", { tempo })}</Estado>
  );
}

/** Os vídeos da pasta com as poses prontas, cada um com a situação da marca (LO1). Um aberto por vez. */
export function Lutadores({ videos }: { videos: readonly VideoPronto[] }) {
  const { t } = useTranslation();
  const acompanhamentos = useAcompanhamentos();
  const [aberto, setAberto] = useState<string | null>(null);
  if (acompanhamentos.isPending) {
    return <Carregando />;
  }
  if (acompanhamentos.isError) {
    return <FalhaAoCarregar erro={acompanhamentos.error} tentar={() => void acompanhamentos.refetch()} />;
  }
  const de = new Map(acompanhamentos.data.map((a) => [a.extracao_id, a]));
  return (
    <>
      <p className="max-w-prose text-sm">{t("laboratorio.lutadores.texto")}</p>
      <ul className="flex flex-col gap-2">
        {videos.map(({ arquivo, extracao }) => {
          const acompanhamento = de.get(extracao.id);
          const mostra = aberto === extracao.id;
          return (
            <li key={extracao.id} className="flex flex-col gap-3 rounded-md border border-borda p-3">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div className="text-sm">
                  <p className="font-medium wrap-anywhere">{caminhoDo(arquivo)}</p>
                  <Situacao acompanhamento={acompanhamento} />
                </div>
                <Botao
                  type="button"
                  variante={mostra || acompanhamento?.sugestoes_em ? "contorno" : "primaria"}
                  aria-expanded={mostra}
                  aria-label={t(mostra ? "laboratorio.lutadores.fechar_de" : "laboratorio.lutadores.abrir_de", {
                    nome: caminhoDo(arquivo),
                  })}
                  onClick={() => {
                    setAberto(mostra ? null : extracao.id);
                  }}
                >
                  {t(
                    mostra
                      ? "laboratorio.lutadores.fechar"
                      : acompanhamento?.sugestoes_em
                        ? "laboratorio.lutadores.ver"
                        : "laboratorio.lutadores.marcar",
                  )}
                </Botao>
              </div>
              {mostra && <Marcador arquivo={arquivo} extracao={extracao} acompanhamento={acompanhamento} />}
            </li>
          );
        })}
      </ul>
    </>
  );
}
