/**
 * Motores e câmeras da luta ao vivo (F08-06b, #225; decisão V3 revista).
 *
 * - **Motores:** um por câmera, cada um no seu worker. O modelo é baixado e conferido uma vez; cada worker recebe uma
 *   cópia dos bytes. Na CPU, no máximo `max(1, floor(núcleos / 2))` motores. A câmera sem motor próprio (pelo limite ou
 *   porque a abertura falhou) divide um motor aberto, em rodízio, com um aviso na tela.
 * - **Aquecimento (#253):** o primeiro cálculo na GPU leva cerca de 2 s, porque compila os programas dela. Cada motor
 *   calcula uma imagem vazia ao abrir; sem isso, a luta começava com uma falta que parecia da câmera.
 * - **Câmera:** o quadro que chega com o motor ocupado é pulado e contado (`pulados`). O `timestamp_ms` vem do instante
 *   da captura, a partir de um início comum a todas as câmeras: a sincronia não depende do motor.
 */
import type { InferResult, Mode, PoseFrameV1 } from "@senpai/browser-engine";

import type { PedidoDeQuadro } from "./processar";

export interface MotorAbertoLike {
  cliente: { infer(pedido: PedidoDeQuadro): Promise<InferResult>; close(): Promise<void> };
  pronto: { mode: Mode; gpu: unknown; fallbackReason: string | null };
}

/** Quantos motores abrir para tantas câmeras, no modo do primeiro motor. */
export function limiteDeMotores(cameras: number, modo: Mode, nucleos: number | undefined): number {
  if (cameras <= 0) {
    return 0;
  }
  if (modo === "cpu") {
    return Math.min(cameras, Math.max(1, Math.floor((nucleos ?? 2) / 2)));
  }
  return cameras;
}

export interface Motores<M extends MotorAbertoLike = MotorAbertoLike> {
  motores: M[];
  /** Detalhe das aberturas que falharam depois da primeira; a câmera delas divide um motor aberto. */
  falhas: string[];
}

const detalheDe = (erro: unknown) => (erro instanceof Error ? erro.message : String(erro));

/** O formato não importa: depois do primeiro cálculo, outro tamanho de imagem não custa de novo. */
const AQUECIMENTO = { width: 1280, height: 720 };

/** Faz o primeiro cálculo do motor recém-aberto. Se ele falha, o motor é fechado, e a falha conta como a da abertura. */
async function aquecer<M extends MotorAbertoLike>(motor: M): Promise<M> {
  const { width, height } = AQUECIMENTO;
  try {
    const { mode } = await motor.cliente.infer({
      pixels: new ArrayBuffer(width * height * 4),
      width,
      height,
      sourceId: "aquecimento",
      frameIndex: 0,
      timestampMs: 0,
    });
    // O motor pode ter trocado a GPU pela CPU neste cálculo: quem abre precisa saber o modo que ficou.
    return mode === motor.pronto.mode
      ? motor
      : { ...motor, pronto: { mode, gpu: null, fallbackReason: "a GPU falhou no primeiro cálculo" } };
  } catch (erro) {
    void motor.cliente.close().catch(() => undefined);
    throw erro;
  }
}

/**
 * Abre e aquece os motores, um de cada vez (a abertura simultânea disputa a GPU). A falha do primeiro sobe; as outras ficam
 * em `falhas`, e as câmeras passam a dividir os motores abertos.
 */
export async function abrirMotores<M extends MotorAbertoLike>(
  bytes: ArrayBuffer,
  cameras: number,
  abrir: (copia: ArrayBuffer) => Promise<M>,
  nucleos: number | undefined,
): Promise<Motores<M>> {
  const primeiro = await aquecer(await abrir(bytes.slice(0)));
  const motores = [primeiro];
  const falhas: string[] = [];
  const limite = limiteDeMotores(cameras, primeiro.pronto.mode, nucleos);
  while (motores.length < limite) {
    try {
      motores.push(await aquecer(await abrir(bytes.slice(0))));
    } catch (erro) {
      falhas.push(detalheDe(erro));
      break;
    }
  }
  return { motores, falhas };
}

/** O motor de cada câmera, em rodízio. */
export const motorDaCamera = <M>(motores: readonly M[], camera: number): M => {
  const motor = motores[camera % motores.length];
  if (motor === undefined) {
    throw new RangeError("sem motor");
  }
  return motor;
};

