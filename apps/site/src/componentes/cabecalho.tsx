import { Marca, SeletorIdioma, SeletorTema } from "@senpai/ui";
import type { ReactNode } from "react";

/** Marca à esquerda; idioma, tema e a ação da página à direita. */
export function Cabecalho({ children }: { children?: ReactNode }) {
  return (
    <header className="border-b border-borda bg-superficie">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <Marca href="/" />
        <div className="flex flex-wrap items-center gap-2">
          <SeletorIdioma />
          <SeletorTema />
          {children}
        </div>
      </div>
    </header>
  );
}
