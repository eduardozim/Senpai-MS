import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { caminhoDo } from "../../importacao/pasta";
import { CHAVE_LAB, type Acompanhamento, type MarcasDoVideo } from "../../laboratorio";
import { chaveMarcas, useMarcas } from "./consultas";
import type { VideoPronto } from "./lutadores";
import { Luta } from "./luta";

/** O que o sistema acertou, só depois de a pessoa ver a luta inteira (LW9). Não é nota de ninguém. */
function Resumo({ golpes, resumo }: { golpes: number; resumo: NonNullable<MarcasDoVideo["resumo"]> }) {
  const { t } = useTranslation();
  const linhas = [
    ["marcados", golpes],
    ["vistos", resumo.vistos],
    ["perdidos", resumo.perdidos],
    ["falsos", resumo.falsos],
  ] as const;
  return (
    <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {linhas.map(([nome, n]) => (
        <div key={nome} className="flex flex-col-reverse justify-end rounded-md border border-borda px-3 py-2">
          <dt className="text-xs text-texto-suave">{t(`laboratorio.luta.resumo.${nome}`)}</dt>
          <dd className="text-lg font-bold tabular-nums">{n}</dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * Marcar os golpes vendo a luta inteira (F09 entrega 3, 3b-4, #332; LO8, LS13 e LW1 a LW9): os vídeos com os lutadores
 * acompanhados, um aberto por vez. É opcional, e fica recolhido abaixo da revisão (LX1, #334).
 */
export function MarcarGolpes({
  videos,
  acompanhamentos,
  visivel,
}: {
  videos: readonly VideoPronto[];
  acompanhamentos: readonly Acompanhamento[];
  visivel: boolean;
}) {
  const { t } = useTranslation();
  const consultas = useQueryClient();
  const ids = videos.map(({ extracao }) => extracao.id);
  const marcas = useMarcas(ids);
  const [aberto, setAberto] = useState<string | null>(null);
  const [mostrando, setMostrando] = useState(false);
  if (marcas.isPending) {
    return <Carregando />;
  }
  if (marcas.isError) {
    return <FalhaAoCarregar erro={marcas.error} tentar={() => void marcas.refetch()} />;
  }
  const guardar = (nova: MarcasDoVideo) => {
    consultas.setQueryData<MarcasDoVideo[]>(chaveMarcas(ids), (antes) =>
      antes?.map((m) => (m.extracao_id === nova.extracao_id ? nova : m)),
    );
    // A marca pode responder a uma sugestão, e o vídeo visto até o fim sai da fila (LW5 e LW7).
    void consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "curadoria"] });
  };
  return (
    <details
      className="border-t border-borda pt-3 text-sm"
      onToggle={(evento) => {
        setMostrando(evento.currentTarget.open);
      }}
    >
      <summary className="cursor-pointer font-medium">{t("laboratorio.luta.titulo")}</summary>
      <p className="my-3 max-w-prose">{t("laboratorio.luta.texto")}</p>
      <ul className="flex flex-col gap-3">
        {videos.map(({ arquivo, extracao }) => {
          const nome = caminhoDo(arquivo);
          const dele = marcas.data.find((m) => m.extracao_id === extracao.id);
          const acompanhamento = acompanhamentos.find((a) => a.extracao_id === extracao.id);
          if (dele === undefined || acompanhamento === undefined) {
            return null;
          }
          const mostra = aberto === extracao.id;
          return (
            <li key={extracao.id} className="flex flex-col gap-3 rounded-md border border-borda p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-medium wrap-anywhere">{nome}</p>
                  <Estado tipo={dele.assistido ? "sucesso" : "atencao"}>
                    {t(dele.assistido ? "laboratorio.luta.assistido" : "laboratorio.luta.falta", {
                      n: dele.golpes.length,
                    })}
                  </Estado>
                </div>
                <Botao
                  type="button"
                  variante={mostra || dele.assistido ? "contorno" : "primaria"}
                  aria-expanded={mostra}
                  aria-label={t(mostra ? "laboratorio.luta.fechar_de" : "laboratorio.luta.abrir_de", { nome })}
                  onClick={() => {
                    setAberto(mostra ? null : extracao.id);
                  }}
                >
                  {t(mostra ? "laboratorio.luta.fechar" : "laboratorio.luta.abrir")}
                </Botao>
              </div>
              {dele.resumo !== null && <Resumo golpes={dele.golpes.length} resumo={dele.resumo} />}
              {mostra && (
                <Luta
                  arquivo={arquivo}
                  extracao={extracao}
                  acompanhamento={acompanhamento}
                  marcas={dele}
                  parado={!visivel || !mostrando}
                  aoMudar={guardar}
                />
              )}
            </li>
          );
        })}
      </ul>
    </details>
  );
}
