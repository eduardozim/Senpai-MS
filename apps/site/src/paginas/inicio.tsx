import { Botao } from "@senpai/ui";
import {
  ArrowRight,
  Building2,
  Camera,
  ClipboardCheck,
  GraduationCap,
  ScanEye,
  ShieldCheck,
  Swords,
  Users,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { BotaoComecar } from "../componentes/botao-entrar";
import { CartaoTelemetria } from "../componentes/cartao-telemetria";
import { CenaEditorial } from "../componentes/cena-editorial";
import { ChamadaFinal } from "../componentes/chamada-final";
import { Pagina } from "../componentes/pagina";
import { PreviaPlayerDesktop } from "../componentes/previa-player-desktop";

const CONFIANCA_HERO = [
  { chave: "navegador", Icone: ScanEye },
  { chave: "cameras", Icone: Camera },
  { chave: "privacidade", Icone: ShieldCheck },
] as const;

const PUBLICOS = [
  { chave: "kendoca", Icone: Swords },
  { chave: "sensei", Icone: GraduationCap },
  { chave: "gestor", Icone: Building2 },
] as const;

const RECURSOS = [
  { chave: "navegador", Icone: ScanEye },
  { chave: "medicao", Icone: ClipboardCheck },
  { chave: "dojo", Icone: Users },
] as const;

const PASSOS = ["passo1", "passo2", "passo3", "passo4"] as const;
const PRIVACIDADE = ["menores", "treino", "escolhas"] as const;

/** A homepage institucional e comercial (Manual v2.0 + handoff v2.1). Não há link para a subpágina de ambientes. */
export function Inicio({ carregarEntrada }: { carregarEntrada?: () => Promise<string | null> }) {
  const { t } = useTranslation();

  return (
    <Pagina titulo="titulo" carregarEntrada={carregarEntrada}>
      {(acesso) => (
        <>
          <section aria-labelledby="hero" className="grid items-center gap-12 lg:grid-cols-[1.15fr_0.85fr]">
            <div className="flex flex-col gap-5">
              <p className="border-l-2 border-aka pl-3 text-xs font-semibold tracking-widest text-aka uppercase">
                {t("inicio.hero.etiqueta")}
              </p>
              <h1 id="hero" className="text-[clamp(2.25rem,4vw,3.35rem)] leading-[1.08] font-bold tracking-tight">
                {t("inicio.hero.titulo")}
              </h1>
              <p className="max-w-xl text-lg text-texto-suave">{t("inicio.hero.texto")}</p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <BotaoComecar estado={acesso} />
                <Botao asChild variante="contorno" tamanho="grande" className="rounded-full">
                  <a href="/recursos/">
                    {t("inicio.hero.conhecer")}
                    <ArrowRight aria-hidden="true" className="size-4" />
                  </a>
                </Botao>
              </div>
              <p className="font-titulo text-xl font-semibold text-secundaria">{t("inicio.hero.assinatura")}</p>
              <ul className="mt-2 flex flex-wrap gap-x-6 gap-y-2 border-t border-madeira/25 pt-4 text-sm text-texto-suave">
                {CONFIANCA_HERO.map(({ chave, Icone }) => (
                  <li key={chave} className="inline-flex items-center gap-2">
                    <Icone aria-hidden="true" className="size-4 text-secundaria" />
                    <span>{t(`inicio.hero.destaques.${chave}`)}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="relative mx-auto w-full max-w-md pb-24 sm:pb-20">
              <div className="mx-auto w-[84%] sm:w-[78%]">
                <CenaEditorial
                  imagem="hero"
                  rotulo="inicio.hero.ilustracao"
                  prioridade
                  overlay
                  className="rounded-2xl border-2 border-madeira/35 shadow-2xl"
                />
              </div>
              <CartaoTelemetria className="absolute right-0 bottom-0 shadow-xl" />
            </div>
          </section>

          <section aria-labelledby="publicos" className="flex flex-col gap-6">
            <div className="flex max-w-2xl flex-col gap-2">
              <p className="text-xs font-semibold tracking-widest text-secundaria uppercase">
                {t("inicio.publicos.etiqueta")}
              </p>
              <h2 id="publicos" className="text-[1.75rem] leading-tight font-semibold">
                {t("inicio.publicos.titulo")}
              </h2>
            </div>
            <ul className="grid gap-5 md:grid-cols-3">
              {PUBLICOS.map(({ chave, Icone }) => (
                <li
                  key={chave}
                  className="flex flex-col gap-3 rounded-lg border border-borda border-t-4 border-t-madeira/70 bg-superficie p-6 shadow-xs"
                >
                  <span className="inline-flex size-10 items-center justify-center rounded-md bg-fundo text-primaria">
                    <Icone aria-hidden="true" className="size-5" />
                  </span>
                  <h3 className="text-lg font-semibold">{t(`inicio.publicos.${chave}.titulo`)}</h3>
                  <p className="text-sm text-texto-suave">{t(`inicio.publicos.${chave}.texto`)}</p>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="faz" className="flex flex-col gap-6">
            <h2 id="faz" className="text-[1.75rem] font-semibold">
              {t("inicio.faz.titulo")}
            </h2>
            <ul className="grid gap-4 md:grid-cols-3">
              {RECURSOS.map(({ chave, Icone }) => (
                <li
                  key={chave}
                  className="flex flex-col gap-2.5 rounded-lg border border-borda bg-superficie p-6 shadow-xs"
                >
                  <Icone aria-hidden="true" className="size-6 text-primaria" />
                  <h3 className="text-lg font-semibold">{t(`inicio.faz.${chave}.titulo`)}</h3>
                  <p className="text-texto-suave">{t(`inicio.faz.${chave}.texto`)}</p>
                </li>
              ))}
            </ul>
          </section>

          <PreviaPlayerDesktop />

          <section aria-labelledby="como" className="flex flex-col gap-6">
            <h2 id="como" className="text-[1.75rem] font-semibold">
              {t("inicio.como.titulo")}
            </h2>
            <ol className="grid gap-4 md:grid-cols-4">
              {PASSOS.map((passo, indice) => (
                <li
                  key={passo}
                  className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-5 shadow-xs"
                >
                  <span aria-hidden="true" className="font-titulo text-3xl font-bold text-secundaria tabular-nums">
                    {String(indice + 1).padStart(2, "0")}
                  </span>
                  <h3 className="text-lg font-semibold">{t(`inicio.como.${passo}.titulo`)}</h3>
                  <p className="text-sm text-texto-suave">{t(`inicio.como.${passo}.texto`)}</p>
                </li>
              ))}
            </ol>
          </section>

          <section
            aria-labelledby="privacidade"
            className="flex flex-col gap-4 rounded-lg border border-borda border-l-4 border-l-aka bg-superficie p-6 md:p-8"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="privacidade" className="flex items-center gap-2 text-[1.75rem] font-semibold">
                <ShieldCheck aria-hidden="true" className="size-6 text-secundaria" />
                {t("inicio.privacidade.titulo")}
              </h2>
              <a
                href="/perguntas/"
                className="inline-flex items-center gap-1 text-sm font-medium text-secundaria underline underline-offset-4 hover:opacity-80 focus-visible:outline-2 focus-visible:outline-secundaria"
              >
                {t("inicio.privacidade.saiba_mais")}
                <ArrowRight aria-hidden="true" className="size-4" />
              </a>
            </div>
            <ul className="flex list-disc flex-col gap-2 pl-5 text-texto-suave">
              {PRIVACIDADE.map((item) => (
                <li key={item}>{t(`inicio.privacidade.${item}`)}</li>
              ))}
            </ul>
          </section>

          <ChamadaFinal acesso={acesso} linkSecundario={{ href: "/metodologia/", chave: "cta.metodologia" }} />
        </>
      )}
    </Pagina>
  );
}
