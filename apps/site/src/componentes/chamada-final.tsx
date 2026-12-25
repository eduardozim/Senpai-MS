import { Botao } from "@senpai/ui";
import { ArrowRight } from "lucide-react";
import { useTranslation } from "react-i18next";

import { BotaoComecar, type AcessoSistema } from "./botao-entrar";

/** Bloco final de conversão comercial sobre Índigo Aizome (`.dark`), com assinatura institucional e link secundário. */
export function ChamadaFinal({
  acesso,
  linkSecundario = { href: "/perguntas/", chave: "cta.perguntas" },
}: {
  acesso: AcessoSistema;
  linkSecundario?: { href: string; chave: string };
}) {
  const { t } = useTranslation();
  return (
    <section
      aria-labelledby="cta-final"
      className="dark relative overflow-hidden rounded-lg border border-borda bg-superficie p-8 text-texto shadow-lg md:p-12"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-0 left-0 h-1.5 w-full bg-gradient-to-r from-aka via-secundaria to-madeira"
      />
      <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
        <div className="flex max-w-2xl flex-col gap-3">
          <p className="font-titulo text-sm font-semibold tracking-wide text-secundaria">
            {t("inicio.hero.assinatura")}
          </p>
          <h2 id="cta-final" className="text-[clamp(1.5rem,3vw,2.25rem)] leading-tight font-bold">
            {t("cta.titulo")}
          </h2>
          <p className="text-texto-suave">{t("cta.texto")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <BotaoComecar estado={acesso} />
          <Botao asChild variante="contorno" tamanho="grande" className="rounded-full">
            <a href={linkSecundario.href}>
              {t(linkSecundario.chave)}
              <ArrowRight aria-hidden="true" className="size-4" />
            </a>
          </Botao>
        </div>
      </div>
    </section>
  );
}
