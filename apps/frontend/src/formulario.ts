import { useState, type SubmitEvent } from "react";
import { useTranslation } from "react-i18next";

import { mensagemErro } from "./erros";

/** Valor de texto de um campo do formulário ("" se não houver). */
export function campo(dados: FormData, nome: string): string {
  const valor = dados.get(nome);
  return typeof valor === "string" ? valor : "";
}

/** Envio de formulário com estado de erro e de envio; o erro vira texto pelo `codigo` da API. */
export function useEnvio() {
  const { t } = useTranslation();
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function executar(acao: () => Promise<void>) {
    setErro(null);
    setEnviando(true);
    try {
      await acao();
    } catch (falha) {
      setErro(mensagemErro(t, falha));
    } finally {
      setEnviando(false);
    }
  }

  function enviar(acao: (dados: FormData) => Promise<void>) {
    return (evento: SubmitEvent<HTMLFormElement>) => {
      evento.preventDefault();
      const dados = new FormData(evento.currentTarget);
      void executar(() => acao(dados));
    };
  }

  return { erro, setErro, enviando, enviar, executar };
}
