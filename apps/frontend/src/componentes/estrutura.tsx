import { Botao, Marca, SeletorIdioma, SeletorTema, cn } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  Building2,
  Cpu,
  FlaskConical,
  House,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, Outlet, useNavigate } from "react-router";

import { exigir } from "../api/cliente";
import type { components } from "../api/esquema";
import { useSistema } from "../api/contexto";
import { SeletorDojo } from "./seletor-dojo";

export const CHAVE_MENU = "senpai.menu";

/** Itens do menu: só telas que já existem (o critério de aceite proíbe tela decorativa). */
const ITENS = [
  { para: "/", chave: "menu.inicio", Icone: House, fim: true },
  { para: "/dojo", chave: "menu.dojo", Icone: Building2, fim: false },
  { para: "/conta", chave: "menu.conta", Icone: UserRound, fim: false },
  { para: "/motor", chave: "menu.motor", Icone: Cpu, fim: false },
  { para: "/guia", chave: "menu.guia", Icone: BookOpen, fim: false },
  { para: "/admin/dojos", chave: "menu.admin", Icone: ShieldCheck, fim: false },
  { para: "/admin/laboratorio", chave: "menu.laboratorio", Icone: FlaskConical, fim: false },
] as const;

function lerRecolhido(): boolean {
  try {
    return window.localStorage.getItem(CHAVE_MENU) === "recolhido";
  } catch {
    return false;
  }
}

function gravarRecolhido(recolhido: boolean): void {
  try {
    if (recolhido) {
      window.localStorage.setItem(CHAVE_MENU, "recolhido");
    } else {
      window.localStorage.removeItem(CHAVE_MENU);
    }
  } catch {
    // Sem armazenamento, a escolha vale só nesta página.
  }
}

function iniciais(nome: string): string {
  const partes = nome.trim().split(/\s+/).filter(Boolean);
  if (partes.length === 0) {
    return "?";
  }
  const primeira = partes[0]?.[0] ?? "";
  const ultima = partes.length > 1 ? (partes.at(-1)?.[0] ?? "") : "";
  return `${primeira}${ultima}`.toUpperCase();
}

/** Cabeçalho, menu lateral retrátil (decisão Y2; tokens de superfície v2.0 `bg-menu`) e a tela da rota. */
export function Estrutura({ perfil }: { perfil: components["schemas"]["Perfil"] }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const idMenu = useId();
  const [recolhido, setRecolhido] = useState(lerRecolhido);
  // "Dojo" só para quem tem vínculo (decisão BB3); o administrador sem vínculo entra pelo endereço.
  // "Administração" e "Laboratório" só para o administrador da plataforma (decisões GG2 e LD1).
  const itens = ITENS.filter(
    (item) =>
      (item.para !== "/dojo" || perfil.vinculos.length > 0) &&
      (!item.para.startsWith("/admin/") || perfil.administrador),
  );

  const alternar = () => {
    gravarRecolhido(!recolhido);
    setRecolhido(!recolhido);
  };

  const sair = async () => {
    try {
      await exigir(cliente.POST("/api/v1/auth/logout"));
    } catch {
      // Sessão já encerrada ou sem conexão: o cookie some no servidor ou vence sozinho.
    }
    consultas.clear();
    void navegar("/entrar", { replace: true });
  };

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-borda bg-menu/95 px-4 py-2.5 backdrop-blur">
        <div className="flex items-center gap-2">
          <Botao
            type="button"
            variante="fantasma"
            tamanho="icone"
            aria-expanded={!recolhido}
            aria-controls={idMenu}
            aria-label={recolhido ? t("menu.expandir") : t("menu.recolher")}
            onClick={alternar}
          >
            {recolhido ? <PanelLeftOpen aria-hidden="true" /> : <PanelLeftClose aria-hidden="true" />}
          </Botao>
          <Link to="/" aria-label={t("cabecalho.marca")}>
            <Marca />
          </Link>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <SeletorDojo perfil={perfil} />
          <SeletorIdioma />
          <SeletorTema />
          <div className="flex items-center gap-2 rounded-full border border-borda bg-fundo/70 py-1 pr-3 pl-1.5">
            <span
              aria-hidden="true"
              className="inline-flex size-6 items-center justify-center rounded-full bg-primaria font-titulo text-xs font-bold text-primaria-texto"
            >
              {iniciais(perfil.nome)}
            </span>
            <span className="text-sm font-medium text-texto">{perfil.nome}</span>
          </div>
          <Botao type="button" variante="contorno" tamanho="pequeno" onClick={() => void sair()}>
            <LogOut aria-hidden="true" className="size-4" />
            {t("cabecalho.sair")}
          </Botao>
        </div>
      </header>
      <div className="flex flex-1">
        <nav
          id={idMenu}
          aria-label={t("menu.rotulo")}
          className={cn(
            "shrink-0 border-r border-borda bg-menu p-2 transition-[width] duration-150",
            recolhido ? "w-14" : "w-60",
          )}
        >
          <ul className="flex flex-col gap-1">
            {itens.map(({ para, chave, Icone, fim }) => (
              <li key={para}>
                <NavLink
                  to={para}
                  end={fim}
                  title={recolhido ? t(chave) : undefined}
                  className={({ isActive }) =>
                    cn(
                      "flex h-10 items-center gap-3 rounded-md border-l-2 border-transparent px-3 text-sm text-texto-suave transition-colors hover:bg-fundo hover:text-texto",
                      "focus-visible:outline-2 focus-visible:outline-secundaria",
                      isActive && "border-l-aka bg-fundo font-semibold text-texto",
                    )
                  }
                >
                  <Icone aria-hidden="true" className="size-5 shrink-0 text-primaria" />
                  <span className={cn("truncate", recolhido && "sr-only")}>{t(chave)}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <main className="flex-1 p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
