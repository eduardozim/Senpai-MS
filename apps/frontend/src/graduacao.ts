import { useTranslation } from "react-i18next";

import type { components } from "./api/esquema";

export type Graduacao = NonNullable<components["schemas"]["MembroSaida"]["graduacao"]>;

/**
 * A lista fechada da graduação (#173, ADR 0014), na ordem das telas: sem graduação, do 6º ao 1º Kyu e do 1º ao 10º
 * Dan. Nulo quer dizer "não informada". Quem atribui é o gestor do dojo ou o administrador.
 */
export const GRADUACOES = [
  "sem",
  "kyu6",
  "kyu5",
  "kyu4",
  "kyu3",
  "kyu2",
  "kyu1",
  "dan1",
  "dan2",
  "dan3",
  "dan4",
  "dan5",
  "dan6",
  "dan7",
  "dan8",
  "dan9",
  "dan10",
] as const satisfies readonly Graduacao[];

export function ehGraduacao(valor: string): valor is Graduacao {
  return (GRADUACOES as readonly string[]).includes(valor);
}

/**
 * O nome da graduação no idioma da tela. Nulo vira "Não informada". Um texto que não é código (a graduação da época
 * numa revisão anterior à lista fechada) aparece como está.
 */
export function useNomeGraduacao(): (valor: string | null | undefined) => string {
  const { t } = useTranslation();
  return (valor) => {
    if (valor === null || valor === undefined) {
      return t("graduacoes.nao_informada");
    }
    return ehGraduacao(valor) ? t(`graduacoes.${valor}`) : valor;
  };
}
