import { useId, type ComponentProps } from "react";

/** Rótulo e lista de opções ligados pelo id. */
export function Selecao({ rotulo, ...props }: ComponentProps<"select"> & { rotulo: string }) {
  const id = useId();
  return (
    <div className="flex max-w-full min-w-0 flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {rotulo}
      </label>
      <select
        id={id}
        className="h-10 w-full max-w-xs rounded-md border border-borda bg-superficie px-2 text-sm text-texto"
        {...props}
      />
    </div>
  );
}
