import "./estilos.css";

import { aplicarTemaInicial, ProvedorTema } from "@senpai/ui";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { I18nextProvider } from "react-i18next";

import { criarCliente } from "./api/cliente";
import { criarSistema, Sistema } from "./app";
import { carregarConfig } from "./config";
import { iniciarI18nSistema } from "./i18n";
import { ErroConfig } from "./paginas/erro-config";

/** Liga o sistema ao navegador: tema, i18n e configuração antes do React. */
export async function montar(janela: Window = window, buscar: typeof fetch = fetch): Promise<void> {
  aplicarTemaInicial(janela);
  const [i18n, config] = await Promise.all([iniciarI18nSistema(), carregarConfig(buscar)]);
  const raiz = janela.document.getElementById("raiz");
  if (raiz === null) {
    throw new Error("Falta o elemento #raiz na página");
  }
  const conteudo =
    config === null ? (
      <I18nextProvider i18n={i18n}>
        <ProvedorTema janela={janela}>
          <ErroConfig />
        </ProvedorTema>
      </I18nextProvider>
    ) : (
      <Sistema config={config} cliente={criarCliente()} i18n={i18n} {...criarSistema()} />
    );
  createRoot(raiz).render(<StrictMode>{conteudo}</StrictMode>);
}
