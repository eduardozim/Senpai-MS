import { Marca, SeletorIdioma, SeletorTema } from "@senpai/ui";
import { ArrowLeft, CheckCircle2 } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useSistema } from "../api/contexto";

const GARANTIAS = ["navegador", "explicita", "privacidade"] as const;

/**
 * Moldura das telas sem sessão (Entrar, Cadastro, Recuperar): em telas grandes exibe o painel editorial da marca
 * SenpAI à esquerda (em Índigo Aizome) e o formulário em cartão limpo à direita; em telas menores, coluna única.
 */
export function TelaPublica({ children, rodape }: { children: ReactNode; rodape?: ReactNode }) {
  const { t } = useTranslation();
  const { config } = useSistema();
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-borda bg-menu/95 px-4 py-3 backdrop-blur">
        <Marca />
        <div className="flex items-center gap-2">
          <SeletorIdioma />
          <SeletorTema />
        </div>
      </header>
      <div className="mx-auto grid w-full max-w-5xl flex-1 items-center gap-8 px-4 py-8 lg:grid-cols-[1.05fr_0.95fr] lg:py-12">
        <aside
          aria-label={t("acesso_painel.rotulo")}
          className="dark relative hidden flex-col justify-between gap-6 overflow-hidden rounded-lg border border-borda bg-superficie p-8 text-texto shadow-xl lg:flex"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-0 left-0 h-1.5 w-full bg-gradient-to-r from-aka via-secundaria to-madeira"
          />
          <div className="flex flex-col gap-3">
            <p className="font-titulo text-sm font-semibold tracking-wide text-secundaria">
              {t("acesso_painel.assinatura")}
            </p>
            <p className="font-titulo text-2xl leading-tight font-bold">{t("acesso_painel.titulo")}</p>
            <p className="text-sm text-texto-suave">{t("acesso_painel.texto")}</p>
          </div>
          <div className="overflow-hidden rounded-md border border-borda bg-video">
            <img
              src="/imagens/dojo-hero.jpg"
              alt={t("acesso_painel.imagem")}
              width={864}
              height={1152}
              loading="lazy"
              decoding="async"
              className="aspect-[16/10] w-full object-cover object-[50%_28%]"
            />
          </div>
          <ul className="flex flex-col gap-2.5 text-sm">
            {GARANTIAS.map((item) => (
              <li key={item} className="flex items-start gap-2 text-texto-suave">
                <CheckCircle2 aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-sucesso" />
                <span>{t(`acesso_painel.garantias.${item}`)}</span>
              </li>
            ))}
          </ul>
        </aside>

        <main className="mx-auto flex w-full max-w-md flex-col gap-6">
          <div className="rounded-lg border border-borda bg-superficie p-6 shadow-md sm:p-8">{children}</div>
          <div className="flex flex-wrap gap-4 px-1 text-sm">
            {rodape}
            <a
              href={config.site}
              className="inline-flex items-center gap-1 text-secundaria underline underline-offset-4"
            >
              <ArrowLeft aria-hidden="true" className="size-4" />
              {t("entrar.voltar_site")}
            </a>
          </div>
        </main>
      </div>
    </div>
  );
}

/** Link interno no estilo dos links do rodapé. */
export const CLASSE_LINK = "text-secundaria underline underline-offset-4";
