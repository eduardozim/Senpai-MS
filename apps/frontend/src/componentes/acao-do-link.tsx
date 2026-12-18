import { Botao } from "@senpai/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useEnvio } from "../formulario";
import { useTokenDaUrl } from "../token";
import { Alerta } from "./campo";
import { CLASSE_LINK, TelaPublica } from "./tela-publica";

interface Textos {
  titulo: string;
  texto: string;
  botao: string;
  feito_titulo: string;
  feito_texto: string;
}

/**
 * Tela aberta por um link de e-mail que só confirma uma ação (F07-03b). A ação só acontece com o clique: assim o
 * mesmo token nunca vai duas vezes ao servidor.
 */
export function AcaoDoLink({ textos, acao }: { textos: Textos; acao: (token: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const token = useTokenDaUrl();
  const { erro, enviando, executar } = useEnvio();
  const [feito, setFeito] = useState(false);

  const rodape = (
    <Link to="/entrar" className={CLASSE_LINK}>
      {t("entrar.titulo")}
    </Link>
  );

  if (token === null) {
    return (
      <TelaPublica rodape={rodape}>
        <h1 className="text-2xl font-bold">{textos.titulo}</h1>
        <Alerta>{t("erros.token-invalido")}</Alerta>
      </TelaPublica>
    );
  }

  if (feito) {
    return (
      <TelaPublica rodape={rodape}>
        <section role="status" className="flex flex-col gap-3">
          <h1 className="text-2xl font-bold">{textos.feito_titulo}</h1>
          <p className="text-texto-suave">{textos.feito_texto}</p>
        </section>
      </TelaPublica>
    );
  }

  return (
    <TelaPublica rodape={rodape}>
      <h1 className="text-2xl font-bold">{textos.titulo}</h1>
      <p className="text-texto-suave">{textos.texto}</p>
      <Alerta>{erro}</Alerta>
      <Botao
        type="button"
        disabled={enviando}
        onClick={() =>
          void executar(async () => {
            await acao(token);
            setFeito(true);
          })
        }
      >
        {textos.botao}
      </Botao>
    </TelaPublica>
  );
}
