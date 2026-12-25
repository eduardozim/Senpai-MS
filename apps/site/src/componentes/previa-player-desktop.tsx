import { cn, Estado } from "@senpai/ui";
import { Play, Sparkles, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { CenaEditorial } from "./cena-editorial";
import { SeloExemplo } from "./pagina";

type Cenario = "men" | "kote";

const CENARIOS: Record<
  Cenario,
  {
    tempo: number;
    posicao: string;
    ms: number;
    baixaConfianca: boolean;
    estadoAvaliacao: "sucesso" | "atencao";
    estadoConfianca: "sucesso" | "atencao";
    lado: "AKA" | "SHIRO";
  }
> = {
  men: {
    tempo: 14.2,
    posicao: "34%",
    ms: -33,
    baixaConfianca: false,
    estadoAvaliacao: "sucesso",
    estadoConfianca: "sucesso",
    lado: "AKA",
  },
  kote: {
    tempo: 28.6,
    posicao: "71%",
    ms: 48,
    baixaConfianca: true,
    estadoAvaliacao: "atencao",
    estadoConfianca: "atencao",
    lado: "SHIRO",
  },
};

/**
 * Prévia interativa do player de computador com linha do tempo (Manual v2.0, nota da Figura 1). Sempre em tema escuro
 * (`.dark`), com selo "Exemplo ilustrativo" visível e critérios que o sistema realmente avalia.
 */
export function PreviaPlayerDesktop({ idTitulo = "player-desktop" }: { idTitulo?: string }) {
  const { t, i18n } = useTranslation();
  const [ativo, setAtivo] = useState<Cenario>("men");
  const cenario = CENARIOS[ativo];
  const decimal = new Intl.NumberFormat(i18n.language, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const inteiro = new Intl.NumberFormat(i18n.language, { signDisplay: "exceptZero" });
  // A frase já diz "antes" ou "depois": o valor vai sem sinal.
  const semSinal = new Intl.NumberFormat(i18n.language);

  return (
    <section
      aria-labelledby={idTitulo}
      className="dark flex flex-col gap-6 rounded-lg border border-borda bg-fundo p-6 text-texto shadow-xl md:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-borda pb-4">
        <div className="flex flex-col gap-1">
          <p className="text-xs font-semibold tracking-widest text-secundaria uppercase">
            {t("player_desktop.etiqueta")}
          </p>
          <h2 id={idTitulo} className="text-[1.75rem] leading-tight font-semibold">
            {t("player_desktop.titulo")}
          </h2>
        </div>
        <SeloExemplo />
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-[1.45fr_1fr]">
        <div className="flex flex-col gap-4">
          <div className="relative">
            <CenaEditorial
              imagem="shiai"
              rotulo={`player_desktop.cenarios.${ativo}.imagem`}
              overlay
              baixaConfianca={cenario.baixaConfianca}
            />
            <div className="absolute top-3 right-3 flex items-center gap-2 rounded-full bg-video/90 px-3 py-1 text-xs font-medium text-video-texto tabular-nums">
              <Play aria-hidden="true" className="size-3.5 text-secundaria" />
              <span>{t("player_desktop.tempo", { valor: decimal.format(cenario.tempo) })}</span>
            </div>
            {cenario.baixaConfianca && (
              <p className="absolute top-3 left-3 flex items-center gap-1.5 rounded-full bg-video/90 px-3 py-1 text-xs font-semibold text-atencao">
                <TriangleAlert aria-hidden="true" className="size-4" />
                {t("tecnologia.player.alerta")}
              </p>
            )}
          </div>

          {/* Linha do tempo clicável com marcadores de golpes */}
          <div className="flex flex-col gap-3 rounded-md border border-borda bg-superficie p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-texto-suave">
              <span className="font-semibold tracking-wide uppercase">{t("player_desktop.linha_tempo")}</span>
              <span className="tabular-nums">{t("player_desktop.duracao")}</span>
            </div>
            <div className="relative h-2.5 w-full rounded-full bg-elevada">
              <div
                className="h-full rounded-full bg-primaria transition-all duration-200"
                style={{ width: cenario.posicao }}
              />
              {(["men", "kote"] as const).map((chave) => (
                <span
                  key={chave}
                  aria-hidden="true"
                  className={cn(
                    "absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-fundo",
                    chave === ativo ? "bg-aka scale-110" : "bg-texto-suave",
                  )}
                  style={{ left: CENARIOS[chave].posicao }}
                />
              ))}
            </div>
            <div className="flex flex-wrap gap-2" role="group" aria-label={t("player_desktop.escolher_golpe")}>
              {(["men", "kote"] as const).map((chave) => {
                const selecionado = chave === ativo;
                return (
                  <button
                    key={chave}
                    type="button"
                    aria-pressed={selecionado}
                    onClick={() => {
                      setAtivo(chave);
                    }}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-secundaria",
                      selecionado
                        ? "border-primaria bg-primaria text-primaria-texto"
                        : "border-borda bg-elevada text-texto hover:border-secundaria",
                    )}
                  >
                    <span className="tabular-nums">
                      {t("player_desktop.tempo", { valor: decimal.format(CENARIOS[chave].tempo) })}
                    </span>
                    <span>{t(`player_desktop.cenarios.${chave}.botao`)}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Painel lateral: Medição, Avaliação, Confiança e Dica */}
        <dl className="flex flex-col gap-3">
          <div className="flex flex-col gap-1 rounded-md border border-borda bg-superficie p-4">
            <dt className="text-xs font-semibold tracking-wide text-texto-suave uppercase">
              {t("tecnologia.player.medicao.titulo")}
            </dt>
            <dd className="flex flex-col gap-1">
              <span className="text-sm font-medium">{t(`player_desktop.cenarios.${ativo}.medicao_nome`)}</span>
              <span className="font-titulo text-3xl font-bold text-primaria tabular-nums">
                {t("inicio.telemetria.ms", { valor: inteiro.format(cenario.ms) })}
              </span>
              <span className="text-sm text-texto-suave">
                {t(`player_desktop.cenarios.${ativo}.medicao_texto`, { ms: semSinal.format(Math.abs(cenario.ms)) })}
              </span>
            </dd>
          </div>

          <div className="flex flex-col gap-1 rounded-md border border-borda bg-superficie p-4">
            <dt className="text-xs font-semibold tracking-wide text-texto-suave uppercase">
              {t("tecnologia.player.avaliacao.titulo")}
            </dt>
            <dd className="flex flex-col gap-1">
              <Estado tipo={cenario.estadoAvaliacao}>{t(`player_desktop.cenarios.${ativo}.avaliacao_estado`)}</Estado>
              <span className="text-sm text-texto-suave">{t(`player_desktop.cenarios.${ativo}.avaliacao_texto`)}</span>
            </dd>
          </div>

          <div className="flex flex-col gap-1 rounded-md border border-borda bg-superficie p-4">
            <dt className="text-xs font-semibold tracking-wide text-texto-suave uppercase">
              {t("tecnologia.player.confianca.titulo")}
            </dt>
            <dd className="flex flex-col gap-1">
              <Estado tipo={cenario.estadoConfianca}>{t(`player_desktop.cenarios.${ativo}.confianca_estado`)}</Estado>
              <span className="text-sm text-texto-suave">{t(`player_desktop.cenarios.${ativo}.confianca_texto`)}</span>
            </dd>
          </div>

          <div className="flex flex-col gap-1 rounded-md border border-secundaria/50 bg-elevada p-4">
            <dt className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-secundaria uppercase">
              <Sparkles aria-hidden="true" className="size-4" />
              {t("tecnologia.player.dica.titulo")}
            </dt>
            <dd className="text-sm">{t(`player_desktop.cenarios.${ativo}.dica`)}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}
