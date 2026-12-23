import { Marca, SeletorIdioma, SeletorTema } from "@senpai/ui";
import type { ReactNode } from "react";

/** Cabeçalho fixo de 72 px (handoff v2.1): marca completa à esquerda; idioma, tema e a ação da página à direita. */
export function Cabecalho({ children }: { children?: ReactNode }) {
  return (
    <header className="sticky top-0 z-40 border-b border-borda bg-menu/95 backdrop-blur">
      <div className="mx-auto flex min-h-18 max-w-[1200px] flex-wrap items-center justify-between gap-3 px-4 py-2">
        <Marca href="/" completo />
        <div className="flex flex-wrap items-center gap-2">
          <SeletorIdioma />
          <SeletorTema />
          {children}
        </div>
      </div>
    </header>
  );
}
