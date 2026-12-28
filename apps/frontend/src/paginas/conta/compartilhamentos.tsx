import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { dojosDoPerfil, temPermissao, type DojoDoPerfil } from "../../dojos";
import { campo, useEnvio } from "../../formulario";
import { useNomeGraduacao } from "../../graduacao";

type Compartilhamento = components["schemas"]["CompartilhamentoSaida"];

function Pessoa({ item }: { item: Compartilhamento }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const nomeGraduacao = useNomeGraduacao();
  return (
    <>
      <p className="font-medium">
        {item.pessoa.graduacao === null
          ? item.pessoa.nome
          : t("conta.compartilhamentos.pessoa", {
              nome: item.pessoa.nome,
              graduacao: nomeGraduacao(item.pessoa.graduacao),
            })}
      </p>
      <p className="text-texto-suave">
        {t(item.videos ? "conta.compartilhamentos.com_videos" : "conta.compartilhamentos.sem_videos", {
          data: datas.instante(item.concedido_em),
        })}
      </p>
      {item.revogado_em !== null && (
        <p className="text-texto-suave">
          {t("conta.compartilhamentos.revogado_em", { data: datas.instante(item.revogado_em) })}
        </p>
      )}
    </>
  );
}

function Concedidos({ dojo }: { dojo: DojoDoPerfil }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const idVideos = useId();
  const { erro, enviando, enviar } = useEnvio();
  const chave = ["compartilhamentos", dojo.id];
  const caminho = { params: { path: { dojo_id: dojo.id } } };
  const lista = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/dojos/{dojo_id}/compartilhamentos", { ...caminho, signal })),
  });

  const conceder = async (dados: FormData, formulario: HTMLFormElement) => {
    await exigir(
      cliente.POST("/api/v1/dojos/{dojo_id}/compartilhamentos", {
        ...caminho,
        body: { destinatario_email: campo(dados, "email").trim(), videos: dados.get("videos") === "sim" },
      }),
    );
    formulario.reset();
    await consultas.invalidateQueries({ queryKey: chave });
  };

  return (
    <section aria-label={dojo.nome} className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-4">
      <h2 className="text-lg font-bold">{dojo.nome}</h2>
      <form
        className="flex flex-col gap-3"
        onSubmit={(evento) => {
          const formulario = evento.currentTarget;
          enviar((dados) => conceder(dados, formulario))(evento);
        }}
      >
        <Campo rotulo={t("conta.compartilhamentos.email")} name="email" type="email" required maxLength={320} />
        <div className="flex items-center gap-2">
          <input id={idVideos} name="videos" value="sim" type="checkbox" />
          <label htmlFor={idVideos} className="text-sm">
            {t("conta.compartilhamentos.videos")}
          </label>
        </div>
        <Alerta>{erro}</Alerta>
        <div>
          <Botao type="submit" disabled={enviando}>
            {t("conta.compartilhamentos.conceder")}
          </Botao>
        </div>
      </form>
      {lista.isPending ? (
        <Carregando />
      ) : lista.isError ? (
        <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />
      ) : lista.data.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("conta.compartilhamentos.nenhum")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {lista.data.map((item) => (
            <li key={item.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
              <Pessoa item={item} />
              {item.revogado_em === null && (
                <div>
                  <Confirmar
                    rotulo={t("conta.compartilhamentos.revogar")}
                    titulo={t("conta.compartilhamentos.revogar_titulo", { nome: item.pessoa.nome })}
                    texto={t("conta.compartilhamentos.revogar_texto")}
                    acao={async () => {
                      await exigir(
                        cliente.DELETE("/api/v1/dojos/{dojo_id}/compartilhamentos/{compartilhamento_id}", {
                          params: { path: { dojo_id: dojo.id, compartilhamento_id: item.id } },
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
  );
}

function Recebidos({ dojo }: { dojo: DojoDoPerfil }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const lista = useQuery({
    queryKey: ["compartilhamentos-recebidos", dojo.id],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/compartilhamentos/recebidos", {
          params: { path: { dojo_id: dojo.id } },
          signal,
        }),
      ),
  });
  return (
    <section aria-label={dojo.nome} className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-4">
      <h3 className="font-bold">{dojo.nome}</h3>
      {lista.isPending ? (
        <Carregando />
      ) : lista.isError ? (
        <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />
      ) : lista.data.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("conta.compartilhamentos.nenhum_recebido")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {lista.data.map((item) => (
            <li key={item.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
              <Pessoa item={item} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/**
 * Compartilhamentos (decisão BB6): o kendoca concede a leitura pelo e-mail do professor ou gestor, com os vídeos
 * desligados por padrão, e revoga; professor e gestor veem os recebidos, se puderem ver análises (#281, etapa 4b).
 */
export function CompartilhamentosConta() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  if (perfil === undefined) {
    return null;
  }
  const comoKendoca = dojosDoPerfil(perfil, ["kendoca"]);
  const comoProfessor = dojosDoPerfil(perfil, ["professor", "gestor"]);
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-texto-suave">{t("conta.compartilhamentos.texto")}</p>
      {comoKendoca.length === 0 && comoProfessor.length === 0 && (
        <p className="text-texto-suave">{t("conta.compartilhamentos.sem_dojo")}</p>
      )}
      {comoKendoca.map((dojo) => (
        <Concedidos key={dojo.id} dojo={dojo} />
      ))}
      {comoProfessor.length > 0 && (
        <>
          <h2 className="text-lg font-bold">{t("conta.compartilhamentos.recebidos")}</h2>
          {comoProfessor.map((dojo) =>
            temPermissao(perfil, dojo.id, "ver_analises") ? (
              <Recebidos key={dojo.id} dojo={dojo} />
            ) : (
              <section
                key={dojo.id}
                aria-label={dojo.nome}
                className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-4"
              >
                <h3 className="font-bold">{dojo.nome}</h3>
                <SemFuncao desligada />
              </section>
            ),
          )}
        </>
      )}
    </div>
  );
}
