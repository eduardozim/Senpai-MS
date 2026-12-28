import { useQueryClient } from "@tanstack/react-query";
import { Check, Minus } from "lucide-react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { CHAVE_PERFIL } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { CHAVE_ATRIBUIVEIS } from "../../atribuicao";
import { Confirmar } from "../../componentes/confirmar";
import type { Permissao } from "../../dojos";
import PERFIS from "../../perfis-de-usuario.json";

export type Perfil = components["schemas"]["PerfilAcessoSaida"];
type Situacao = components["schemas"]["PermissaoSaida"];
type Grupo = keyof typeof PERFIS;

export const COLUNAS = ["kendoca", "professor", "gestor", "responsavel", "administrador"] as const;
export type Coluna = (typeof COLUNAS)[number];

export interface LinhaDaTabela {
  id: string;
  respostas: Record<Coluna, string>;
  /** A permissão que o administrador liga e desliga nesta linha, nos perfis que a têm. */
  permissao?: string;
  /** A linha não tem interruptor próprio: vale enquanto esta permissão valer. */
  segue?: string;
}

export const TABELA = PERFIS as Record<Grupo, LinhaDaTabela[]>;
export const GRUPOS = Object.keys(PERFIS) as Grupo[];
/** O texto de cada permissão é o da linha dela na tabela. */
const ACAO = new Map(
  GRUPOS.flatMap((grupo) => TABELA[grupo]).flatMap((linha) =>
    linha.permissao === undefined ? [] : [[linha.permissao, linha.id] as const],
  ),
);
/** Sem estas em nenhum perfil, a função para em todos os dojos (PT8). */
export const AVISAR: readonly Permissao[] = ["criar_atividades", "convidar"];
export const CHAVE = ["admin", "perfis"] as const;

export const achar = (perfil: Perfil, permissao: string | undefined) =>
  perfil.permissoes.find((item) => item.permissao === permissao);

/** O alcance da permissão no papel de origem, como "Só kendocas". */
export const respostaDe = (papel: Perfil["papel_base"], permissao: string) =>
  GRUPOS.flatMap((grupo) => TABELA[grupo]).find((linha) => linha.permissao === permissao)?.respostas[papel] ?? "sim";

export function useNomeAcao() {
  const { t } = useTranslation();
  return (permissao: string) => t(`perfis.acoes.${ACAO.get(permissao) ?? permissao}`);
}

/** A resposta sempre em texto; o ícone só reforça (PU4). */
export function Resposta({ valor }: { valor: string }) {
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
export function Interruptor({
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
  const nome = perfil.sistema ? t(`perfis.perfis.${perfil.papel_base}`) : perfil.nome;
  const acao = nomeAcao(permissao);
  const sentido = ligada ? "desligar" : "ligar";
  const dependentes = perfil.permissoes.filter((item) => item.exige === permissao && item.ligada);
  const faltaExigencia = exige !== null && achar(perfil, exige)?.vale === false;
  const ninguemMais =
    ligada &&
    AVISAR.includes(permissao) &&
    perfis.every((outro) => outro.id === perfil.id || achar(outro, permissao)?.vale !== true);
  const texto = [
    perfil.sistema
      ? t(`perfis.efeitos.${sentido}.${perfil.papel_base}.${permissao}`)
      : t(`perfis.criados.${sentido}`, { nome }),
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
            await consultas.invalidateQueries({ queryKey: CHAVE_ATRIBUIVEIS });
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
