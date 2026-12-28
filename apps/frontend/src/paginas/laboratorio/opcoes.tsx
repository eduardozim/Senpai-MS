import { useId } from "react";
import { useTranslation } from "react-i18next";

import type { LabVideo, Licenca } from "../../laboratorio";

const FINALIDADES: readonly LabVideo["finalidade"][] = ["treino", "referencia"];
export const SELECT = "h-10 rounded-md border border-borda bg-superficie px-3 text-texto";

/** A licença, com a mais nova já escolhida, e a finalidade: iguais no registro de um vídeo e no da pasta. */
export function LicencaEFinalidade({ licencas }: { licencas: readonly Licenca[] }) {
  const { t } = useTranslation();
  const id = useId();
  const ativas = licencas.filter((l) => l.retirada_em === null);
  const padrao = ativas.at(-1)?.id ?? "";
  return (
    <>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-licenca`} className="text-sm font-medium">
          {t("laboratorio.video.licenca")}
        </label>
        <select key={padrao} id={`${id}-licenca`} name="licenca" defaultValue={padrao} className={SELECT}>
          <option value="">{t("laboratorio.video.sem_licenca")}</option>
          {ativas.map((licenca) => (
            <option key={licenca.id} value={licenca.id}>
              {licenca.referencia}
            </option>
          ))}
        </select>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-finalidade`} className="text-sm font-medium">
          {t("laboratorio.video.finalidade")}
        </label>
        <select id={`${id}-finalidade`} name="finalidade" defaultValue="treino" className={SELECT}>
          {FINALIDADES.map((opcao) => (
            <option key={opcao} value={opcao}>
              {t(`laboratorio.finalidades.${opcao}`)}
            </option>
          ))}
        </select>
      </div>
    </>
  );
}
