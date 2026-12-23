import { Botao } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { campo, useEnvio } from "../../formulario";
import { AVISO_MFA_REINICIADO } from "../../navegacao";

/**
 * Reinício do próprio MFA (MFA-2, #164): senha e código do aplicativo ou de recuperação, conferidos no servidor. As
 * sessões terminam, e a tela vai para a entrada, onde a pessoa configura o MFA de novo.
 */
export function ReiniciarMfa() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const id = useId();
  const { erro, enviando, enviar } = useEnvio();

  const reiniciar = async (dados: FormData) => {
    const body = { senha: campo(dados, "senha"), codigo: campo(dados, "codigo").replace(/\s/g, "") };
    await exigir(cliente.POST("/api/v1/me/mfa/reiniciar", { body }));
    // Primeiro sai da tela: uma consulta que receber 401 já em /entrar não leva de volta com `?volta=`.
    await navegar("/entrar", { replace: true, state: { aviso: AVISO_MFA_REINICIADO } });
    consultas.clear();
  };

  return (
    <section aria-labelledby={`${id}-titulo`} className="flex flex-col gap-3">
      <h2 id={`${id}-titulo`} className="text-lg font-bold">
        {t("conta.mfa.titulo")}
      </h2>
      <p className="max-w-prose text-sm text-texto-suave">{t("conta.mfa.texto")}</p>
      <form className="flex max-w-md flex-col gap-3" onSubmit={enviar(reiniciar)}>
        <Campo rotulo={t("conta.mfa.senha")} name="senha" type="password" required autoComplete="current-password" />
        <Campo rotulo={t("conta.mfa.codigo")} name="codigo" required maxLength={64} autoComplete="one-time-code" />
        <Alerta>{erro}</Alerta>
        <div>
          <Botao type="submit" disabled={enviando}>
            {t("conta.mfa.enviar")}
          </Botao>
        </div>
      </form>
    </section>
  );
}
