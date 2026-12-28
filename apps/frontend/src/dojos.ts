import type { components } from "./api/esquema";

type Perfil = components["schemas"]["Perfil"];
export type Papel = "gestor" | "professor" | "kendoca";
export type Permissao = components["schemas"]["PermissaoSaida"]["permissao"];

export interface DojoDoPerfil {
  id: string;
  nome: string;
  papeis: string[];
}

/** Os dojos dos vínculos ativos, um por dojo, com os papéis; `papeis` filtra pelos papéis pedidos. */
export function dojosDoPerfil(perfil: Perfil, papeis?: readonly Papel[]): DojoDoPerfil[] {
  const dojos = new Map<string, DojoDoPerfil>();
  for (const vinculo of perfil.vinculos) {
    const dojo = dojos.get(vinculo.dojo_id) ?? { id: vinculo.dojo_id, nome: vinculo.dojo_nome, papeis: [] };
    dojo.papeis.push(vinculo.papel);
    dojos.set(vinculo.dojo_id, dojo);
  }
  const todos = [...dojos.values()];
  return papeis === undefined ? todos : todos.filter((dojo) => dojo.papeis.some((p) => papeis.includes(p as Papel)));
}

/**
 * Se um dos papéis da pessoa no dojo tem a permissão ligada (#281, etapa 4b); `papel` olha só um deles. O administrador
 * da plataforma não depende de permissões, e quem chama confere isso. Só organiza as telas: quem autoriza é o servidor.
 */
export function temPermissao(perfil: Perfil, dojoId: string | null, permissao: Permissao, papel?: Papel): boolean {
  return perfil.vinculos.some(
    (vinculo) =>
      vinculo.dojo_id === dojoId &&
      (papel === undefined || vinculo.papel === papel) &&
      vinculo.permissoes.includes(permissao),
  );
}

/** Os papéis de vínculo, na ordem em que aparecem nas telas. */
export const PAPEIS = ["gestor", "professor", "kendoca"] as const;
