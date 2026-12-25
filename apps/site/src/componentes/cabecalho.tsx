import { cn, Marca, SeletorIdioma, SeletorTema } from "@senpai/ui";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

/** As páginas públicas do site (handoff v2.1 + páginas explicativas comerciais). A subpágina de ambientes fica fora. */
export const PAGINAS = ["recursos", "tecnologia", "metodologia", "dojo", "perguntas"] as const;
export type PaginaSite = (typeof PAGINAS)[number];

/**
 * Cabeçalho fixo de 72 px (handoff v2.1): marca completa à esquerda, navegação semântica com `aria-current` e
 * indicador em Vermelhão Hanko (não apenas cor) e, à direita, idioma, tema e a ação principal da página.
 */
export function Cabecalho({ atual, children }: { atual?: PaginaSite | undefined; children?: ReactNode }) {
  const { t } = useTranslation();
  return (
    <header className="sticky top-0 z-40 border-b border-borda bg-menu/95 backdrop-blur">
      <div className="mx-auto flex min-h-18 max-w-[1200px] flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-2">
        <Marca href="/" completo />
        <nav aria-label={t("nav.rotulo")} className="order-last w-full lg:order-none lg:w-auto">
          <ul className="flex flex-wrap items-center gap-1">
            {PAGINAS.map((pagina) => (
              <li key={pagina}>
                <a
                  href={`/${pagina}/`}
                  aria-current={pagina === atual ? "page" : undefined}
                  className={cn(
                    "block rounded-sm px-3 py-2 text-sm font-medium text-texto-suave transition-colors hover:bg-fundo hover:text-texto focus-visible:outline-2 focus-visible:outline-secundaria",
                    pagina === atual && "text-texto underline decoration-aka decoration-2 underline-offset-8",
                  )}
                >
                  {t(`nav.${pagina}`)}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="flex flex-wrap items-center gap-2">
          <SeletorIdioma />
          <SeletorTema />
          {children}
        </div>
      </div>
    </header>
  );
}
