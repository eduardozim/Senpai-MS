/**
 * O que o menu mostra a cada pessoa (#281; decisões ME1 a ME8). Só organiza as telas: quem autoriza é o backend.
 * Entram apenas telas que já existem (o critério de aceite proíbe tela decorativa), e só as que a pessoa pode usar com
 * as permissões ligadas do perfil dela (etapa 4b, PT5).
 */
import { matchPath } from "react-router";

import type { components } from "./api/esquema";
import { dojosDoPerfil, temPermissao, type Papel, type Permissao } from "./dojos";

type Perfil = components["schemas"]["Perfil"];

export interface ItemMenu {
  para: string;
  /** Chave do texto no dicionário. */
  chave: string;
  /** Só fica ativo no endereço exato. */
  fim?: boolean;
  /** Título que separa os itens dentro do grupo, como "Dojo" em "Administração". */
  secao?: string;
}

export type IdGrupo = "analise" | "treinamento" | "conta" | "ensino" | "admin";

export interface GrupoMenu {
  id: IdGrupo;
  chave: string;
  itens: ItemMenu[];
}

/** O dojo a que o menu se refere: o do endereço, o último escolhido ou o primeiro. */
export function dojoDoMenu(perfil: Perfil, caminho: string, guardado: string | null): string | null {
  const dojos = dojosDoPerfil(perfil).map((dojo) => dojo.id);
  const naRota = /^\/dojo\/([^/]+)/.exec(caminho)?.[1];
  // O administrador abre um dojo sem ter vínculo com ele.
  if (naRota !== undefined && (perfil.administrador || dojos.includes(naRota))) {
    return naRota;
  }
  return dojos.find((id) => id === guardado) ?? dojos.at(0) ?? null;
}

export function gruposDoMenu(perfil: Perfil, dojoId: string | null, temMenores: boolean): GrupoMenu[] {
  const papeis = dojosDoPerfil(perfil).find((dojo) => dojo.id === dojoId)?.papeis ?? [];
  const kendoca = papeis.includes("kendoca");
  const professor = papeis.includes("professor");
  const gerencia = papeis.includes("gestor") || perfil.administrador;
  const pode = (permissao: Permissao, papel?: Papel) => temPermissao(perfil, dojoId, permissao, papel);
  // O conteúdo de quem compartilhou depende da permissão; o próprio, do kendoca, não.
  const veAnalises = kendoca || pode("ver_analises");
  const base = `/dojo/${dojoId ?? ""}`;
  const se = (mostrar: boolean, ...itens: ItemMenu[]) => (mostrar ? itens : []);
  const noDojo = (...itens: ItemMenu[]) => itens.map((item) => ({ ...item, secao: "menu.dojo" }));
  const grupos: GrupoMenu[] = [
    {
      id: "analise",
      chave: "menu.analise",
      itens: [
        // Só o kendoca cria sessões e análises (DD6 e V1); professor e gestor veem as de quem compartilhou (FF5).
        ...se(
          kendoca,
          { para: `${base}/lutas/nova`, chave: "dojo.abas.nova_luta" },
          { para: `${base}/lutas/ao-vivo`, chave: "dojo.abas.ao_vivo" },
          { para: `${base}/treinos/novo`, chave: "dojo.abas.novo_treino" },
        ),
        ...se(
          veAnalises,
          { para: `${base}/analises`, chave: "dojo.abas.analises" },
          { para: `${base}/desempenho`, chave: "dojo.abas.desempenho" },
        ),
      ],
    },
    {
      id: "treinamento",
      chave: "menu.treinamento",
      itens: se(
        perfil.administrador,
        { para: "/admin/laboratorio", chave: "menu.laboratorio" },
        { para: "/motor", chave: "menu.motor" },
      ),
    },
    {
      id: "conta",
      chave: "menu.conta",
      itens: [
        { para: "/conta", chave: "conta.abas.perfil", fim: true },
        { para: "/conta/consentimentos", chave: "conta.abas.consentimentos" },
        { para: "/conta/compartilhamentos", chave: "conta.abas.compartilhamentos" },
        { para: "/conta/dados", chave: "conta.abas.dados" },
        // Só para quem é responsável por alguém (BB3 e ME4).
        ...se(temMenores, { para: "/conta/menores", chave: "conta.abas.menores" }),
      ],
    },
    {
      id: "ensino",
      // O kendoca vê só o que é dele (ME1). O administrador sem vínculo não tem acesso ao ensino no backend.
      chave: professor || papeis.includes("gestor") ? "menu.desempenho_dojo" : "menu.acompanhamento",
      itens: [
        ...se(papeis.length > 0, { para: `${base}/atividades`, chave: "dojo.abas.atividades" }),
        ...se(
          veAnalises,
          { para: `${base}/metas`, chave: "dojo.abas.metas" },
          { para: `${base}/pareceres`, chave: "dojo.abas.pareceres" },
        ),
      ],
    },
    {
      id: "admin",
      chave: "menu.admin",
      itens: [
        // Um item só: o administrador vê todas as contas; o gestor, as do dojo (CV1 e CV2).
        ...se(perfil.administrador, { para: "/admin/contas", chave: "menu.contas" }),
        ...se(!perfil.administrador && pode("ver_membros", "gestor"), { para: `${base}/contas`, chave: "menu.contas" }),
        ...noDojo(
          ...se(perfil.administrador, { para: "/admin/dojos", chave: "menu.lista_dojos" }),
          ...se(dojoId !== null && gerencia, { para: base, chave: "dojo.abas.geral", fim: true }),
          // O professor vê os membros e convida kendocas (ME2).
          ...se(dojoId !== null && (perfil.administrador || pode("ver_membros")), {
            para: `${base}/membros`,
            chave: "dojo.abas.membros",
          }),
          ...se(dojoId !== null && (perfil.administrador || pode("convidar")), {
            para: `${base}/convites`,
            chave: "dojo.abas.convites",
          }),
        ),
        // De toda a plataforma, só para o administrador (AU1 e AU2).
        ...se(
          perfil.administrador,
          { para: "/admin/auditoria", chave: "menu.auditoria" },
          { para: "/admin/perfis", chave: "menu.perfis" },
          // A validade do MFA (#316, MV3).
          { para: "/admin/configuracoes", chave: "menu.configuracoes" },
        ),
      ],
    },
  ];
  return grupos.filter((grupo) => grupo.itens.length > 0);
}

/** A tela aberta é deste grupo. */
export function grupoAtivo(grupo: GrupoMenu, caminho: string): boolean {
  return (
    (grupo.id === "conta" && caminho.startsWith("/conta/")) ||
    grupo.itens.some((item) => matchPath({ path: item.para, end: item.fim ?? false }, caminho) !== null)
  );
}
