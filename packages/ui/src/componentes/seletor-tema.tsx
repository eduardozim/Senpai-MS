import { Monitor, Moon, Sun } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useTema } from "../tema-react";
import type { Tema } from "../tema";
import { cn } from "../utils";

const OPCOES: readonly { tema: Tema; Icone: typeof Sun }[] = [
  { tema: "claro", Icone: Sun },
  { tema: "escuro", Icone: Moon },
  { tema: "sistema", Icone: Monitor },
];

/** Três botões com `aria-pressed`: claro, escuro e do sistema. */
export function SeletorTema({ className }: { className?: string }) {
  const { t } = useTranslation("comum");
  const { tema, escolher } = useTema();
  return (
    <div
      role="group"
      aria-label={t("tema.rotulo")}
      className={cn("inline-flex rounded-md border border-borda", className)}
    >
      {OPCOES.map(({ tema: opcao, Icone }) => (
        <button
          key={opcao}
          type="button"
          aria-pressed={tema === opcao}
          title={t(`tema.${opcao}`)}
          onClick={() => {
            escolher(opcao);
          }}
          className={cn(
            "inline-flex size-9 items-center justify-center text-texto-suave first:rounded-l-md last:rounded-r-md",
            "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-secundaria",
            "aria-pressed:bg-superficie aria-pressed:text-texto",
          )}
        >
          <Icone aria-hidden="true" className="size-4" />
          <span className="sr-only">{t(`tema.${opcao}`)}</span>
        </button>
      ))}
    </div>
  );
}
