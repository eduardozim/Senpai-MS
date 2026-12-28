import { Botao } from "@senpai/ui";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import ACOES from "../../acoes-da-auditoria.json";
import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Campo } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { Selecao } from "../../componentes/selecao";
import { Celula, Linha, Tabela } from "../../componentes/tabela";
import { useDatas } from "../../datas";
import PERFIS_DO_SISTEMA from "../../perfis-do-sistema.json";

type Registro = components["schemas"]["AuditoriaPlataformaSaida"];
type Grupo = keyof typeof ACOES;

const TAMANHO = 50;
/** O máximo que a API entrega numa página: o filtro mostra os dojos mais recentes. */
const MAXIMO_DE_DOJOS = 100;
const GRUPOS = Object.keys(ACOES) as Grupo[];
const SEM_DOJO = "sem";
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

interface Filtros {
  desde: string;
  ate: string;
  grupo: Grupo | "";
  acao: string;
  /** O id de um dojo, `SEM_DOJO` ou vazio, para qualquer um. */
  dojo: string;
}
const SEM_FILTROS: Filtros = { desde: "", ate: "", grupo: "", acao: "", dojo: "" };

/** Início do dia local em ISO; `seguinte` dá o início do dia seguinte (o `ate` da API é exclusivo). */
function inicioDoDia(data: string, seguinte = false): string {
  const dia = new Date(`${data}T00:00:00`);
  if (seguinte) {
    dia.setDate(dia.getDate() + 1);
  }
  return dia.toISOString();
}

function consulta({ desde, ate, grupo, acao, dojo }: Filtros, pessoa: string | null) {
  return {
    ...(desde === "" ? {} : { desde: inicioDoDia(desde) }),
    ...(ate === "" ? {} : { ate: inicioDoDia(ate, true) }),
    ...(grupo === "" ? {} : { grupo }),
    ...(acao === "" ? {} : { acao }),
    ...(dojo === "" ? {} : dojo === SEM_DOJO ? { sem_dojo: true } : { dojo_id: dojo }),
    ...(pessoa === null ? {} : { pessoa_id: pessoa }),
  };
}

