import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Alerta, Campo } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";

type Dados = components["schemas"]["ConfiguracoesSaida"];

const CHAVE = ["admin", "configuracoes"];
/** O servidor confere o mesmo limite: 7 dias. */
const MAXIMO_H = 168;

function ValidadeMfa({ atual }: { atual: Dados }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const id = useId();
  const { erro, enviando, enviar } = useEnvio();
  const [salvo, setSalvo] = useState(false);
  // Depois de salvar, o formulário recomeça: a senha e o código não ficam na tela.
  const [vez, setVez] = useState(0);

  const salvar = async (dados: FormData) => {
    setSalvo(false);
    const novo = await exigir(
      cliente.PUT("/api/v1/admin/configuracoes", {
        body: {
          validade_mfa_h: Number(campo(dados, "horas")),
          senha: campo(dados, "senha"),
          codigo: campo(dados, "codigo").replace(/\s/g, ""),
        },
      }),
    );
    consultas.setQueryData<Dados>(CHAVE, novo);
    setSalvo(true);
    setVez((n) => n + 1);
  };

  return (
    <section aria-labelledby={`${id}-titulo`} className="flex flex-col gap-3">
      <h2 id={`${id}-titulo`} className="text-lg font-bold">
        {t("configuracoes.mfa.titulo")}
      </h2>
      <p className="max-w-prose text-sm text-texto-suave">{t("configuracoes.mfa.texto")}</p>
      <p className="font-medium">
        {atual.validade_mfa_h === 0
          ? t("configuracoes.mfa.atual_sempre")
          : t("configuracoes.mfa.atual", { count: atual.validade_mfa_h })}
      </p>
      {atual.alterado_em !== null && (
        <p className="text-sm text-texto-suave">
          {t("configuracoes.mfa.alterado", { data: datas.instante(atual.alterado_em) })}
        </p>
      )}
      <form key={vez} className="flex max-w-md flex-col gap-3" onSubmit={enviar(salvar)}>
        <Campo
          rotulo={t("configuracoes.mfa.horas")}
          name="horas"
          type="number"
          required
          min={0}
          max={MAXIMO_H}
          step={1}
          defaultValue={atual.validade_mfa_h}
          aria-describedby={`${id}-ajuda`}
        />
        <p id={`${id}-ajuda`} className="text-sm text-texto-suave">
          {t("configuracoes.mfa.ajuda")}
        </p>
        <Campo
          rotulo={t("configuracoes.mfa.senha")}
          name="senha"
          type="password"
          required
          autoComplete="current-password"
        />
        <Campo
          rotulo={t("configuracoes.mfa.codigo")}
          name="codigo"
          required
          maxLength={64}
          autoComplete="one-time-code"
        />
        <Alerta>{erro}</Alerta>
        <div>
          <Botao type="submit" disabled={enviando}>
            {t("configuracoes.mfa.salvar")}
          </Botao>
        </div>
      </form>
      {salvo && erro === null && <p role="status">{t("configuracoes.mfa.salvo")}</p>}
    </section>
  );
}

function Conteudo() {
  const { cliente } = useSistema();
  const configuracoes = useQuery({
    queryKey: CHAVE,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/configuracoes", { signal })),
  });
  if (configuracoes.isPending) {
    return <Carregando />;
  }
  if (configuracoes.isError) {
    return <FalhaAoCarregar erro={configuracoes.error} tentar={() => void configuracoes.refetch()} />;
  }
  return <ValidadeMfa atual={configuracoes.data} />;
}

/** Configurações da plataforma (#316, MV3), só para o administrador. Quem autoriza é o servidor. */
export function AdminConfiguracoes() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  if (perfil === undefined) {
    return null;
  }
  if (!perfil.administrador) {
    return (
      <div role="alert" className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("admin.sem_acesso.titulo")}</h1>
        <p className="text-texto-suave">{t("admin.sem_acesso.texto")}</p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-bold">{t("configuracoes.titulo")}</h1>
        <p className="text-sm text-texto-suave">{t("configuracoes.texto")}</p>
      </div>
      <Conteudo />
    </div>
  );
}
