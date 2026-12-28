import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { ErroApi, exigir } from "./api/cliente";
import { useSistema } from "./api/contexto";
import type { components } from "./api/esquema";
import type { Papel } from "./dojos";

type Resumo = components["schemas"]["PerfilResumo"];

/** Uma opção dos campos "Perfil" de Convites e Membros (#281, etapa 4c-2). */
export interface Opcao {
  /** O papel, nos originais; o identificador, nos perfis criados pelo administrador. */
  valor: string;
  nome: string;
  corpo: { papel: Papel; perfil_id?: string };
}

/** O nome do perfil da pessoa: o original do papel, ou o criado, com a origem dele (PN7). */
export function useNomePerfil() {
  const { t } = useTranslation();
  return (papel: string, perfil?: Resumo | null) =>
    perfil == null ? t(`papeis.${papel}`) : t("papel_derivado", { nome: perfil.nome, origem: t(`papeis.${papel}`) });
}

/** Papéis e perfis criados de uma conta, que a API devolve em duas listas; há no máximo um perfil por papel. */
export function usePerfisDaConta() {
  const nome = useNomePerfil();
  return ({ papeis, perfis }: { papeis: string[]; perfis: Resumo[] }) =>
    papeis
      .map((papel) =>
        nome(
          papel,
          perfis.find((perfil) => perfil.papel_base === papel),
        ),
      )
      .join(", ");
}

export const valorDoPerfil = (papel: string, perfil?: Resumo | null) => perfil?.id ?? papel;

export const CHAVE_ATRIBUIVEIS = ["perfis-do-dojo"] as const;

/**
 * O que a pessoa pode atribuir no dojo: Kendoca, sempre, e os perfis que o servidor listar. `tentar` relê a lista quando
 * o servidor recusa, porque um perfil pode ter sido excluído ou mudado com a tela aberta.
 */
export function useAtribuiveis(dojoId: string, ligado: boolean) {
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const nome = useNomePerfil();
  const consulta = useQuery({
    queryKey: [...CHAVE_ATRIBUIVEIS, dojoId],
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/dojos/{dojo_id}/perfis", { params: { path: { dojo_id: dojoId } }, signal })),
    enabled: ligado,
  });
  const opcoes: Opcao[] = [
    { valor: "kendoca", nome: nome("kendoca"), corpo: { papel: "kendoca" } },
    ...(consulta.data ?? []).map((perfil) =>
      perfil.sistema
        ? { valor: perfil.papel_base, nome: nome(perfil.papel_base), corpo: { papel: perfil.papel_base } }
        : {
            valor: perfil.id,
            nome: nome(perfil.papel_base, perfil),
            corpo: { papel: perfil.papel_base, perfil_id: perfil.id },
          },
    ),
  ];
  const tentar = async (acao: () => Promise<unknown>) => {
    try {
      await acao();
    } catch (falha) {
      if (falha instanceof ErroApi && ["perfil-invalido", "sem-permissao"].includes(falha.codigo)) {
        void consultas.invalidateQueries({ queryKey: CHAVE_ATRIBUIVEIS });
      }
      throw falha;
    }
  };
  return { consulta, opcoes, tentar };
}
