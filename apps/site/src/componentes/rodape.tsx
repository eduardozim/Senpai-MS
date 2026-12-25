import { Marca, MARCA } from "@senpai/ui";
import { useTranslation } from "react-i18next";

import { PAGINAS } from "./cabecalho";

/** Rodapé institucional com navegação entre páginas públicas, assinatura da marca e nota de postura do kendo. */
export function Rodape() {
  const { t } = useTranslation();
  return (
    <footer className="border-t-2 border-madeira/30 bg-superficie/70">
      <div className="mx-auto grid max-w-[1200px] gap-8 px-4 py-10 md:grid-cols-[1.3fr_1fr_1.2fr]">
        <div className="flex flex-col gap-3">
          <Marca href="/" />
          <p className="font-titulo text-sm font-semibold text-secundaria">{t("inicio.hero.assinatura")}</p>
          <p className="max-w-sm text-sm text-texto-suave">{t("rodape.descricao")}</p>
        </div>

        <nav aria-label={t("rodape.navegacao")} className="flex flex-col gap-2">
          <p className="text-xs font-semibold tracking-wider text-texto-suave uppercase">{t("rodape.explorar")}</p>
          <ul className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm">
            <li>
              <a
                href="/"
                className="text-texto-suave underline-offset-4 hover:text-texto hover:underline focus-visible:outline-2 focus-visible:outline-secundaria"
              >
                {t("rodape.inicio")}
              </a>
            </li>
            {PAGINAS.map((pagina) => (
              <li key={pagina}>
                <a
                  href={`/${pagina}/`}
                  className="text-texto-suave underline-offset-4 hover:text-texto hover:underline focus-visible:outline-2 focus-visible:outline-secundaria"
                >
                  {t(`nav.${pagina}`)}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <div className="flex flex-col gap-2 text-sm text-texto-suave">
          <p className="text-xs font-semibold tracking-wider uppercase">{t("rodape.postura")}</p>
          <p>{t("rodape.aviso")}</p>
          <p className="pt-2 text-xs">{`© ${String(new Date().getFullYear())} ${MARCA}`}</p>
        </div>
      </div>
    </footer>
  );
}
