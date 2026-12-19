import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { CLASSE_LINK } from "../../componentes/tela-publica";
import { useDatas } from "../../datas";
import { AvisoRascunho, PainelConsentimentos, useTermos } from "./consentimentos-painel";
import { CHAVE_MENORES, useMenores } from "./consultas";
import { FormExclusao } from "./exclusao-form";
import { Exportacoes } from "./exportacoes";

/** Os menores de quem a conta é responsável (decisão BB8). */
export function Menores() {
  const { t } = useTranslation();
  const datas = useDatas();
  const menores = useMenores();
  if (menores.isPending) {
    return <Carregando />;
  }
  if (menores.isError) {
    return <FalhaAoCarregar erro={menores.error} tentar={() => void menores.refetch()} />;
  }
  if (menores.data.length === 0) {
    return <p className="text-texto-suave">{t("conta.menores.vazio")}</p>;
  }
  return (
    <ul className="flex flex-col gap-2">
      {menores.data.map((menor) => (
        <li key={menor.id} className="rounded-lg border border-borda bg-superficie p-4">
          <Link to={`/conta/menores/${menor.id}`} className={CLASSE_LINK}>
            {menor.nome}
          </Link>
          <p className="text-sm text-texto-suave">
            {t("conta.menores.item", {
              data: datas.dia(`${menor.data_nascimento}T12:00:00`),
              situacao: t(`conta.situacoes.${menor.situacao}`),
            })}
          </p>
        </li>
      ))}
    </ul>
  );
}

/** Um menor: vínculos, consentimentos por dojo, exportação e exclusão, tudo pelo responsável (decisão BB8). */
export function Menor() {
  const { t } = useTranslation();
  const { menorId = "" } = useParams();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const termos = useTermos();
  const [agendada, setAgendada] = useState<string | null>(null);
  const chave = ["menor", menorId];
  const menor = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/responsaveis/menores/{menor_id}", { params: { path: { menor_id: menorId } }, signal }),
      ),
  });

  if (menor.isPending) {
    return <Carregando />;
  }
  if (menor.isError) {
    return <FalhaAoCarregar erro={menor.error} tentar={() => void menor.refetch()} />;
  }
  const dados = menor.data;
  const atualizar = async () => {
    await consultas.invalidateQueries({ queryKey: chave });
    await consultas.invalidateQueries({ queryKey: CHAVE_MENORES });
  };

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-1">
        <h2 className="text-xl font-bold">{dados.nome}</h2>
        <p className="text-sm text-texto-suave">
          {t("conta.menores.item", {
            data: datas.dia(`${dados.data_nascimento}T12:00:00`),
            situacao: t(`conta.situacoes.${dados.situacao}`),
          })}
        </p>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-bold">{t("conta.consentimentos.titulo")}</h2>
        <AvisoRascunho termos={termos.data} />
        {dados.vinculos.length === 0 ? (
          <p className="text-texto-suave">{t("conta.menores.sem_vinculo")}</p>
        ) : (
          dados.vinculos.map((vinculo) => (
            <PainelConsentimentos
              key={vinculo.id}
              dojoNome={vinculo.dojo_nome}
              consentimentos={dados.consentimentos.filter((c) => c.dojo_id === vinculo.dojo_id)}
              termos={termos.data}
              publico="responsavel"
              conceder={async (finalidade, versao) => {
                await exigir(
                  cliente.POST("/api/v1/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos", {
                    params: { path: { menor_id: menorId, dojo_id: vinculo.dojo_id } },
                    body: { finalidade, versao_termo: versao },
                  }),
                );
                await atualizar();
              }}
              revogar={async (consentimento) => {
                await exigir(
                  cliente.DELETE(
                    "/api/v1/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos/{consentimento_id}",
                    {
                      params: {
                        path: { menor_id: menorId, dojo_id: vinculo.dojo_id, consentimento_id: consentimento.id },
                      },
                    },
                  ),
                );
                await atualizar();
              }}
            />
          ))
        )}
      </section>

      <Exportacoes
        chave={["exportacoes-menor", menorId]}
        listar={(signal) =>
          exigir(
            cliente.GET("/api/v1/responsaveis/menores/{menor_id}/exportacoes", {
              params: { path: { menor_id: menorId } },
              signal,
            }),
          )
        }
        pedir={(incluir_midia) =>
          exigir(
            cliente.POST("/api/v1/responsaveis/menores/{menor_id}/exportacao", {
              params: { path: { menor_id: menorId } },
              body: { incluir_midia },
            }),
          )
        }
        gerarUrl={(id) =>
          exigir(
            cliente.GET("/api/v1/responsaveis/menores/{menor_id}/exportacoes/{exportacao_id}/url", {
              params: { path: { menor_id: menorId, exportacao_id: id } },
            }),
          )
        }
      />

      {agendada === null ? (
        <FormExclusao
          texto={t("conta.menores.exclusao_texto", { nome: dados.nome })}
          agendar={(senha, codigo) =>
            exigir(
              cliente.POST("/api/v1/responsaveis/menores/{menor_id}/exclusao", {
                params: { path: { menor_id: menorId } },
                body: { senha, codigo },
              }),
            )
          }
          agendada={(resposta) => {
            setAgendada(resposta.executar_em);
            void atualizar();
          }}
        />
      ) : (
        <p role="status" className="rounded-md border border-borda p-3">
          {t("conta.menores.exclusao_agendada", { nome: dados.nome, data: datas.instante(agendada) })}
        </p>
      )}
    </div>
  );
}
