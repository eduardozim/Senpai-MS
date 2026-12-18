import { iniciarI18n, type Idioma } from "@senpai/ui";

import en from "./locales/en/sistema.json";
import ja from "./locales/ja/sistema.json";
import pt from "./locales/pt-BR/sistema.json";

export const NAMESPACE = "sistema";

/** i18n do sistema: os dicionários comuns do design system mais os do sistema. */
export function iniciarI18nSistema(idioma?: Idioma) {
  return iniciarI18n({
    namespace: NAMESPACE,
    recursos: { "pt-BR": { sistema: pt }, en: { sistema: en }, ja: { sistema: ja } },
    ...(idioma === undefined ? {} : { idioma }),
  });
}
