import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { ErroApi, exigir } from "../../api/cliente";
import { CHAVE_PERFIL } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import { CHAVE_ATRIBUIVEIS } from "../../atribuicao";
import { Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import type { Permissao } from "../../dojos";
import { CHAVE, Interruptor, respostaDe, useNomeAcao, type Perfil } from "./interruptor";

type Origem = Perfil["papel_base"];
const ORIGENS: readonly Origem[] = ["professor", "gestor"];
const NOME_MAXIMO = 60;

/** Grava na lista o que o servidor devolveu e relê o que depende dela: as opções dos dojos e o menu da pessoa. */
function useAtualizar() {
  const consultas = useQueryClient();
  return async (mudar: (atual: Perfil[]) => Perfil[]) => {
    consultas.setQueryData<Perfil[]>(CHAVE, (atual) => (atual === undefined ? atual : mudar(atual)));
    await consultas.invalidateQueries({ queryKey: CHAVE_ATRIBUIVEIS });
    await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
  };
}

/** Criar (PN2 e PN3): tudo começa desligado, e a permissão que depende de outra avisa, sem ligar nada sozinha. */
function CriarPerfil({ perfis }: { perfis: Perfil[] }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const nomeAcao = useNomeAcao();
  const atualizar = useAtualizar();
  const id = useId();
  const [nome, setNome] = useState("");
  const [origem, setOrigem] = useState<Origem>("professor");
  const [ligadas, setLigadas] = useState<readonly Permissao[]>([]);
  const [criado, setCriado] = useState<string | null>(null);
  const permissoes = perfis.find((perfil) => perfil.sistema && perfil.papel_base === origem)?.permissoes ?? [];
  const lista = permissoes.filter((item) => ligadas.includes(item.permissao)).map((item) => nomeAcao(item.permissao));
  const limpo = nome.trim();

  return (
    <section
      aria-labelledby={`${id}-titulo`}
      className="flex max-w-2xl flex-col gap-3 rounded-lg border border-borda bg-superficie p-4"
    >
      <h3 id={`${id}-titulo`} className="font-bold">
        {t("perfis.criados.criar_titulo")}
      </h3>
      <Campo
        rotulo={t("perfis.criados.nome")}
        value={nome}
        maxLength={NOME_MAXIMO}
        autoComplete="off"
        onChange={(evento) => {
          setNome(evento.target.value);
          setCriado(null);
        }}
      />
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-origem`} className="text-sm font-medium">
          {t("perfis.criados.origem")}
        </label>
        <select
          id={`${id}-origem`}
          value={origem}
          onChange={(evento) => {
            setOrigem(evento.target.value as Origem);
            setLigadas([]);
          }}
          className="h-10 rounded-md border border-borda bg-superficie px-3 text-texto"
        >
          {ORIGENS.map((opcao) => (
            <option key={opcao} value={opcao}>
              {t(`perfis.perfis.${opcao}`)}
            </option>
          ))}
        </select>
        <p className="text-sm text-texto-suave">{t("perfis.criados.origem_texto")}</p>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("perfis.criados.permissoes")}</legend>
        {permissoes.map(({ permissao, exige }) => {
          const ligada = ligadas.includes(permissao);
          return (
            <div key={permissao} className="flex flex-col text-sm">
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  checked={ligada}
                  onChange={() => {
                    setLigadas(ligada ? ligadas.filter((outra) => outra !== permissao) : [...ligadas, permissao]);
                  }}
                  className="mt-0.5 size-4 accent-primaria"
                />
                <span>{nomeAcao(permissao)}</span>
              </label>
              {ligada && exige !== null && !ligadas.includes(exige) && (
                <span className="pl-6 text-texto-suave">{t("perfis.sem_efeito", { acao: nomeAcao(exige) })}</span>
              )}
            </div>
          );
        })}
      </fieldset>
      <div>
        <Confirmar
          rotulo={t("perfis.criados.criar")}
          titulo={t("perfis.criados.criar_confirma", { nome: limpo })}
          texto={`${
            lista.length === 0
              ? t("perfis.criados.criar_nenhuma")
              : t("perfis.criados.criar_lista", { lista: lista.join("; ") })
          } ${t("perfis.criados.criar_texto")}`}
          variante="primaria"
          desabilitado={limpo === ""}
          acao={async () => {
            const novo = await exigir(
              cliente.POST("/api/v1/admin/perfis", {
                body: { nome: limpo, papel_base: origem, permissoes: [...ligadas] },
              }),
            );
            setCriado(novo.nome);
            setNome("");
            setLigadas([]);
            await atualizar((atual) => [...atual, novo]);
          }}
        />
      </div>
      {criado !== null && (
        <p role="status" className="text-sm">
          {t("perfis.criados.criado", { nome: criado })}
        </p>
      )}
    </section>
  );
}

function CartaoDoPerfil({ perfil, perfis }: { perfil: Perfil; perfis: Perfil[] }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const nomeAcao = useNomeAcao();
  const atualizar = useAtualizar();
  const [nome, setNome] = useState(perfil.nome);
  const limpo = nome.trim();
  const emUso = perfil.pessoas > 0 || perfil.convites > 0;
  const caminho = { params: { path: { perfil_id: perfil.id } } };
  return (
    <details className="rounded-lg border border-borda bg-superficie p-4 text-sm">
      <summary className="cursor-pointer">
        <span className="font-bold">{perfil.nome}</span>{" "}
        <span className="text-texto-suave">
          {t("perfis.criados.resumo", {
            origem: t(`perfis.perfis.${perfil.papel_base}`),
            pessoas: t("perfis.criados.pessoas", { count: perfil.pessoas }),
            convites: t("perfis.criados.convites", { count: perfil.convites }),
          })}
        </span>
      </summary>
      <div className="mt-4 flex flex-col gap-4">
        <ul aria-label={t("perfis.criados.permissoes_de", { nome: perfil.nome })} className="flex flex-col gap-3">
          {perfil.permissoes.map((situacao) => (
            <li key={situacao.permissao} className="flex flex-wrap items-start justify-between gap-2">
              <span>{nomeAcao(situacao.permissao)}</span>
              <Interruptor
                perfil={perfil}
                situacao={situacao}
                resposta={respostaDe(perfil.papel_base, situacao.permissao)}
                perfis={perfis}
              />
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap items-end gap-2 border-t border-borda pt-4">
          <Campo
            rotulo={t("perfis.criados.novo_nome", { nome: perfil.nome })}
            value={nome}
            maxLength={NOME_MAXIMO}
            autoComplete="off"
            onChange={(evento) => {
              setNome(evento.target.value);
            }}
          />
          <Confirmar
            rotulo={t("perfis.criados.renomear")}
            titulo={t("perfis.criados.renomear_titulo", { antigo: perfil.nome, novo: limpo })}
            texto={t("perfis.criados.renomear_texto")}
            desabilitado={limpo === "" || limpo === perfil.nome}
            acao={async () => {
              const novo = await exigir(
                cliente.PATCH("/api/v1/admin/perfis/{perfil_id}", { ...caminho, body: { nome: limpo } }),
              );
              setNome(novo.nome);
              await atualizar((atual) => atual.map((item) => (item.id === novo.id ? novo : item)));
            }}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Confirmar
            rotulo={t("perfis.criados.excluir")}
            titulo={t("perfis.criados.excluir_titulo", { nome: perfil.nome })}
            texto={t("perfis.criados.excluir_texto")}
            desabilitado={emUso}
            acao={async () => {
              try {
                await exigir(cliente.DELETE("/api/v1/admin/perfis/{perfil_id}", caminho));
              } catch (falha) {
                if (falha instanceof ErroApi && falha.codigo === "perfil-em-uso") {
                  // Alguém o recebeu com a tela aberta: relê as contagens, que desabilitam o botão.
                  void consultas.invalidateQueries({ queryKey: CHAVE });
                }
                throw falha;
              }
              await atualizar((atual) => atual.filter((item) => item.id !== perfil.id));
            }}
          />
          {emUso && <span>{t("perfis.criados.em_uso")}</span>}
        </div>
      </div>
    </details>
  );
}

/** Os perfis que o administrador criou (#281, etapa 4c-2; PN1 a PN4). */
export function PerfisCriados({ perfis }: { perfis: Perfil[] }) {
  const { t } = useTranslation();
  const id = useId();
  const criados = perfis.filter((perfil) => !perfil.sistema);
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-lg font-bold">
        {t("perfis.criados.titulo")}
      </h2>
      <p className="text-sm text-texto-suave">{t("perfis.criados.texto")}</p>
      {criados.length === 0 ? (
        <p className="text-sm">{t("perfis.criados.vazio")}</p>
      ) : (
        criados.map((perfil) => <CartaoDoPerfil key={perfil.id} perfil={perfil} perfis={perfis} />)
      )}
      <CriarPerfil perfis={perfis} />
    </section>
  );
}
