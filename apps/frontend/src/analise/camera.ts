/**
 * Câmeras do navegador (F08-06b, #225; decisões V2 e V6): a lista (webcam, USB, câmera virtual do OBS), a abertura
 * em 1280×720 ideal, a captura quadro a quadro com o instante de cada quadro no relógio da página e a gravação em WebM.
 *
 * Fica fora da cobertura (o jsdom não tem câmera nem vídeo): `tests/camera.test.ts` testa a captura com um leitor e um
 * vídeo falsos, e o E2E a exercita no Chromium com a câmera falsa.
 */

export interface CameraDisponivel {
  id: string;
  rotulo: string;
}

export class ErroCamera extends Error {
  constructor(readonly motivo: "sem-camera" | "camera-negada" | "camera-indisponivel") {
    super(motivo);
    this.name = "ErroCamera";
  }
}

const motivoDe = (erro: unknown): ErroCamera["motivo"] =>
  erro instanceof DOMException && (erro.name === "NotAllowedError" || erro.name === "SecurityError")
    ? "camera-negada"
    : erro instanceof DOMException && erro.name === "NotFoundError"
      ? "sem-camera"
      : "camera-indisponivel";

/** As câmeras do navegador. Pede a permissão antes, para os nomes aparecerem. */
export async function listarCameras(): Promise<CameraDisponivel[]> {
  const midia = typeof navigator === "undefined" ? undefined : navigator.mediaDevices;
  if (midia === undefined || typeof midia.getUserMedia !== "function") {
    throw new ErroCamera("camera-indisponivel");
  }
  try {
    const teste = await midia.getUserMedia({ video: true, audio: false });
    for (const trilha of teste.getTracks()) {
      trilha.stop();
    }
  } catch (erro) {
    throw new ErroCamera(motivoDe(erro));
  }
  const dispositivos = await midia.enumerateDevices();
  const cameras = dispositivos
    .filter((d) => d.kind === "videoinput" && d.deviceId !== "")
    .map((d, i) => ({ id: d.deviceId, rotulo: d.label === "" ? String(i + 1) : d.label }));
  if (cameras.length === 0) {
    throw new ErroCamera("sem-camera");
  }
  return cameras;
}

