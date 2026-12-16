import "./estilos.css";

import { aplicarTemaInicial, ProvedorTema } from "@senpai/ui";
import { StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { I18nextProvider } from "react-i18next";

import { iniciarI18nSite } from "./i18n";

/** Liga uma página ao navegador: tema antes de tudo, depois o i18n e o React. */
export async function montar(pagina: ReactNode, janela: Window = window): Promise<void> {
  aplicarTemaInicial(janela);
  const i18n = await iniciarI18nSite();
  const raiz = janela.document.getElementById("raiz");
  if (raiz === null) {
    throw new Error("Falta o elemento #raiz na página");
  }
  createRoot(raiz).render(
    <StrictMode>
      <I18nextProvider i18n={i18n}>
        <ProvedorTema janela={janela}>{pagina}</ProvedorTema>
      </I18nextProvider>
    </StrictMode>,
  );
}
