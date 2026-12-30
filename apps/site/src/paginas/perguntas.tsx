import { ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ChamadaFinal } from "../componentes/chamada-final";
import { Abertura, Pagina } from "../componentes/pagina";

const GRUPOS = [
  {
    chave: "sistema",
    itens: ["instalacao", "gpu", "escolher_gpu", "celular", "multicamera"],
  },
  {
    chave: "kendo",
    itens: ["sensei", "ippon", "inconclusivo", "confianca"],
  },
  {
    chave: "privacidade",
    itens: ["videos", "menores", "treino_ia", "isolamento"],
  },
] as const;

/**
 * Página Perguntas Frequentes (/perguntas/): usa acordeões nativos (`<details class="acordeao">`) não-exclusivos e
 * sem headings dentro de `<summary>`, mantendo busca nativa na página (Ctrl+F) e acessibilidade por teclado.
 */
export function Perguntas({ carregarEntrada }: { carregarEntrada?: () => Promise<string | null> }) {
  const { t } = useTranslation();

  return (
    <Pagina atual="perguntas" titulo="perguntas.titulo_aba" carregarEntrada={carregarEntrada}>
      {(acesso) => (
        <>
          <Abertura prefixo="perguntas" />

          <div className="flex flex-col gap-12">
            {GRUPOS.map(({ chave, itens }) => (
              <section key={chave} aria-labelledby={`faq-${chave}`} className="flex flex-col gap-4">
                <h2 id={`faq-${chave}`} className="text-[1.5rem] font-semibold">
                  {t(`perguntas.grupos.${chave}.titulo`)}
                </h2>
                <div className="flex flex-col gap-3">
                  {itens.map((item) => (
                    <details
                      key={item}
                      className="acordeao group rounded-lg border border-borda bg-superficie shadow-xs"
                    >
                      <summary className="flex cursor-pointer items-center gap-3 px-5 py-4 text-base font-semibold text-texto select-none hover:bg-fundo/60 focus-visible:outline-2 focus-visible:outline-secundaria">
                        <ChevronRight
                          aria-hidden="true"
                          className="size-4 shrink-0 text-secundaria transition-transform duration-200 group-open:rotate-90"
                        />
                        <span>{t(`perguntas.grupos.${chave}.${item}.pergunta`)}</span>
                      </summary>
                      <div className="border-t border-borda px-5 py-4 pl-12 text-texto-suave">
                        <p>{t(`perguntas.grupos.${chave}.${item}.resposta`)}</p>
                      </div>
                    </details>
                  ))}
                </div>
              </section>
            ))}
          </div>

          <ChamadaFinal acesso={acesso} linkSecundario={{ href: "/recursos/", chave: "cta.recursos" }} />
        </>
      )}
    </Pagina>
  );
}
