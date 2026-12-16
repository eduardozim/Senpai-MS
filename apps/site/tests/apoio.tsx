import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";

import { ProvedorTema } from "@senpai/ui";

import { iniciarI18nSite } from "../src/i18n";

/** Resposta falsa de fetch: só o que o carregador usa. */
export function resposta(corpo: unknown, ok = true): Response {
  return {
    ok,
    json: () => (corpo instanceof Error ? Promise.reject(corpo) : Promise.resolve(corpo)),
  } as Response;
}

export async function renderizar(pagina: ReactNode) {
  const i18n = await iniciarI18nSite("pt-BR");
  const resultado = render(
    <I18nextProvider i18n={i18n}>
      <ProvedorTema>{pagina}</ProvedorTema>
    </I18nextProvider>,
  );
  return { ...resultado, i18n };
}
