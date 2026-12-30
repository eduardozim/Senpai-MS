import { Botao, cn, Estado, OVERLAY } from "@senpai/ui";
import {
  ArrowRight,
  BookOpen,
  Camera,
  CheckCircle2,
  Cpu,
  Eye,
  PlayCircle,
  ShieldCheck,
  Sparkles,
  Swords,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";

import { usePerfil } from "../api/consultas";

const SECOES = [
  { id: "primeiros-passos", Icone: CheckCircle2 },
  { id: "gravacao", Icone: Camera },
  { id: "analise", Icone: PlayCircle },
  { id: "resultados", Icone: Eye },
] as const;

type SecaoId = (typeof SECOES)[number]["id"];

function lerSecao(valor: string | null): SecaoId {
  return SECOES.some((s) => s.id === valor) ? (valor as SecaoId) : "primeiros-passos";
}

const PASSOS_INICIAIS = ["p1", "p2", "p3", "p4"] as const;
const PASSOS_GPU = ["a1", "a2", "a3", "a4"] as const;
const DICAS_GRAVACAO = ["enquadramento", "luz", "angulo", "multicamera"] as const;
const MODOS_ANALISE = ["luta", "ao_vivo", "treino"] as const;
const VEREDITOS_GUIA = [
  { chave: "valido", tipo: "sucesso" },
  { chave: "invalido", tipo: "erro" },
  { chave: "inconclusivo", tipo: "atencao" },
] as const;

/**
 * Tutorial / Guia de uso integrado ao sistema (100% frontend, sem alterações de backend).
 * Aceita `?secao=primeiros-passos|gravacao|analise|resultados` para links contextuais das telas internas.
 */
export function Guia() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  const [busca, setBusca] = useSearchParams();
  const ativa = lerSecao(busca.get("secao"));

  const escolher = (id: SecaoId) => {
    const proxima = new URLSearchParams(busca);
    proxima.set("secao", id);
    setBusca(proxima, { replace: true });
  };

  return (
    <div className="flex max-w-5xl flex-col gap-8">
      <header className="flex flex-col gap-2 border-b border-borda pb-5">
        <p className="inline-flex items-center gap-1.5 text-xs font-semibold tracking-widest text-aka uppercase">
          <BookOpen aria-hidden="true" className="size-4" />
          <span>{t("guia.etiqueta")}</span>
        </p>
        <h1 className="text-3xl font-bold tracking-tight">{t("guia.titulo")}</h1>
        <p className="max-w-3xl text-texto-suave">{t("guia.texto")}</p>
      </header>

      <nav aria-label={t("guia.navegacao")} className="flex flex-wrap gap-2">
        {SECOES.map(({ id, Icone }) => {
          const selecionada = id === ativa;
          return (
            <button
              key={id}
              type="button"
              aria-pressed={selecionada}
              onClick={() => {
                escolher(id);
              }}
              className={cn(
                "inline-flex items-center gap-2 rounded-md border px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-secundaria",
                selecionada
                  ? "border-primaria bg-primaria text-primaria-texto shadow-xs"
                  : "border-borda bg-superficie text-texto hover:bg-fundo",
              )}
            >
              <Icone aria-hidden="true" className="size-4" />
              <span>{t(`guia.abas.${id}`)}</span>
            </button>
          );
        })}
      </nav>

      {ativa === "primeiros-passos" && (
        <section aria-labelledby="guia-primeiros" className="flex flex-col gap-6">
          <h2 id="guia-primeiros" className="text-xl font-bold">
            {t("guia.primeiros.titulo")}
          </h2>
          <ol className="grid gap-4 md:grid-cols-2">
            {PASSOS_INICIAIS.map((passo, indice) => (
              <li
                key={passo}
                className="flex flex-col gap-2 rounded-lg border border-borda border-t-4 border-t-madeira/70 bg-superficie p-5 shadow-xs"
              >
                <span aria-hidden="true" className="font-titulo text-2xl font-bold text-secundaria tabular-nums">
                  {String(indice + 1).padStart(2, "0")}
                </span>
                <h3 className="text-base font-bold">{t(`guia.primeiros.${passo}.titulo`)}</h3>
                <p className="text-sm text-texto-suave">{t(`guia.primeiros.${passo}.texto`)}</p>
              </li>
            ))}
          </ol>
          <section
            aria-labelledby="guia-gpu"
            className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-5"
          >
            <h3 id="guia-gpu" className="text-base font-bold">
              {t("guia.primeiros.gpu.titulo")}
            </h3>
            <p className="text-sm text-texto-suave">{t("guia.primeiros.gpu.texto")}</p>
            <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-sm">
              {PASSOS_GPU.map((passo) => (
                <li key={passo}>{t(`guia.primeiros.gpu.${passo}`)}</li>
              ))}
            </ol>
            <p className="text-sm text-texto-suave">{t("guia.primeiros.gpu.nota")}</p>
          </section>
          <div className="flex flex-wrap gap-3 rounded-lg border border-borda bg-superficie p-5">
            <Botao asChild tamanho="pequeno">
              <Link to="/conta/consentimentos">
                <ShieldCheck aria-hidden="true" className="size-4" />
                {t("guia.primeiros.ir_consentimentos")}
              </Link>
            </Botao>
            {perfil?.administrador === true && (
              <Botao asChild variante="contorno" tamanho="pequeno">
                <Link to="/motor">
                  <Cpu aria-hidden="true" className="size-4" />
                  {t("guia.primeiros.ir_motor")}
                </Link>
              </Botao>
            )}
            <Botao asChild variante="contorno" tamanho="pequeno">
              <Link to="/dojo">
                <Swords aria-hidden="true" className="size-4" />
                {t("guia.primeiros.ir_dojo")}
                <ArrowRight aria-hidden="true" className="size-4" />
              </Link>
            </Botao>
          </div>
        </section>
      )}

      {ativa === "gravacao" && (
        <section aria-labelledby="guia-gravacao" className="flex flex-col gap-6">
          <h2 id="guia-gravacao" className="text-xl font-bold">
            {t("guia.gravacao.titulo")}
          </h2>
          <figure className="overflow-hidden rounded-lg border border-borda bg-superficie shadow-xs">
            <img
              src="/imagens/shiai-duelo.jpg"
              alt={t("guia.gravacao.imagem")}
              width={1344}
              height={756}
              loading="lazy"
              decoding="async"
              className="aspect-[16/7] w-full object-cover"
            />
            <figcaption className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-sm text-texto-suave">
              <span>{t("guia.gravacao.legenda")}</span>
              <span className="rounded-full border border-borda px-2 py-0.5 text-xs">{t("guia.exemplo")}</span>
            </figcaption>
          </figure>
          <ul className="grid gap-4 md:grid-cols-2">
            {DICAS_GRAVACAO.map((dica) => (
              <li key={dica} className="flex flex-col gap-1.5 rounded-lg border border-borda bg-superficie p-5">
                <h3 className="text-base font-bold">{t(`guia.gravacao.${dica}.titulo`)}</h3>
                <p className="text-sm text-texto-suave">{t(`guia.gravacao.${dica}.texto`)}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      {ativa === "analise" && (
        <section aria-labelledby="guia-analise" className="flex flex-col gap-6">
          <h2 id="guia-analise" className="text-xl font-bold">
            {t("guia.analise.titulo")}
          </h2>
          <ul className="grid gap-4 md:grid-cols-3">
            {MODOS_ANALISE.map((modo) => (
              <li
                key={modo}
                className="flex flex-col gap-2 rounded-lg border border-borda border-t-4 border-t-madeira/70 bg-superficie p-5 shadow-xs"
              >
                <h3 className="text-base font-bold">{t(`guia.analise.${modo}.titulo`)}</h3>
                <p className="text-sm text-texto-suave">{t(`guia.analise.${modo}.texto`)}</p>
              </li>
            ))}
          </ul>
          <div className="flex flex-col gap-2 rounded-lg border border-borda border-l-4 border-l-info bg-superficie p-5">
            <Estado tipo="info">{t("guia.analise.privacidade_titulo")}</Estado>
            <p className="text-sm text-texto-suave">{t("guia.analise.privacidade_texto")}</p>
          </div>
        </section>
      )}

      {ativa === "resultados" && (
        <section aria-labelledby="guia-resultados" className="flex flex-col gap-6">
          <h2 id="guia-resultados" className="text-xl font-bold">
            {t("guia.resultados.titulo")}
          </h2>
          <ul className="grid gap-4 md:grid-cols-3">
            {VEREDITOS_GUIA.map(({ chave, tipo }) => (
              <li key={chave} className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-5">
                <Estado tipo={tipo}>{t(`guia.resultados.vereditos.${chave}.nome`)}</Estado>
                <p className="text-sm text-texto-suave">{t(`guia.resultados.vereditos.${chave}.texto`)}</p>
              </li>
            ))}
          </ul>

          <div className="dark flex flex-col gap-4 rounded-lg border border-borda bg-fundo p-6 text-texto">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg font-bold">{t("guia.resultados.overlay_titulo")}</h3>
              <span className="rounded-full border border-borda px-2 py-0.5 text-xs text-texto-suave">
                {t("guia.exemplo")}
              </span>
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div className="flex items-center gap-4 rounded-md border border-borda bg-superficie p-4">
                <svg viewBox="0 0 80 24" aria-hidden="true" className="h-6 w-20 shrink-0">
                  <line
                    x1="6"
                    y1="12"
                    x2="74"
                    y2="12"
                    stroke={OVERLAY.contorno}
                    strokeWidth="6"
                    strokeLinecap="round"
                  />
                  <line x1="6" y1="12" x2="74" y2="12" stroke={OVERLAY.linha} strokeWidth="3" strokeLinecap="round" />
                </svg>
                <div className="flex flex-col gap-0.5">
                  <span className="text-sm font-semibold">{t("guia.resultados.linha_continua_titulo")}</span>
                  <span className="text-xs text-texto-suave">{t("guia.resultados.linha_continua_texto")}</span>
                </div>
              </div>
              <div className="flex items-center gap-4 rounded-md border border-borda bg-superficie p-4">
                <svg viewBox="0 0 80 24" aria-hidden="true" className="h-6 w-20 shrink-0">
                  <line
                    x1="6"
                    y1="12"
                    x2="74"
                    y2="12"
                    stroke={OVERLAY.contorno}
                    strokeWidth="6"
                    strokeDasharray="6 4"
                  />
                  <line x1="6" y1="12" x2="74" y2="12" stroke={OVERLAY.linha} strokeWidth="3" strokeDasharray="6 4" />
                </svg>
                <div className="flex flex-col gap-0.5">
                  <span className="text-sm font-semibold">{t("guia.resultados.linha_tracejada_titulo")}</span>
                  <span className="text-xs text-texto-suave">{t("guia.resultados.linha_tracejada_texto")}</span>
                </div>
              </div>
            </div>
            <p className="flex items-start gap-2 text-sm text-texto-suave">
              <Sparkles aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-secundaria" />
              <span>{t("guia.resultados.sensei")}</span>
            </p>
          </div>
        </section>
      )}
    </div>
  );
}
