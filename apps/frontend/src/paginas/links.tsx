import { Botao } from "@senpai/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../api/cliente";
import { useSistema } from "../api/contexto";
import { AcaoDoLink } from "../componentes/acao-do-link";
import { Alerta, Campo } from "../componentes/campo";
import { CLASSE_LINK, TelaPublica } from "../componentes/tela-publica";
import { campo, useEnvio } from "../formulario";
import { useTokenDaUrl } from "../token";

/** `/confirmar-email?token=…`: confirma o e-mail do cadastro (F07-03b). */
export function ConfirmarEmail() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  return (
    <AcaoDoLink
      textos={{
        titulo: t("confirmar_email.titulo"),
        texto: t("confirmar_email.texto"),
        botao: t("confirmar_email.botao"),
        feito_titulo: t("confirmar_email.feito.titulo"),
        feito_texto: t("confirmar_email.feito.texto"),
      }}
      acao={(token) => exigir(cliente.POST("/api/v1/auth/email/confirmar", { body: { token } }))}
    />
  );
}

/** `/cancelar-exclusao?token=…`: cancela a exclusão agendada da conta (F07-03b). */
export function CancelarExclusao() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  return (
    <AcaoDoLink
      textos={{
        titulo: t("cancelar_exclusao.titulo"),
        texto: t("cancelar_exclusao.texto"),
        botao: t("cancelar_exclusao.botao"),
        feito_titulo: t("cancelar_exclusao.feito.titulo"),
        feito_texto: t("cancelar_exclusao.feito.texto"),
      }}
      acao={(token) => exigir(cliente.POST("/api/v1/auth/exclusao/cancelar", { body: { token } }))}
    />
  );
}

/** `/recuperar-senha?token=…`: define a nova senha e encerra todas as sessões (F07-03b). */
export function RecuperarSenha() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const token = useTokenDaUrl();
  const { erro, setErro, enviando, enviar } = useEnvio();
  const [feito, setFeito] = useState(false);

  const rodape = (
    <Link to="/entrar" className={CLASSE_LINK}>
      {t("entrar.titulo")}
    </Link>
  );

  const redefinir = async (dados: FormData) => {
    const nova = campo(dados, "nova_senha");
    if (nova !== campo(dados, "confirmacao")) {
      setErro(t("recuperar_senha.diferentes"));
      return;
    }
    await exigir(cliente.POST("/api/v1/auth/recuperacao/concluir", { body: { token: token ?? "", nova_senha: nova } }));
    setFeito(true);
  };

  return (
    <TelaPublica rodape={rodape}>
      {token === null ? (
        <>
          <h1 className="text-2xl font-bold">{t("recuperar_senha.titulo")}</h1>
          <Alerta>{t("erros.token-invalido")}</Alerta>
        </>
      ) : feito ? (
        <section role="status" className="flex flex-col gap-3">
          <h1 className="text-2xl font-bold">{t("recuperar_senha.feito.titulo")}</h1>
          <p className="text-texto-suave">{t("recuperar_senha.feito.texto")}</p>
        </section>
      ) : (
        <form className="flex flex-col gap-4" onSubmit={enviar(redefinir)}>
          <h1 className="text-2xl font-bold">{t("recuperar_senha.titulo")}</h1>
          <Campo
            rotulo={t("recuperar_senha.nova")}
            name="nova_senha"
            type="password"
            required
            minLength={12}
            maxLength={128}
            autoComplete="new-password"
            autoFocus
          />
          <Campo
            rotulo={t("recuperar_senha.confirmacao")}
            name="confirmacao"
            type="password"
            required
            autoComplete="new-password"
          />
          <p className="text-sm text-texto-suave">{t("cadastro.dica_senha")}</p>
          <Alerta>{erro}</Alerta>
          <Botao type="submit" disabled={enviando}>
            {t("recuperar_senha.enviar")}
          </Botao>
        </form>
      )}
    </TelaPublica>
  );
}
