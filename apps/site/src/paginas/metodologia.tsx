import { Estado } from "@senpai/ui";
import { HeartHandshake, MessageSquareQuote, ScanEye } from "lucide-react";
import { useTranslation } from "react-i18next";

import { CenaEditorial } from "../componentes/cena-editorial";
import { ChamadaFinal } from "../componentes/chamada-final";
import { Abertura, Pagina, SeloExemplo } from "../componentes/pagina";

/** Os critérios que o sistema avalia (os pilares das regras de kendo; ADR 0001). */
const SENPAI = ["impacto", "fumikomi", "postura", "zanshin", "hasuji", "seme"] as const;
/** O que continua com o sensei, o dojo e os shinpans. */
const DOJO = ["maai", "kiai", "reigi", "zanshin", "shinpan"] as const;
const LEITURA = ["tres", "inconclusivo", "conversa"] as const;
const VEREDITOS = [
  { chave: "valido", tipo: "sucesso" },
  { chave: "invalido", tipo: "erro" },
  { chave: "inconclusivo", tipo: "atencao" },
] as const;

function Lista({ grupo, itens }: { grupo: "senpai" | "dojo"; itens: readonly string[] }) {
  const { t } = useTranslation();
  return (
    <ul className="flex flex-col gap-3">
      {itens.map((item) => (
        <li key={item} className="flex flex-col border-l-2 border-secundaria pl-3">
          <span className="font-semibold">{t(`metodologia.${grupo}.${item}.nome`)}</span>
          <span className="text-sm text-texto-suave">{t(`metodologia.${grupo}.${item}.texto`)}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * Página Metodologia (handoff v2.1, item 4.2; #184): o apoio técnico do SenpAI ao lado do papel do sensei e do dojo.
 * A coluna do SenpAI lista os critérios que o sistema avalia de verdade.
 */
export function Metodologia({ carregarEntrada }: { carregarEntrada?: () => Promise<string | null> }) {
  const { t } = useTranslation();

  return (
    <Pagina atual="metodologia" titulo="metodologia.titulo_aba" carregarEntrada={carregarEntrada}>
      {(acesso) => (
        <>
          <div className="grid items-center gap-8 lg:grid-cols-[1.1fr_0.9fr]">
            <Abertura prefixo="metodologia" />
            <CenaEditorial imagem="keiko" rotulo="metodologia.imagem" />
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            <section
              aria-labelledby="senpai"
              className="flex flex-col gap-4 rounded-lg border border-borda bg-superficie p-6 shadow-xs md:p-8"
            >
              <h2 id="senpai" className="flex items-center gap-2 text-[1.75rem] font-semibold">
                <ScanEye aria-hidden="true" className="size-6 text-secundaria" />
                {t("metodologia.senpai.titulo")}
              </h2>
              <p className="text-texto-suave">{t("metodologia.senpai.texto")}</p>
              <Lista grupo="senpai" itens={SENPAI} />
            </section>
            {/* O cartão do dojo é sempre Índigo (handoff v2.1): a classe .dark troca os tokens só aqui. */}
            <section
              aria-labelledby="dojo"
              className="dark flex flex-col gap-4 rounded-lg border border-borda bg-superficie p-6 text-texto shadow-md md:p-8"
            >
              <h2 id="dojo" className="flex items-center gap-2 text-[1.75rem] font-semibold">
                <HeartHandshake aria-hidden="true" className="size-6 text-secundaria" />
                {t("metodologia.dojo.titulo")}
              </h2>
              <p className="text-texto-suave">{t("metodologia.dojo.texto")}</p>
              <Lista grupo="dojo" itens={DOJO} />
            </section>
          </div>

          <section aria-labelledby="vereditos" className="flex flex-col gap-6">
            <h2 id="vereditos" className="text-[1.75rem] font-semibold">
              {t("metodologia.vereditos.titulo")}
            </h2>
            <ul className="grid gap-4 md:grid-cols-3">
              {VEREDITOS.map(({ chave, tipo }) => (
                <li
                  key={chave}
                  className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-5 shadow-xs"
                >
                  <Estado tipo={tipo}>{t(`metodologia.vereditos.${chave}.nome`)}</Estado>
                  <p className="text-sm text-texto-suave">{t(`metodologia.vereditos.${chave}.texto`)}</p>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="leitura" className="flex flex-col gap-6">
            <h2 id="leitura" className="text-[1.75rem] font-semibold">
              {t("metodologia.leitura.titulo")}
            </h2>
            <ol className="grid gap-4 md:grid-cols-3">
              {LEITURA.map((item, indice) => (
                <li
                  key={item}
                  className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-5 shadow-xs"
                >
                  <span aria-hidden="true" className="font-titulo text-3xl font-bold text-secundaria tabular-nums">
                    {String(indice + 1).padStart(2, "0")}
                  </span>
                  <h3 className="text-lg font-semibold">{t(`metodologia.leitura.${item}.titulo`)}</h3>
                  <p className="text-sm text-texto-suave">{t(`metodologia.leitura.${item}.texto`)}</p>
                </li>
              ))}
            </ol>
          </section>

          <figure
            aria-labelledby="dica"
            className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-6 shadow-xs md:p-8"
          >
            <div className="flex flex-wrap items-center gap-3">
              <MessageSquareQuote aria-hidden="true" className="size-6 text-secundaria" />
              <p id="dica" className="font-titulo text-lg font-semibold">
                {t("metodologia.dica.titulo")}
              </p>
              <SeloExemplo />
            </div>
            <blockquote className="border-l-2 border-aka pl-4 text-lg">{t("metodologia.dica.texto")}</blockquote>
          </figure>

          <ChamadaFinal acesso={acesso} linkSecundario={{ href: "/dojo/", chave: "cta.dojo" }} />
        </>
      )}
    </Pagina>
  );
}
