import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { Lado } from "../../analise/envio";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { mensagemErro } from "../../erros";
import { chaveSessao } from "./grade";

const OPCOES = ["AKA", "SHIRO", null] as const;

/** Rótulo de um lado: Aka (vermelho), Shiro (branco) ou "não sei". */
export function useRotuloLado() {
  const { t } = useTranslation();
  return (lado: Lado | null) => t(`lado.opcoes.${lado ?? "nao_sei"}`);
}

/** Nome curto do lado, sem a cor: para frases que já têm parênteses (#194). */
export function useNomeLado() {
  const { t } = useTranslation();
  return (lado: Lado) => t(`lado.curto.${lado}`);
}

/** Escolha do lado do kendoca na luta (#194): Aka, Shiro ou "não sei", que é o padrão. */
export function EscolherLado({
  nome,
  valor,
  aoMudar,
}: {
  nome: string;
  valor: Lado | null;
  aoMudar: (lado: Lado | null) => void;
}) {
  const { t } = useTranslation();
  const rotulo = useRotuloLado();
  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-borda p-3">
      <legend className="px-1 text-sm font-medium">{t("lado.titulo")}</legend>
      <p className="text-sm text-texto-suave">{t("lado.texto")}</p>
      <div className="flex flex-wrap gap-4 text-sm">
        {OPCOES.map((opcao) => (
          <label key={opcao ?? "nao_sei"} className="flex items-center gap-1">
            <input
              type="radio"
              name={nome}
              value={opcao ?? ""}
              checked={valor === opcao}
              onChange={() => {
                aoMudar(opcao);
              }}
            />
            {rotulo(opcao)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/**
 * O lado do kendoca na luta, na tela de resultado (#194). O titular muda; quem tem o compartilhamento só lê. O lado é
 * da sessão: vale para todas as análises da luta, e o painel passa a contar só os golpes desse lado.
 */
export function LadoDaLuta({ dojoId, sessaoId, titular }: { dojoId: string; sessaoId: string; titular: boolean }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const rotulo = useRotuloLado();
  const sessao = useQuery({
    queryKey: chaveSessao(dojoId, sessaoId),
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}", {
          params: { path: { dojo_id: dojoId, sessao_id: sessaoId } },
          signal,
        }),
      ),
  });
  const [escolha, setEscolha] = useState<Lado | null | undefined>(undefined);
  const [estado, setEstado] = useState<{ fase: "livre" | "salvando" | "salvo" } | { fase: "falha"; mensagem: string }>({
    fase: "livre",
  });

  if (sessao.isPending) {
    return <Carregando />;
  }
  if (sessao.isError) {
    return <FalhaAoCarregar erro={sessao.error} tentar={() => void sessao.refetch()} />;
  }
  const atual = sessao.data.lado;
  const valor = escolha === undefined ? atual : escolha;

  const salvar = async () => {
    setEstado({ fase: "salvando" });
    try {
      await exigir(
        cliente.PATCH("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}", {
          params: { path: { dojo_id: dojoId, sessao_id: sessaoId } },
          body: { lado: valor },
        }),
      );
      await Promise.all([
        consultas.invalidateQueries({ queryKey: chaveSessao(dojoId, sessaoId) }),
        consultas.invalidateQueries({ queryKey: ["painel", dojoId] }),
      ]);
      setEscolha(undefined);
      setEstado({ fase: "salvo" });
    } catch (erro) {
      setEstado({ fase: "falha", mensagem: mensagemErro(t, erro) });
    }
  };

  return (
    <section className="flex flex-col gap-2 text-sm" aria-label={t("lado.titulo")}>
      {/* O titular vê o lado salvo na própria escolha; quem tem o compartilhamento, nesta linha. */}
      {!titular && <p>{t("lado.atual", { lado: atual === null ? t("lado.nao_informado") : rotulo(atual) })}</p>}
      {titular && (
        <>
          <EscolherLado
            nome={`lado-${sessaoId}`}
            valor={valor}
            aoMudar={(lado) => {
              setEscolha(lado);
              setEstado({ fase: "livre" });
            }}
          />
          <p className="text-texto-suave">{t("lado.trocados")}</p>
          <div>
            <Botao
              type="button"
              variante="contorno"
              disabled={valor === atual || estado.fase === "salvando"}
              onClick={() => void salvar()}
            >
              {t("lado.salvar")}
            </Botao>
          </div>
          {estado.fase === "salvo" && <p role="status">{t("lado.salvo")}</p>}
          {estado.fase === "falha" && <p role="alert">{estado.mensagem}</p>}
        </>
      )}
    </section>
  );
}
