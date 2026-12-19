import { Botao } from "@senpai/ui";
import type { GpuInfo } from "@senpai/browser-engine";
import { useTranslation } from "react-i18next";

import { useSistema } from "../api/contexto";
import { useMotor, type EstadoMotor } from "../motor/use-motor";

function gpuTexto(gpu: GpuInfo | null): string | null {
  if (gpu === null) {
    return null;
  }
  const nome = [gpu.vendor, gpu.architecture, gpu.description].filter((parte) => parte !== "").join(" · ");
  return nome === "" ? null : nome;
}

function Situacao({ estado }: { estado: EstadoMotor }) {
  const { t } = useTranslation();
  switch (estado.fase) {
    case "parado":
      return null;
    case "baixando": {
      const { recebidos, total } = estado.progresso;
      const mb = (bytes: number) => (bytes / 1_048_576).toFixed(1);
      return (
        <p role="status">
          {total === null
            ? t("motor.baixando", { recebidos: mb(recebidos) })
            : t("motor.baixando_total", { recebidos: mb(recebidos), total: mb(total) })}
        </p>
      );
    }
    case "abrindo":
      return <p role="status">{t("motor.abrindo")}</p>;
    case "falha":
      return (
        <div role="alert" className="flex flex-col gap-1">
          <p className="font-medium">{t(`motor.falhas.${estado.falha}`)}</p>
          <p className="text-sm text-texto-suave">{t("motor.detalhe", { detalhe: estado.detalhe })}</p>
        </div>
      );
    case "pronto": {
      const gpu = gpuTexto(estado.gpu);
      return (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="font-medium">{t("motor.modo")}</dt>
          <dd role="status">{t(`motor.modos.${estado.modo}`)}</dd>
          {estado.modo === "webgpu" && (
            <>
              <dt className="font-medium">{t("motor.gpu")}</dt>
              <dd>{gpu ?? t("motor.gpu_desconhecida")}</dd>
            </>
          )}
          {estado.motivo !== null && (
            <>
              <dt className="font-medium">{t("motor.motivo")}</dt>
              <dd>{estado.motivo}</dd>
            </>
          )}
          {estado.avisos.map((aviso, i) => (
            <dd key={i} className="col-span-2 text-texto-suave">
              {t("motor.aviso", { aviso })}
            </dd>
          ))}
        </dl>
      );
    }
  }
}

/**
 * Motor de análise (F07-05a, #147; decisões DD2 e DD5): prepara o modelo de pose no navegador e mostra o modo
 * (WebGPU ou CPU), a GPU e o motivo do fallback. Sem o bloco `modelo` na configuração, avisa que a análise não está
 * disponível neste ambiente.
 */
export function Motor() {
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
          <Situacao estado={estado} />
        </>
      )}
    </div>
  );
}