/** Os filtros só valem em "Filtrar", porque cada consulta também fica na auditoria (AU5, AU7 e AV4). */
function Busca({ iniciais, aplicar }: { iniciais: Filtros; aplicar: (filtros: Filtros) => void }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const [filtros, setFiltros] = useState(iniciais);
  const dojos = useQuery({
    queryKey: ["admin", "dojos", "opcoes"],
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/admin/dojos", { params: { query: { limite: MAXIMO_DE_DOJOS } }, signal })),
  });
  const mudar = (parte: Partial<Filtros>) => {
    setFiltros({ ...filtros, ...parte });
  };
  const foraDaLista =
    filtros.dojo !== "" && filtros.dojo !== SEM_DOJO && !dojos.data?.some((dojo) => dojo.id === filtros.dojo);
  return (
    <form
      role="search"
      className="flex flex-wrap items-end gap-3"
      onSubmit={(evento) => {
        evento.preventDefault();
        aplicar(filtros);
      }}
    >
      <Campo
        rotulo={t("auditoria.desde")}
        type="date"
        value={filtros.desde}
        onChange={(evento) => {
          mudar({ desde: evento.target.value });
        }}
      />
      <Campo
        rotulo={t("auditoria.ate")}
        type="date"
        value={filtros.ate}
        onChange={(evento) => {
          mudar({ ate: evento.target.value });
        }}
      />
      <Selecao
        rotulo={t("auditoria.grupo")}
        value={filtros.grupo}
        onChange={(evento) => {
          const grupo = evento.target.value as Filtros["grupo"];
          // A ação de outro grupo sairia da lista e deixaria a consulta sempre vazia.
          const cabe = grupo === "" || ACOES[grupo].includes(filtros.acao);
          mudar({ grupo, acao: cabe ? filtros.acao : "" });
        }}
      >
        <option value="">{t("auditoria.qualquer_grupo")}</option>
        {GRUPOS.map((grupo) => (
          <option key={grupo} value={grupo}>
            {t(`auditoria.grupos.${grupo}`)}
          </option>
        ))}
      </Selecao>
      <Selecao
        rotulo={t("auditoria.acao")}
        value={filtros.acao}
        onChange={(evento) => {
          mudar({ acao: evento.target.value });
        }}
      >
        <option value="">{t("auditoria.qualquer_acao")}</option>
        {GRUPOS.filter((grupo) => filtros.grupo === "" || filtros.grupo === grupo).map((grupo) => (
          <optgroup key={grupo} label={t(`auditoria.grupos.${grupo}`)}>
            {ACOES[grupo].map((acao) => (
              <option key={acao} value={acao}>
                {t(`auditoria.acoes.${acao}`)}
              </option>
            ))}
          </optgroup>
        ))}
      </Selecao>
      <Selecao
        rotulo={t("auditoria.dojo")}
        value={filtros.dojo}
        onChange={(evento) => {
          mudar({ dojo: evento.target.value });
        }}
      >
        <option value="">{t("auditoria.qualquer_dojo")}</option>
        <option value={SEM_DOJO}>{t("auditoria.sem_dojo")}</option>
        {foraDaLista && <option value={filtros.dojo}>{t("auditoria.dojo_selecionado")}</option>}
        {dojos.data?.map((dojo) => (
          <option key={dojo.id} value={dojo.id}>
            {dojo.nome}
          </option>
        ))}
      </Selecao>
      <Botao type="submit">{t("auditoria.filtrar")}</Botao>
      <Botao
        type="button"
        variante="contorno"
        onClick={() => {
          setFiltros(SEM_FILTROS);
          aplicar(SEM_FILTROS);
        }}
      >
        {t("auditoria.limpar")}
      </Botao>
      {dojos.isError && <p className="w-full text-sm text-texto-suave">{t("auditoria.dojos_falha")}</p>}
    </form>
  );
}

/** A permissão mudou em qual perfil: o registro leva só o identificador dele (PT9). */
function perfilDaPermissao({ alvo_tipo: tipo, alvo_id: id }: Registro): string | null {
  return tipo?.startsWith("permissao_") === true
    ? (Object.entries(PERFIS_DO_SISTEMA).find(([, perfil]) => perfil === id)?.[0] ?? null)
    : null;
}

function LinhaDoRegistro({ registro }: { registro: Registro }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const { alvo_tipo: tipo } = registro;
  const perfil = perfilDaPermissao(registro);
  const alvo = tipo === null ? "" : t(`auditoria.alvos.${tipo}`, { defaultValue: tipo });
  return (
    <Linha>
      <Celula rotulo={t("auditoria.quando")}>{datas.instante(registro.em)}</Celula>
      <Celula principal>{t(`auditoria.acoes.${registro.acao}`, { defaultValue: registro.acao })}</Celula>
      <Celula rotulo={t("auditoria.quem")}>
        {registro.ator_nome ?? <span className="text-texto-suave">{t("auditoria.sem_autor")}</span>}
      </Celula>
      <Celula rotulo={t("auditoria.dojo")}>
        {registro.dojo_nome ?? <span className="text-texto-suave">{t("auditoria.sem_dojo")}</span>}
      </Celula>
      <Celula rotulo={t("auditoria.alvo")}>
        {registro.alvo_nome ?? (
          <span className="text-texto-suave">
            {tipo === null
              ? t("auditoria.sem_alvo")
              : tipo === "usuario" && registro.alvo_id !== null
                ? t("auditoria.conta_sem_nome")
                : perfil === null
                  ? alvo
                  : t("auditoria.alvo_do_perfil", { alvo, perfil: t(`perfis.perfis.${perfil}`) })}
          </span>
        )}
      </Celula>
    </Linha>
  );
}

