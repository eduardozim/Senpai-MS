import { useTranslation } from "react-i18next";

/**
 * Cartão de telemetria da página inicial (handoff v2.1, item 4.1): **exemplo ilustrativo** das capacidades do sistema,
 * com números de demonstração, marcado como exemplo na própria tela (decisão do responsável em 2026-12-23; ADR 0015,
 * decisão 9). Não vem de uma análise. Os números seguem o separador decimal do idioma.
 */
const EXEMPLO = { postura: 0.942, fumikomiMs: -33 } as const;

export function CartaoTelemetria({ className }: { className?: string }) {
  const { t, i18n } = useTranslation();
  const porcento = new Intl.NumberFormat(i18n.language, {
    style: "percent",
    maximumFractionDigits: 1,
    minimumFractionDigits: 1,
  });
  const inteiro = new Intl.NumberFormat(i18n.language, { signDisplay: "exceptZero" });
  return (
    <figure
      className={`flex w-64 flex-col gap-3 rounded-md border border-borda bg-elevada p-4 shadow-lg ${className ?? ""}`}
      aria-labelledby="telemetria-titulo"
    >
      <div className="flex flex-col items-start gap-1">
        <p id="telemetria-titulo" className="text-xs font-semibold tracking-wide text-texto-suave uppercase">
          {t("inicio.telemetria.titulo")}
        </p>
        <span className="rounded-full border border-borda px-2 text-[11px] whitespace-nowrap text-texto-suave">
          {t("inicio.telemetria.exemplo")}
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-2 tabular-nums">
        <div>
          <dt className="text-xs text-texto-suave">{t("inicio.telemetria.postura")}</dt>
          <dd className="font-titulo text-2xl font-bold text-primaria">{porcento.format(EXEMPLO.postura)}</dd>
        </div>
        <div>
          <dt className="text-xs text-texto-suave">{t("inicio.telemetria.fumikomi")}</dt>
          <dd className="font-titulo text-2xl font-bold text-primaria">
            {t("inicio.telemetria.ms", { valor: inteiro.format(EXEMPLO.fumikomiMs) })}
          </dd>
        </div>
      </dl>
      <svg viewBox="0 0 200 48" aria-hidden="true" className="h-12 w-full">
        <path
          d="M 0 40 C 30 38 50 30 70 32 S 110 8 130 10 S 170 30 200 24"
          fill="none"
          stroke="var(--secundaria)"
          strokeWidth="2.5"
        />
        <line x1="130" y1="0" x2="130" y2="48" stroke="var(--borda)" strokeDasharray="3 3" />
      </svg>
    </figure>
  );
}
