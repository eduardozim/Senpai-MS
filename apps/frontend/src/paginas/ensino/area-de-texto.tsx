import { cn } from "@senpai/ui";
import { useId, type ComponentProps } from "react";

/** Rótulo e área de texto ligados pelo id, no estilo do `Campo`. */
export function AreaDeTexto({ rotulo, className, ...props }: ComponentProps<"textarea"> & { rotulo: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {rotulo}
      </label>
      <textarea
        id={id}
        rows={4}
        className={cn(
          "rounded-md border border-borda bg-superficie px-3 py-2 text-texto",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-secundaria",
          className,
        )}
        {...props}
      />
    </div>
  );
}
