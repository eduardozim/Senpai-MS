import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { ErroApi, exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { CHAVE_CELULARES, CHAVE_SESSOES } from "./consultas";

type Celular = components["schemas"]["CelularSaida"];

/**
 * Celulares confiáveis (#287, decisões CL1 a CL7): os que entram com a senha e a digital, só os válidos. O registro é
 * feito no app; aqui a pessoa vê e remove. Remover encerra as outras sessões ligadas ao celular, no servidor.
 */
export function CelularesConfiaveis() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const id = useId();
  const [aviso, setAviso] = useState<string | null>(null);
  const lista = useQuery({
    queryKey: CHAVE_CELULARES,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/me/celulares", { signal })),
  });

  const remover = async (celular: Celular) => {
    setAviso(null);
    let texto = t("conta.celulares.removido", { nome: celular.nome });
    try {
      await exigir(
        cliente.DELETE("/api/v1/me/celulares/{celular_id}", { params: { path: { celular_id: celular.id } } }),
      );
    } catch (falha) {
      if (!(falha instanceof ErroApi && falha.codigo === "celular-nao-encontrado")) {
        throw falha;
      }
      // Removido pelo app ou vencido com a tela aberta: a lista é relida.
      texto = t("conta.celulares.ja_removido", { nome: celular.nome });
    }
    setAviso(texto);
    void consultas.invalidateQueries({ queryKey: CHAVE_CELULARES });
    void consultas.invalidateQueries({ queryKey: CHAVE_SESSOES });
  };

  return (
    <section aria-labelledby={`${id}-titulo`} className="flex flex-col gap-2">
      <h2 id={`${id}-titulo`} className="text-lg font-bold">
        {t("conta.celulares.titulo")}
      </h2>
      <p className="max-w-prose text-sm text-texto-suave">{t("conta.celulares.texto")}</p>
      <p className="max-w-prose text-sm text-texto-suave">{t("conta.celulares.perda")}</p>
      {aviso !== null && (
        <p role="status" className="text-sm">
          {aviso}
        </p>
      )}
      {lista.isPending ? (
        <Carregando />
      ) : lista.isError ? (
        <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />
      ) : lista.data.length === 0 ? (
        <p className="max-w-prose text-sm">{t("conta.celulares.vazio")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {lista.data.map((celular) => (
            <li key={celular.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
              <p className="font-medium wrap-anywhere">{celular.nome}</p>
              <p className="text-texto-suave">
                {t("conta.celulares.registro", {
                  inicio: datas.instante(celular.criado_em),
                  fim: datas.instante(celular.expira_em),
                })}
              </p>
              <p className="text-texto-suave">
                {celular.ultimo_uso_em === null
                  ? t("conta.celulares.sem_uso")
                  : t("conta.celulares.uso", { uso: datas.instante(celular.ultimo_uso_em) })}
              </p>
              <div>
                <Confirmar
                  rotulo={t("conta.celulares.remover")}
                  titulo={t("conta.celulares.remover_titulo", { nome: celular.nome })}
                  texto={t("conta.celulares.remover_texto")}
                  acao={() => remover(celular)}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
