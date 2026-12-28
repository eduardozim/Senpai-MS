import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Minus } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { CHAVE_PERFIL, usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { Celula, Linha, Tabela } from "../../componentes/tabela";
import { useDatas } from "../../datas";
import type { Permissao } from "../../dojos";
import PERFIS from "../../perfis-de-usuario.json";

type Perfil = components["schemas"]["PerfilAcessoSaida"];
type Situacao = components["schemas"]["PermissaoSaida"];
type Grupo = keyof typeof PERFIS;

const COLUNAS = ["kendoca", "professor", "gestor", "responsavel", "administrador"] as const;
type Coluna = (typeof COLUNAS)[number];

interface LinhaDaTabela {
  id: string;
  respostas: Record<Coluna, string>;
  /** A permissão que o administrador liga e desliga nesta linha, nos perfis que a têm. */
  permissao?: string;
  /** A linha não tem interruptor próprio: vale enquanto esta permissão valer. */
  segue?: string;
}

const TABELA = PERFIS as Record<Grupo, LinhaDaTabela[]>;
const GRUPOS = Object.keys(PERFIS) as Grupo[];
/** O texto de cada permissão é o da linha dela na tabela. */
const ACAO = new Map(
  GRUPOS.flatMap((grupo) => TABELA[grupo]).flatMap((linha) =>
    linha.permissao === undefined ? [] : [[linha.permissao, linha.id] as const],
  ),
);
/** Sem estas em nenhum perfil, a função para em todos os dojos (PT8). */
const AVISAR: readonly Permissao[] = ["criar_atividades", "convidar"];
const CHAVE = ["admin", "perfis"] as const;

const achar = (perfil: Perfil, permissao: string | undefined) =>
  perfil.permissoes.find((item) => item.permissao === permissao);

function useNomeAcao() {
  const { t } = useTranslation();
  return (permissao: string) => t(`perfis.acoes.${ACAO.get(permissao) ?? permissao}`);
}

/** A resposta sempre em texto; o ícone só reforça (PU4). */
function Resposta({ valor }: { valor: string }) {
  const { t } = useTranslation();
  const negada = valor === "nao";
  const Icone = negada ? Minus : Check;
  return (
    <span className={negada ? "text-texto-suave" : "font-medium"}>
      <Icone aria-hidden="true" className="mr-1 inline size-4 align-text-bottom" />
      {t(`perfis.respostas.${valor}`)}
    </span>
  );
}

/**
 * O interruptor de uma permissão (PT1 a PT3). Nada muda sem a confirmação, que diz o efeito, o que para ou volta junto
 * e, quando for o caso, que ninguém mais fica com a função.
 */
function Interruptor({
  perfil,
  situacao,
  resposta,
  perfis,
}: {
  perfil: Perfil;
  situacao: Situacao;
  resposta: string;
  perfis: Perfil[];
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const nomeAcao = useNomeAcao();
  const { permissao, ligada, vale, exige } = situacao;
  const nome = t(`perfis.perfis.${perfil.papel_base}`);
  const acao = nomeAcao(permissao);
  const sentido = ligada ? "desligar" : "ligar";
  const dependentes = perfil.permissoes.filter((item) => item.exige === permissao && item.ligada);
  const faltaExigencia = exige !== null && achar(perfil, exige)?.vale === false;
  const ninguemMais =
    ligada &&
    AVISAR.includes(permissao) &&
    perfis.every((outro) => outro.id === perfil.id || achar(outro, permissao)?.vale !== true);
  const texto = [
    t(`perfis.efeitos.${sentido}.${perfil.papel_base}.${permissao}`),
    ...(dependentes.length === 0
      ? []
      : [t(`perfis.tambem.${sentido}`, { lista: dependentes.map((item) => nomeAcao(item.permissao)).join("; ") })]),
    ...(!ligada && faltaExigencia ? [t("perfis.so_com", { acao: nomeAcao(exige) })] : []),
    ...(ninguemMais ? [t(`perfis.ninguem.${permissao}`)] : []),
  ].join(" ");

  return (
    <span className="inline-flex flex-col gap-1 align-top">
      <span className="flex flex-wrap items-center gap-2">
        <Confirmar
          rotulo={t(`perfis.${sentido}`)}
          titulo={t(`perfis.${sentido}_titulo`, { acao, perfil: nome })}
          texto={texto}
          interruptor={{ ligado: ligada, nome: t("perfis.interruptor", { perfil: nome, acao }) }}
          acao={async () => {
            const novo = await exigir(
              cliente.PUT("/api/v1/admin/perfis/{perfil_id}/permissoes/{permissao}", {
                params: { path: { perfil_id: perfil.id, permissao } },
                body: { ligada: !ligada },
              }),
            );
            consultas.setQueryData<Perfil[]>(CHAVE, (atual) =>
              atual?.map((item) => (item.id === novo.id ? novo : item)),
            );
            // O administrador também pode ser professor ou gestor: o menu dele acompanha.
            await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
          }}
        />
        <Resposta valor={vale ? resposta : "nao"} />
      </span>
      {ligada && !vale && exige !== null && (
        <span className="text-texto-suave">{t("perfis.sem_efeito", { acao: nomeAcao(exige) })}</span>
      )}
    </span>
  );
}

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
    </>
  );
}

/**
 * Perfis de usuários (#281, etapas 4a e 4b), só para o administrador. A tabela é um resumo da matriz de autorização, e
 * um teste do backend confere uma com a outra. Só as permissões do Sensei e do Gestor têm interruptor, e só para tirar
 * e devolver o que o perfil já tinha (PC2). Quem autoriza é o servidor.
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
