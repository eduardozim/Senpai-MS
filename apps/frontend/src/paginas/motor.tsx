import { Botao } from "@senpai/ui";
import { useTranslation } from "react-i18next";

import { usePerfil } from "../api/consultas";
import { useSistema } from "../api/contexto";
import { SituacaoMotor } from "../motor/situacao";
import { useMotor } from "../motor/use-motor";

/** Só o administrador da plataforma abre a tela (ME5, #281); as análises preparam o motor sozinhas. */
export function Motor() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  if (perfil === undefined) {
    return null;
  }
  if (!perfil.administrador) {
    return (
      <div role="alert" className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("motor.sem_acesso.titulo")}</h1>
        <p className="text-texto-suave">{t("motor.sem_acesso.texto")}</p>
      </div>
    );
  }
  return <TelaMotor />;
}

/**
 * Motor de análise (F07-05a, #147; decisões DD2 e DD5): prepara o modelo de pose no navegador e mostra o modo
 * (WebGPU ou CPU), a GPU e o motivo do fallback. Sem o bloco `modelo` na configuração, avisa que a análise não está
 * disponível neste ambiente.
 */
function TelaMotor() {
  const { t } = useTranslation();
  const { config } = useSistema();
  const { estado, preparar, encerrar } = useMotor(config.modelo);
  const ocupado = estado.fase === "baixando" || estado.fase === "abrindo";

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      <h1 className="text-2xl font-bold">{t("motor.titulo")}</h1>
      <p className="text-texto-suave">{t("motor.texto")}</p>
      {config.modelo === undefined ? (
        <div role="alert" className="flex flex-col gap-1">
          <p className="font-medium">{t("motor.indisponivel.titulo")}</p>
          <p className="text-sm text-texto-suave">{t("motor.indisponivel.texto")}</p>
        </div>
      ) : (
        <>
          <p className="text-sm text-texto-suave">
            {t("motor.modelo", { nome: config.modelo.nome, sha: config.modelo.sha256.slice(0, 12) })}
          </p>
          <div className="flex gap-2">
            {estado.fase === "pronto" ? (
              <Botao type="button" variante="contorno" onClick={() => void encerrar()}>
                {t("motor.encerrar")}
              </Botao>
            ) : (
              <Botao type="button" disabled={ocupado} onClick={() => void preparar()}>
                {estado.fase === "falha" ? t("motor.tentar") : t("motor.preparar")}
              </Botao>
            )}
          </div>
          <SituacaoMotor estado={estado} />
        </>
      )}
    </div>
  );
}
