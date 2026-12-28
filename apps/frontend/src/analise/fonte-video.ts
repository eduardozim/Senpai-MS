/**
 * Fonte de quadros de um vídeo local (F07-05b, #147; decisão DD8). A cada quadro apresentado
 * (`requestVideoFrameCallback`), o vídeo pausa, o quadro vai para um canvas e só depois o vídeo segue: o motor pode
 * demorar o quanto precisar sem perder quadros de propósito. O tempo vem do próprio vídeo (`mediaTime`).
 *
 * Com a página escondida, o navegador para de entregar os quadros, mas o vídeo seguiria tocando, e o trecho se perderia
 * (#270; VE1). Por isso ele pausa ali e, na volta, retoma do último quadro lido. O quadro que vem de novo é ignorado em
 * `processar`, pelo tempo.
 *
 * Fica fora da cobertura dos testes de componentes (o jsdom não decodifica vídeo): `tests/fonte-video.test.ts` testa a
 * pausa com um vídeo falso, e o E2E a exercita no Chromium.
 */
import type { FonteDeQuadros, Quadro } from "./processar";

export class ErroFonte extends Error {
  constructor(readonly motivo: "video-ilegivel" | "sem-quadros") {
    super(motivo);
    this.name = "ErroFonte";
  }
}

export interface FonteDoVideo extends FonteDeQuadros {
  /** Vai para este instante, antes do primeiro quadro; os quadros até ele podem vir de novo (F09-03b, #299). */
  retomar(ms: number): void;
}

export async function fonteDoVideo(video: HTMLVideoElement, endereco: string): Promise<FonteDoVideo> {
  video.muted = true;
  video.playsInline = true;
  await new Promise<void>((pronto, falha) => {
    video.onloadedmetadata = () => {
      pronto();
    };
    video.onerror = () => {
      falha(new ErroFonte("video-ilegivel"));
    };
    video.src = endereco;
  });
  if (typeof video.requestVideoFrameCallback !== "function" || video.videoWidth === 0) {
    throw new ErroFonte("sem-quadros");
  }
  const largura = video.videoWidth;
  const altura = video.videoHeight;
  const canvas = document.createElement("canvas");
  canvas.width = largura;
  canvas.height = altura;
  const contexto = canvas.getContext("2d", { willReadFrequently: true });
  if (contexto === null) {
    throw new ErroFonte("sem-quadros");
  }
  let pendente: ((quadro: Quadro | null) => void) | null = null;
  let terminou = false;
  let pedido = 0;
  let ultimoS = 0;
  /** A página foi escondida com um quadro pedido: na volta, é preciso retomar do último lido. */
  let interrompido = false;
  const entregar = (quadro: Quadro | null) => {
    const resolver = pendente;
    pendente = null;
    resolver?.(quadro);
  };
  video.onended = () => {
    if (interrompido) {
      return; // terminou escondido, com quadros por ler
    }
    terminou = true;
    entregar(null);
  };

  const pedir = () => {
    pedido = video.requestVideoFrameCallback((_agora, meta) => {
      video.pause();
      contexto.drawImage(video, 0, 0, largura, altura);
      const pixels = contexto.getImageData(0, 0, largura, altura).data.buffer;
      ultimoS = meta.mediaTime;
      entregar({ tempoMs: meta.mediaTime * 1000, pixels });
    });
    video.play().catch((erro: unknown) => {
      // O pause() do quadro anterior interrompe um play() ainda pendente: isso não é o fim do vídeo.
      if (erro instanceof DOMException && erro.name === "AbortError") {
        return;
      }
      terminou = true;
      entregar(null);
    });
  };
  const mudouVisibilidade = () => {
    if (pendente === null) {
      return;
    }
    if (document.hidden) {
      interrompido = true;
      video.cancelVideoFrameCallback(pedido);
      video.pause();
    } else if (interrompido) {
      interrompido = false;
      video.currentTime = ultimoS;
      pedir();
    }
  };
  document.addEventListener("visibilitychange", mudouVisibilidade);

  return {
    largura,
    altura,
    duracaoMs: Number.isFinite(video.duration) ? video.duration * 1000 : null,
    retomar: (ms) => {
      ultimoS = ms / 1000;
      video.currentTime = ultimoS;
    },
    proximo: () =>
      new Promise<Quadro | null>((resolver) => {
        if (terminou || video.ended) {
          resolver(null);
          return;
        }
        pendente = resolver;
        if (document.hidden) {
          interrompido = true; // espera a página voltar
          return;
        }
        pedir();
      }),
    encerrar: () => {
      document.removeEventListener("visibilitychange", mudouVisibilidade);
      video.pause();
      video.onended = null;
      video.removeAttribute("src");
      video.load();
    },
  };
}
