import { Botao } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Alerta } from "../../componentes/campo";
import { CLASSE_LINK } from "../../componentes/tela-publica";
import { useEnvio } from "../../formulario";
import { apagarToken, lerToken } from "../../link-guardado";
import { CHAVE_MENORES } from "./consultas";

/**
 * Confirmação do responsável (decisão BB9), já com sessão. O token veio do link de `/responsavel/confirmar` e está
 * só no `sessionStorage` da aba; é apagado depois do uso ou do erro. A ação só acontece com o clique.
 */
export function ConfirmarResponsavel() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const [token] = useState(() => lerToken("responsavel"));
  const [menor, setMenor] = useState<components["schemas"]["MenorSaida"] | null>(null);
  const { erro, enviando, executar } = useEnvio();

  if (menor !== null) {
    return (
      <section role="status" className="flex flex-col gap-3">
        <h2 className="text-lg font-bold">{t("conta.responsavel.feito_titulo")}</h2>
        <p className="text-texto-suave">{t("conta.responsavel.feito_texto", { nome: menor.nome })}</p>
        <Link to={`/conta/menores/${menor.id}`} className={CLASSE_LINK}>
          {t("conta.responsavel.ver")}
        </Link>
      </section>
    );
  }

  if (token === null) {
    return (
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-bold">{t("conta.responsavel.titulo")}</h2>
        <Alerta>{t("conta.responsavel.sem_token")}</Alerta>
      </section>
    );
  }

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-bold">{t("conta.responsavel.titulo")}</h2>
      <p className="text-texto-suave">{t("conta.responsavel.texto")}</p>
      <Alerta>{erro}</Alerta>
      <div>
        <Botao
          type="button"
          disabled={enviando || erro !== null}
          onClick={() =>
            void executar(async () => {
              try {
                const confirmado = await exigir(cliente.POST("/api/v1/responsaveis/confirmar", { body: { token } }));
                await consultas.invalidateQueries({ queryKey: CHAVE_MENORES });
                setMenor(confirmado);
              } finally {
                apagarToken("responsavel");
              }
            })
          }
        >
          {t("conta.responsavel.botao")}
        </Botao>
      </div>
    </section>
  );
}
