import { useMemo } from "react";
import { useTranslation } from "react-i18next";

/** Número com `casas` decimais fixas, no formato do idioma (vírgula em português, ponto em inglês). */
export type Decimal = (valor: number, casas: number) => string;

/**
 * Formatador de decimais para um idioma (proposta D2, #189).
 *
 * O número sai do mesmo `toFixed` de antes, e só os separadores vêm do idioma. O `Intl.NumberFormat` sozinho não
 * serve: ele arredonda os empates pela forma decimal (1,005 vira 1,01), e o `toFixed` pelo valor binário (1,00).
 * Assim, a precisão e o arredondamento mostrados não mudam.
 */
export function formatadorDecimal(idioma: string): Decimal {
  const partes = new Intl.NumberFormat(idioma).formatToParts(1234567.5);
  const milhar = partes.find((parte) => parte.type === "group")?.value ?? "";
  const separador = partes.find((parte) => parte.type === "decimal")?.value ?? ".";
  return (valor, casas) => {
    const [inteiro = "", fracao = ""] = valor.toFixed(casas).split(".");
    const agrupado = inteiro.replace(/\B(?=(\d{3})+(?!\d))/g, milhar);
    return casas > 0 ? `${agrupado}${separador}${fracao}` : agrupado;
  };
}

/** Decimais no idioma escolhido, no molde do `useDatas()`. */
export function useNumeros(): { decimal: Decimal } {
  const { i18n } = useTranslation();
  const idioma = i18n.resolvedLanguage ?? "pt-BR";
  return useMemo(() => ({ decimal: formatadorDecimal(idioma) }), [idioma]);
}
