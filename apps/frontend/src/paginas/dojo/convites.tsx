import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { useAtribuiveis, useNomePerfil } from "../../atribuicao";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { useDojo } from "./layout";

/**
 * Convites (decisão BB10): gestor e administrador convidam para os perfis que podem atribuir, listam e revogam; o professor só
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
  const nomePerfil = useNomePerfil();
  const { consulta: atribuiveis, opcoes, tentar } = useAtribuiveis(dojo.id, gerencia);
  const [valor, setValor] = useState("kendoca");
  const escolhida = opcoes.find((opcao) => opcao.valor === valor);
  const chave = ["convites", dojo.id];
  const caminho = { params: { path: { dojo_id: dojo.id } } };
  const lista = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/dojos/{dojo_id}/convites", { ...caminho, signal })),
    enabled: gerencia,
  });

  const convidar = async (dados: FormData, formulario: HTMLFormElement) => {
    if (escolhida === undefined) {
      return;
    }
    setEnviadoPara(null);
    const email = campo(dados, "email").trim();
    await tentar(() =>
      exigir(cliente.POST("/api/v1/dojos/{dojo_id}/convites", { ...caminho, body: { email, ...escolhida.corpo } })),
    );
    formulario.reset();
    setValor("kendoca");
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
            {t("dojo.convites.perfil")}
          </label>
          <select
            id={idPapel}
            required
            value={escolhida?.valor ?? ""}
            onChange={(evento) => {
              setValor(evento.target.value);
            }}
            className="h-10 rounded-md border border-borda bg-superficie px-3 text-texto"
          >
            {/* O perfil escolhido saiu da lista com a tela aberta: a pessoa escolhe de novo, nada é trocado sozinho. */}
            {escolhida === undefined && (
              <option value="" disabled>
                {t("dojo.convites.escolher")}
              </option>
            )}
            {opcoes.map((opcao) => (
              <option key={opcao.valor} value={opcao.valor}>
                {opcao.nome}
              </option>
            ))}
          </select>
          {gerencia && atribuiveis.isError && (
            <FalhaAoCarregar erro={atribuiveis.error} tentar={() => void atribuiveis.refetch()} />
          )}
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
                      papel: nomePerfil(convite.papel, convite.perfil),
                      situacao: t(`dojo.convites.situacoes.${convite.situacao}`),
                      criado: datas.instante(convite.criado_em),
                      expira: datas.instante(convite.expira_em),
                    })}
                  </p>
                  {convite.pode_revogar && (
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
