import { cn } from "@senpai/ui";
import type { ReactNode } from "react";

/**
 * Tabela que vira cartões em tela estreita (#281; CV7). Os papéis de acessibilidade são explícitos porque o
 * `display: block` dos cartões os tiraria em alguns navegadores.
 */
export function Tabela({
  rotulo,
  colunas,
  fixa = false,
  children,
}: {
  rotulo: string;
  colunas: string[];
  /** Colunas da mesma largura, para tabelas seguidas ficarem alinhadas; a primeira é mais larga. */
  fixa?: boolean;
  children: ReactNode;
}) {
  return (
    <table
      role="table"
      aria-label={rotulo}
      className={cn("w-full text-left text-sm max-lg:block", fixa && "table-fixed")}
    >
      <thead role="rowgroup" className="max-lg:sr-only">
        <tr role="row" className="border-b border-borda">
          {colunas.map((coluna) => (
            <th key={coluna} role="columnheader" scope="col" className={cn("p-2", fixa && "first:w-[30%]")}>
              {coluna}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup" className="max-lg:flex max-lg:flex-col max-lg:gap-3">
        {children}
      </tbody>
    </table>
  );
}

export function Linha({ children }: { children: ReactNode }) {
  return (
    <tr
      role="row"
      className="border-b border-borda align-top max-lg:flex max-lg:flex-col max-lg:gap-1 max-lg:rounded-md max-lg:border max-lg:p-3"
    >
      {children}
    </tr>
  );
}

/** Uma célula. No cartão, `rotulo` aparece antes do valor, no lugar do cabeçalho da coluna. */
export function Celula({
  rotulo,
  principal = false,
  children,
}: {
  rotulo?: string;
  principal?: boolean;
  children: ReactNode;
}) {
  const conteudo = (
    <>
      {rotulo !== undefined && (
        <span aria-hidden="true" className="mr-1 text-texto-suave lg:hidden">
          {`${rotulo}:`}
        </span>
      )}
      {children}
    </>
  );
  const classe = "p-2 max-lg:p-0";
  return principal ? (
    <th role="rowheader" scope="row" className={cn(classe, "font-medium")}>
      {conteudo}
    </th>
  ) : (
    <td role="cell" className={classe}>
      {conteudo}
    </td>
  );
}

export function Etiqueta({ children }: { children: ReactNode }) {
  return (
    <span className="rounded-full border border-borda bg-fundo px-2 py-0.5 text-xs font-medium text-texto-suave">
      {children}
    </span>
  );
}
