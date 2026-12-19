import { Botao } from "@senpai/ui";
import { useId, useRef, useState } from "react";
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
}

/**
 * Ação que pede confirmação num `<dialog>` nativo (decisão BB12): revogações, encerramentos e envios que não se
 * desfazem. O erro do servidor aparece dentro do diálogo; com sucesso, ele fecha.
 */
export function Confirmar({ rotulo, titulo, texto, acao, variante = "contorno", desabilitado = false }: Props) {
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
      <Botao type="button" variante={variante} tamanho="pequeno" disabled={desabilitado} onClick={abrir}>
        {rotulo}
      </Botao>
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
          <h2 id={idTitulo} className="text-lg font-bold">
            {titulo}
          </h2>
          <p className="text-texto-suave">{texto}</p>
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
