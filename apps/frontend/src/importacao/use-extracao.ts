/**
 * Fila da extração das poses (F09-03b, #299; decisões LE9 e LF6 a LF8): um vídeo por vez, enquanto a página estiver
 * aberta. Só para o que impede todos os vídeos (motor, sessão, servidor sem configuração) e na troca da GPU pela CPU.
 * Sem conexão, tenta de novo sozinha. A falha de um vídeo não para os outros.
 */
import type { Mode } from "@senpai/browser-engine";
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { ErroApi } from "../api/cliente";
import { useSistema } from "../api/contexto";
import { Cancelado } from "../analise/processar";
import { CHAVE_LAB, type LabExtracao, type LabVideo } from "../laboratorio";
import { useMotor } from "../motor/use-motor";
import { cancelarExtracao, extrairVideo, TrocaDeMotor, type AndamentoExtracao } from "./extrair";
import { ArquivoIlegivel, LeituraParada, sha256EmPartes } from "./hash";
import { abrirVideo, SemLeituraDeQuadros, VideoParado } from "./video";

export interface ItemDaFila {
  arquivo: File;
  video: LabVideo;
}

export type Falha = "arquivo-mudou" | "video-parado" | "pulado" | ErroApi;

export type Resultado = { tipo: "concluida" | "recusada"; extracao: LabExtracao } | { tipo: "falhou"; falha: Falha };

export type Pausa = "pessoa" | "motor" | "navegador" | "outra-aba" | ErroApi;

export type EstadoFila =
  | { fase: "parada" }
  | { fase: "motor" }
  | { fase: "extraindo"; item: ItemDaFila; andamento: AndamentoExtracao | null }
  | { fase: "sem-conexao"; item: ItemDaFila }
  | { fase: "troca"; item: ItemDaFila; extracaoId: string; para: Mode }
  | { fase: "pausada"; pausa: Pausa }
  | { fase: "fim" };

const ESPERA_MS = 30_000;
const TRAVA = "senpai-extracao";
/** Falhas que são só daquele vídeo; qualquer outra resposta do servidor aconteceria com todos. */
const DO_VIDEO = /^(extracao|pedaco|video)-|^(pose-invalida|nao-encontrado|objeto-grande)$/;

const semConexao = (erro: ErroApi) =>
  erro.status === 0 ||
  erro.status === 429 ||
  (erro.status >= 500 && !erro.codigo.endsWith("configurado") && !erro.codigo.endsWith("configurada"));

function esperar(ms: number, sinal: AbortSignal): Promise<void> {
  return new Promise((pronto, falha) => {
    const parar = () => {
      clearTimeout(relogio);
      falha(new Cancelado());
    };
    const relogio = setTimeout(() => {
      sinal.removeEventListener("abort", parar);
      pronto();
    }, ms);
    sinal.addEventListener("abort", parar, { once: true });
  });
}

/** Mantém a tela ligada enquanto a fila anda (LE9), se o navegador deixar. Devolve como soltar. */
function manterTelaLigada(): () => void {
  let trava: WakeLockSentinel | null = null;
  let solta = false;
  const pedir = () => {
    if (document.hidden || !("wakeLock" in navigator)) {
      return;
    }
    navigator.wakeLock.request("screen").then(
      (nova) => {
        trava = nova;
        if (solta) {
          void nova.release();
        }
      },
      () => undefined,
    );
  };
  pedir();
  // O navegador solta a trava quando a página é escondida.
  document.addEventListener("visibilitychange", pedir);
  return () => {
    solta = true;
    document.removeEventListener("visibilitychange", pedir);
    void trava?.release();
  };
}

/** Só uma aba extrai por vez: duas disputariam a GPU e o mesmo vídeo. */
async function comTrava(acao: () => Promise<void>): Promise<boolean> {
  if (!("locks" in navigator)) {
    await acao();
    return true;
  }
  return navigator.locks.request(TRAVA, { ifAvailable: true }, async (trava) => {
    if (trava === null) {
      return false;
    }
    await acao();
    return true;
  });
}

