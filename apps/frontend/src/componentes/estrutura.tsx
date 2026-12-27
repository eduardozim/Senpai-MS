import { Botao, cn, Marca, SeletorIdioma, SeletorTema } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { LogOut, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, Outlet, useNavigate } from "react-router";

import { exigir } from "../api/cliente";
import type { components } from "../api/esquema";
import { useSistema } from "../api/contexto";
import { Menu } from "./menu";
import { SeletorDojo } from "./seletor-dojo";

export const CHAVE_MENU = "senpai.menu";

/** Tela estreita (ME7): o menu começa recolhido e se recolhe de novo depois de cada escolha. */
function telaEstreita(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(max-width: 767px)").matches;
}

function lerRecolhido(): boolean {
  if (telaEstreita()) {
    return true;
  }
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

/** Cabeçalho, menu lateral retrátil (decisão Y2; grupos em `menu.tsx`, #281) e a tela da rota. */
export function Estrutura({ perfil }: { perfil: components["schemas"]["Perfil"] }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const idMenu = useId();
  const [recolhido, setRecolhido] = useState(lerRecolhido);
  const mudar = (novo: boolean) => {
    // Em tela estreita, a escolha vale só agora: não muda a preferência da tela larga.
    if (!telaEstreita()) {
      gravarRecolhido(novo);
    }
    setRecolhido(novo);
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
            onClick={() => {
              mudar(!recolhido);
            }}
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
        <Menu
          id={idMenu}
          perfil={perfil}
          recolhido={recolhido}
          aoExpandir={() => {
            mudar(false);
          }}
          aoNavegar={() => {
            if (telaEstreita()) {
              setRecolhido(true);
            }
          }}
        />
        {/* Em tela estreita, o menu aberto ocupa a tela; a página continua montada, só escondida. */}
        <main className={cn("min-w-0 flex-1 p-4 sm:p-6 lg:p-8", !recolhido && "max-md:hidden")}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
