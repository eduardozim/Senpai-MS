import { Botao, cn } from "@senpai/ui";
import { useId, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useEnvio } from "../formulario";
import { Alerta } from "./campo";

interface Props {
  /** Texto do botão que abre a confirmação e do botão que confirma. */
  rotulo: string;
  titulo: string;
  texto: string;
  acao: () => Promise<void>;
  variante?: "primaria" | "contorno";
  desabilitado?: boolean;
  /** Abre por um interruptor no lugar do botão; ele só muda depois da confirmação, quando `ligado` mudar. */
  interruptor?: { ligado: boolean; nome: string };
  /** Um campo a preencher antes de confirmar; só existe com o diálogo aberto. */
  children?: ReactNode;
}

/**
 * Ação que pede confirmação num `<dialog>` nativo (decisão BB12): revogações, encerramentos e envios que não se
 * desfazem. O erro do servidor aparece dentro do diálogo; com sucesso, ele fecha.
 */
export function Confirmar({
  rotulo,
  titulo,
  texto,
  acao,
  variante = "contorno",
  desabilitado = false,
  interruptor,
  children,
}: Props) {
  const { t } = useTranslation();
  const dialogo = useRef<HTMLDialogElement>(null);
  const idTitulo = useId();
  const [aberto, setAberto] = useState(false);
  const { erro, setErro, enviando, executar } = useEnvio();

  const abrir = () => {
    setErro(null);
    setAberto(true);
    const elemento = dialogo.current;
    if (elemento !== null && typeof elemento.showModal === "function") {
      elemento.showModal();
    }
  };

  const fechar = () => {
    const elemento = dialogo.current;
    if (elemento !== null && typeof elemento.close === "function") {
      elemento.close();
    }
    setAberto(false);
  };

  return (
    <>
      {interruptor === undefined ? (
        <Botao type="button" variante={variante} tamanho="pequeno" disabled={desabilitado} onClick={abrir}>
          {rotulo}
        </Botao>
      ) : (
        <button
          type="button"
          role="switch"
          aria-checked={interruptor.ligado}
          aria-label={interruptor.nome}
          disabled={desabilitado}
          onClick={abrir}
          className={cn(
            "inline-flex h-6 w-11 shrink-0 items-center rounded-full border px-0.5",
            "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-secundaria",
            interruptor.ligado
              ? "justify-end border-primaria bg-primaria"
              : "justify-start border-texto-suave bg-fundo",
          )}
        >
          <span
            aria-hidden="true"
            className={cn("size-4 rounded-full", interruptor.ligado ? "bg-primaria-texto" : "bg-texto-suave")}
          />
        </button>
      )}
      <dialog
        ref={dialogo}
        open={aberto || undefined}
        aria-labelledby={idTitulo}
        onClose={() => {
          setAberto(false);
        }}
        className="m-auto max-w-md rounded-lg border border-borda bg-superficie p-6 text-texto backdrop:bg-black/50"
      >
        <div className="flex flex-col gap-4">
          <h2 id={idTitulo} className="text-lg font-bold wrap-anywhere">
            {titulo}
          </h2>
          <p className="text-texto-suave">{texto}</p>
          {aberto && children}
          <Alerta>{erro}</Alerta>
          <div className="flex justify-end gap-2">
            <Botao type="button" variante="fantasma" onClick={fechar}>
              {t("acoes.voltar")}
            </Botao>
            <Botao
              type="button"
              disabled={enviando}
              onClick={() =>
                void executar(async () => {
                  await acao();
                  fechar();
                })
              }
            >
              {rotulo}
            </Botao>
          </div>
        </div>
      </dialog>
    </>
  );
}
