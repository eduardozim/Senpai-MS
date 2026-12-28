import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { CHAVE_PERFIL, usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { AcoesDaConta } from "../../componentes/acoes-da-conta";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { Alerta } from "../../componentes/campo";
import { useDatas } from "../../datas";
import { PAPEIS } from "../../dojos";
import { useEnvio } from "../../formulario";
import { GRADUACOES, useNomeGraduacao, type Graduacao } from "../../graduacao";
import { useDojo } from "./layout";

type Membro = components["schemas"]["MembroSaida"];

/**
 * Graduação do membro (#173, ADR 0014), só para o gestor e o administrador: a lista fechada, mais "não informada".
 * O gestor atribui a de qualquer membro do dojo, inclusive a própria.
 */
function GraduacaoDoMembro({
  nome,
  usuarioId,
  graduacao,
  recarregar,
}: {
  nome: string;
  usuarioId: string;
  graduacao: Graduacao | null;
  recarregar: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo } = useDojo();
  const nomeGraduacao = useNomeGraduacao();
  const { erro, enviando, executar } = useEnvio();
  const id = useId();
  const [valor, setValor] = useState<Graduacao | "">(graduacao ?? "");
  const [salvo, setSalvo] = useState(false);
  const salvar = () =>
    executar(async () => {
      setSalvo(false);
      await exigir(
        cliente.PUT("/api/v1/dojos/{dojo_id}/membros/{usuario_id}/graduacao", {
          params: { path: { dojo_id: dojo.id, usuario_id: usuarioId } },
          body: { graduacao: valor === "" ? null : valor },
        }),
      );
      setSalvo(true);
      await recarregar();
    });
  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={id} className="sr-only">
          {t("dojo.membros.graduacao", { nome })}
        </label>
        <select
          id={id}
          value={valor}
          onChange={(evento) => {
            setSalvo(false);
            setValor(evento.target.value as Graduacao | "");
          }}
          className="h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-texto"
        >
          <option value="">{nomeGraduacao(null)}</option>
          {GRADUACOES.map((opcao) => (
            <option key={opcao} value={opcao}>
              {nomeGraduacao(opcao)}
            </option>
          ))}
        </select>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          disabled={enviando || valor === (graduacao ?? "")}
          onClick={() => void salvar()}
        >
          {t("dojo.membros.salvar_graduacao")}
        </Botao>
      </div>
      <Alerta>{erro}</Alerta>
      {salvo && (
        <p role="status" className="text-sm">
          {t("dojo.membros.graduacao_salva", { nome })}
        </p>
      )}
    </div>
  );
}

function AcoesDoMembro({
  membro,
  recarregar,
}: {
  membro: Membro & { vinculo_id: string };
  recarregar: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo } = useDojo();
  const id = useId();
  const [papel, setPapel] = useState(membro.papel);
  const caminho = { params: { path: { dojo_id: dojo.id, vinculo_id: membro.vinculo_id } } };
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor={id} className="sr-only">
        {t("dojo.membros.novo_papel", { nome: membro.nome })}
      </label>
      <select
        id={id}
        value={papel}
        onChange={(evento) => {
          setPapel(evento.target.value as (typeof PAPEIS)[number]);
        }}
        className="h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-texto"
      >
        {PAPEIS.map((opcao) => (
          <option key={opcao} value={opcao}>
            {t(`papeis.${opcao}`)}
          </option>
        ))}
      </select>
      <Confirmar
        rotulo={t("dojo.membros.trocar")}
        titulo={t("dojo.membros.trocar_titulo", { nome: membro.nome, papel: t(`papeis.${papel}`) })}
        texto={t("dojo.membros.trocar_texto")}
        desabilitado={papel === membro.papel}
        acao={async () => {
          await exigir(
            cliente.PATCH("/api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}", {
              ...caminho,
              body: { papel },
            }),
          );
          await recarregar();
        }}
      />
      <Confirmar
        rotulo={t("dojo.membros.encerrar")}
        titulo={t("dojo.membros.encerrar_titulo", { nome: membro.nome })}
        texto={t("dojo.membros.encerrar_texto")}
        acao={async () => {
          await exigir(cliente.DELETE("/api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}", caminho));
          await recarregar();
        }}
      />
    </div>
  );
}

