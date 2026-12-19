/**
 * Fonte de quadros de um vídeo local (F07-05b, #147; decisão DD8). A cada quadro apresentado
 * (`requestVideoFrameCallback`), o vídeo pausa, o quadro vai para um canvas e só depois o vídeo segue: o motor pode
 * demorar o quanto precisar sem perder quadros de propósito. O tempo vem do próprio vídeo (`mediaTime`).
 *
 * Fica fora da cobertura dos testes de componentes (o jsdom não decodifica vídeo); o E2E a exercita no Chromium.
 */
import type { FonteDeQuadros, Quadro } from "./processar";

export class ErroFonte extends Error {
  constructor(readonly motivo: "video-ilegivel" | "sem-quadros") {
    super(motivo);
    this.name = "ErroFonte";
  }
}

export async function fonteDoVideo(video: HTMLVideoElement, endereco: string): Promise<FonteDeQuadros> {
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
  const entregar = (quadro: Quadro | null) => {
    const resolver = pendente;
    pendente = null;
    resolver?.(quadro);
  };
  video.onended = () => {
    terminou = true;
    entregar(null);
  };

  return {
    largura,
    altura,
    duracaoMs: Number.isFinite(video.duration) ? video.duration * 1000 : null,
    proximo: () =>
      new Promise<Quadro | null>((resolver) => {
        if (terminou || video.ended) {
          resolver(null);
          return;
        }
        pendente = resolver;
        video.requestVideoFrameCallback((_agora, meta) => {
          video.pause();
          contexto.drawImage(video, 0, 0, largura, altura);
          const pixels = contexto.getImageData(0, 0, largura, altura).data.buffer;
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
      }),
    encerrar: () => {
      video.pause();
      video.onended = null;
      video.removeAttribute("src");
      video.load();
    },
  };
}
