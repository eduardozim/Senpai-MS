import { cn } from "@senpai/ui";
import { useTranslation } from "react-i18next";

import type { QuadrosDoVideo } from "../../laboratorio";

/** O lutador 1 ou o 2, pela posição. */
export type Quem = 0 | 1;

const COR = ["border-atencao", "border-info"] as const;
const COR_DO_LADO = ["border-aka", "border-video-texto"] as const;

/** As caixas sobre o vídeo: botões na hora de marcar ou de responder; depois, só os dois lutadores. */
export function Caixas({
  pessoas,
  donos,
  nomes,
  comLado,
  candidato,
  aoEscolher,
}: {
  pessoas: QuadrosDoVideo["quadros"][number]["pessoas"];
  /** A pessoa de cada lutador. */
  donos: readonly unknown[];
  nomes: readonly [string, string];
  comLado: boolean;
  /** Quem pode ser o lutador encoberto. */
  candidato?: number | undefined;
  /** Sem ele, as caixas só mostram quem é quem. */
  aoEscolher: ((pessoa: number) => void) | undefined;
}) {
  const { t } = useTranslation();
  const estilo = ([x1, y1, x2, y2]: readonly number[]) => ({
    left: `${String(x1 * 100)}%`,
    top: `${String(y1 * 100)}%`,
    width: `${String((x2 - x1) * 100)}%`,
    height: `${String((y2 - y1) * 100)}%`,
  });
  return pessoas.map((caixa, i) => {
    const quem = donos.indexOf(i) as Quem | -1;
    const texto = quem >= 0 ? (comLado ? nomes[quem as Quem] : String(quem + 1)) : i === candidato ? "?" : null;
    const rotulo = texto !== null && (
      <span className="absolute top-0 left-0 bg-video px-1 text-xs font-bold text-video-texto">{texto}</span>
    );
    const borda =
      quem >= 0
        ? cn("border-4", (comLado ? COR_DO_LADO : COR)[quem as Quem])
        : i === candidato
          ? "border-4 border-dashed border-atencao"
          : "border-2 border-dashed border-video-texto";
    if (aoEscolher !== undefined) {
      return (
        <button
          key={i}
          type="button"
          disabled={quem >= 0}
          aria-label={
            quem >= 0
              ? t("laboratorio.lutadores.pessoa_escolhida", { n: i + 1, quem: nomes[quem as Quem] })
              : t("laboratorio.lutadores.pessoa", { n: i + 1 })
          }
          onClick={() => {
            aoEscolher(i);
          }}
          style={estilo(caixa)}
          className={cn("absolute cursor-pointer hover:bg-video-texto/20 disabled:cursor-default", borda)}
        >
          {rotulo}
        </button>
      );
    }
    return quem >= 0 ? (
      <div key={i} aria-hidden="true" style={estilo(caixa)} className={cn("pointer-events-none absolute", borda)}>
        {rotulo}
      </div>
    ) : null;
  });
}