/**
 * Membros ativos (decisão BB10). O professor vê nome e graduação; gestor e administrador veem também os metadados
 * e trocam o papel (o servidor encerra o vínculo e cria outro) ou encerram o vínculo, sempre com confirmação. Depende
 * das permissões "ver_membros" e "gerir_membros" (#281, etapa 4b): sem a segunda, a lista é só leitura.
 */
export function MembrosDojo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const nomeGraduacao = useNomeGraduacao();
  const { dojo, gere, pode, desligada } = useDojo();
  const gerencia = gere("gerir_membros");
  const ve = gere("ver_membros") || pode("ver_membros");
  const { data: perfil } = usePerfil();
  const chave = ["membros", dojo.id];
  const membros = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/dojos/{dojo_id}/membros", { params: { path: { dojo_id: dojo.id } }, signal })),
    enabled: ve,
  });
  const recarregar = async () => {
    await consultas.invalidateQueries({ queryKey: chave });
    await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
  };

  if (!ve) {
    return <SemFuncao desligada={desligada("ver_membros")} />;
  }
  if (membros.isPending) {
    return <Carregando />;
  }
  if (membros.isError) {
    return <FalhaAoCarregar erro={membros.error} tentar={() => void membros.refetch()} />;
  }
  if (membros.data.length === 0) {
    return <p className="text-texto-suave">{t("dojo.membros.vazio")}</p>;
  }
  // A mesma pessoa pode ter vários papéis: as ações da conta aparecem só no primeiro item dela.
  const primeiros = new Set<number>();
  const vistos = new Set<string>();
  membros.data.forEach((membro, indice) => {
    if (typeof membro.usuario_id === "string" && !vistos.has(membro.usuario_id)) {
      vistos.add(membro.usuario_id);
      primeiros.add(indice);
    }
  });
  return (
    <ul className="flex flex-col gap-2">
      {membros.data.map((membro, indice) => (
        <li
          key={membro.vinculo_id ?? `${membro.nome}-${String(indice)}`}
          className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm"
        >
          <p className="font-medium">
            {membro.graduacao === null
              ? membro.nome
              : t("conta.compartilhamentos.pessoa", { nome: membro.nome, graduacao: nomeGraduacao(membro.graduacao) })}
          </p>
          <p className="text-texto-suave">
            {membro.desde === null
              ? t(`papeis.${membro.papel}`)
              : t("inicio.vinculos.item", { papel: t(`papeis.${membro.papel}`), data: datas.dia(membro.desde) })}
          </p>
          {membro.conta_situacao != null && membro.conta_situacao !== "ativa" && (
            <p className="font-medium">
              {t("dojo.membros.conta", { situacao: t(`dojo.membros.situacoes.${membro.conta_situacao}`) })}
            </p>
          )}
          {gerencia && typeof membro.usuario_id === "string" && primeiros.has(indice) && (
            <GraduacaoDoMembro
              nome={membro.nome}
              usuarioId={membro.usuario_id}
              graduacao={membro.graduacao}
              recarregar={recarregar}
            />
          )}
          {gerencia && typeof membro.vinculo_id === "string" && (
            <AcoesDoMembro membro={{ ...membro, vinculo_id: membro.vinculo_id }} recarregar={recarregar} />
          )}
          {perfil?.administrador === true &&
            membro.conta_situacao != null &&
            typeof membro.usuario_id === "string" &&
            membro.usuario_id !== perfil.id &&
            primeiros.has(indice) && (
              <AcoesDaConta
                nome={membro.nome}
                usuarioId={membro.usuario_id}
                situacao={membro.conta_situacao}
                recarregar={recarregar}
              />
            )}
        </li>
      ))}
    </ul>
  );
}
