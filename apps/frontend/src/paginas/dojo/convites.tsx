import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { PAPEIS } from "../../dojos";
import { campo, useEnvio } from "../../formulario";
import { useDojo } from "./layout";

type Papel = (typeof PAPEIS)[number];

/**
 * Convites (decisão BB10): gestor e administrador convidam para qualquer papel, listam e revogam; o professor só
 * convida kendocas e não vê a lista. A resposta não diz se o e-mail já tem conta. Depende da permissão "convidar" de
 * cada papel (#281, etapa 4b): o gestor sem ela que também é professor convida só kendocas.
 */
export function ConvitesDojo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const { dojo, gere, pode, desligada } = useDojo();
  const gerencia = gere("convidar");
  const idPapel = useId();
  const { erro, enviando, enviar } = useEnvio();
  const [enviadoPara, setEnviadoPara] = useState<string | null>(null);
  const papeis: readonly Papel[] = gerencia ? PAPEIS : ["kendoca"];
  const chave = ["convites", dojo.id];
  const caminho = { params: { path: { dojo_id: dojo.id } } };
  const lista = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/dojos/{dojo_id}/convites", { ...caminho, signal })),
    enabled: gerencia,
  });

  const convidar = async (dados: FormData, formulario: HTMLFormElement) => {
    setEnviadoPara(null);
    const email = campo(dados, "email").trim();
    await exigir(
      cliente.POST("/api/v1/dojos/{dojo_id}/convites", {
        ...caminho,
        body: { email, papel: campo(dados, "papel") as Papel },
      }),
    );
    formulario.reset();
    setEnviadoPara(email);
    await consultas.invalidateQueries({ queryKey: chave });
  };

  if (!gerencia && !pode("convidar")) {
    return <SemFuncao desligada={desligada("convidar")} />;
  }
  return (
    <div className="flex flex-col gap-8">
      <form
        className="flex max-w-md flex-col gap-3"
        onSubmit={(evento) => {
          const formulario = evento.currentTarget;
          enviar((dados) => convidar(dados, formulario))(evento);
        }}
      >
        <h2 className="text-lg font-bold">{t("dojo.convites.titulo")}</h2>
        <p className="text-sm text-texto-suave">
          {t(gerencia ? "dojo.convites.texto" : "dojo.convites.texto_professor")}
        </p>
        <Campo rotulo={t("entrar.email")} name="email" type="email" required maxLength={320} />
        <div className="flex flex-col gap-1">
          <label htmlFor={idPapel} className="text-sm font-medium">
            {t("dojo.convites.papel")}
          </label>
          <select
            id={idPapel}
            name="papel"
            defaultValue="kendoca"
            className="h-10 rounded-md border border-borda bg-superficie px-3 text-texto"
          >
            {papeis.map((papel) => (
              <option key={papel} value={papel}>
                {t(`papeis.${papel}`)}
              </option>
            ))}
          </select>
        </div>
        <Alerta>{erro}</Alerta>
        {enviadoPara !== null && (
          <p role="status" className="text-sm">
            {t("dojo.convites.enviado", { email: enviadoPara })}
          </p>
        )}
        <div>
          <Botao type="submit" disabled={enviando}>
            {t("dojo.convites.enviar")}
          </Botao>
        </div>
      </form>

      {gerencia && (
        <section aria-labelledby={`${idPapel}-lista`} className="flex flex-col gap-3">
          <h2 id={`${idPapel}-lista`} className="text-lg font-bold">
            {t("dojo.convites.lista")}
          </h2>
          {lista.isPending ? (
            <Carregando />
          ) : lista.isError ? (
            <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />
          ) : lista.data.length === 0 ? (
            <p className="text-sm text-texto-suave">{t("dojo.convites.vazio")}</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {lista.data.map((convite) => (
                <li key={convite.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
                  <p className="font-medium">{convite.email}</p>
                  <p className="text-texto-suave">
                    {t("dojo.convites.item", {
                      papel: t(`papeis.${convite.papel}`),
                      situacao: t(`dojo.convites.situacoes.${convite.situacao}`),
                      criado: datas.instante(convite.criado_em),
                      expira: datas.instante(convite.expira_em),
                    })}
                  </p>
                  {convite.situacao === "pendente" && (
                    <div>
                      <Confirmar
                        rotulo={t("dojo.convites.revogar")}
                        titulo={t("dojo.convites.revogar_titulo", { email: convite.email })}
                        texto={t("dojo.convites.revogar_texto")}
                        acao={async () => {
                          await exigir(
                            cliente.DELETE("/api/v1/dojos/{dojo_id}/convites/{convite_id}", {
                              params: { path: { dojo_id: dojo.id, convite_id: convite.id } },
                            }),
                          );
                          await consultas.invalidateQueries({ queryKey: chave });
                        }}
                      />
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
