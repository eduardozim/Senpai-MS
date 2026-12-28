import { Botao, Estado } from "@senpai/ui";
import { useTranslation } from "react-i18next";

import { mensagemErro } from "../erros";

export function Carregando() {
  const { t } = useTranslation();
  return (
    <p role="status" aria-busy="true" className="p-6">
      <Estado tipo="processamento">{t("carregando")}</Estado>
    </p>
  );
}

/** A pessoa abriu o endereço de uma função que o perfil dela não tem, ou que o administrador desligou (PT6). */
export function SemFuncao({ desligada }: { desligada: boolean }) {
  const { t } = useTranslation();
  return (
    <div role="alert" className="flex flex-col gap-1">
      <p className="font-medium">{t(desligada ? "funcao.desligada" : "funcao.sem_acesso")}</p>
      {desligada && <p className="text-sm text-texto-suave">{t("funcao.desligada_texto")}</p>}
    </div>
  );
}

/** Falha ao carregar uma tela, com a mensagem do código e o botão de tentar de novo. */
export function FalhaAoCarregar({ erro, tentar }: { erro: unknown; tentar: () => void }) {
  const { t } = useTranslation();
  return (
    <div role="alert" className="flex flex-col items-start gap-3 p-6">
      <p className="font-bold">
        <Estado tipo="erro">{t("estado.erro")}</Estado>
      </p>
      <p className="text-texto-suave">{mensagemErro(t, erro)}</p>
      <Botao type="button" variante="contorno" onClick={tentar}>
        {t("estado.tentar")}
      </Botao>
    </div>
  );
}