/** O nome vem dos próprios registros: o endereço leva só o identificador da conta (AV5). */
function nomeDaPessoa(lista: Registro[], pessoa: string): string | null {
  for (const registro of lista) {
    if (registro.ator_id === pessoa && registro.ator_nome !== null) {
      return registro.ator_nome;
    }
    if (registro.alvo_tipo === "usuario" && registro.alvo_id === pessoa && registro.alvo_nome !== null) {
      return registro.alvo_nome;
    }
  }
  return null;
}

function Trilha() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const [endereco, setEndereco] = useSearchParams();
  const doEndereco = (nome: string) => {
    const valor = endereco.get(nome);
    return valor !== null && UUID.test(valor) ? valor.toLowerCase() : null;
  };
  const pessoa = doEndereco("pessoa");
  const [filtros, setFiltros] = useState<Filtros>({ ...SEM_FILTROS, dojo: doEndereco("dojo") ?? "" });
  const registros = useInfiniteQuery({
    queryKey: ["admin", "auditoria", filtros, pessoa],
    initialPageParam: null as { antes: string; antes_id: string } | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/auditoria", {
          params: { query: { limite: TAMANHO, ...consulta(filtros, pessoa), ...(pageParam ?? {}) } },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => {
      const ultimo = pagina.at(-1);
      return pagina.length < TAMANHO || ultimo === undefined ? null : { antes: ultimo.em, antes_id: ultimo.id };
    },
  });
  const lista = registros.data?.pages.flat() ?? [];
  const nome = pessoa === null ? null : nomeDaPessoa(lista, pessoa);
  return (
    <>
      <Busca
        iniciais={filtros}
        aplicar={(novos) => {
          setFiltros(novos);
          // O dojo do endereço só vale na chegada; depois, quem manda é o filtro da tela.
          setEndereco(pessoa === null ? {} : { pessoa }, { replace: true });
        }}
      />
      {pessoa !== null && (
        <div className="flex flex-wrap items-center gap-3 rounded-md border border-borda p-3 text-sm">
          <p>{nome === null ? t("auditoria.pessoa_sem_nome") : t("auditoria.pessoa", { nome })}</p>
          <Botao
            type="button"
            variante="contorno"
            onClick={() => {
              setEndereco({}, { replace: true });
            }}
          >
            {t("auditoria.retirar_pessoa")}
          </Botao>
        </div>
      )}
      {registros.isPending ? (
        <Carregando />
      ) : registros.isError ? (
        <FalhaAoCarregar erro={registros.error} tentar={() => void registros.refetch()} />
      ) : (
        <>
          <p role="status" className="text-sm text-texto-suave">
            {lista.length === 0
              ? t("auditoria.vazio")
              : t(registros.hasNextPage ? "auditoria.mostrados_ha_mais" : "auditoria.mostrados", {
                  total: lista.length,
                })}
          </p>
          {lista.length > 0 && (
            <Tabela
              rotulo={t("auditoria.titulo")}
              colunas={[
                t("auditoria.quando"),
                t("auditoria.acao"),
                t("auditoria.quem"),
                t("auditoria.dojo"),
                t("auditoria.alvo"),
              ]}
            >
              {lista.map((registro) => (
                <LinhaDoRegistro key={registro.id} registro={registro} />
              ))}
            </Tabela>
          )}
          {registros.hasNextPage && (
            <div>
              <Botao
                type="button"
                variante="contorno"
                disabled={registros.isFetchingNextPage}
                onClick={() => void registros.fetchNextPage()}
              >
                {t("acoes.carregar_mais")}
              </Botao>
            </div>
          )}
        </>
      )}
    </>
  );
}

/** Auditoria da plataforma (#281, etapa 3b; AU1 a AU9 e AV1 a AV7), só para o administrador e só leitura. */
export function AdminAuditoria() {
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
        <h1 className="text-2xl font-bold">{t("auditoria.titulo")}</h1>
        <p className="text-sm text-texto-suave">{t("auditoria.texto")}</p>
      </div>
      <Trilha />
    </div>
  );
}
