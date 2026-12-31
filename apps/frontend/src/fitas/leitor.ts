/**
 * Lê a cor das fitas num vídeo da pasta (LR3, #320), sem mandar nada ao servidor. O vídeo toca mudo e acelerado, fora da
 * tela, e só o recorte das costas de cada lutador vai para um canvas pequeno.
 *
 * Fica fora da cobertura dos testes de componentes: o jsdom não decodifica vídeo. A medição com vídeos reais no Chrome
 * está em `docs/F09-laboratorio-ia.md`.
 */
import { ALTURA, corDaFita, LARGURA, type Cor } from "./cor";
import type { Leitura, QuadroDoVideo } from "./trocas";

/** Entre uma leitura e a seguinte. */
const PASSO_MS = 200;
/** Um quadro com leitura até esta distância não precisa de outra: tocando acelerado, nem todo quadro chega. */
const PERTO_MS = 500;
/** Uma falta maior que isto é pulada, em vez de tocada. */
const PULO_MS = 2000;
const VELOCIDADE = 4;
/** Sem quadro por este tempo, com a página à vista, a leitura desiste. */
const ESPERA_MS = 20_000;

/** O que já foi lido de cada arquivo, por instante e recorte: corrigir uma marca não lê o vídeo inteiro de novo. */
const lidas = new WeakMap<File, Map<string, Cor>>();
const chave = (ms: number, tronco: readonly number[]) => `${String(Math.round(ms))}:${tronco.join()}`;

type ComTroncos = QuadroDoVideo & { troncos: [number[], number[]] };
const temOsDois = (quadro: QuadroDoVideo): quadro is ComTroncos =>
  quadro.troncos[0] !== null && quadro.troncos[1] !== null;

export async function lerFitas(
  arquivo: File,
  quadros: readonly QuadroDoVideo[],
  sinal: AbortSignal,
  andou: (ms: number) => void,
): Promise<Leitura[]> {
  const cores = lidas.get(arquivo) ?? new Map<string, Cor>();
  lidas.set(arquivo, cores);
  const comDois = quadros.filter(temOsDois);
  const leitura = ({ ms, troncos: [a, b] }: ComTroncos): Leitura | null => {
    const aka = cores.get(chave(ms, a));
    const shiro = cores.get(chave(ms, b));
    return aka && shiro ? { ms, cores: [aka, shiro] } : null;
  };
  // Só falta o que não tem leitura por perto.
  const prontas = comDois.filter((quadro) => leitura(quadro) !== null).map(({ ms }) => ms);
  let p = 0;
  const faltam = comDois.filter(({ ms }) => {
    while (p < prontas.length && (prontas.at(p) ?? 0) < ms - PERTO_MS) {
      p += 1;
    }
    return (prontas.at(p) ?? Infinity) > ms + PERTO_MS;
  });
  const faixas: ComTroncos[][] = [];
  for (const quadro of faltam) {
    const faixa = faixas.at(-1);
    if (faixa !== undefined && quadro.ms - (faixa.at(-1)?.ms ?? 0) <= PULO_MS) {
      faixa.push(quadro);
    } else {
      faixas.push([quadro]);
    }
  }
  if (faixas.length > 0) {
    await lerFaixas(arquivo, faixas, cores, sinal, andou);
  }
  return comDois.flatMap((quadro) => leitura(quadro) ?? []);
}

