import { cn } from "@senpai/ui";
import { FolderOpen, Globe } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useCanais, useManifesto } from "./consultas";

/** De onde vêm os vídeos (LN1). Fica no endereço da página, para "Voltar" e atualizar funcionarem (LN8). */
export const CAMINHOS = ["pasta", "internet"] as const;
export type Caminho = (typeof CAMINHOS)[number];

const ICONES = { pasta: FolderOpen, internet: Globe };

export function Caminhos({ escolhido }: { escolhido: Caminho }) {
  const { t } = useTranslation();
  const id = useId();
  const manifesto = useManifesto();
  const canais = useCanais();
  const contagens = {
    pasta: manifesto.data?.videos.filter((v) => v.origem === "propria").length,
    internet: canais.data?.filter((c) => c.situacao === "aguardando").length,
  };
  return (
    <nav aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-lg font-bold">
        {t("laboratorio.caminhos.titulo")}
      </h2>
      <ul className="grid gap-3 sm:grid-cols-2">
        {CAMINHOS.map((caminho) => {
          const Icone = ICONES[caminho];
          const atual = caminho === escolhido;
          const n = contagens[caminho];
          return (
            <li key={caminho} className="flex">
              <Link
                to={{ search: `?origem=${caminho}` }}
                aria-current={atual ? "true" : undefined}
                className={cn(
                  "flex w-full items-start gap-4 rounded-lg border-2 bg-superficie p-4 sm:p-5",
                  atual ? "border-primaria" : "border-borda hover:border-primaria",
                )}
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "flex size-11 shrink-0 items-center justify-center rounded-md border",
                    atual ? "border-primaria bg-primaria text-primaria-texto" : "border-borda",
                  )}
                >
                  <Icone className="size-6" />
                </span>
                <span className="flex flex-col gap-1">
                  <span className="font-bold">{t(`laboratorio.caminhos.${caminho}`)}</span>
                  <span className="text-sm text-texto-suave">{t(`laboratorio.caminhos.${caminho}_texto`)}</span>
                  {n !== undefined && (
                    <span className="text-sm font-medium">{t(`laboratorio.caminhos.${caminho}_n`, { n })}</span>
                  )}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
