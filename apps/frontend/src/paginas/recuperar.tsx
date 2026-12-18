import { Botao } from "@senpai/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../api/cliente";
import { useSistema } from "../api/contexto";
import { Alerta, Campo } from "../componentes/campo";
import { CLASSE_LINK, TelaPublica } from "../componentes/tela-publica";
import { campo, useEnvio } from "../formulario";

/** Pedido do link de redefinição de senha (F07-03b). A resposta não diz se há conta com o e-mail. */
export function Recuperar() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { erro, enviando, enviar } = useEnvio();
  const [enviado, setEnviado] = useState(false);

  const pedir = async (dados: FormData) => {
    await exigir(cliente.POST("/api/v1/auth/recuperacao", { body: { email: campo(dados, "email").trim() } }));
    setEnviado(true);
  };

  const rodape = (
    <Link to="/entrar" className={CLASSE_LINK}>
      {t("recuperar.voltar")}
    </Link>
  );

  return (
    <TelaPublica rodape={rodape}>
      {enviado ? (
        <section role="status" className="flex flex-col gap-3">
          <h1 className="text-2xl font-bold">{t("recuperar.enviado.titulo")}</h1>
          <p className="text-texto-suave">{t("recuperar.enviado.texto")}</p>
        </section>
      ) : (
        <form className="flex flex-col gap-4" onSubmit={enviar(pedir)}>
          <h1 className="text-2xl font-bold">{t("recuperar.titulo")}</h1>
          <p className="text-texto-suave">{t("recuperar.texto")}</p>
          <Campo rotulo={t("entrar.email")} name="email" type="email" required autoComplete="email" autoFocus />
          <Alerta>{erro}</Alerta>
          <Botao type="submit" disabled={enviando}>
            {t("recuperar.enviar")}
          </Botao>
        </form>
      )}
    </TelaPublica>
  );
}
