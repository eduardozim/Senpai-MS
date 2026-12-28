import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fonteDoVideo } from "../src/analise/fonte-video";
import type { Quadro } from "../src/analise/processar";

/** Vídeo falso: o teste apresenta os quadros. O jsdom não decodifica vídeo. */
class VideoFalso {
  muted = false;
  playsInline = false;
  videoWidth = 4;
  videoHeight = 2;
  duration = 10;
  currentTime = 0;
  ended = false;
  tocando = false;
  onloadedmetadata: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onended: (() => void) | null = null;
  private pedidos = new Map<number, (agora: number, meta: { mediaTime: number }) => void>();
  private numero = 0;
  set src(_endereco: string) {
    queueMicrotask(() => this.onloadedmetadata?.());
  }
  requestVideoFrameCallback(cb: (agora: number, meta: { mediaTime: number }) => void) {
    this.numero += 1;
    this.pedidos.set(this.numero, cb);
    return this.numero;
  }
  cancelVideoFrameCallback(id: number) {
    this.pedidos.delete(id);
  }
  play() {
    this.tocando = true;
    return Promise.resolve();
  }
  pause() {
    this.tocando = false;
  }
  removeAttribute() {}
  load() {}
  /** O navegador mostra o quadro deste instante, se alguém o pediu. */
  apresentar(mediaTime: number) {
    this.currentTime = mediaTime;
    const atuais = [...this.pedidos.values()];
    this.pedidos.clear();
    for (const cb of atuais) {
      cb(0, { mediaTime });
    }
    return atuais.length;
  }
}

describe("leitura do vídeo enviado com a página escondida (#270; VE1)", () => {
  let escondida = false;
  let video: VideoFalso;
  const mudar = (esconder: boolean) => {
    escondida = esconder;
    document.dispatchEvent(new Event("visibilitychange"));
  };
  const abrir = () => fonteDoVideo(video as unknown as HTMLVideoElement, "blob:x");

  beforeEach(() => {
    escondida = false;
    video = new VideoFalso();
    vi.spyOn(document, "hidden", "get").mockImplementation(() => escondida);
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      drawImage: vi.fn(),
      getImageData: () => ({ data: new Uint8ClampedArray(32) }),
    } as unknown as RenderingContext);
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("pausa ao esconder e, na volta, retoma do último quadro lido", async () => {
    const fonte = await abrir();
    const primeiro = fonte.proximo();
    video.apresentar(0.5);
    expect((await primeiro)?.tempoMs).toBe(500);
    expect(video.tocando).toBe(false);

    const segundo = fonte.proximo();
    mudar(true);
    expect(video.tocando).toBe(false);
    // Nada chega escondido, nem se o navegador ainda mostrasse um quadro.
    expect(video.apresentar(3)).toBe(0);
    mudar(false);
    expect(video.currentTime).toBe(0.5);
    expect(video.tocando).toBe(true);
    expect(video.apresentar(0.533)).toBe(1);
    expect((await segundo)?.tempoMs).toBeCloseTo(533);
  });

  it("retoma de um instante antes do primeiro quadro, também se a página for escondida (#299)", async () => {
    const fonte = await abrir();
    fonte.retomar(60_000);
    expect(video.currentTime).toBe(60);
    const quadro = fonte.proximo();
    mudar(true);
    video.currentTime = 0;
    mudar(false);
    expect(video.currentTime).toBe(60);
    video.apresentar(60.04);
    expect((await quadro)?.tempoMs).toBeCloseTo(60_040);
  });

  it("não toca se o quadro é pedido com a página já escondida; o fim escondido não encerra", async () => {
    const fonte = await abrir();
    const primeiro = fonte.proximo();
    video.apresentar(1);
    await primeiro;
    // Esconder entre dois quadros, com o motor calculando: não há nada pedido.
    mudar(true);
    let chegou: Quadro | null | undefined;
    const segundo = fonte.proximo().then((q) => (chegou = q));
    expect(video.tocando).toBe(false);
    video.onended?.();
    await Promise.resolve();
    expect(chegou).toBeUndefined();
    mudar(false);
    mudar(true);
    mudar(false);
    expect(video.currentTime).toBe(1);
    expect(video.apresentar(1.033)).toBe(1);
    await segundo;
    expect(chegou?.tempoMs).toBeCloseTo(1033);

    // Visível, o fim encerra; depois de encerrada, a visibilidade não mexe mais no vídeo.
    const ultimo = fonte.proximo();
    video.onended?.();
    expect(await ultimo).toBeNull();
    fonte.encerrar();
    video.tocando = true;
    mudar(true);
    expect(video.tocando).toBe(true);
  });
});
