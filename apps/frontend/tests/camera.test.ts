import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { capturaComJanelaEscondida, capturar, medidasDa, type QuadroCapturado } from "../src/analise/camera";

/** Um `MediaStreamTrackProcessor` falso: o teste entrega os quadros. */
class LeitorFalso {
  static criados: LeitorFalso[] = [];
  controle!: ReadableStreamDefaultController<VideoFrame>;
  cancelado = false;
  readable: ReadableStream<VideoFrame>;
  constructor(readonly opcoes: { track: MediaStreamTrack; maxBufferSize?: number }) {
    this.readable = new ReadableStream<VideoFrame>({
      start: (controle) => {
        this.controle = controle;
      },
      cancel: () => {
        this.cancelado = true;
      },
    });
    LeitorFalso.criados.push(this);
  }
}

const quadroFalso = () => ({ displayWidth: 4, displayHeight: 2, close: vi.fn() });
const fluxoCom = (readyState: string) => ({ getVideoTracks: () => [{ readyState }] }) as unknown as MediaStream;
const passar = () => new Promise((fim) => setTimeout(fim, 0));

describe("medidas da câmera", () => {
  const comFps = (frameRate?: number) =>
    ({
      getVideoTracks: () => [{ getSettings: () => ({ width: 1280, height: 720, frameRate }) }],
    }) as unknown as MediaStream;

  it("arredonda os quadros por segundo a 3 casas, como a API aceita (#253)", () => {
    expect(medidasDa(comFps(28.052346809364046))).toEqual({ largura: 1280, altura: 720, fps: 28.052 });
    expect(medidasDa(comFps(30)).fps).toBe(30);
    expect(medidasDa(comFps(0)).fps).toBeNull();
    expect(medidasDa(comFps()).fps).toBeNull();
  });
});

describe("captura da câmera (#250)", () => {
  let video: HTMLVideoElement;
  const desenhar = vi.fn();

  beforeEach(() => {
    LeitorFalso.criados = [];
    desenhar.mockClear();
    video = document.createElement("video");
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockReturnValue();
    Object.defineProperty(video, "srcObject", { value: null, writable: true });
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      drawImage: desenhar,
      getImageData: (_x: number, _y: number, l: number, a: number) => ({ data: new Uint8ClampedArray(l * a * 4) }),
    } as unknown as RenderingContext);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("lê direto da trilha, com o instante da leitura, sem depender do vídeo apresentado (J1, J5)", async () => {
    vi.stubGlobal("MediaStreamTrackProcessor", LeitorFalso);
    const apresentado = vi.fn();
    Object.assign(video, { requestVideoFrameCallback: apresentado });
    vi.spyOn(performance, "now").mockReturnValue(1234);
    const lidos: { ms: number; imagem: ReturnType<QuadroCapturado["pixels"]> }[] = [];
    const parar = await capturar(video, fluxoCom("live"), (q) => {
      lidos.push({ ms: q.capturadoMs, imagem: q.pixels() });
    });
    expect(capturaComJanelaEscondida()).toBe(true);
    const leitor = LeitorFalso.criados[0];
    expect(leitor.opcoes.maxBufferSize).toBe(1);
    const quadro = quadroFalso();
    leitor.controle.enqueue(quadro as unknown as VideoFrame);
    await passar();
    expect(lidos).toHaveLength(1);
    expect(lidos[0]?.ms).toBe(1234);
    expect(lidos[0]?.imagem).toMatchObject({ largura: 4, altura: 2 });
    expect(lidos[0]?.imagem.pixels.byteLength).toBe(32);
    expect(desenhar).toHaveBeenCalledWith(quadro, 0, 0, 4, 2);
    expect(quadro.close).toHaveBeenCalledOnce();
    expect(apresentado).not.toHaveBeenCalled();
    parar();
    await passar();
    expect(leitor.cancelado).toBe(true);
    expect(video.srcObject).toBeNull();
  });

  it("fecha todo quadro: o não usado, o que chega ao parar e o que falha", async () => {
    vi.stubGlobal("MediaStreamTrackProcessor", LeitorFalso);
    const relatado = vi.fn();
    vi.stubGlobal("reportError", relatado);
    const naoUsado = quadroFalso();
    const aoParar = quadroFalso();
    const vistos = vi.fn();
    const parar = await capturar(video, fluxoCom("live"), vistos);
    const primeiro = LeitorFalso.criados[0];
    primeiro.controle.enqueue(naoUsado as unknown as VideoFrame);
    await passar();
    expect(naoUsado.close).toHaveBeenCalledOnce();
    primeiro.controle.enqueue(aoParar as unknown as VideoFrame);
    parar();
    await passar();
    expect(aoParar.close).toHaveBeenCalledOnce();
    expect(vistos).toHaveBeenCalledOnce();
    expect(relatado).not.toHaveBeenCalled();

    const comFalha = quadroFalso();
    await capturar(video, fluxoCom("live"), () => {
      throw new Error("falhou");
    });
    LeitorFalso.criados[1].controle.enqueue(comFalha as unknown as VideoFrame);
    await passar();
    expect(comFalha.close).toHaveBeenCalledOnce();
    expect(relatado).toHaveBeenCalledOnce();
  });

  it("recusa a trilha já encerrada", async () => {
    vi.stubGlobal("MediaStreamTrackProcessor", LeitorFalso);
    await expect(capturar(video, fluxoCom("ended"), vi.fn())).rejects.toMatchObject({ motivo: "camera-indisponivel" });
  });

  it("sem o leitor direto, usa os quadros apresentados, com o instante da captura ou da chegada (J2)", async () => {
    expect(capturaComJanelaEscondida()).toBe(false);
    let apresentar: VideoFrameRequestCallback = () => undefined;
    const cancelar = vi.fn();
    Object.assign(video, {
      requestVideoFrameCallback: (volta: VideoFrameRequestCallback) => {
        apresentar = volta;
        return 7;
      },
      cancelVideoFrameCallback: cancelar,
    });
    const instantes: number[] = [];
    const meta = { captureTime: 10, receiveTime: 20, expectedDisplayTime: 30, width: 4, height: 2 };
    for (const instante of ["captura", "chegada"] as const) {
      const parar = await capturar(video, fluxoCom("live"), (q) => instantes.push(q.capturadoMs), instante);
      apresentar(40, meta as unknown as VideoFrameCallbackMetadata);
      parar();
    }
    expect(instantes).toEqual([10, 20]);
    expect(cancelar).toHaveBeenCalledTimes(2);
    await expect(capturar(document.createElement("video"), fluxoCom("live"), vi.fn())).rejects.toMatchObject({
      motivo: "camera-indisponivel",
    });
  });
});
