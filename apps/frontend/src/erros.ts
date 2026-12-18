import type { TFunction } from "i18next";

import { ErroApi } from "./api/cliente";

/** Texto do erro pelo `codigo` da API (decisão AA8); código desconhecido mostra a mensagem genérica. */
export function mensagemErro(t: TFunction, erro: unknown): string {
  const chave = `erros.${erro instanceof ErroApi ? erro.codigo : "generico"}`;
  return t(chave, { defaultValue: t("erros.generico") });
}
