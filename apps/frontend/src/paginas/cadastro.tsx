import { Botao } from "@senpai/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../api/cliente";
import { useSistema } from "../api/contexto";
import { AvisoPrivacidade } from "../componentes/aviso-privacidade";
import { Alerta, Campo } from "../componentes/campo";
import { CLASSE_LINK, TelaPublica } from "../componentes/tela-publica";
import { campo, useEnvio } from "../formulario";

/**
 * Cadastro (F07-03b). A resposta é a mesma com ou sem conta existente, então a tela não diz se o e-mail já estava
 * cadastrado. O e-mail do responsável é sempre opcional na tela: a idade mínima fica no servidor, que recusa o
 * cadastro de menor sem ele (`menor-requer-responsavel`).
 */
export function Cadastro() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { erro, enviando, enviar } = useEnvio();
  const [enviado, setEnviado] = useState<{ comResponsavel: boolean } | null>(null);

  const cadastrar = async (dados: FormData) => {
    const responsavel = campo(dados, "responsavel_email").trim();
    await exigir(
      cliente.POST("/api/v1/auth/cadastro", {
        body: {
          nome: campo(dados, "nome").trim(),
          email: campo(dados, "email").trim(),
          senha: campo(dados, "senha"),
          data_nascimento: campo(dados, "data_nascimento"),
          ...(responsavel === "" ? {} : { responsavel_email: responsavel }),
        },
      }),
    );
    setEnviado({ comResponsavel: responsavel !== "" });
  };

  const rodape = (
    <Link to="/entrar" className={CLASSE_LINK}>
      {t("cadastro.ja_tenho")}
    </Link>
  );

  if (enviado !== null) {
    return (
      <TelaPublica rodape={rodape}>
        <section role="status" className="flex flex-col gap-3">
          <h1 className="text-2xl font-bold">{t("cadastro.enviado.titulo")}</h1>
          <p className="text-texto-suave">{t("cadastro.enviado.texto")}</p>
          {enviado.comResponsavel && <p className="text-texto-suave">{t("cadastro.enviado.menor")}</p>}
        </section>
      </TelaPublica>
    );
  }

  return (
    <TelaPublica rodape={rodape}>
      <form className="flex flex-col gap-4" onSubmit={enviar(cadastrar)}>
        <h1 className="text-2xl font-bold">{t("cadastro.titulo")}</h1>
        <Campo rotulo={t("cadastro.nome")} name="nome" required maxLength={120} autoComplete="name" autoFocus />
        <Campo rotulo={t("entrar.email")} name="email" type="email" required maxLength={320} autoComplete="email" />
        <Campo
          rotulo={t("cadastro.senha")}
          name="senha"
          type="password"
          required
          minLength={12}
          maxLength={128}
          autoComplete="new-password"
          aria-describedby="dica-senha"
        />
        <p id="dica-senha" className="-mt-3 text-sm text-texto-suave">
          {t("cadastro.dica_senha")}
        </p>
        <Campo rotulo={t("cadastro.nascimento")} name="data_nascimento" type="date" required autoComplete="bday" />
        <Campo
          rotulo={t("cadastro.responsavel")}
          name="responsavel_email"
          type="email"
          maxLength={320}
          aria-describedby="dica-responsavel"
        />
        <p id="dica-responsavel" className="-mt-3 text-sm text-texto-suave">
          {t("cadastro.dica_responsavel")}
        </p>
        <AvisoPrivacidade />
        <Alerta>{erro}</Alerta>
        <Botao type="submit" disabled={enviando}>
          {t("cadastro.enviar")}
        </Botao>
      </form>
    </TelaPublica>
  );
}
