import { useId, type ComponentProps } from "react";

import { cn } from "@senpai/ui";

/** Rótulo e campo de texto ligados pelo id. */
export function Campo({ rotulo, className, ...props }: ComponentProps<"input"> & { rotulo: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {rotulo}
      </label>
      <input
        id={id}
        className={cn(
          "h-10 rounded-md border border-borda bg-superficie px-3 text-texto",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-secundaria",
          className,
        )}
        {...props}
      />
    </div>
  );
}

/** Mensagem de erro anunciada pelo leitor de tela. */
export function Alerta({ children }: { children: string | null }) {
  if (children === null) {
    return null;
  }
  return (
    <p role="alert" className="rounded-md border border-destaque px-3 py-2 text-sm">
      {children}
    </p>
  );
}