async function lerFaixas(
  arquivo: File,
  faixas: readonly ComTroncos[][],
  cores: Map<string, Cor>,
  sinal: AbortSignal,
  andou: (ms: number) => void,
): Promise<void> {
  const video = document.createElement("video");
  if (typeof video.requestVideoFrameCallback !== "function") {
    throw new Error("o navegador não lê os quadros do vídeo");
  }
  const canvas = document.createElement("canvas");
  canvas.width = LARGURA;
  canvas.height = ALTURA;
  const contexto = canvas.getContext("2d", { willReadFrequently: true });
  if (contexto === null) {
    throw new Error("sem canvas");
  }
  contexto.imageSmoothingQuality = "high";
  const endereco = URL.createObjectURL(arquivo);
  video.muted = true;
  video.playsInline = true;
  video.preload = "auto";
  const ler = (tronco: number[]): Cor => {
    const [x1 = 0, y1 = 0, x2 = 0, y2 = 0] = tronco;
    const { videoWidth: w, videoHeight: h } = video;
    contexto.drawImage(video, x1 * w, y1 * h, (x2 - x1) * w, (y2 - y1) * h, 0, 0, LARGURA, ALTURA);
    return corDaFita(contexto.getImageData(0, 0, LARGURA, ALTURA).data);
  };
  try {
    await new Promise<void>((pronto, falha) => {
      let f = 0;
      let i = 0;
      let ultima = -Infinity;
      let semQuadro = 0;
      const relogio = setInterval(() => {
        semQuadro = document.hidden ? 0 : semQuadro + 1000;
        if (semQuadro >= ESPERA_MS) {
          terminar(new Error("o vídeo parou de entregar quadros"));
        }
      }, 1000);
      const daVez = () => faixas.at(f) ?? [];
      const terminar = (erro?: Error) => {
        clearInterval(relogio);
        sinal.removeEventListener("abort", cancelar);
        document.removeEventListener("visibilitychange", mudouVisibilidade);
        video.pause();
        if (erro === undefined) {
          pronto();
        } else {
          falha(erro);
        }
      };
      const cancelar = () => {
        terminar(new DOMException("cancelada", "AbortError"));
      };
      const tocar = () => {
        video.playbackRate = VELOCIDADE;
        video.play().catch(() => undefined);
      };
      // Escondida, a página não recebe quadros, e o vídeo seguiria tocando sem ninguém ler.
      const mudouVisibilidade = () => {
        if (document.hidden) {
          video.pause();
        } else {
          video.currentTime = (daVez().at(i)?.ms ?? 0) / 1000;
          tocar();
        }
      };
      const irParaFaixa = () => {
        i = 0;
        ultima = -Infinity;
        const primeiro = daVez().at(0);
        if (primeiro === undefined) {
          terminar();
          return;
        }
        video.currentTime = Math.max(primeiro.ms - 50, 0) / 1000;
        tocar();
      };
      const quadroNovo = (_agora: number, { mediaTime }: VideoFrameCallbackMetadata) => {
        if (sinal.aborted) {
          return;
        }
        semQuadro = 0;
        const ms = mediaTime * 1000;
        const faixa = daVez();
        while (i < faixa.length && (faixa.at(i)?.ms ?? 0) < ms - 2) {
          i += 1;
        }
        const quadro = faixa.at(i);
        if (quadro !== undefined && Math.abs(quadro.ms - ms) <= 2 && ms - ultima >= PASSO_MS) {
          for (const tronco of quadro.troncos) {
            cores.set(chave(quadro.ms, tronco), ler(tronco));
          }
          ultima = ms;
          andou(ms);
        }
        if (quadro === undefined) {
          f += 1;
          irParaFaixa();
        }
        video.requestVideoFrameCallback(quadroNovo);
      };
      sinal.addEventListener("abort", cancelar);
      document.addEventListener("visibilitychange", mudouVisibilidade);
      video.onerror = () => {
        terminar(new Error("vídeo ilegível"));
      };
      video.onended = () => {
        f += 1;
        irParaFaixa();
      };
      video.onloadeddata = () => {
        video.onloadeddata = null;
        video.requestVideoFrameCallback(quadroNovo);
        irParaFaixa();
      };
      video.src = endereco;
      if (sinal.aborted) {
        cancelar();
      }
    });
  } finally {
    video.onended = video.onerror = null;
    video.removeAttribute("src");
    video.load();
    URL.revokeObjectURL(endereco);
  }
}
