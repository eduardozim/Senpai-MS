import { CircleCheck, CircleMinus, CircleX, Info, LoaderCircle, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../utils";

export type TipoEstado = "sucesso" | "atencao" | "erro" | "info" | "processamento" | "neutro";

const ICONES = {
  sucesso: CircleCheck,
  atencao: TriangleAlert,
  erro: CircleX,
  info: Info,
  processamento: LoaderCircle,
  neutro: CircleMinus,
} as const;

const CORES: Record<TipoEstado, string> = {
  sucesso: "text-sucesso",
  atencao: "text-atencao",
  erro: "text-erro",
  info: "text-info",
  processamento: "text-processamento",
  neutro: "text-neutro",
};

/**
 * Estado semântico (identidade visual v2.0, #175, ADR 0015): cor, ícone e texto juntos, para que o estado nunca
 * dependa só da cor. O ícone é decorativo; quem lê a tela ouve o texto.
 */
export function Estado({ tipo, children, className }: { tipo: TipoEstado; children: ReactNode; className?: string }) {
  const Icone = ICONES[tipo];
  return (
    <span data-estado={tipo} className={cn("inline-flex items-center gap-1.5 font-medium", CORES[tipo], className)}>
      <Icone
        aria-hidden="true"
        className={cn("size-4 shrink-0", tipo === "processamento" && "motion-safe:animate-spin")}
      />
      <span>{children}</span>
    </span>
  );
}
