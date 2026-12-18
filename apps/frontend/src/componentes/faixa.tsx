import { useTranslation } from "react-i18next";

import { useSistema } from "../api/contexto";
import { ehProducao } from "../config";

/** Fora de produção, uma faixa fixa com o nome do ambiente em todas as telas (decisão Y6). */
export function Faixa() {
  const { t } = useTranslation();
  const { config } = useSistema();
  if (ehProducao(config)) {
    return null;
  }
  return (
    <div
      role="note"
      className="sticky top-0 z-50 bg-secundaria px-4 py-1 text-center text-sm font-medium text-secundaria-texto"
    >
      {t("faixa.texto", { ambiente: t(`ambientes.${config.ambiente}`) })}
    </div>
  );
}
