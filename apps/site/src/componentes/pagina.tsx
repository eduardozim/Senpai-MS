import { cn } from "@senpai/ui";
import { useEffect, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { BotaoEntrar, useAcessoSistema, type AcessoSistema } from "./botao-entrar";
import { Cabecalho, type PaginaSite } from "./cabecalho";
import { Rodape } from "./rodape";

/**
 * Moldura comum das páginas públicas: cabeçalho com navegação e Entrar, conteúdo de até 1200 px e rodapé. O título da
 * aba vem do dicionário e acompanha o idioma.
 */
export function Pagina({
  atual,
  titulo,
  carregarEntrada,
  children,
}: {
  atual?: PaginaSite | undefined;
  titulo: string;
  carregarEntrada?: (() => Promise<string | null>) | undefined;
  children: (acesso: AcessoSistema) => ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const acesso = useAcessoSistema(carregarEntrada);

  useEffect(() => {
    document.title = t(titulo);
  }, [t, titulo, i18n.language]);

  return (
    <div className="flex min-h-screen flex-col">
      <Cabecalho atual={atual}>
        <BotaoEntrar estado={acesso} />
      </Cabecalho>
      <main className="mx-auto flex w-full max-w-[1200px] flex-1 flex-col gap-20 px-4 py-12 leading-[1.6]">
        {children(acesso)}
      </main>
      <Rodape />
    </div>
  );
}

/** Abertura das páginas internas: marcador numerado em Vermelhão Hanko, título e texto. */
export function Abertura({ prefixo }: { prefixo: string }) {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="abertura" className="flex max-w-3xl flex-col gap-5">
      <p className="border-l-2 border-aka pl-3 text-xs font-semibold tracking-widest text-aka uppercase">
        {t(`${prefixo}.etiqueta`)}
      </p>
      <h1 id="abertura" className="text-[clamp(2.25rem,4vw,3.25rem)] leading-[1.1] font-bold tracking-tight">
        {t(`${prefixo}.titulo`)}
      </h1>
      <p className="text-lg text-texto-suave">{t(`${prefixo}.texto`)}</p>
    </section>
  );
}

/** Selo "Exemplo ilustrativo": todo número de demonstração do site o leva à vista (ADR 0015, decisão 9). */
export function SeloExemplo({ className }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      className={cn("rounded-full border border-borda px-2 text-[11px] whitespace-nowrap text-texto-suave", className)}
    >
      {t("exemplo")}
    </span>
  );
}
