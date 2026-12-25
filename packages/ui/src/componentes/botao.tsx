import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";

import { cn } from "../utils";

export const variantesBotao = cva(
  "inline-flex items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-all duration-150 " +
    "active:scale-[0.99] motion-reduce:active:scale-100 " +
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-secundaria " +
    "disabled:pointer-events-none disabled:opacity-50 aria-disabled:pointer-events-none aria-disabled:opacity-50",
  {
    variants: {
      variante: {
        primaria: "bg-primaria text-primaria-texto shadow-xs hover:opacity-90",
        secundaria: "bg-secundaria text-secundaria-texto shadow-xs hover:opacity-90",
        contorno: "border border-borda bg-superficie text-texto hover:bg-fundo",
        fantasma: "text-texto hover:bg-superficie",
      },
      tamanho: {
        normal: "h-10 px-4 text-sm",
        pequeno: "h-8 px-3 text-sm",
        grande: "h-12 px-6 text-base",
        icone: "size-9",
      },
    },
    defaultVariants: { variante: "primaria", tamanho: "normal" },
  },
);

export type PropsBotao = ComponentProps<"button"> &
  VariantProps<typeof variantesBotao> & {
    /** Passa o estilo ao filho (por exemplo, um link `<a>`) em vez de criar um `<button>`. */
    asChild?: boolean;
  };

export function Botao({ className, variante, tamanho, asChild = false, ...props }: PropsBotao) {
  const Componente = asChild ? Slot.Root : "button";
  return <Componente className={cn(variantesBotao({ variante, tamanho }), className)} {...props} />;
}
