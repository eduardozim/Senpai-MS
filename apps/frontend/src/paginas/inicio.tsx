import { useTranslation } from "react-i18next";

import { usePerfil } from "../api/consultas";

/** Início (decisão AA6): dados reais de `GET /api/v1/me`, o nome e os vínculos com dojos. */
export function Inicio() {
  const { t, i18n } = useTranslation();
  const { data: perfil } = usePerfil();
  if (perfil === undefined) {
    return null;
  }
  const data = new Intl.DateTimeFormat(i18n.resolvedLanguage ?? "pt-BR", { dateStyle: "long" });
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <h1 className="text-2xl font-bold">{t("inicio.ola", { nome: perfil.nome })}</h1>
      <section aria-labelledby="titulo-vinculos" className="flex flex-col gap-3">
        <h2 id="titulo-vinculos" className="text-lg font-bold">
          {t("inicio.vinculos.titulo")}
        </h2>
        {perfil.vinculos.length === 0 ? (
          <p className="text-texto-suave">{t("inicio.vinculos.vazio")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {perfil.vinculos.map((vinculo) => (
              <li key={vinculo.id} className="rounded-lg border border-borda bg-superficie p-4">
                <p className="font-bold">{vinculo.dojo_nome}</p>
                <p className="text-sm text-texto-suave">
                  {t("inicio.vinculos.item", {
                    papel: t(`papeis.${vinculo.papel}`),
                    data: data.format(new Date(vinculo.desde)),
                  })}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
