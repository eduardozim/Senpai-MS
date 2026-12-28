import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { Celula, Linha, Tabela } from "../../componentes/tabela";
import { useDatas } from "../../datas";
import {
  achar,
  AVISAR,
  CHAVE,
  COLUNAS,
  GRUPOS,
  Interruptor,
  Resposta,
  TABELA,
  useNomeAcao,
  type Coluna,
  type LinhaDaTabela,
  type Perfil,
} from "./interruptor";
import { PerfisCriados } from "./perfis-criados";

/** O que está fora do padrão, antes da tabela (PT4), e o que parou para todos (PT8). */
function Resumo({ perfis }: { perfis: Perfil[] }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const nomeAcao = useNomeAcao();
  // Os perfis criados (etapa 4c) nascem com o que o administrador escolheu: não estão fora de padrão nenhum.
  const originais = perfis.filter((perfil) => perfil.sistema);
  const desligadas = originais.flatMap((perfil) =>
    perfil.permissoes.filter((item) => !item.ligada).map((item) => ({ perfil, item })),
  );
  const paradas = AVISAR.filter((permissao) => perfis.every((perfil) => achar(perfil, permissao)?.vale !== true));
  return (
    <section
      aria-label={t("perfis.resumo.titulo")}
      className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-4 text-sm"
    >
      <p role="status" className="font-medium">
        {desligadas.length === 0
          ? t("perfis.resumo.padrao")
          : t("perfis.resumo.desligadas", { count: desligadas.length })}
      </p>
      {desligadas.length > 0 && (
        <ul className="list-disc pl-5">
          {desligadas.map(({ perfil, item }) => (
            <li key={`${perfil.id}-${item.permissao}`}>
              {t(item.alterada_em === null ? "perfis.resumo.item" : "perfis.resumo.item_desde", {
                perfil: t(`perfis.perfis.${perfil.papel_base}`),
                acao: nomeAcao(item.permissao),
                data: item.alterada_em === null ? "" : datas.instante(item.alterada_em),
              })}
            </li>
          ))}
        </ul>
      )}
      {paradas.map((permissao) => (
        <p key={permissao} className="font-medium">
          {t(`perfis.ninguem.${permissao}`)}
        </p>
      ))}
    </section>
  );
}

function Tabelas({ perfis }: { perfis: Perfil[] }) {
  const { t } = useTranslation();
  const conteudo = (linha: LinhaDaTabela, coluna: Coluna) => {
    const resposta = linha.respostas[coluna];
    const perfil = perfis.find((item) => item.sistema && item.papel_base === coluna);
    if (perfil === undefined) {
      return <Resposta valor={resposta} />;
    }
    const situacao = achar(perfil, linha.permissao);
    if (situacao !== undefined) {
      return <Interruptor perfil={perfil} situacao={situacao} resposta={resposta} perfis={perfis} />;
    }
    return <Resposta valor={achar(perfil, linha.segue)?.vale === false ? "nao" : resposta} />;
  };
  return GRUPOS.map((grupo) => {
    const nome = t(`perfis.grupos.${grupo}`);
    return (
      <section key={grupo} className="flex flex-col gap-2">
        <h2 className="text-lg font-bold">{nome}</h2>
        <Tabela
          rotulo={t("perfis.tabela", { grupo: nome })}
          colunas={[t("perfis.acao"), ...COLUNAS.map((coluna) => t(`perfis.perfis.${coluna}`))]}
          fixa
        >
          {TABELA[grupo].map((linha) => (
            <Linha key={linha.id}>
              <Celula principal>{t(`perfis.acoes.${linha.id}`)}</Celula>
              {COLUNAS.map((coluna) => (
                <Celula key={coluna} rotulo={t(`perfis.perfis.${coluna}`)}>
                  {conteudo(linha, coluna)}
                </Celula>
              ))}
            </Linha>
          ))}
        </Tabela>
      </section>
    );
  });
}

function Configuracao() {
  const { cliente } = useSistema();
  const perfis = useQuery({
    queryKey: CHAVE,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/admin/perfis", { signal })),
  });
  if (perfis.isPending) {
    return <Carregando />;
  }
  if (perfis.isError) {
    return <FalhaAoCarregar erro={perfis.error} tentar={() => void perfis.refetch()} />;
  }
  return (
    <>
      <Resumo perfis={perfis.data} />
      <Tabelas perfis={perfis.data} />
      <PerfisCriados perfis={perfis.data} />
    </>
  );
}

/**
 * Perfis de usuários (#281, etapa 4), só para o administrador. A tabela é um resumo da matriz de autorização, e
 * um teste do backend confere uma com a outra. Na tabela, só as permissões do Sensei e do Gestor têm
 * interruptor, e só para tirar e devolver o que o perfil já tinha (PC2); os perfis criados ficam abaixo (PN1). Quem autoriza é o servidor.
 */
export function AdminPerfis() {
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
        <h1 className="text-2xl font-bold">{t("perfis.titulo")}</h1>
        <p className="text-sm text-texto-suave">
          {t("perfis.texto")}{" "}
          <Link to="/admin/auditoria" className="underline">
            {t("perfis.abrir_auditoria")}
          </Link>
        </p>
      </div>
      <Configuracao />
      <section className="flex flex-col gap-2 text-sm">
        <h2 className="text-lg font-bold">{t("perfis.notas.titulo")}</h2>
        <ul className="list-disc pl-5">
          <li>{t("perfis.notas.dojo")}</li>
          <li>{t("perfis.notas.fixas")}</li>
          <li>{t("perfis.notas.responsavel")}</li>
          <li>{t("perfis.notas.administrador")}</li>
        </ul>
      </section>
      <section className="flex flex-col gap-2 text-sm">
        <h2 className="text-lg font-bold">{t("perfis.trocar.titulo")}</h2>
        <ul className="list-disc pl-5">
          <li>
            {t("perfis.trocar.membros")}{" "}
            <Link to="/admin/dojos" className="underline">
              {t("perfis.trocar.abrir")}
            </Link>
          </li>
          <li>{t("perfis.trocar.administrador")}</li>
        </ul>
      </section>
    </div>
  );
}
