import { Botao } from "@senpai/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { usePerfisDaConta } from "../../atribuicao";
import { Campo } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { Celula, Etiqueta, Linha, Tabela } from "../../componentes/tabela";
import { useDatas } from "../../datas";
import { useNomeGraduacao } from "../../graduacao";
import { useDojo } from "./layout";

function Lista() {
  const { t } = useTranslation();
  const perfisDaConta = usePerfisDaConta();
  const { cliente } = useSistema();
  const datas = useDatas();
  const nomeGraduacao = useNomeGraduacao();
  const { dojo, gere } = useDojo();
  const [texto, setTexto] = useState("");
  const [busca, setBusca] = useState("");
  const contas = useQuery({
    queryKey: ["contas", dojo.id, busca],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/contas", {
          params: { path: { dojo_id: dojo.id }, query: busca === "" ? {} : { busca } },
          signal,
        }),
      ),
  });
  return (
    <>
      <p className="text-sm text-texto-suave">
        {t("contas.texto_dojo")}{" "}
        <Link to={`/dojo/${dojo.id}/membros`} className="underline">
          {t("contas.abrir_membros")}
        </Link>
      </p>
      {!gere("ver_email") && <p className="text-sm text-texto-suave">{t("contas.sem_email")}</p>}
      <form
        role="search"
        className="flex flex-wrap items-end gap-3"
        onSubmit={(evento) => {
          evento.preventDefault();
          setBusca(texto.trim());
        }}
      >
        <Campo
          rotulo={t("contas.busca_nome")}
          type="search"
          autoComplete="off"
          maxLength={200}
          value={texto}
          onChange={(evento) => {
            setTexto(evento.target.value);
          }}
        />
        <Botao type="submit">{t("contas.buscar")}</Botao>
      </form>
      {contas.isPending ? (
        <Carregando />
      ) : contas.isError ? (
        <FalhaAoCarregar erro={contas.error} tentar={() => void contas.refetch()} />
      ) : (
        <>
          <p role="status" className="text-sm text-texto-suave">
            {contas.data.length === 0 ? t("contas.vazio") : t("contas.mostradas", { total: contas.data.length })}
          </p>
          {contas.data.length > 0 && (
            <Tabela
              rotulo={t("contas.titulo")}
              colunas={[t("contas.pessoa"), t("contas.papeis"), t("contas.graduacao"), t("contas.desde")]}
            >
              {contas.data.map((conta) => (
                <Linha key={conta.usuario_id}>
                  <Celula principal>
                    <span className="flex flex-wrap items-center gap-1.5">
                      {conta.nome}
                      {conta.menor && <Etiqueta>{t("contas.menor")}</Etiqueta>}
                    </span>
                    <span className="block font-normal break-all text-texto-suave">
                      {conta.email ?? t("contas.email_oculto")}
                    </span>
                  </Celula>
                  <Celula rotulo={t("contas.papeis")}>{perfisDaConta(conta)}</Celula>
                  <Celula rotulo={t("contas.graduacao")}>{nomeGraduacao(conta.graduacao)}</Celula>
                  <Celula rotulo={t("contas.desde")}>{datas.dia(conta.desde)}</Celula>
                </Linha>
              ))}
            </Tabela>
          )}
        </>
      )}
    </>
  );
}

/** Contas do dojo (#281, etapa 2b; CT2, CT3 e CV3), só leitura, para o administrador e o gestor com a permissão "ver_membros". */
export function ContasDojo() {
  const { t } = useTranslation();
  const { gere, papeis } = useDojo();
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-bold">{t("contas.titulo")}</h2>
      {gere("ver_membros") ? (
        <Lista />
      ) : papeis.includes("gestor") ? (
        <SemFuncao desligada />
      ) : (
        <p role="alert" className="text-texto-suave">
          {t("contas.sem_acesso")}
        </p>
      )}
    </section>
  );
}
