import { Botao } from "@senpai/ui";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type ComponentProps } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { CHAVE_PERFIL, usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { AcoesDaConta } from "../../componentes/acoes-da-conta";
import { Campo } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { Celula, Etiqueta, Linha, Tabela } from "../../componentes/tabela";
import { useDatas } from "../../datas";
import { useNomeGraduacao } from "../../graduacao";

type Conta = components["schemas"]["ContaPlataformaSaida"];

const TAMANHO = 50;
/** O máximo que a API entrega numa página: o filtro mostra os dojos mais recentes (CV8). */
const MAXIMO_DE_DOJOS = 100;
const CHAVE = ["admin", "contas"] as const;
/** As excluídas estão anonimizadas e não vêm na lista. */
const SITUACOES = [
  "ativa",
  "pendente_email",
  "pendente_responsavel",
  "suspensa",
  "suspensa_responsavel",
  "exclusao_pendente",
] as const satisfies readonly Conta["situacao"][];
const SEM_DOJO = "sem";

interface Filtros {
  busca: string;
  situacao: (typeof SITUACOES)[number] | "";
  /** O id de um dojo, `SEM_DOJO` ou vazio, para qualquer um. */
  dojo: string;
}
const SEM_FILTROS: Filtros = { busca: "", situacao: "", dojo: "" };

function consulta({ busca, situacao, dojo }: Filtros) {
  return {
    ...(busca === "" ? {} : { busca }),
    ...(situacao === "" ? {} : { situacao }),
    ...(dojo === "" ? {} : dojo === SEM_DOJO ? { sem_dojo: true } : { dojo_id: dojo }),
  };
}

function Selecao({ rotulo, ...props }: ComponentProps<"select"> & { rotulo: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {rotulo}
      </label>
      <select
        id={id}
        className="h-10 rounded-md border border-borda bg-superficie px-2 text-sm text-texto"
        {...props}
      />
    </div>
  );
}

/**
 * Busca e filtros (CV3 e CV4): só valem ao enviar, porque cada consulta fica na auditoria, e não vão para o endereço
 * da página, para um e-mail não ficar no histórico do navegador.
 */
function Busca({ aplicar }: { aplicar: (filtros: Filtros) => void }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const [filtros, setFiltros] = useState(SEM_FILTROS);
  const dojos = useQuery({
    queryKey: ["admin", "dojos", "opcoes"],
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/admin/dojos", { params: { query: { limite: MAXIMO_DE_DOJOS } }, signal })),
  });
  const mudar = (parte: Partial<Filtros>) => {
    setFiltros({ ...filtros, ...parte });
  };
  return (
    <form
      role="search"
      className="flex flex-wrap items-end gap-3"
      onSubmit={(evento) => {
        evento.preventDefault();
        aplicar({ ...filtros, busca: filtros.busca.trim() });
      }}
    >
      <Campo
        rotulo={t("contas.busca")}
        type="search"
        autoComplete="off"
        maxLength={320}
        value={filtros.busca}
        onChange={(evento) => {
          mudar({ busca: evento.target.value });
        }}
      />
      <Selecao
        rotulo={t("contas.situacao")}
        value={filtros.situacao}
        onChange={(evento) => {
          mudar({ situacao: evento.target.value as Filtros["situacao"] });
        }}
      >
        <option value="">{t("contas.qualquer_situacao")}</option>
        {SITUACOES.map((situacao) => (
          <option key={situacao} value={situacao}>
            {t(`dojo.membros.situacoes.${situacao}`)}
          </option>
        ))}
      </Selecao>
      <Selecao
        rotulo={t("contas.dojo")}
        value={filtros.dojo}
        onChange={(evento) => {
          mudar({ dojo: evento.target.value });
        }}
      >
        <option value="">{t("contas.qualquer_dojo")}</option>
        <option value={SEM_DOJO}>{t("contas.sem_dojo")}</option>
        {dojos.data?.map((dojo) => (
          <option key={dojo.id} value={dojo.id}>
            {dojo.nome}
          </option>
        ))}
      </Selecao>
      <Botao type="submit">{t("contas.buscar")}</Botao>
      <Botao
        type="button"
        variante="contorno"
        onClick={() => {
          setFiltros(SEM_FILTROS);
          aplicar(SEM_FILTROS);
        }}
      >
        {t("contas.limpar")}
      </Botao>
      {dojos.isError && <p className="w-full text-sm text-texto-suave">{t("contas.dojos_falha")}</p>}
    </form>
  );
}

function LinhaDaConta({ conta, recarregar }: { conta: Conta; recarregar: () => Promise<void> }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const nomeGraduacao = useNomeGraduacao();
  return (
    <Linha>
      <Celula principal>
        <span className="flex flex-wrap items-center gap-1.5">
          {conta.nome}
          {conta.administrador && <Etiqueta>{t("contas.administrador")}</Etiqueta>}
          {conta.menor && <Etiqueta>{t("contas.menor")}</Etiqueta>}
        </span>
        <span className="block font-normal break-all text-texto-suave">{conta.email}</span>
      </Celula>
      <Celula rotulo={t("contas.situacao")}>{t(`dojo.membros.situacoes.${conta.situacao}`)}</Celula>
      <Celula rotulo={t("contas.dojos")}>
        {conta.dojos.length === 0 ? (
          <span className="text-texto-suave">{t("contas.sem_dojo")}</span>
        ) : (
          <ul className="max-lg:inline">
            {conta.dojos.map((dojo) => (
              <li key={dojo.id}>
                <Link to={`/dojo/${dojo.id}`} className="underline">
                  {dojo.nome}
                </Link>{" "}
                <span className="text-texto-suave">{dojo.papeis.map((papel) => t(`papeis.${papel}`)).join(", ")}</span>
              </li>
            ))}
          </ul>
        )}
      </Celula>
      <Celula rotulo={t("contas.graduacao")}>{nomeGraduacao(conta.graduacao)}</Celula>
      <Celula rotulo={t("contas.criada_em")}>{datas.dia(conta.criado_em)}</Celula>
      <Celula rotulo={t("contas.mfa")}>{conta.mfa_ativo ? t("contas.mfa_ativa") : t("contas.mfa_inativa")}</Celula>
      <Celula>
        {/* A própria conta e a de outro administrador, o servidor recusa (CV5). */}
        {!conta.administrador && (
          <AcoesDaConta
            nome={conta.nome}
            usuarioId={conta.id}
            situacao={conta.situacao}
            mfaAtivo={conta.mfa_ativo}
            recarregar={recarregar}
          />
        )}
      </Celula>
    </Linha>
  );
}

function ListaDeContas() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const [filtros, setFiltros] = useState(SEM_FILTROS);
  const chave = [...CHAVE, filtros];
  const contas = useInfiniteQuery({
    queryKey: chave,
    initialPageParam: null as { antes: string; antes_id: string } | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/contas", {
          params: { query: { limite: TAMANHO, ...consulta(filtros), ...(pageParam ?? {}) } },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => {
      const ultima = pagina.at(-1);
      return pagina.length < TAMANHO || ultima === undefined ? null : { antes: ultima.criado_em, antes_id: ultima.id };
    },
  });
  const lista = contas.data?.pages.flat() ?? [];
  const recarregar = async () => {
    await consultas.invalidateQueries({ queryKey: CHAVE });
    await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
  };
  return (
    <>
      <Busca
        aplicar={(novos) => {
          setFiltros(novos);
        }}
      />
      {contas.isPending ? (
        <Carregando />
      ) : contas.isError ? (
        <FalhaAoCarregar erro={contas.error} tentar={() => void contas.refetch()} />
      ) : (
        <>
          <p role="status" className="text-sm text-texto-suave">
            {lista.length === 0
              ? t("contas.vazio")
              : t(contas.hasNextPage ? "contas.mostradas_ha_mais" : "contas.mostradas", { total: lista.length })}
          </p>
          {lista.length > 0 && (
            <Tabela
              rotulo={t("contas.titulo")}
              colunas={[
                t("contas.pessoa"),
                t("contas.situacao"),
                t("contas.dojos"),
                t("contas.graduacao"),
                t("contas.criada_em"),
                t("contas.mfa"),
                t("contas.acoes"),
              ]}
            >
              {lista.map((conta) => (
                <LinhaDaConta key={conta.id} conta={conta} recarregar={recarregar} />
              ))}
            </Tabela>
          )}
          {contas.hasNextPage && (
            <div>
              <Botao
                type="button"
                variante="contorno"
                disabled={contas.isFetchingNextPage}
                onClick={() => void contas.fetchNextPage()}
              >
                {t("contas.mais")}
              </Botao>
            </div>
          )}
        </>
      )}
    </>
  );
}

/** Contas da plataforma (#281, etapa 2b; CT1 e CV1 a CV8), só para o administrador. A autorização é do backend. */
export function AdminContas() {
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
        <h1 className="text-2xl font-bold">{t("contas.titulo")}</h1>
        <p className="text-sm text-texto-suave">{t("contas.texto_plataforma")}</p>
      </div>
      <ListaDeContas />
    </div>
  );
}
