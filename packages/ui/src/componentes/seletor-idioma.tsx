import { useId } from "react";
import { useTranslation } from "react-i18next";

import { IDIOMAS, normalizarIdioma } from "../i18n";
import { cn } from "../utils";

/** `<select>` nativo; os nomes dos idiomas ficam na própria língua e não se traduzem. */
export function SeletorIdioma({ className }: { className?: string }) {
  const { t, i18n } = useTranslation("comum");
  const id = useId();
  return (
    <div className={cn("inline-flex items-center gap-2", className)}>
      <label htmlFor={id} className="sr-only">
        {t("idioma.rotulo")}
      </label>
      <select
        id={id}
        value={normalizarIdioma(i18n.resolvedLanguage ?? i18n.language)}
        onChange={(evento) => {
          void i18n.changeLanguage(evento.target.value);
        }}
        className={cn(
          "h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-texto",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-secundaria",
        )}
      >
        {IDIOMAS.map((idioma) => (
          <option key={idioma.codigo} value={idioma.codigo} lang={idioma.codigo}>
            {idioma.nome}
          </option>
        ))}
      </select>
    </div>
  );
}
