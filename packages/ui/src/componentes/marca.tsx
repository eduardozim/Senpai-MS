import { useTranslation } from "react-i18next";

import { cn, MARCA } from "../utils";

/** Símbolo original (um círculo de enso com um ponto de articulação) e o nome do produto. */
export function Marca({ className, href }: { className?: string; href?: string }) {
  const { t } = useTranslation("comum");
  const conteudo = (
    <>
      <svg viewBox="0 0 32 32" aria-hidden="true" className="size-8 shrink-0">
        <circle cx="16" cy="16" r="12" fill="none" stroke="var(--destaque)" strokeWidth="3" strokeDasharray="66 10" />
        <circle cx="16" cy="16" r="3.5" fill="var(--secundaria)" />
      </svg>
      <span className="text-lg font-bold tracking-tight">{MARCA}</span>
    </>
  );
  const classes = cn("inline-flex items-center gap-2 text-texto", className);
  if (href === undefined) {
    return <span className={classes}>{conteudo}</span>;
  }
  return (
    <a href={href} aria-label={t("marca.rotulo")} className={classes}>
      {conteudo}
    </a>
  );
}
