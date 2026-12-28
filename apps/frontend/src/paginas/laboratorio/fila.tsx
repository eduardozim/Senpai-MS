import { Botao, cn, Estado } from "@senpai/ui";
import { useEffect, useId, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useBlocker } from "react-router";

import { ErroApi } from "../../api/cliente";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import { caminhoDo } from "../../importacao/pasta";
import type { EstadoFila, Pausa, Resultado, useExtracao } from "../../importacao/use-extracao";
import { SituacaoMotor } from "../../motor/situacao";
import { useNumeros } from "../../numeros";
import { AvisoJanelaNoVideo } from "../analise/janela";

export const PROGRESSO = cn(
  "h-2 w-full appearance-none overflow-hidden rounded-full bg-borda",
  "[&::-moz-progress-bar]:bg-primaria [&::-webkit-progress-bar]:bg-borda",
  "[&::-webkit-progress-value]:bg-primaria",
);

type Extracao = ReturnType<typeof useExtracao>;

/** Se a fila está trabalhando agora. */
export const andando = ({ fase }: EstadoFila): boolean =>
  fase === "motor" || fase === "extraindo" || fase === "sem-conexao";

/** Sair da página para a extração (LF2): pede confirmação, e o que já foi enviado fica guardado. */
function AoSair({ ativo }: { ativo: boolean }) {
  const { t } = useTranslation();
  const id = useId();
  const dialogo = useRef<HTMLDialogElement>(null);
  const bloqueio = useBlocker(
    ({ currentLocation, nextLocation }) => ativo && currentLocation.pathname !== nextLocation.pathname,
  );
  const aberto = bloqueio.state === "blocked";

  useEffect(() => {
    if (!ativo) {
      return;
    }
    const avisar = (evento: BeforeUnloadEvent) => {
      evento.preventDefault();
    };
    window.addEventListener("beforeunload", avisar);
    return () => {
      window.removeEventListener("beforeunload", avisar);
    };
  }, [ativo]);

  useEffect(() => {
    const elemento = dialogo.current;
    if (aberto && elemento !== null && typeof elemento.showModal === "function") {
      elemento.showModal();
      return () => {
        elemento.close();
      };
    }
    return undefined;
  }, [aberto]);

  if (!aberto) {
    return null;
  }
  return (
    <dialog
      ref={dialogo}
      open={typeof HTMLDialogElement.prototype.showModal !== "function" || undefined}
      aria-labelledby={id}
      onCancel={() => {
        bloqueio.reset();
      }}
      className="m-auto max-w-md rounded-lg border border-borda bg-superficie p-6 text-texto backdrop:bg-black/50"
    >
      <div className="flex flex-col gap-4">
        <h2 id={id} className="text-lg font-bold">
          {t("laboratorio.fila.sair_titulo")}
        </h2>
        <p className="text-texto-suave">{t("laboratorio.fila.sair_texto")}</p>
        <div className="flex justify-end gap-2">
          <Botao
            type="button"
            variante="fantasma"
            onClick={() => {
              bloqueio.reset();
            }}
          >
            {t("laboratorio.fila.ficar")}
          </Botao>
          <Botao
            type="button"
            onClick={() => {
              bloqueio.proceed();
            }}
          >
            {t("laboratorio.fila.sair")}
          </Botao>
        </div>
      </div>
    </dialog>
  );
}

function usePausa() {
  const { t } = useTranslation();
  return (pausa: Pausa) => (pausa instanceof ErroApi ? mensagemErro(t, pausa) : t(`laboratorio.fila.pausas.${pausa}`));
}

