import { cn } from "@senpai/ui";
import { useId, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

/**
 * Um passo do caminho (LN2, LN4 e LN5), com leitura em Z: número e título à esquerda, situação à direita, o conteúdo e,
 * no fim, o botão. O próximo passo a fazer fica em destaque; o que ainda não pode ser feito fica apagado e diz por quê.
 */
export function Passo({
  n,
  titulo,
  situacao,
  atual = false,
  motivo,
  acao,
  children,
}: {
  /** Ausente fora do caminho: o quadro da análise, visto pela internet (LN7). */
  n?: number | undefined;
  titulo: string;
  situacao?: ReactNode;
  atual?: boolean;
  motivo?: string | undefined;
  acao?: ReactNode;
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  const id = useId();
  const bloqueado = motivo !== undefined;
  return (
    <section
      aria-labelledby={id}
      aria-current={atual ? "step" : undefined}
      className={cn(
        "flex flex-col gap-4 rounded-lg border bg-superficie p-4 sm:p-5",
        atual ? "border-primaria ring-1 ring-primaria" : "border-borda",
        bloqueado && "border-dashed bg-transparent",
      )}
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
        <h3 id={id} className={cn("flex items-center gap-3 font-bold", bloqueado && "text-texto-suave")}>
          {n !== undefined && (
            <span
              aria-hidden="true"
              className={cn(
                "flex size-8 shrink-0 items-center justify-center rounded-full border text-sm",
                atual ? "border-primaria bg-primaria text-primaria-texto" : "border-borda",
              )}
            >
              {n}
            </span>
          )}
          <span>
            {n !== undefined && <span className="sr-only">{t("laboratorio.passo", { n })}</span>} {titulo}
          </span>
        </h3>
        {Boolean(situacao) && <div className="text-sm">{situacao}</div>}
      </div>
      {bloqueado && <p className="text-sm text-texto-suave">{motivo}</p>}
      {children}
      {Boolean(acao) && <div className="flex flex-wrap gap-2 sm:justify-end">{acao}</div>}
    </section>
  );
}
