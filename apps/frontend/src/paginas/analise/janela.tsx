import { useTranslation } from "react-i18next";

import { useJanelaEscondida } from "../../analise/janela";

/**
 * Enquanto um vídeo é processado (#270; VE2): pede para deixar a janela visível e, na volta, diz por quanto tempo o
 * processamento ficou parado. Fica montado só durante o processamento: cada vídeo começa do zero.
 */
export function AvisoJanelaNoVideo() {
  const { t } = useTranslation();
  const segundos = useJanelaEscondida(true);
  return (
    <>
      <p role="note" className="text-sm">
        {t("analise.janela.deixe_visivel")}
      </p>
      {segundos > 0 && (
        <p role="status" className="text-sm font-medium">
          {t("analise.janela.ficou_parado", { segundos })}
        </p>
      )}
    </>
  );
}
