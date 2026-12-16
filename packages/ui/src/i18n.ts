/**
 * Internacionalização (F07-02, #136; decisão Z3).
 *
 * PT-BR é o idioma padrão e o de reserva. EN e JA já têm dicionários com as mesmas chaves, mas os textos ficam em
 * branco até depois dos testes finais do sistema (decisão do responsável, 2026-12-16): com `returnEmptyString: false`,
 * uma chave em branco mostra o texto em português. A escolha fica só no navegador (`localStorage`).
 */
import i18next, { type i18n, type Resource } from "i18next";
import LanguageDetector from "i18next-browser-languagedetector";
import { initReactI18next } from "react-i18next";

import comumEn from "./locales/en/comum.json";
import comumJa from "./locales/ja/comum.json";
import comumPt from "./locales/pt-BR/comum.json";

export const IDIOMAS = [
  { codigo: "pt-BR", nome: "Português" },
  { codigo: "en", nome: "English" },
  { codigo: "ja", nome: "日本語" },
] as const;
export type Idioma = (typeof IDIOMAS)[number]["codigo"];

export const IDIOMA_PADRAO: Idioma = "pt-BR";
export const CHAVE_IDIOMA = "senpai.idioma";

/** Os dicionários do design system: cada app junta os seus a estes. */
export const RECURSOS_COMUNS = {
  "pt-BR": { comum: comumPt },
  en: { comum: comumEn },
  ja: { comum: comumJa },
} as const satisfies Resource;

/** Leva o idioma do navegador ("pt-PT", "en-US", "ja-JP") a um dos idiomas do produto; o resto fica em PT-BR. */
export function normalizarIdioma(codigo: string): Idioma {
  const base = codigo.toLowerCase().split(/[-_]/)[0];
  if (base === "en") {
    return "en";
  }
  if (base === "ja") {
    return "ja";
  }
  return IDIOMA_PADRAO;
}

export interface OpcoesI18n {
  /** Dicionários do app, por idioma e namespace; precisam ter as mesmas chaves nos três idiomas. */
  recursos?: Partial<Record<Idioma, Record<string, object>>>;
  /** Namespace padrão do app. */
  namespace?: string;
  /** Para testes: idioma fixo, sem detector. */
  idioma?: Idioma;
  documento?: Document;
}

function juntar(recursos: OpcoesI18n["recursos"]): Resource {
  const saida: Resource = {};
  for (const { codigo } of IDIOMAS) {
    saida[codigo] = { ...RECURSOS_COMUNS[codigo], ...(recursos?.[codigo] ?? {}) };
  }
  return saida;
}

/** Cria e inicia uma instância própria do i18next (sem estado global entre apps e testes). */
export async function iniciarI18n(opcoes: OpcoesI18n = {}): Promise<i18n> {
  const instancia = i18next.createInstance();
  const documento = opcoes.documento ?? (typeof document === "undefined" ? undefined : document);
  instancia.on("languageChanged", (idioma) => {
    if (documento !== undefined) {
      documento.documentElement.lang = idioma;
    }
  });
  if (opcoes.idioma === undefined) {
    instancia.use(LanguageDetector);
  }
  instancia.use(initReactI18next);
  await instancia.init({
    resources: juntar(opcoes.recursos),
    ...(opcoes.idioma === undefined ? {} : { lng: opcoes.idioma }),
    fallbackLng: IDIOMA_PADRAO,
    supportedLngs: IDIOMAS.map((idioma) => idioma.codigo),
    defaultNS: opcoes.namespace ?? "comum",
    ns: ["comum", ...(opcoes.namespace === undefined ? [] : [opcoes.namespace])],
    returnEmptyString: false,
    returnNull: false,
    interpolation: { escapeValue: false },
    detection: {
      order: ["localStorage", "navigator"],
      lookupLocalStorage: CHAVE_IDIOMA,
      caches: ["localStorage"],
      convertDetectedLanguage: normalizarIdioma,
    },
  });
  return instancia;
}