export async function abrirCamera(id: string): Promise<MediaStream> {
  try {
    return await navigator.mediaDevices.getUserMedia({
      video: { deviceId: { exact: id }, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
  } catch (erro) {
    throw new ErroCamera(motivoDe(erro));
  }
}

export function fecharCamera(fluxo: MediaStream): void {
  for (const trilha of fluxo.getTracks()) {
    trilha.stop();
  }
}

/** Largura, altura e quadros por segundo informados pela câmera. */
export function medidasDa(fluxo: MediaStream): { largura: number; altura: number; fps: number | null } {
  const ajustes = fluxo.getVideoTracks()[0]?.getSettings() ?? {};
  return {
    largura: ajustes.width ?? 0,
    altura: ajustes.height ?? 0,
    // A fonte RTSP informa um valor medido, com mais casas do que a API aceita (#253).
    fps: ajustes.frameRate !== undefined && ajustes.frameRate > 0 ? Math.round(ajustes.frameRate * 1000) / 1000 : null,
  };
}

/** Um quadro da câmera: o instante dele no relógio da página e, só se pedidos na hora, os pixels RGBA. */
export interface QuadroCapturado {
  capturadoMs: number;
  pixels(): { pixels: ArrayBuffer; largura: number; altura: number };
}

/**
 * De onde vem o instante de cada quadro: da captura (câmeras do navegador) ou da chegada ao navegador (fonte RTSP pelo
 * gateway; F08-08c, #237, decisão W4, que segue a G8 do ADR 0016).
 */
export type InstanteDoQuadro = "captura" | "chegada";

/** O leitor direto dos quadros de uma trilha, que ainda não está nos tipos do TypeScript. */
type LeitorDaTrilha = new (opcoes: { track: MediaStreamTrack; maxBufferSize?: number }) => {
  readable: ReadableStream<VideoFrame>;
};

const leitorDaTrilha = (): LeitorDaTrilha | undefined =>
  (globalThis as { MediaStreamTrackProcessor?: LeitorDaTrilha }).MediaStreamTrackProcessor;

/** A captura continua com a janela escondida? Sem o leitor direto, o navegador para de entregar os quadros (#250). */
export function capturaComJanelaEscondida(): boolean {
  return leitorDaTrilha() !== undefined;
}

/** Copia uma imagem para RGBA, num canvas reaproveitado entre os quadros. */
function copiador(): (
  imagem: CanvasImageSource,
  largura: number,
  altura: number,
) => ReturnType<QuadroCapturado["pixels"]> {
  const canvas = document.createElement("canvas");
  const contexto = canvas.getContext("2d", { willReadFrequently: true });
  if (contexto === null) {
    throw new ErroCamera("camera-indisponivel");
  }
  return (imagem, largura, altura) => {
    if (canvas.width !== largura || canvas.height !== altura) {
      canvas.width = largura;
      canvas.height = altura;
    }
    contexto.drawImage(imagem, 0, 0, largura, altura);
    return { pixels: contexto.getImageData(0, 0, largura, altura).data.buffer, largura, altura };
  };
}

/**
 * Lê os quadros direto da trilha (#250; J1): não depende de a página estar visível. O quadro não traz o instante da
 * captura nem o da chegada, e por isso vale o da leitura (J5). Cada quadro é fechado logo depois do uso: sem isso, a
 * câmera para de entregar os seguintes.
 */
function lerDaTrilha(
  Leitor: LeitorDaTrilha,
  fluxo: MediaStream,
  aoQuadro: (quadro: QuadroCapturado) => void,
): () => void {
  const trilha = fluxo.getVideoTracks().find((t) => t.readyState === "live");
  if (trilha === undefined) {
    throw new ErroCamera("camera-indisponivel");
  }
  const copiar = copiador();
  // Só o quadro mais novo espera: com a página ocupada, os velhos saem.
  const leitor = new Leitor({ track: trilha, maxBufferSize: 1 }).readable.getReader();
  let parado = false;
  const ler = async () => {
    for (;;) {
      const { done, value: quadro } = await leitor.read();
      if (done) {
        return;
      }
      try {
        if (!parado) {
          aoQuadro({
            capturadoMs: performance.now(),
            pixels: () => copiar(quadro, quadro.displayWidth, quadro.displayHeight),
          });
        }
      } finally {
        quadro.close();
      }
    }
  };
  ler().catch((erro: unknown) => {
    if (!parado) {
      reportError(erro);
    }
  });
  return () => {
    parado = true;
    leitor.cancel().catch(() => undefined);
  };
}

/** Os quadros apresentados (`requestVideoFrameCallback`), num navegador sem o leitor direto (J2). */
function lerDoVideo(
  video: HTMLVideoElement,
  aoQuadro: (quadro: QuadroCapturado) => void,
  instante: InstanteDoQuadro,
): () => void {
  if (typeof video.requestVideoFrameCallback !== "function") {
    throw new ErroCamera("camera-indisponivel");
  }
  const copiar = copiador();
  let parado = false;
  let pedido = 0;
  const proximo = () => {
    pedido = video.requestVideoFrameCallback((agora, meta) => {
      if (parado) {
        return;
      }
      const capturadoMs = (instante === "chegada" ? meta.receiveTime : meta.captureTime) ?? meta.expectedDisplayTime;
      aoQuadro({
        capturadoMs: Number.isFinite(capturadoMs) ? capturadoMs : agora,
        pixels: () => copiar(video, meta.width, meta.height),
      });
      proximo();
    });
  };
  proximo();
  return () => {
    parado = true;
    video.cancelVideoFrameCallback(pedido);
  };
}

/**
 * Mostra o fluxo no `video` e chama `aoQuadro` a cada quadro da câmera. O instante do quadro é o da leitura (J5). Num
 * navegador sem o leitor direto, é o `captureTime` da câmera, com `instante: "captura"`, ou o `receiveTime` do WebRTC,
 * com `"chegada"`; sem eles, vale o da apresentação. Os pixels só são copiados se o motor puder calcular o quadro.
 * Devolve a função que para.
 */
export async function capturar(
  video: HTMLVideoElement,
  fluxo: MediaStream,
  aoQuadro: (quadro: QuadroCapturado) => void,
  instante: InstanteDoQuadro = "captura",
): Promise<() => void> {
  video.muted = true;
  video.playsInline = true;
  video.srcObject = fluxo;
  await video.play();
  const Leitor = leitorDaTrilha();
  const parar = Leitor === undefined ? lerDoVideo(video, aoQuadro, instante) : lerDaTrilha(Leitor, fluxo, aoQuadro);
  return () => {
    parar();
    video.pause();
    video.srcObject = null;
  };
}

export interface Gravacao {
  /** Para a gravação e devolve o arquivo WebM. */
  parar(): Promise<Blob>;
}

/** O tipo de gravação aceito pelo navegador, ou `null` se ele não grava WebM. */
export function tipoDeGravacao(): string | null {
  if (typeof MediaRecorder === "undefined") {
    return null;
  }
  return (
    ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"].find((t) => MediaRecorder.isTypeSupported(t)) ??
    null
  );
}

export function gravar(fluxo: MediaStream, tipo: string): Gravacao {
  const gravador = new MediaRecorder(fluxo, { mimeType: tipo });
  const pedacos: Blob[] = [];
  gravador.ondataavailable = (evento) => {
    if (evento.data.size > 0) {
      pedacos.push(evento.data);
    }
  };
  gravador.start(1000);
  return {
    parar: () =>
      new Promise<Blob>((resolver) => {
        if (gravador.state === "inactive") {
          resolver(new Blob(pedacos, { type: "video/webm" }));
          return;
        }
        gravador.onstop = () => {
          resolver(new Blob(pedacos, { type: "video/webm" }));
        };
        gravador.stop();
      }),
  };
}
