import { Botao } from "@senpai/ui";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "../../api/esquema";
import { Alerta, Campo } from "../../componentes/campo";
import { campo, useEnvio } from "../../formulario";

type Agendada = components["schemas"]["ExclusaoAgendada"];

interface Props {
  texto: string;
  agendar: (senha: string, codigo: string) => Promise<Agendada>;
  agendada: (resposta: Agendada) => void;
}

/**
 * Exclusão da conta (decisão BB7): senha, código do MFA e a frase de confirmação digitada. A frase é conferida no
 * navegador; senha e código, no servidor.
 */
export function FormExclusao({ texto, agendar, agendada }: Props) {
  const { t } = useTranslation();
  const id = useId();
  const { erro, setErro, enviando, enviar } = useEnvio();
  const frase = t("conta.exclusao.frase");

  const excluir = async (dados: FormData) => {
    if (campo(dados, "frase").trim() !== frase) {
      setErro(t("conta.exclusao.frase_errada"));
      return;
    }
    agendada(await agendar(campo(dados, "senha"), campo(dados, "codigo").replace(/\s/g, "")));
  };

  return (
    <section aria-labelledby={`${id}-titulo`} className="flex flex-col gap-3">
      <h2 id={`${id}-titulo`} className="text-lg font-bold">
        {t("conta.exclusao.titulo")}
      </h2>
      <p className="text-sm text-texto-suave">{texto}</p>
      <form className="flex max-w-md flex-col gap-3" onSubmit={enviar(excluir)}>
        <Campo
          rotulo={t("conta.exclusao.senha")}
          name="senha"
          type="password"
          required
          autoComplete="current-password"
        />
        <Campo rotulo={t("conta.exclusao.codigo")} name="codigo" required maxLength={64} autoComplete="one-time-code" />
        <Campo rotulo={t("conta.exclusao.digite", { frase })} name="frase" required autoComplete="off" />
        <Alerta>{erro}</Alerta>
        <div>
          <Botao type="submit" disabled={enviando}>
            {t("conta.exclusao.enviar")}
          </Botao>
        </div>
      </form>
    </section>
  );
}
