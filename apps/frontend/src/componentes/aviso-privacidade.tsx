import { ShieldCheck } from "lucide-react";
import { useTranslation } from "react-i18next";

const ITENS = ["gravacao", "menores", "envio", "isolamento"] as const;

/**
 * Aviso de privacidade do cadastro e do login (handoff v2.1, proposta D1, #189). Só informa regras que o sistema já
 * cumpre: não é um consentimento novo, não tem caixa de marcar e não cita termo nem lei. O consentimento continua por
 * dojo, em Conta › Consentimentos. `curto` é a versão de uma linha, para o login.
 */
export function AvisoPrivacidade({ curto = false }: { curto?: boolean }) {
  const { t } = useTranslation();
  if (curto) {
    return (
      <p className="flex items-start gap-2 text-sm text-texto-suave">
        <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-secundaria" />
        {t("privacidade.curto")}
      </p>
    );
  }
  return (
    <aside
      aria-labelledby="aviso-privacidade"
      className="flex flex-col gap-2 rounded-md border border-borda bg-superficie p-4 text-sm"
    >
      <p id="aviso-privacidade" className="flex items-center gap-2 font-semibold">
        <ShieldCheck aria-hidden="true" className="size-4 shrink-0 text-secundaria" />
        {t("privacidade.titulo")}
      </p>
      <ul className="flex list-disc flex-col gap-1 pl-5 text-texto-suave">
        {ITENS.map((item) => (
          <li key={item}>{t(`privacidade.${item}`)}</li>
        ))}
      </ul>
    </aside>
  );
}
