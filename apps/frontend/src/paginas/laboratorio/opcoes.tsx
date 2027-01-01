import { cn } from "@senpai/ui";
import { useId, type ReactNode } from "react";

import type { Resposta } from "../../laboratorio";

export type Tecnica = NonNullable<Resposta["tecnica"]>;

export const TECNICAS = ["MEN", "KOTE", "DO", "TSUKI"] as const satisfies readonly Tecnica[];
/** Não deu para ver a técnica (LS6); diferente de ainda não ter respondido. */
export const SEM_VER = "sem-ver";

/** Uma pergunta da curadoria, com uma resposta só. */
export function Opcoes<T extends string | number>({
  titulo,
  opcoes,
  valor,
  largas = false,
  aoMudar,
}: {
  titulo: string;
  opcoes: readonly { valor: T; texto: string; ajuda?: ReactNode }[];
  valor: T | undefined;
  /** Com a mesma largura, lado a lado ou, ao lado do vídeo, uma por linha: as que têm explicação. */
  largas?: boolean;
  aoMudar: (valor: T) => void;
}) {
  const nome = useId();
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-2 font-bold @3xl:mb-1">{titulo}</legend>
      <div className={largas ? "grid gap-2 sm:grid-cols-2 @3xl:grid-cols-1 @3xl:gap-1.5" : "flex flex-wrap gap-2"}>
        {opcoes.map((opcao) => (
          <label
            key={opcao.valor}
            className={cn(
              "flex cursor-pointer items-start gap-2 rounded-md border-2 px-3 py-2 @3xl:px-2 @3xl:py-1",
              opcao.valor === valor ? "border-primaria" : "border-borda",
            )}
          >
            <input
              type="radio"
              className="mt-1"
              name={nome}
              value={opcao.valor}
              checked={opcao.valor === valor}
              onChange={() => {
                aoMudar(opcao.valor);
              }}
            />
            <span>
              <span className="block font-medium">{opcao.texto}</span>
              {opcao.ajuda !== undefined && (
                <span className="block text-sm text-texto-suave @3xl:text-xs">{opcao.ajuda}</span>
              )}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
