import { Botao } from "@senpai/ui";
import { ArrowRight, BookOpen, Building2, ChartColumn, History, Swords, X } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useNomePerfil } from "../atribuicao";
import { usePerfil } from "../api/consultas";

export const CHAVE_BOAS_VINDAS = "senpai.inicio.guia_oculto";

function lerOculto(): boolean {
  try {
    return window.localStorage.getItem(CHAVE_BOAS_VINDAS) === "1";
  } catch {
    return false;
  }
}

function gravarOculto(): void {
  try {
    window.localStorage.setItem(CHAVE_BOAS_VINDAS, "1");
  } catch {
    // Sem armazenamento, vale só nesta sessão.
  }
}

/** Início (decisão AA6): dados reais de `GET /api/v1/me`, atalhos para cada dojo vinculado e acesso ao guia de uso. */
export function Inicio() {
  const { t, i18n } = useTranslation();
  const nomePerfil = useNomePerfil();
  const { data: perfil } = usePerfil();
  const [guiaOculto, setGuiaOculto] = useState(lerOculto);
  if (perfil === undefined) {
    return null;
  }
  const data = new Intl.DateTimeFormat(i18n.resolvedLanguage ?? "pt-BR", { dateStyle: "long" });

  const dispensarGuia = () => {
    gravarOculto();
    setGuiaOculto(true);
  };

  return (
    <div className="flex max-w-5xl flex-col gap-8">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-borda pb-5">
        <div className="flex flex-col gap-1">
          <p className="text-xs font-semibold tracking-widest text-secundaria uppercase">{t("inicio.assinatura")}</p>
          <h1 className="text-3xl font-bold tracking-tight">{t("inicio.ola", { nome: perfil.nome })}</h1>
          <p className="text-sm text-texto-suave">{t("inicio.subtitulo")}</p>
        </div>
        <Botao asChild variante="contorno" tamanho="pequeno">
          <Link to="/guia">
            <BookOpen aria-hidden="true" className="size-4" />
            {t("inicio.abrir_guia")}
          </Link>
        </Botao>
      </header>

      {!guiaOculto && (
        <section
          aria-labelledby="titulo-primeiros-passos"
          className="dark relative overflow-hidden rounded-lg border border-borda bg-superficie p-6 text-texto shadow-md"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-0 left-0 h-1 w-full bg-gradient-to-r from-aka via-secundaria to-madeira"
          />
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex max-w-2xl flex-col gap-2">
              <p className="text-xs font-semibold tracking-widest text-secundaria uppercase">
                {t("inicio.guia.etiqueta")}
              </p>
              <h2 id="titulo-primeiros-passos" className="text-xl font-bold">
                {t("inicio.guia.titulo")}
              </h2>
              <p className="text-sm text-texto-suave">{t("inicio.guia.texto")}</p>
              <div className="flex flex-wrap gap-2 pt-2">
                <Botao asChild tamanho="pequeno">
                  <Link to="/guia">
                    {t("inicio.guia.acao")}
                    <ArrowRight aria-hidden="true" className="size-4" />
                  </Link>
                </Botao>
              </div>
            </div>
            <Botao
              type="button"
              variante="fantasma"
              tamanho="icone"
              aria-label={t("inicio.guia.fechar")}
              onClick={dispensarGuia}
            >
              <X aria-hidden="true" className="size-4" />
            </Botao>
          </div>
        </section>
      )}

      <section aria-labelledby="titulo-vinculos" className="flex flex-col gap-4">
        <h2 id="titulo-vinculos" className="text-xl font-bold">
          {t("inicio.vinculos.titulo")}
        </h2>
        {perfil.vinculos.length === 0 ? (
          <div className="flex flex-col gap-3 rounded-lg border border-dashed border-borda bg-superficie p-6">
            <p className="text-texto-suave">{t("inicio.vinculos.vazio")}</p>
            <p className="text-sm text-texto-suave">{t("inicio.vinculos.vazio_ajuda")}</p>
            <div>
              <Botao asChild variante="contorno" tamanho="pequeno">
                <Link to="/guia?secao=primeiros-passos">
                  <BookOpen aria-hidden="true" className="size-4" />
                  {t("inicio.vinculos.ver_passos")}
                </Link>
              </Botao>
            </div>
          </div>
        ) : (
          <ul className="grid gap-4 md:grid-cols-2">
            {perfil.vinculos.map((vinculo) => {
              const base = `/dojo/${vinculo.dojo_id}`;
              return (
                <li
                  key={vinculo.id}
                  className="flex flex-col justify-between gap-4 rounded-lg border border-borda border-t-4 border-t-madeira/70 bg-superficie p-5 shadow-xs"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex flex-col gap-1">
                      <div className="flex items-center gap-2">
                        <Building2 aria-hidden="true" className="size-4 text-primaria" />
                        <p className="font-titulo text-lg font-bold">{vinculo.dojo_nome}</p>
                      </div>
                      <p className="text-sm text-texto-suave">
                        {t("inicio.vinculos.item", {
                          papel: nomePerfil(vinculo.papel, vinculo.perfil),
                          data: data.format(new Date(vinculo.desde)),
                        })}
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2 border-t border-borda pt-3">
                    <Botao asChild tamanho="pequeno">
                      <Link to={base}>
                        {t("inicio.vinculos.abrir")}
                        <ArrowRight aria-hidden="true" className="size-4" />
                      </Link>
                    </Botao>
                    {vinculo.papel === "kendoca" && (
                      <Botao asChild variante="contorno" tamanho="pequeno">
                        <Link to={`${base}/lutas/nova`}>
                          <Swords aria-hidden="true" className="size-4" />
                          {t("dojo.abas.nova_luta")}
                        </Link>
                      </Botao>
                    )}
                    {(vinculo.papel === "kendoca" || vinculo.permissoes.includes("ver_analises")) && (
                      <>
                        <Botao asChild variante="contorno" tamanho="pequeno">
                          <Link to={`${base}/analises`}>
                            <History aria-hidden="true" className="size-4" />
                            {t("dojo.abas.analises")}
                          </Link>
                        </Botao>
                        <Botao asChild variante="contorno" tamanho="pequeno">
                          <Link to={`${base}/desempenho`}>
                            <ChartColumn aria-hidden="true" className="size-4" />
                            {t("dojo.abas.desempenho")}
                          </Link>
                        </Botao>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
