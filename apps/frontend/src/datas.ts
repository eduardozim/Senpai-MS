import { useTranslation } from "react-i18next";

/** Formata datas ISO no idioma escolhido; `null` vira traço. */
export function useDatas() {
  const { i18n } = useTranslation();
  const idioma = i18n.resolvedLanguage ?? "pt-BR";
  const dia = new Intl.DateTimeFormat(idioma, { dateStyle: "long" });
  const instante = new Intl.DateTimeFormat(idioma, { dateStyle: "medium", timeStyle: "short" });
  return {
    dia: (iso: string | null | undefined) => (iso ? dia.format(new Date(iso)) : "—"),
    instante: (iso: string | null | undefined) => (iso ? instante.format(new Date(iso)) : "—"),
  };
}
