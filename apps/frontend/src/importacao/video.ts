/**
 * Abre um arquivo da pasta para a extração das poses (F09-03b, #299). Por cima da leitura da análise
 * (`analise/fonte-video.ts`), cuida do que uma fila sem ninguém olhando precisa: para na hora quando a pessoa pede,
 * percebe o arquivo que estraga no meio e não espera para sempre um quadro que não vem.
 */
import { ErroFonte, fonteDoVideo } from "../analise/fonte-video";
import { Cancelado, type Quadro } from "../analise/processar";

/** O vídeo parou de entregar quadros, com a página visível. */
export class VideoParado extends Error {
  constructor() {
    super("o vídeo parou de entregar quadros");
    this.name = "VideoParado";
  }
}

/** O navegador não entrega os quadros do vídeo: não é culpa do arquivo. */
export class SemLeituraDeQuadros extends Error {
  constructor() {
    super("o navegador não lê os quadros do vídeo");
    this.name = "SemLeituraDeQuadros";
  }
}

export interface VideoAberto {
  largura: number;
  altura: number;
  duracaoMs: number | null;
  /** Vai para este instante; os quadros até ele podem vir de novo. */
  retomar(ms: number): void;
  proximo(): Promise<Quadro | null>;
  encerrar(): void;
}

/** De quanto em quanto tempo confere, e quantas vezes seguidas sem quadro contam como parado: um minuto. */
const CONFERIR_MS = 10_000;
const VEZES = 6;

export async function abrirVideo(elemento: HTMLVideoElement, arquivo: Blob, sinal: AbortSignal): Promise<VideoAberto> {
  if (typeof elemento.requestVideoFrameCallback !== "function") {
    throw new SemLeituraDeQuadros();
  }
  const endereco = URL.createObjectURL(arquivo);
  let fonte: Awaited<ReturnType<typeof fonteDoVideo>>;
  try {
    fonte = await fonteDoVideo(elemento, endereco);
  } catch (erro) {
    URL.revokeObjectURL(endereco);
    throw erro;
  }
  return {
    largura: fonte.largura,
    altura: fonte.altura,
    duracaoMs: fonte.duracaoMs,
    retomar: (ms) => {
      fonte.retomar(ms);
    },
    proximo: () =>
      new Promise((pronto, falha) => {
        let semQuadro = 0;
        const limpar = () => {
          clearInterval(relogio);
          sinal.removeEventListener("abort", cancelar);
          elemento.removeEventListener("error", estragou);
        };
        const falhar = (erro: unknown) => {
          limpar();
          falha(erro instanceof Error ? erro : new Error(String(erro)));
        };
        const cancelar = () => {
          falhar(new Cancelado());
        };
        const estragou = () => {
          falhar(new ErroFonte("video-ilegivel"));
        };
        // Conta as conferências seguidas, e não o relógio: o computador pode ter dormido.
        const relogio = setInterval(() => {
          semQuadro = document.hidden ? 0 : semQuadro + 1;
          if (semQuadro >= VEZES) {
            falhar(new VideoParado());
          }
        }, CONFERIR_MS);
        if (sinal.aborted) {
          cancelar();
          return;
        }
        sinal.addEventListener("abort", cancelar);
        elemento.addEventListener("error", estragou);
        fonte.proximo().then((quadro) => {
          // Sem quadro e com erro, o vídeo não acabou: estragou.
          if (quadro === null && elemento.error !== null) {
            estragou();
            return;
          }
          limpar();
          pronto(quadro);
        }, falhar);
      }),
    encerrar: () => {
      fonte.encerrar();
      URL.revokeObjectURL(endereco);
    },
  };
}
