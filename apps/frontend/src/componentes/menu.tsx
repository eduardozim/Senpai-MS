import { cn } from "@senpai/ui";
import {
  BookOpen,
  ChartNoAxesCombined,
  ChevronDown,
  FlaskConical,
  House,
  ShieldCheck,
  Swords,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { Fragment, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, useLocation } from "react-router";

import type { components } from "../api/esquema";
import { lerDojoAtual } from "../dojo-atual";
import { dojoDoMenu, grupoAtivo, gruposDoMenu, type GrupoMenu, type IdGrupo } from "../menu";
import { useMenores } from "../paginas/conta/consultas";

const ICONES: Record<IdGrupo, LucideIcon> = {
  analise: Swords,
  treinamento: FlaskConical,
  conta: UserRound,
  ensino: ChartNoAxesCombined,
  admin: ShieldCheck,
};

const LINHA = cn(
  "flex min-h-10 w-full items-center gap-3 rounded-md border-l-2 border-transparent px-3 text-left text-sm text-texto-suave transition-colors hover:bg-fundo hover:text-texto",
  "focus-visible:outline-2 focus-visible:outline-secundaria",
);
const ATIVA = "border-l-aka bg-fundo font-semibold text-texto";

interface Props {
  id: string;
  perfil: components["schemas"]["Perfil"];
  recolhido: boolean;
  /** Um grupo só abre com o menu expandido. */
  aoExpandir: () => void;
  /** Em tela estreita, a estrutura recolhe o menu depois da escolha. */
  aoNavegar: () => void;
}

/**
 * Menu lateral por grupos (#281; ME7). Um grupo começa aberto se a tela atual é dele; "Análise" começa sempre
 * aberto. Recolhido, sobram os ícones, e clicar num grupo expande o menu e o abre.
 */
export function Menu({ id, perfil, recolhido, aoExpandir, aoNavegar }: Props) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const [escolhas, setEscolhas] = useState<Partial<Record<IdGrupo, boolean>>>({});
  const estaAberto = (grupo: IdGrupo, ativo: boolean) => escolhas[grupo] ?? (ativo || grupo === "analise");
  // Só pergunta pelos menores quando "Conta" está aberto.
  const menores = useMenores(!recolhido && estaAberto("conta", /^\/conta(\/|$)/.test(pathname)));
  const grupos = gruposDoMenu(perfil, dojoDoMenu(perfil, pathname, lerDojoAtual()), (menores.data?.length ?? 0) > 0);

  const solto = (para: string, chave: string, Icone: LucideIcon) => (
    <li>
      <NavLink
        to={para}
        end={para === "/"}
        title={recolhido ? t(chave) : undefined}
        onClick={aoNavegar}
        className={({ isActive }) => cn(LINHA, isActive && ATIVA)}
      >
        <Icone aria-hidden="true" className="size-5 shrink-0 text-primaria" />
        <span className={cn(recolhido && "sr-only")}>{t(chave)}</span>
      </NavLink>
    </li>
  );

  const agrupado = (grupo: GrupoMenu) => {
    const Icone = ICONES[grupo.id];
    const ativo = grupoAtivo(grupo, pathname);
    const aberto = !recolhido && estaAberto(grupo.id, ativo);
    const lista = `${id}-${grupo.id}`;
    return (
      <li key={grupo.id}>
        <button
          type="button"
          aria-expanded={aberto}
          aria-controls={aberto ? lista : undefined}
          title={recolhido ? t(grupo.chave) : undefined}
          onClick={() => {
            setEscolhas({ ...escolhas, [grupo.id]: !aberto });
            if (recolhido) {
              aoExpandir();
            }
          }}
          className={cn(LINHA, ativo && !aberto && ATIVA)}
        >
          <Icone aria-hidden="true" className="size-5 shrink-0 text-primaria" />
          <span className={cn("flex-1", recolhido && "sr-only")}>{t(grupo.chave)}</span>
          {!recolhido && (
            <ChevronDown
              aria-hidden="true"
              className={cn(
                "size-4 shrink-0 transition-transform motion-reduce:transition-none",
                aberto && "rotate-180",
              )}
            />
          )}
        </button>
        {aberto && (
          <ul id={lista} className="mt-1 ml-5 flex flex-col gap-0.5 border-l border-borda pl-2">
            {grupo.itens.map((item, indice) => (
              <Fragment key={item.para}>
                {item.secao !== undefined && item.secao !== grupo.itens[indice - 1]?.secao && (
                  <li className="px-3 pt-1 text-xs font-semibold text-texto-suave">{t(item.secao)}</li>
                )}
                <li>
                  <NavLink
                    to={item.para}
                    end={item.fim ?? false}
                    onClick={aoNavegar}
                    className={({ isActive }) => cn(LINHA, "min-h-9", isActive && ATIVA)}
                  >
                    {t(item.chave)}
                  </NavLink>
                </li>
              </Fragment>
            ))}
          </ul>
        )}
      </li>
    );
  };

  return (
    <nav
      id={id}
      aria-label={t("menu.rotulo")}
      className={cn(
        "shrink-0 border-r border-borda bg-menu p-2 transition-[width] duration-150",
        recolhido ? "w-14" : "w-full md:w-64",
      )}
    >
      <ul className="flex flex-col gap-1">
        {solto("/", "menu.inicio", House)}
        {grupos.filter((grupo) => grupo.id !== "admin").map(agrupado)}
        {solto("/guia", "menu.guia", BookOpen)}
        {grupos.filter((grupo) => grupo.id === "admin").map(agrupado)}
      </ul>
    </nav>
  );
}
