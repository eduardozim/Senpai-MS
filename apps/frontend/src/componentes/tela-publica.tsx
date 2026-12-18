import { Marca, SeletorIdioma, SeletorTema } from "@senpai/ui";
import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useSistema } from "../api/contexto";

/** Moldura das telas sem sessão: marca, idioma e tema em cima; o link de volta ao site embaixo (decisão Y6). */
export function TelaPublica({ children, rodape }: { children: ReactNode; rodape?: ReactNode }) {
  const { t } = useTranslation();
  const { config } = useSistema();
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <Marca />
        <div className="flex items-center gap-2">
          <SeletorIdioma />
          <SeletorTema />
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-6 px-4 py-8">
        {children}
        <div className="flex flex-wrap gap-4 text-sm">
          {rodape}
          <a href={config.site} className="inline-flex items-center gap-1 text-secundaria underline underline-offset-4">
            <ArrowLeft aria-hidden="true" className="size-4" />
            {t("entrar.voltar_site")}
          </a>
        </div>
      </main>
    </div>
  );
}

/** Link interno no estilo dos links do rodapé. */
export const CLASSE_LINK = "text-secundaria underline underline-offset-4";