/** Uma vaga de motor: o cliente e se ele está calculando um quadro. */
export interface Vaga {
  cliente: { infer(pedido: PedidoDeQuadro): Promise<InferResult> };
  ocupado: boolean;
}

export interface QuadroDaCamera {
  capturadoMs: number;
  pixels(): { pixels: ArrayBuffer; largura: number; altura: number };
}

export interface MedidasDaCamera {
  quadros: number;
  comPessoa: number;
  pulados: number;
  fps: number | null;
  modo: Mode | null;
  largura: number | null;
  altura: number | null;
  /** A imagem está com outro tamanho (o celular girou, por exemplo): os quadros não entram até ela voltar. */
  tamanhoMudou: boolean;
}

export interface OpcoesCamera {
  vaga: Vaga;
  sourceId: string;
  /** Início comum das câmeras, no relógio da página: o `timestamp_ms` zero. */
  inicioMs: number;
  enviar: (quadro: PoseFrameV1, capturadoMs: number) => void;
  pular: () => void;
  aoMedir: (medidas: MedidasDaCamera) => void;
  aoFalhar: (erro: unknown) => void;
  /** Janela da medida do fps, em ms. */
  janelaMs?: number;
}

export interface Camera {
  aoQuadro(quadro: QuadroDaCamera): void;
  /** Para de aceitar quadros e espera o que está no motor. */
  parar(): Promise<void>;
  medidas(): MedidasDaCamera;
}

export function criarCamera(opcoes: OpcoesCamera): Camera {
  const { vaga, sourceId, inicioMs, enviar, pular, aoMedir, aoFalhar, janelaMs = 2000 } = opcoes;
  let parado = false;
  let proximo = 0;
  let comPessoa = 0;
  let pulados = 0;
  let modo: Mode | null = null;
  let largura: number | null = null;
  let altura: number | null = null;
  let tamanhoMudou = false;
  let emCurso: Promise<void> = Promise.resolve();
  const tempos: number[] = [];

  const fps = (): number | null => {
    if (tempos.length < 2) {
      return null;
    }
    const primeiro = tempos[0] ?? 0;
    const ultimo = tempos[tempos.length - 1] ?? 0;
    return ultimo > primeiro ? Math.round(((tempos.length - 1) * 1000 * 10) / (ultimo - primeiro)) / 10 : null;
  };
  const medidas = (): MedidasDaCamera => ({
    quadros: proximo,
    comPessoa,
    pulados,
    fps: fps(),
    modo,
    largura,
    altura,
    tamanhoMudou,
  });

  return {
    aoQuadro(quadro) {
      if (parado) {
        return;
      }
      if (vaga.ocupado) {
        pulados += 1;
        pular();
        aoMedir(medidas());
        return;
      }
      const { pixels, largura: w, altura: h } = quadro.pixels();
      if (largura === null) {
        largura = w;
        altura = h;
      } else if (w !== largura || h !== altura) {
        // A câmera mudou de tamanho no meio: o quadro não entra (a pose precisa de uma só medida).
        pulados += 1;
        pular();
        tamanhoMudou = true;
        aoMedir(medidas());
        return;
      }
      tamanhoMudou = false;
      const frameIndex = proximo;
      proximo += 1;
      const timestampMs = Math.round(Math.max(0, quadro.capturadoMs - inicioMs) * 1000) / 1000;
      vaga.ocupado = true;
      emCurso = vaga.cliente
        .infer({ pixels, width: w, height: h, sourceId, frameIndex, timestampMs })
        .then((resultado) => {
          modo = resultado.mode;
          if (resultado.frame.persons.length > 0) {
            comPessoa += 1;
          }
          tempos.push(quadro.capturadoMs);
          while (tempos.length > 1 && quadro.capturadoMs - (tempos[0] ?? 0) > janelaMs) {
            tempos.shift();
          }
          enviar(resultado.frame, quadro.capturadoMs);
          aoMedir(medidas());
        })
        .catch((erro: unknown) => {
          if (!parado) {
            parado = true;
            aoFalhar(erro);
          }
        })
        .finally(() => {
          vaga.ocupado = false;
        });
    },
    async parar() {
      parado = true;
      await emCurso;
    },
    medidas,
  };
}