function Situacao({ extracao }: { extracao: Extracao }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const textoDaPausa = usePausa();
  const { estado, faltam } = extracao;
  const minutos = (ms: number) => decimal(ms / 60_000, 1);
  switch (estado.fase) {
    case "parada":
      return null;
    case "motor":
      return (
        <p role="status" className="text-sm">
          <Estado tipo="processamento">{t("laboratorio.fila.motor")}</Estado>
        </p>
      );
    case "extraindo": {
      const { item, andamento } = estado;
      const duracaoMs = andamento?.duracaoMs ?? null;
      return (
        <div className="flex max-w-xl flex-col gap-2 text-sm">
          <p role="status">
            <Estado tipo="processamento">{t("laboratorio.fila.extraindo", { n: faltam })}</Estado>
          </p>
          <p className="font-medium wrap-anywhere">{caminhoDo(item.arquivo)}</p>
          {andamento === null ? (
            <p className="text-texto-suave">{t("laboratorio.fila.conferindo")}</p>
          ) : (
            <>
              {duracaoMs !== null && (
                <progress
                  aria-label={t("laboratorio.fila.progresso")}
                  className={PROGRESSO}
                  max={duracaoMs}
                  value={Math.min(andamento.tempoMs, duracaoMs)}
                />
              )}
              <p className="text-texto-suave">
                {duracaoMs === null
                  ? t("laboratorio.fila.lido", { tempo: minutos(andamento.tempoMs) })
                  : t("laboratorio.fila.lido_de", {
                      tempo: minutos(andamento.tempoMs),
                      duracao: minutos(duracaoMs),
                    })}
                {andamento.restanteMs !== null &&
                  ` ${t("laboratorio.fila.restante", { tempo: minutos(andamento.restanteMs) })}`}
              </p>
            </>
          )}
          <AvisoJanelaNoVideo />
        </div>
      );
    }
    case "sem-conexao":
      return (
        <p role="status" className="text-sm">
          <Estado tipo="atencao">{t("laboratorio.fila.sem_conexao")}</Estado>
        </p>
      );
    case "troca":
      return (
        <div role="alert" className="flex max-w-prose flex-col gap-2 text-sm">
          <p className="font-medium">{t(`laboratorio.fila.troca_${estado.para}`)}</p>
          <p className="wrap-anywhere">{caminhoDo(estado.item.arquivo)}</p>
          <p className="text-texto-suave">{t("laboratorio.fila.troca_texto")}</p>
          <div className="flex flex-wrap gap-2">
            <Botao type="button" tamanho="pequeno" onClick={() => void extracao.decidirTroca(true)}>
              {t("laboratorio.fila.recomecar")}
            </Botao>
            <Botao
              type="button"
              tamanho="pequeno"
              variante="contorno"
              onClick={() => void extracao.decidirTroca(false)}
            >
              {t("laboratorio.fila.pular")}
            </Botao>
          </div>
        </div>
      );
    case "pausada":
      return estado.pausa === "pessoa" ? (
        <p role="status" className="text-sm">
          <Estado tipo="atencao">{textoDaPausa(estado.pausa)}</Estado>
        </p>
      ) : (
        <Alerta>{textoDaPausa(estado.pausa)}</Alerta>
      );
    case "fim":
      return (
        <p role="status" className="text-sm">
          <Estado tipo="sucesso">{t("laboratorio.fila.fim")}</Estado>
        </p>
      );
  }
}

/** Contagem do que já saiu da fila nesta visita e o que falhou, com o motivo. */
function Resultados({ resultados, nomes }: { resultados: Extracao["resultados"]; nomes: ReadonlyMap<string, string> }) {
  const { t } = useTranslation();
  if (resultados.size === 0) {
    return null;
  }
  const concluidas = [...resultados.values()].filter((r) => r.tipo === "concluida").length;
  const motivo = (r: Resultado) => {
    if (r.tipo === "recusada") {
      return t(`laboratorio.recusas.${r.extracao.recusa ?? "arquivo-ilegivel"}`);
    }
    if (r.tipo === "falhou") {
      return r.falha instanceof ErroApi ? mensagemErro(t, r.falha) : t(`laboratorio.fila.falhas.${r.falha}`);
    }
    return null;
  };
  const problemas = [...resultados].flatMap(([id, r]) => {
    const texto = motivo(r);
    return texto === null ? [] : [{ id, texto }];
  });
  return (
    <div className="flex flex-col gap-1 text-sm">
      <p>{t("laboratorio.fila.concluidas", { n: concluidas })}</p>
      {problemas.length > 0 && (
        <details open>
          <summary className="cursor-pointer font-medium">
            {t("laboratorio.fila.problemas", { n: problemas.length })}
          </summary>
          <ul className="mt-2 flex list-disc flex-col gap-1 pl-5">
            {problemas.map(({ id, texto }) => (
              <li key={id} className="wrap-anywhere">
                {nomes.get(id)}
                <span className="block text-texto-suave">{texto}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/** A fila da extração das poses (LE9): o vídeo atual, o andamento, a pausa e o que não deu certo. */
export function Fila({ extracao, nomes }: { extracao: Extracao; nomes: ReadonlyMap<string, string> }) {
  const { t } = useTranslation();
  const { estado, motor, elemento, temModelo } = extracao;
  const trabalhando = andando(estado);
  return (
    <div className="flex flex-col gap-3">
      <AoSair ativo={trabalhando} />
      {!temModelo && (
        <p role="note" className="max-w-prose text-sm">
          <Estado tipo="atencao">{t("laboratorio.fila.sem_modelo")}</Estado>
        </p>
      )}
      <Situacao extracao={extracao} />
      {(motor.fase === "falha" || motor.fase === "baixando" || (motor.fase === "pronto" && trabalhando)) && (
        <SituacaoMotor estado={motor} />
      )}
      {/* Sempre na página: a leitura dos quadros usa este elemento. */}
      <video
        ref={elemento}
        muted
        playsInline
        aria-label={t("laboratorio.fila.previa")}
        className={estado.fase === "extraindo" ? "max-h-48 w-fit max-w-full rounded-md" : "hidden"}
      />
      <div className="flex flex-wrap gap-2 empty:hidden">
        {trabalhando && (
          <Botao type="button" variante="contorno" onClick={extracao.pausar}>
            {t("laboratorio.fila.pausar")}
          </Botao>
        )}
        {estado.fase === "pausada" && (
          <Botao type="button" onClick={() => void extracao.continuar()}>
            {t("laboratorio.fila.continuar")}
          </Botao>
        )}
      </div>
      <Resultados resultados={extracao.resultados} nomes={nomes} />
    </div>
  );
}
