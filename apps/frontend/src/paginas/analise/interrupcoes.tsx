import { TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { Interrupcao } from "../../analise/documento";
import { useNumeros } from "../../numeros";

/** Trechos em que a câmera ficou sem imagem, no tempo do vídeo (#252; RC2). Sem interrupção, nada aparece. */
export function AvisoInterrupcoes({
  interrupcoes,
  angulo,
}: {
  interrupcoes: Interrupcao[] | undefined;
  /** Número do ângulo, na análise fundida. */
  angulo?: string;
}) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  if (interrupcoes === undefined || interrupcoes.length === 0) {
    return null;
  }
  return (
    <div role="note" className="flex gap-2 rounded-md border border-borda border-l-4 border-l-atencao p-3 text-sm">
      <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <div className="flex flex-col gap-1">
        <ul>
          {interrupcoes.map((i) => {
            const tempos = { inicio: decimal(i.start_ms / 1000, 1), fim: decimal(i.end_ms / 1000, 1) };
            return (
              <li key={i.start_ms}>
                {angulo === undefined
                  ? t("resultado.interrupcao.trecho", tempos)
                  : t("resultado.interrupcao.trecho_angulo", { ...tempos, n: angulo })}
              </li>
            );
          })}
        </ul>
        <p>{t("resultado.interrupcao.explicacao")}</p>
      </div>
    </div>
  );
}
