import { Botao } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { exigir } from "../api/cliente";
import { CHAVE_PERFIL } from "../api/consultas";
import { useSistema } from "../api/contexto";
import { Alerta } from "../componentes/campo";
import { useEnvio } from "../formulario";
import { apagarToken, lerToken } from "../link-guardado";

/**
 * Aceite do convite (decisão BB9), já com sessão. O token veio de `/convite` e está só no `sessionStorage` da aba;
 * é apagado depois do uso ou do erro. Aceito como kendoca, vai para os consentimentos (BB5); nos outros papéis, para
 * o dojo.
 */
export function AceitarConvite() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const [token] = useState(() => lerToken("convite"));
  const { erro, enviando, executar } = useEnvio();

  return (
    <div className="flex max-w-xl flex-col gap-3">
      <h1 className="text-2xl font-bold">{t("convite.titulo")}</h1>
      {token === null ? (
        <Alerta>{t("convite.sem_token")}</Alerta>
      ) : (
        <>
          <p className="text-texto-suave">{t("convite.texto")}</p>
          <Alerta>{erro}</Alerta>
          <div>
            <Botao
              type="button"
              disabled={enviando || erro !== null}
              onClick={() =>
                void executar(async () => {
                  try {
                    const vinculo = await exigir(cliente.POST("/api/v1/convites/aceitar", { body: { token } }));
                    await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
                    void navegar(vinculo.papel === "kendoca" ? "/conta/consentimentos" : `/dojo/${vinculo.dojo_id}`, {
                      replace: true,
                    });
                  } finally {
                    apagarToken("convite");
                  }
                })
              }
            >
              {t("convite.botao")}
            </Botao>
          </div>
        </>
      )}
    </div>
  );
}
