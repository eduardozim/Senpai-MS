import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { useDojo } from "../dojo/layout";
import { EscolherAluno } from "./aluno";
import { AreaDeTexto } from "./area-de-texto";

type Meta = components["schemas"]["MetaSaida"];

function ListaDeMetas({ kendocaId, professor }: { kendocaId: string | null; professor: boolean }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const { dojo } = useDojo();
  const { data: perfil } = usePerfil();
  const chave = ["metas", dojo.id, kendocaId];
  const metas = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/metas", {
          params: { path: { dojo_id: dojo.id }, query: { kendoca_id: kendocaId } },
          signal,
        }),
      ),
  });

  const encerrar = (meta: Meta, situacao: "concluida" | "cancelada") => async () => {
    await exigir(
      cliente.PATCH("/api/v1/dojos/{dojo_id}/metas/{meta_id}", {
        params: { path: { dojo_id: dojo.id, meta_id: meta.id } },
        body: { situacao },
      }),
    );
    await consultas.invalidateQueries({ queryKey: chave });
  };

  if (metas.isPending) {
    return <Carregando />;
  }
  if (metas.isError) {
    return <FalhaAoCarregar erro={metas.error} tentar={() => void metas.refetch()} />;
  }
  if (metas.data.length === 0) {
    return <p className="text-sm text-texto-suave">{t("ensino.metas.vazio")}</p>;
  }
  return (
    <ul className="flex flex-col gap-2">
      {metas.data.map((meta) => (
        <li key={meta.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
          <p className="font-medium">{meta.titulo}</p>
          {meta.descricao !== null && <p className="whitespace-pre-line">{meta.descricao}</p>}
          <p className="text-texto-suave">
            {t("ensino.metas.item", {
              professor: meta.professor_nome,
              situacao: t(`ensino.metas.situacoes.${meta.situacao}`),
              criada: datas.dia(meta.criada_em),
            })}
          </p>
          {meta.prazo !== null && (
            <p className="text-texto-suave">
              {t("ensino.metas.prazo_item", { data: datas.dia(`${meta.prazo}T12:00:00`) })}
            </p>
          )}
          {professor && meta.situacao === "aberta" && meta.professor_id === perfil?.id && (
            <div className="flex gap-2">
              <Confirmar
                rotulo={t("ensino.metas.concluir")}
                titulo={t("ensino.metas.concluir_titulo", { titulo: meta.titulo })}
                texto={t("ensino.metas.encerrar_texto")}
                acao={encerrar(meta, "concluida")}
              />
              <Confirmar
                rotulo={t("ensino.metas.cancelar")}
                titulo={t("ensino.metas.cancelar_titulo", { titulo: meta.titulo })}
                texto={t("ensino.metas.encerrar_texto")}
                acao={encerrar(meta, "cancelada")}
              />
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

function NovaMeta({ kendocaId }: { kendocaId: string }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const { dojo } = useDojo();
  const { erro, enviando, enviar } = useEnvio();

  const criar = async (dados: FormData, formulario: HTMLFormElement) => {
    const descricao = campo(dados, "descricao").trim();
    const prazo = campo(dados, "prazo");
    await exigir(
      cliente.POST("/api/v1/dojos/{dojo_id}/kendocas/{kendoca_id}/metas", {
        params: { path: { dojo_id: dojo.id, kendoca_id: kendocaId } },
        body: {
          titulo: campo(dados, "titulo").trim(),
          descricao: descricao === "" ? null : descricao,
          prazo: prazo === "" ? null : prazo,
        },
      }),
    );
    formulario.reset();
    await consultas.invalidateQueries({ queryKey: ["metas", dojo.id, kendocaId] });
  };

  return (
    <form
      className="flex max-w-md flex-col gap-3"
      onSubmit={(evento) => {
        const formulario = evento.currentTarget;
        enviar((dados) => criar(dados, formulario))(evento);
      }}
    >
      <h3 className="font-bold">{t("ensino.metas.nova")}</h3>
      <Campo rotulo={t("ensino.titulo")} name="titulo" required maxLength={200} />
      <AreaDeTexto rotulo={t("ensino.descricao")} name="descricao" maxLength={4000} />
      <Campo rotulo={t("ensino.metas.prazo")} name="prazo" type="date" />
      <Alerta>{erro}</Alerta>
      <div>
        <Botao type="submit" disabled={enviando}>
          {t("ensino.metas.criar")}
        </Botao>
      </div>
    </form>
  );
}

/**
 * Metas (decisão BB11): o kendoca vê as próprias; professor e gestor veem as do aluno que compartilhou com eles; só o
 * professor cria e, enquanto o compartilhamento valer, conclui ou cancela as que criou. As duas
 * coisas dependem das permissões do perfil (#281, etapa 4b); as próprias metas do kendoca, não.
 */
export function MetasDojo() {
  const { t } = useTranslation();
  const { dojo, papeis, pode, desligada } = useDojo();
  const [aluno, setAluno] = useState("");
  const professor = pode("escrever_metas");
  const leAlunos = pode("ver_analises");
  if (!papeis.includes("kendoca") && desligada("ver_analises")) {
    return <SemFuncao desligada />;
  }
  return (
    <div className="flex flex-col gap-8">
      {papeis.includes("kendoca") && (
        <section className="flex flex-col gap-3">
          <h2 className="text-lg font-bold">{t("ensino.metas.suas")}</h2>
          <ListaDeMetas kendocaId={null} professor={false} />
        </section>
      )}
      {leAlunos && (
        <section className="flex flex-col gap-3">
          <h2 className="text-lg font-bold">{t("ensino.metas.dos_alunos")}</h2>
          <EscolherAluno dojoId={dojo.id} valor={aluno} mudar={setAluno} />
          {aluno !== "" && (
            <>
              {professor && <NovaMeta kendocaId={aluno} />}
              <ListaDeMetas key={aluno} kendocaId={aluno} professor={professor} />
            </>
          )}
        </section>
      )}
    </div>
  );
}
