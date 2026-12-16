import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Cabecalho } from "../componentes/cabecalho";
import { Rodape } from "../componentes/rodape";
import { carregarAmbientes, type Ambiente } from "../config";

/** Subpágina só por link direto (decisão Y3): lista os ambientes que não são de produção. */
export function Ambientes({ carregar = carregarAmbientes }: { carregar?: () => Promise<Ambiente[]> }) {
  const { t, i18n } = useTranslation();
  const [ambientes, setAmbientes] = useState<Ambiente[] | null>(null);

  useEffect(() => {
    document.title = t("ambientes.titulo");
  }, [t, i18n.language]);

  useEffect(() => {
    let ativo = true;
    void carregar().then((lista) => {
      if (ativo) {
        setAmbientes(lista);
      }
    });
    return () => {
      ativo = false;
    };
  }, [carregar]);

  return (
    <div className="flex min-h-screen flex-col">
      <Cabecalho />
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-12">
        <h1 className="text-3xl font-bold">{t("ambientes.titulo")}</h1>
        <p className="text-texto-suave">{t("ambientes.texto")}</p>
        {ambientes === null && (
          <p role="status" aria-busy="true">
            {t("ambientes.carregando")}
          </p>
        )}
        {ambientes?.length === 0 && <p role="status">{t("ambientes.vazio")}</p>}
        {ambientes !== null && ambientes.length > 0 && (
          <ul className="flex flex-col gap-3">
            {ambientes.map((ambiente) => (
              <li key={ambiente.id}>
                <a
                  href={ambiente.url}
                  className="flex flex-wrap items-baseline justify-between gap-2 rounded-lg border border-borda bg-superficie p-4 hover:border-secundaria focus-visible:outline-2 focus-visible:outline-secundaria"
                >
                  <span className="font-bold">{t(`ambientes.nomes.${ambiente.id}`)}</span>
                  <span className="text-sm text-texto-suave">{ambiente.url}</span>
                </a>
              </li>
            ))}
          </ul>
        )}
        <a href="/" className="text-secundaria underline underline-offset-4">
          {t("ambientes.voltar")}
        </a>
      </main>
      <Rodape />
    </div>
  );
}
