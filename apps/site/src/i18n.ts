import { iniciarI18n, type Idioma } from "@senpai/ui";

import en from "./locales/en/site.json";
import ja from "./locales/ja/site.json";
import pt from "./locales/pt-BR/site.json";

export const NAMESPACE = "site";

/** i18n do site: os dicionários comuns do design system mais os do site. */
export function iniciarI18nSite(idioma?: Idioma) {
  return iniciarI18n({
    namespace: NAMESPACE,
    recursos: { "pt-BR": { site: pt }, en: { site: en }, ja: { site: ja } },
    ...(idioma === undefined ? {} : { idioma }),
  });
}
