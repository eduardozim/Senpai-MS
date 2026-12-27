import type { GpuInfo } from "@senpai/browser-engine";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { DEMORA_MS } from "./motor";
import type { EstadoMotor } from "./use-motor";
import { useNumeros } from "../numeros";

/** Situação do motor (F07-05a e F07-05b, #147; decisão DD5): download, abertura, modo, GPU, motivo da CPU e falhas. */
function gpuTexto(gpu: GpuInfo | null): string | null {
  if (gpu === null) {
    return null;
  }
  const nome = [gpu.vendor, gpu.architecture, gpu.description].filter((parte) => parte !== "").join(" · ");
  return nome === "" ? null : nome;
}

/** A abertura, com um aviso quando passa do tempo normal (#268; MT1). */
function Abrindo() {
  const { t } = useTranslation();
  const [demora, setDemora] = useState(false);
  useEffect(() => {
    const relogio = setTimeout(() => {
      setDemora(true);
    }, DEMORA_MS);
    return () => {
      clearTimeout(relogio);
    };
  }, []);
  return (
    <p role="status">
      {t("motor.abrindo")}
      {demora && ` ${t("motor.demorando")}`}
    </p>
  );
}

export function SituacaoMotor({ estado }: { estado: EstadoMotor }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  switch (estado.fase) {
    case "parado":
      return null;
    case "baixando": {
      const { recebidos, total } = estado.progresso;
      const mb = (bytes: number) => decimal(bytes / 1_048_576, 1);
      return (
        <p role="status">
          {total === null
            ? t("motor.baixando", { recebidos: mb(recebidos) })
            : t("motor.baixando_total", { recebidos: mb(recebidos), total: mb(total) })}
        </p>
      );
    }
    case "abrindo":
      return <Abrindo />;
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