export function useExtracao() {
  const { cliente, config } = useSistema();
  const consultas = useQueryClient();
  const motor = useMotor(config.modelo);
  const { cliente: refMotor, preparar, encerrar } = motor;
  const elemento = useRef<HTMLVideoElement>(null);
  const controle = useRef<AbortController | null>(null);
  const fila = useRef<ItemDaFila[]>([]);
  const [estado, setEstado] = useState<EstadoFila>({ fase: "parada" });
  const [resultados, setResultados] = useState<ReadonlyMap<string, Resultado>>(new Map());
  const [faltam, setFaltam] = useState(0);

  useEffect(() => () => controle.current?.abort(), []);

  const guardar = useCallback(
    (item: ItemDaFila, resultado: Resultado) => {
      fila.current = fila.current.filter((outro) => outro.video.id !== item.video.id);
      setFaltam(fila.current.length);
      setResultados((antes) => new Map(antes).set(item.video.id, resultado));
      void consultas.invalidateQueries({ queryKey: CHAVE_LAB });
    },
    [consultas],
  );

  /** Um vídeo; devolve o estado em que a fila deve parar, ou `null` para seguir. */
  const umVideo = useCallback(
    async (item: ItemDaFila, sinal: AbortSignal): Promise<EstadoFila | null> => {
      try {
        setEstado({ fase: "extraindo", item, andamento: null });
        // O arquivo pode ter mudado desde a leitura da pasta (LF4).
        if ((await sha256EmPartes(item.arquivo, { sinal })) !== item.video.sha256) {
          guardar(item, { tipo: "falhou", falha: "arquivo-mudou" });
          return null;
        }
        const video = elemento.current;
        const clienteMotor = refMotor.current;
        if (video === null || clienteMotor === null) {
          return { fase: "pausada", pausa: "motor" };
        }
        let ultimoAviso = 0;
        const extracao = await extrairVideo({
          cliente,
          video: item.video,
          abrir: () => abrirVideo(video, item.arquivo, sinal),
          inferir: (pedido) => clienteMotor.infer(pedido),
          sinal,
          aoAndar: (andamento) => {
            // Duas vezes por segundo bastam para a tela.
            const agora = performance.now();
            if (agora - ultimoAviso >= 500) {
              ultimoAviso = agora;
              setEstado({ fase: "extraindo", item, andamento });
            }
          },
        });
        guardar(item, { tipo: extracao.situacao === "recusada" ? "recusada" : "concluida", extracao });
        return null;
      } catch (erro) {
        if (erro instanceof Cancelado || erro instanceof LeituraParada) {
          return { fase: "pausada", pausa: "pessoa" };
        }
        if (erro instanceof TrocaDeMotor) {
          return { fase: "troca", item, extracaoId: erro.extracaoId, para: erro.para };
        }
        if (erro instanceof ArquivoIlegivel || erro instanceof VideoParado) {
          guardar(item, {
            tipo: "falhou",
            falha: erro instanceof VideoParado ? "video-parado" : "arquivo-mudou",
          });
          return null;
        }
        if (erro instanceof SemLeituraDeQuadros) {
          return { fase: "pausada", pausa: "navegador" };
        }
        if (!(erro instanceof ErroApi)) {
          return { fase: "pausada", pausa: "motor" };
        }
        if (semConexao(erro)) {
          setEstado({ fase: "sem-conexao", item });
          try {
            await esperar(ESPERA_MS, sinal);
          } catch {
            return { fase: "pausada", pausa: "pessoa" };
          }
          return null; // o mesmo vídeo continua na frente da fila
        }
        if (DO_VIDEO.test(erro.codigo)) {
          guardar(item, { tipo: "falhou", falha: erro });
          return null;
        }
        return { fase: "pausada", pausa: erro };
      }
    },
    [cliente, guardar, refMotor],
  );

  const rodar = useCallback(async () => {
    if (controle.current !== null) {
      return;
    }
    const meu = new AbortController();
    controle.current = meu;
    const { signal: sinal } = meu;
    // Função, e não o valor: o sinal muda enquanto o código espera.
    const pediuParar = () => sinal.aborted;
    let final: EstadoFila = { fase: "fim" };
    const soltar = manterTelaLigada();
    try {
      const minha = await comTrava(async () => {
        setEstado({ fase: "motor" });
        await preparar();
        if (refMotor.current === null) {
          final = { fase: "pausada", pausa: "motor" };
          return;
        }
        for (;;) {
          const item = fila.current.at(0);
          if (item === undefined) {
            return;
          }
          if (pediuParar()) {
            final = { fase: "pausada", pausa: "pessoa" };
            return;
          }
          const parou = await umVideo(item, sinal);
          if (parou !== null) {
            final = parou;
            return;
          }
        }
      });
      if (!minha) {
        final = { fase: "pausada", pausa: "outra-aba" };
      }
    } finally {
      soltar();
      controle.current = null;
      setEstado(final);
      void consultas.invalidateQueries({ queryKey: CHAVE_LAB });
    }
  }, [consultas, preparar, refMotor, umVideo]);

  /** Cancela a extração no servidor; sem conexão ou já encerrada, a próxima vez resolve. */
  const descartar = useCallback(
    async (extracaoId: string) => {
      await cancelarExtracao(cliente, extracaoId).catch(() => undefined);
    },
    [cliente],
  );

  const comecar = useCallback(
    (itens: ItemDaFila[]) => {
      if (controle.current !== null || itens.length === 0) {
        return;
      }
      fila.current = [...itens];
      setFaltam(itens.length);
      setResultados(new Map());
      void rodar();
    },
    [rodar],
  );

  const pausar = useCallback(() => {
    controle.current?.abort();
  }, []);

  const continuar = useCallback(async () => {
    // Depois de uma falha do motor, só um motor novo resolve.
    if (estado.fase === "pausada" && estado.pausa === "motor") {
      await encerrar();
    }
    await rodar();
  }, [encerrar, estado, rodar]);

  /** Na troca da GPU pela CPU (LF8): recomeça aquele vídeo ou o deixa para outra vez. */
  const decidirTroca = useCallback(
    async (recomecar: boolean) => {
      if (estado.fase !== "troca") {
        return;
      }
      const { item, extracaoId } = estado;
      if (recomecar) {
        setEstado({ fase: "motor" });
        await descartar(extracaoId);
      } else {
        guardar(item, { tipo: "falhou", falha: "pulado" });
      }
      await rodar();
    },
    [descartar, estado, guardar, rodar],
  );

  return {
    temModelo: config.modelo !== undefined,
    motor: motor.estado,
    elemento,
    estado,
    resultados,
    faltam,
    comecar,
    pausar,
    continuar,
    decidirTroca,
    descartar,
  };
}
