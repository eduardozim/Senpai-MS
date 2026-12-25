import { Estado } from "@senpai/ui";
import { Camera, Clock, Cpu, Gauge, Layers, ListChecks, ScrollText, Sparkles, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ChamadaFinal } from "../componentes/chamada-final";
import { IlustracaoDojo } from "../componentes/ilustracao-dojo";
import { Abertura, Pagina, SeloExemplo } from "../componentes/pagina";

const DENTRO = [
  { chave: "navegador", Icone: Cpu },
  { chave: "regras", Icone: ScrollText },
  { chave: "explicita", Icone: ListChecks },
  { chave: "confianca", Icone: Gauge },
  { chave: "tempo", Icone: Clock },
] as const;

const FLUXO = [
  { chave: "captura", Icone: Camera },
  { chave: "pose", Icone: Cpu },
  { chave: "regras", Icone: Layers },
] as const;

/** Número de demonstração do painel do player (exemplo ilustrativo; ADR 0015, decisão 9). */
const EXEMPLO_FUMIKOMI_MS = 33;

/**
 * Página Tecnologia (handoff v2.1, item 4.3; #184): o player sempre no tema escuro, com o overlay, um trecho de baixa
 * confiança tracejado e o painel que separa medição, avaliação e confiança. Tudo marcado como exemplo.
 */
export function Tecnologia({ carregarEntrada }: { carregarEntrada?: () => Promise<string | null> }) {
  const { t, i18n } = useTranslation();
  const inteiro = new Intl.NumberFormat(i18n.language);

  return (
    <Pagina atual="tecnologia" titulo="tecnologia.titulo_aba" carregarEntrada={carregarEntrada}>
      {(acesso) => (
        <>
          <Abertura prefixo="tecnologia" />

          {/* O player é sempre escuro (handoff v2.1): a classe .dark troca os tokens só nesta seção. */}
          <section
            aria-labelledby="player"
            className="dark flex flex-col gap-6 rounded-lg border border-borda bg-fundo p-6 text-texto shadow-xl md:p-10"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="player" className="text-[1.75rem] font-semibold">
                {t("tecnologia.player.titulo")}
              </h2>
              <SeloExemplo />
            </div>
            <div className="grid items-start gap-8 md:grid-cols-[minmax(0,300px)_1fr]">
              <div className="relative mx-auto w-full max-w-[300px] overflow-hidden rounded-md border border-borda bg-video">
                <IlustracaoDojo
                  className="block aspect-[9/16] w-full"
                  rotulo="tecnologia.player.ilustracao"
                  baixaConfianca
                />
                <p className="absolute top-3 left-3 flex items-center gap-1.5 rounded-full bg-video/90 px-3 py-1 text-xs font-semibold text-atencao">
                  <TriangleAlert aria-hidden="true" className="size-4" />
                  {t("tecnologia.player.alerta")}
                </p>
              </div>
              <dl className="grid gap-4 sm:grid-cols-2">
                <div className="flex flex-col gap-1 rounded-md border border-borda bg-superficie p-4">
                  <dt className="text-xs font-semibold tracking-wide text-texto-suave uppercase">
                    {t("tecnologia.player.medicao.titulo")}
                  </dt>
                  <dd className="flex flex-col gap-1">
                    <span className="font-medium">{t("tecnologia.player.medicao.nome")}</span>
                    <span className="font-titulo text-3xl font-bold text-primaria tabular-nums">
                      {t("inicio.telemetria.ms", { valor: inteiro.format(-EXEMPLO_FUMIKOMI_MS) })}
                    </span>
                    <span className="text-sm text-texto-suave">
                      {t("tecnologia.player.medicao.texto", { ms: inteiro.format(EXEMPLO_FUMIKOMI_MS) })}
                    </span>
                  </dd>
                </div>
                <div className="flex flex-col gap-1 rounded-md border border-borda bg-superficie p-4">
                  <dt className="text-xs font-semibold tracking-wide text-texto-suave uppercase">
                    {t("tecnologia.player.avaliacao.titulo")}
                  </dt>
                  <dd className="flex flex-col gap-1">
                    <Estado tipo="sucesso">{t("tecnologia.player.avaliacao.estado")}</Estado>
                    <span className="text-sm text-texto-suave">{t("tecnologia.player.avaliacao.texto")}</span>
                  </dd>
                </div>
                <div className="flex flex-col gap-1 rounded-md border border-borda bg-superficie p-4">
                  <dt className="text-xs font-semibold tracking-wide text-texto-suave uppercase">
                    {t("tecnologia.player.confianca.titulo")}
                  </dt>
                  <dd className="flex flex-col gap-1">
                    <Estado tipo="atencao">{t("tecnologia.player.confianca.estado")}</Estado>
                    <span className="text-sm text-texto-suave">{t("tecnologia.player.confianca.texto")}</span>
                  </dd>
                </div>
                <div className="flex flex-col gap-1 rounded-md border border-secundaria/50 bg-elevada p-4">
                  <dt className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-secundaria uppercase">
                    <Sparkles aria-hidden="true" className="size-4" />
                    {t("tecnologia.player.dica.titulo")}
                  </dt>
                  <dd className="text-sm">{t("tecnologia.player.dica.texto")}</dd>
                </div>
              </dl>
            </div>
          </section>

          <section aria-labelledby="fluxo-tecnico" className="flex flex-col gap-6">
            <h2 id="fluxo-tecnico" className="text-[1.75rem] font-semibold">
              {t("tecnologia.fluxo.titulo")}
            </h2>
            <ol className="grid gap-5 md:grid-cols-3">
              {FLUXO.map(({ chave, Icone }, indice) => (
                <li
                  key={chave}
                  className="flex flex-col gap-3 rounded-lg border border-borda border-t-4 border-t-madeira/70 bg-superficie p-6 shadow-xs"
                >
                  <div className="flex items-center justify-between">
                    <Icone aria-hidden="true" className="size-6 text-primaria" />
                    <span className="font-titulo text-sm font-bold text-secundaria tabular-nums">
                      {String(indice + 1).padStart(2, "0")}
                    </span>
                  </div>
                  <h3 className="text-lg font-semibold">{t(`tecnologia.fluxo.${chave}.titulo`)}</h3>
                  <p className="text-sm text-texto-suave">{t(`tecnologia.fluxo.${chave}.texto`)}</p>
                </li>
              ))}
            </ol>
          </section>

          <section aria-labelledby="dentro" className="flex flex-col gap-6">
            <h2 id="dentro" className="text-[1.75rem] font-semibold">
              {t("tecnologia.dentro.titulo")}
            </h2>
            <ul className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {DENTRO.map(({ chave, Icone }) => (
                <li
                  key={chave}
                  className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-6 shadow-xs"
                >
                  <Icone aria-hidden="true" className="size-6 text-primaria" />
                  <h3 className="text-lg font-semibold">{t(`tecnologia.dentro.${chave}.titulo`)}</h3>
                  <p className="text-texto-suave">{t(`tecnologia.dentro.${chave}.texto`)}</p>
                </li>
              ))}
            </ul>
          </section>

          <ChamadaFinal acesso={acesso} linkSecundario={{ href: "/recursos/", chave: "cta.recursos" }} />
        </>
      )}
    </Pagina>
  );
}
