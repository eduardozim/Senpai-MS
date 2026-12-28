import { Botao } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { exigir } from "../../api/cliente";
import { CHAVE_PERFIL, usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import { useNomePerfil } from "../../atribuicao";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { chaveDojo, useDojo } from "./layout";

/** Visão geral do dojo (decisão BB10): dados, renomear (administrador e gestor com a permissão) e sair do dojo. */
export function GeralDojo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const datas = useDatas();
  const nomePerfil = useNomePerfil();
  const { dojo, gere } = useDojo();
  const { data: perfil } = usePerfil();
  const { erro, enviando, enviar } = useEnvio();
  const [salvo, setSalvo] = useState(false);
  const meus = perfil?.vinculos.filter((vinculo) => vinculo.dojo_id === dojo.id) ?? [];

  const renomear = async (dados: FormData) => {
    setSalvo(false);
    const novo = await exigir(
      cliente.PATCH("/api/v1/dojos/{dojo_id}", {
        params: { path: { dojo_id: dojo.id } },
        body: { nome: campo(dados, "nome").trim() },
      }),
    );
    consultas.setQueryData(chaveDojo(dojo.id), novo);
    await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
    setSalvo(true);
  };

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-bold">{t("dojo.geral.titulo")}</h2>
        <p className="text-sm text-texto-suave">{t("dojo.geral.criado", { data: datas.dia(dojo.criado_em) })}</p>
        {meus.length > 0 && (
          <ul className="flex flex-col gap-2">
            {meus.map((vinculo) => (
              <li
                key={vinculo.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-borda p-3 text-sm"
              >
                <span>
                  {t("inicio.vinculos.item", {
                    papel: nomePerfil(vinculo.papel, vinculo.perfil),
                    data: datas.dia(vinculo.desde),
                  })}
                </span>
                <Confirmar
                  rotulo={t("dojo.geral.sair")}
                  titulo={t("dojo.geral.sair_titulo", { papel: nomePerfil(vinculo.papel, vinculo.perfil) })}
                  texto={t("dojo.geral.sair_texto")}
                  acao={async () => {
                    await exigir(
                      cliente.DELETE("/api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}", {
                        params: { path: { dojo_id: dojo.id, vinculo_id: vinculo.id } },
                      }),
                    );
                    await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
                    void navegar("/", { replace: true });
                  }}
                />
              </li>
            ))}
          </ul>
        )}
      </section>
      {gere("renomear_dojo") && (
        <form className="flex max-w-md flex-col gap-3" onSubmit={enviar(renomear)}>
          <h2 className="text-lg font-bold">{t("dojo.geral.renomear")}</h2>
          <Campo rotulo={t("dojo.geral.nome")} name="nome" required maxLength={120} defaultValue={dojo.nome} />
          <Alerta>{erro}</Alerta>
          {salvo && (
            <p role="status" className="text-sm">
              {t("dojo.geral.salvo")}
            </p>
          )}
          <div>
            <Botao type="submit" disabled={enviando}>
              {t("acoes.salvar")}
            </Botao>
          </div>
        </form>
      )}
    </div>
  );
}
