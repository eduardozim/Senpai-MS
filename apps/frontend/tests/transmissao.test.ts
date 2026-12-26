import type { InferResult, Mode, PoseFrameV1 } from "@senpai/browser-engine";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  abrirMotores,
  criarCamera,
  limiteDeMotores,
  motorDaCamera,
  type MotorAbertoLike,
  type QuadroDaCamera,
  type Vaga,
} from "../src/analise/ao-vivo";
import type { PedidoDeQuadro } from "../src/analise/processar";
import {
  criarTransmissao,
  enderecoTransmissao,
  ErroTransmissao,
  type EstadoTransmissao,
  type OpcoesTransmissao,
  type SocketVivo,
} from "../src/analise/transmissao";

const SHA = "a".repeat(64);
const TEMPOS = { preprocessMs: 0, inferenceMs: 0, postprocessMs: 0 };

function quadro(indice: number, tempoMs = indice * 33, pessoas = 1): PoseFrameV1 {
  return {
    schema_version: "pose.v1",
    source_id: "camera-teste",
    frame_index: indice,
    timestamp_ms: tempoMs,
    image: { width: 4, height: 2 },
    model: { name: "yolo26n-pose", weights_sha256: SHA, runtime: "cpu", precision: "fp32", params: {} },
    persons: Array.from({ length: pessoas }, (_, i) => ({
      person_index: i,
      bbox_xyxy: [0, 0, 1, 1],
      bbox_confidence: 0.9,
      keypoints: [],
    })),
  } as unknown as PoseFrameV1;
}

class SocketFalso implements SocketVivo {
  static criados: SocketFalso[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((evento: { data: unknown }) => void) | null = null;
  onclose: ((evento: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;
  enviadas: Record<string, unknown>[] = [];
  fechado = false;
  constructor() {
    SocketFalso.criados.push(this);
  }
  send(dados: string): void {
    this.enviadas.push(JSON.parse(dados) as Record<string, unknown>);
  }
  close(): void {
    this.fechado = true;
  }
  receber(dados: unknown): void {
    this.onmessage?.({ data: typeof dados === "string" ? dados : JSON.stringify(dados) });
  }
  cair(code = 1006): void {
    this.onerror?.();
    this.onclose?.({ code });
  }
  ultima(): Record<string, unknown> | undefined {
    return this.enviadas.at(-1);
  }
  doTipo(tipo: string): Record<string, unknown>[] {
    return this.enviadas.filter((m) => m.tipo === tipo);
  }
}

const ultimoSocket = (): SocketFalso => {
  const socket = SocketFalso.criados.at(-1);
  if (socket === undefined) {
    throw new Error("nenhum socket");
  }
  return socket;
};

describe("transmissão ao vivo", () => {
  let agora: number;
  let estados: EstadoTransmissao[];

  beforeEach(() => {
    vi.useFakeTimers();
    SocketFalso.criados = [];
    agora = 1000;
    estados = [];
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  const criar = (opcoes: Partial<OpcoesTransmissao> = {}) =>
    criarTransmissao({
      abrir: () => new SocketFalso(),
      aoMudar: (estado) => {
        estados.push(estado);
      },
      agora: () => agora,
      ...opcoes,
    });

  /** Responde o estado da conexão e as 5 trocas de relógio: ida e volta de 10 ms e servidor 1 000 000 ms à frente. */
  function conectar(socket: SocketFalso, ultimo: number | null = null, quadros = 0, idasVoltas = [30, 10, 20, 40, 50]) {
    socket.receber({ tipo: "estado", situacao: "aberta", quadros, ultimo_quadro: ultimo });
    for (const idaVolta of idasVoltas) {
      const pedido = socket.ultima();
      expect(pedido?.tipo).toBe("relogio");
      const enviado = Number(pedido?.cliente_ms);
      agora += idaVolta;
      socket.receber({ tipo: "relogio", cliente_ms: enviado, servidor_ms: enviado + idaVolta / 2 + 1_000_000 });
    }
  }

  it("acerta o relógio pela troca de menor ida e volta e envia o lote a cada 30 quadros", () => {
    const t = criar();
    const socket = ultimoSocket();
    expect(t.estado().fase).toBe("conectando");
    expect(t.diferencaMs()).toBeNull();
    socket.receber("não é JSON");
    socket.receber({ tipo: "relogio", cliente_ms: 1, servidor_ms: 2 });
    conectar(socket);
    expect(t.estado().fase).toBe("ao-vivo");
    expect(t.diferencaMs()).toBe(1_000_000);
    expect(socket.doTipo("relogio")).toHaveLength(5);

    for (let i = 0; i < 29; i += 1) {
      t.enviar(quadro(i), 2000 + i);
    }
    expect(socket.doTipo("lote")).toHaveLength(0);
    t.enviar(quadro(29), 2029);
    const [lote] = socket.doTipo("lote");
    expect(lote).toMatchObject({ tipo: "lote", numero: 1, descartados: 0, pulados: 0 });
    expect(lote.quadros).toHaveLength(30);
    expect((lote.capturados_ms as number[])[0]).toBe(1_002_000);

    // Um lote por vez: o seguinte espera a confirmação.
    for (let i = 30; i < 60; i += 1) {
      t.enviar(quadro(i), 2000 + i);
    }
    expect(socket.doTipo("lote")).toHaveLength(1);
    socket.receber({ tipo: "confirmado", numero: 99, quadros: 0, ultimo_quadro: null });
    socket.receber({ tipo: "confirmado", numero: 1, quadros: 30, ultimo_quadro: 29 });
    expect(socket.doTipo("lote")).toHaveLength(2);
    expect((socket.doTipo("lote")[1]?.quadros as PoseFrameV1[])[0]?.frame_index).toBe(30);
    expect(t.estado()).toMatchObject({ aceitos: 30, pendentes: 30 });
    t.fechar();
  });

  it("sem 30 quadros, o lote sai a cada 500 ms; o lote vazio leva os contadores, quando mudam", () => {
    const t = criar();
    const socket = ultimoSocket();
    conectar(socket);
    t.enviar(quadro(0), 2000);
    vi.advanceTimersByTime(250);
    expect(socket.doTipo("lote")).toHaveLength(0);
    agora += 500;
    vi.advanceTimersByTime(500);
    expect(socket.doTipo("lote")).toHaveLength(1);
    socket.receber({ tipo: "confirmado", numero: 1, quadros: 1, ultimo_quadro: 0 });

    agora += 600;
    vi.advanceTimersByTime(600);
    expect(socket.doTipo("lote")).toHaveLength(1);
    t.pular();
    agora += 600;
    vi.advanceTimersByTime(500);
    const vazio = socket.doTipo("lote")[1];
    expect(vazio).toMatchObject({ quadros: [], capturados_ms: [], pulados: 1 });
    socket.receber({ tipo: "confirmado", numero: 2, quadros: 1, ultimo_quadro: null });
    expect(t.estado()).toMatchObject({ pulados: 1, pendentes: 0 });
    t.fechar();
    t.pular();
    expect(t.estado().pulados).toBe(1);
  });

  it("passa de 300 quadros sem confirmação: descarta o mais antigo que não foi enviado", () => {
    const t = criar({ bufferMaximo: 40 });
    const socket = ultimoSocket();
    // Antes do relógio, nada sai: tudo fica no buffer.
    for (let i = 0; i < 45; i += 1) {
      t.enviar(quadro(i), 2000 + i);
    }
    expect(socket.doTipo("lote")).toHaveLength(0);
    expect(t.estado()).toMatchObject({ pendentes: 40, descartados: 5 });
    conectar(socket);
    const lote = socket.doTipo("lote")[0];
    expect((lote.quadros as PoseFrameV1[])[0]?.frame_index).toBe(5);
    expect(lote.descartados).toBe(5);
    // Com um lote em voo, o descarte pula os quadros dele.
    for (let i = 45; i < 60; i += 1) {
      t.enviar(quadro(i), 2000 + i);
    }
    expect(t.estado().descartados).toBe(20);
    socket.receber({ tipo: "confirmado", numero: 1, quadros: 30, ultimo_quadro: 34 });
    t.fechar();
  });

  it("reconecta com espera crescente, acerta o relógio de novo e reenvia a partir do último aceito", () => {
    const t = criar();
    let socket = ultimoSocket();
    conectar(socket);
    for (let i = 0; i < 30; i += 1) {
      t.enviar(quadro(i), 2000 + i);
    }
    socket.cair();
    expect(t.estado().fase).toBe("reconectando");
    vi.advanceTimersByTime(999);
    expect(SocketFalso.criados).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(SocketFalso.criados).toHaveLength(2);
    // A segunda tentativa falha: a espera dobra.
    ultimoSocket().cair(4503);
    vi.advanceTimersByTime(1999);
    expect(SocketFalso.criados).toHaveLength(2);
    vi.advanceTimersByTime(1);
    socket = ultimoSocket();
    expect(SocketFalso.criados).toHaveLength(3);
    // O servidor tinha aceitado até o quadro 9.
    conectar(socket, 9, 10);
    expect(socket.doTipo("relogio")).toHaveLength(5);
    expect(t.estado()).toMatchObject({ fase: "ao-vivo", reconexoes: 1, aceitos: 10, pendentes: 20 });
    agora += 500;
    vi.advanceTimersByTime(500);
    expect((socket.doTipo("lote")[0]?.quadros as PoseFrameV1[])[0]?.frame_index).toBe(10);
    t.fechar();
  });

  it("sem conexão por 2 minutos, a câmera para", () => {
    const t = criar({ recuoMaximoMs: 10_000 });
    ultimoSocket().cair();
    for (let i = 0; i < 20; i += 1) {
      agora += 10_000;
      vi.advanceTimersByTime(10_000);
      if (t.estado().fase === "parada") {
        break;
      }
      ultimoSocket().cair();
    }
    expect(t.estado()).toMatchObject({ fase: "parada", erro: "sem-conexao" });
    const n = SocketFalso.criados.length;
    vi.advanceTimersByTime(60_000);
    expect(SocketFalso.criados).toHaveLength(n);
    t.enviar(quadro(0), 0);
    expect(t.estado().pendentes).toBe(0);
  });

  it("abrir que falha agenda a reconexão", () => {
    let vezes = 0;
    const t = criar({
      abrir: () => {
        vezes += 1;
        if (vezes === 1) {
          throw new Error("sem rede");
        }
        return new SocketFalso();
      },
    });
    expect(t.estado().fase).toBe("reconectando");
    vi.advanceTimersByTime(1000);
    expect(SocketFalso.criados).toHaveLength(1);
    t.fechar();
  });

  it("concluir envia o que falta, depois o fim, e devolve a pose", async () => {
    const t = criar();
    const socket = ultimoSocket();
    conectar(socket);
    t.enviar(quadro(0), 2000);
    t.pular();
    const pose = t.concluir("video-1");
    expect(t.estado().fase).toBe("encerrando");
    expect(socket.doTipo("lote")).toHaveLength(1);
    // Quadro chegado depois do pedido de fim não entra.
    t.enviar(quadro(1), 2100);
    socket.receber({ tipo: "confirmado", numero: 1, quadros: 1, ultimo_quadro: 0 });
    expect(socket.ultima()).toEqual({ tipo: "fim", video_id: "video-1" });
    socket.receber({ tipo: "concluida", pose_id: "pose-1" });
    await expect(pose).resolves.toBe("pose-1");
    expect(t.estado().fase).toBe("concluida");
    expect(socket.fechado).toBe(true);
    await expect(t.concluir(null)).rejects.toThrow(ErroTransmissao);
    await expect(t.cancelar()).rejects.toThrow(ErroTransmissao);
  });

  it("erro do vídeo no fim: a transmissão continua e conclui sem ele", async () => {
    const t = criar();
    const socket = ultimoSocket();
    conectar(socket);
    const comVideo = t.concluir("video-1");
    expect(socket.ultima()).toEqual({ tipo: "fim", video_id: "video-1" });
    socket.receber({ tipo: "erro", codigo: "video-indisponivel" });
    await expect(comVideo).rejects.toMatchObject({ codigo: "video-indisponivel" });
    expect(t.estado().fase).toBe("ao-vivo");
    const semVideo = t.concluir(null);
    expect(socket.ultima()).toEqual({ tipo: "fim", video_id: null });
    socket.receber({ tipo: "concluida", pose_id: "pose-2" });
    await expect(semVideo).resolves.toBe("pose-2");
  });

  it("concluir durante a reconexão espera a volta e o relógio", async () => {
    const t = criar();
    conectar(ultimoSocket());
    t.enviar(quadro(0), 2000);
    ultimoSocket().cair();
    const pose = t.concluir(null);
    expect(t.estado().fase).toBe("reconectando");
    vi.advanceTimersByTime(1000);
    const socket = ultimoSocket();
    conectar(socket, null, 0);
    expect(socket.doTipo("lote")).toHaveLength(1);
    socket.receber({ tipo: "confirmado", numero: 1, quadros: 1, ultimo_quadro: 0 });
    expect(socket.ultima()).toEqual({ tipo: "fim", video_id: null });
    socket.receber({ tipo: "concluida", pose_id: "pose-3" });
    await expect(pose).resolves.toBe("pose-3");
  });

  it("servidor ocupado: o mesmo lote, o fim e o cancelamento vão de novo depois de 1 s", async () => {
    const t = criar();
    const socket = ultimoSocket();
    conectar(socket);
    for (let i = 0; i < 30; i += 1) {
      t.enviar(quadro(i), 2000 + i);
    }
    socket.receber({ tipo: "erro", codigo: "servidor-ocupado" });
    vi.advanceTimersByTime(1000);
    const lotes = socket.doTipo("lote");
    expect(lotes).toHaveLength(2);
    expect(lotes[1]?.numero).toBe(1);
    socket.receber({ tipo: "confirmado", numero: 1, quadros: 30, ultimo_quadro: 29 });

    const pose = t.concluir(null);
    expect(socket.doTipo("fim")).toHaveLength(1);
    socket.receber({ tipo: "erro", codigo: "servidor-ocupado" });
    vi.advanceTimersByTime(1000);
    expect(socket.doTipo("fim")).toHaveLength(2);
    socket.receber({ tipo: "concluida", pose_id: "pose-4" });
    await expect(pose).resolves.toBe("pose-4");

    const outra = criar();
    const segundo = ultimoSocket();
    conectar(segundo);
    const cancelada = outra.cancelar();
    expect(segundo.ultima()).toEqual({ tipo: "cancelar" });
    segundo.receber({ tipo: "erro", codigo: "servidor-ocupado" });
    vi.advanceTimersByTime(1000);
    expect(segundo.doTipo("cancelar")).toHaveLength(2);
    segundo.receber({ tipo: "cancelada" });
    await expect(cancelada).resolves.toBeUndefined();
    expect(outra.estado().fase).toBe("cancelada");
  });

  it("cancelar antes do relógio espera a sincronia; cancelar rejeita o fim pendente", async () => {
    const t = criar();
    const socket = ultimoSocket();
    const pose = t.concluir(null);
    const cancelada = t.cancelar();
    await expect(pose).rejects.toMatchObject({ codigo: "cancelada" });
    expect(socket.doTipo("cancelar")).toHaveLength(0);
    conectar(socket);
    expect(socket.ultima()).toEqual({ tipo: "cancelar" });
    socket.receber({ tipo: "cancelada" });
    await expect(cancelada).resolves.toBeUndefined();
  });

  it("quadro inválido: o erro e o fechamento 4409 encerram a câmera com o código", async () => {
    const t = criar();
    const socket = ultimoSocket();
    conectar(socket);
    const pose = t.concluir(null);
    socket.receber({ tipo: "concluida" });
    socket.receber({ tipo: "cancelada" });
    socket.receber({ tipo: "erro" });
    socket.cair(4409);
    await expect(pose).rejects.toMatchObject({ codigo: "erro-interno" });
    expect(t.estado()).toMatchObject({ fase: "falhou", erro: "erro-interno" });

    const outra = criar();
    const segundo = ultimoSocket();
    conectar(segundo);
    t.enviar(quadro(0), 0);
    segundo.receber({ tipo: "erro", codigo: "pose-invalida", quadro: 0 });
    segundo.cair(4409);
    expect(outra.estado()).toMatchObject({ fase: "falhou", erro: "pose-invalida" });
    // Fechamento depois do fim não muda nada.
    segundo.cair(1000);
    expect(outra.estado().fase).toBe("falhou");
  });

  it("transmissão já encerrada, sessão expirada e acesso recusado não reconectam", () => {
    const a = criar();
    ultimoSocket().cair(4409);
    expect(a.estado()).toMatchObject({ fase: "falhou", erro: "transmissao-encerrada" });
    const b = criar();
    ultimoSocket().cair(4401);
    expect(b.estado()).toMatchObject({ fase: "falhou", erro: "nao-autenticado" });
    const c = criar();
    ultimoSocket().cair(4403);
    expect(c.estado()).toMatchObject({ fase: "falhou", erro: "sem-permissao" });
    vi.advanceTimersByTime(20_000);
    expect(SocketFalso.criados).toHaveLength(3);
  });

  it("fechar para sem avisar o servidor", () => {
    const t = criar();
    const socket = ultimoSocket();
    conectar(socket);
    t.fechar();
    expect(socket.fechado).toBe(true);
    expect(t.estado().fase).toBe("parada");
    expect(socket.doTipo("cancelar")).toHaveLength(0);
    t.fechar();
    expect(estados.at(-1)?.fase).toBe("ao-vivo");
  });

  it("endereço do WebSocket na mesma origem, com ws ou wss", () => {
    expect(enderecoTransmissao("d1", "t1", "http://sistema.exemplo")).toBe(
      "ws://sistema.exemplo/api/v1/ws/transmissoes/t1?dojo_id=d1",
    );
    expect(enderecoTransmissao("d1", "t1", "https://sistema.exemplo")).toBe(
      "wss://sistema.exemplo/api/v1/ws/transmissoes/t1?dojo_id=d1",
    );
    expect(enderecoTransmissao("d1", "t1")).toBe(`ws://${window.location.host}/api/v1/ws/transmissoes/t1?dojo_id=d1`);
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Motores e câmeras
// ---------------------------------------------------------------------------------------------------------------

function motorFalso(modo: Mode): MotorAbertoLike & { fechado: boolean } {
  const motor = {
    fechado: false,
    cliente: {
      infer: (pedido: PedidoDeQuadro): Promise<InferResult> =>
        Promise.resolve({ frame: quadro(pedido.frameIndex, pedido.timestampMs), mode: modo, timings: TEMPOS }),
      close: () => {
        motor.fechado = true;
        return Promise.resolve();
      },
    },
    pronto: { mode: modo, gpu: null, fallbackReason: modo === "cpu" ? "sem WebGPU" : null },
  };
  return motor;
}

describe("motores da luta ao vivo", () => {
  it("um por câmera na GPU; na CPU, metade dos núcleos, ao menos um", () => {
    expect(limiteDeMotores(0, "webgpu", 8)).toBe(0);
    expect(limiteDeMotores(4, "webgpu", 2)).toBe(4);
    expect(limiteDeMotores(4, "cpu", 4)).toBe(2);
    expect(limiteDeMotores(4, "cpu", 16)).toBe(4);
    expect(limiteDeMotores(3, "cpu", 1)).toBe(1);
    expect(limiteDeMotores(2, "cpu", undefined)).toBe(1);
  });

  it("abre os motores com uma cópia dos bytes para cada worker", async () => {
    const bytes = new Uint8Array([1, 2, 3]).buffer;
    const copias: ArrayBuffer[] = [];
    const { motores, falhas } = await abrirMotores(
      bytes,
      3,
      (copia) => {
        copias.push(copia);
        return Promise.resolve(motorFalso("webgpu"));
      },
      2,
    );
    expect(motores).toHaveLength(3);
    expect(falhas).toEqual([]);
    expect(new Set(copias).size).toBe(3);
    expect(copias.every((c) => c !== bytes && c.byteLength === 3)).toBe(true);
  });

  it("na CPU, respeita o limite; a falha de um motor depois do primeiro deixa as câmeras dividirem", async () => {
    const cpu = await abrirMotores(new ArrayBuffer(1), 4, () => Promise.resolve(motorFalso("cpu")), 4);
    expect(cpu.motores).toHaveLength(2);

    let vezes = 0;
    const comFalha = await abrirMotores(
      new ArrayBuffer(1),
      4,
      () => {
        vezes += 1;
        return vezes === 2 ? Promise.reject(new Error("sem memória")) : Promise.resolve(motorFalso("webgpu"));
      },
      8,
    );
    expect(comFalha.motores).toHaveLength(1);
    expect(comFalha.falhas).toEqual(["sem memória"]);
    expect(motorDaCamera(["a", "b"], 0)).toBe("a");
    expect(motorDaCamera(["a", "b"], 3)).toBe("b");
    expect(() => motorDaCamera([], 0)).toThrow(RangeError);

    await expect(abrirMotores(new ArrayBuffer(1), 2, () => Promise.reject(new Error("x")), 4)).rejects.toThrow("x");
    let outra = 0;
    const naoErro = await abrirMotores(
      new ArrayBuffer(1),
      2,
      () => {
        outra += 1;
        // eslint-disable-next-line @typescript-eslint/prefer-promise-reject-errors -- o worker pode rejeitar com um valor que não é Error
        return outra === 2 ? Promise.reject("texto") : Promise.resolve(motorFalso("webgpu"));
      },
      4,
    );
    expect(naoErro.falhas).toEqual(["texto"]);
  });

  it("aquece cada motor ao abrir; o que falha no primeiro cálculo é fechado, e vale o modo que ficou (#253)", async () => {
    const abertos = [motorFalso("webgpu"), motorFalso("webgpu")];
    const calculos = abertos.map((m) => vi.spyOn(m.cliente, "infer"));
    calculos[1]?.mockRejectedValue(new Error("GPU sem memória"));
    let vez = 0;
    const abrir = () => Promise.resolve(abertos[vez++]);
    const { motores, falhas } = await abrirMotores(new ArrayBuffer(1), 2, abrir, 8);
    expect(calculos.map((c) => c.mock.calls.length)).toEqual([1, 1]);
    expect(calculos[0]?.mock.calls[0]?.[0].pixels.byteLength).toBe(1280 * 720 * 4);
    expect(motores).toHaveLength(1);
    expect(falhas).toEqual(["GPU sem memória"]);
    expect(abertos.map((m) => m.fechado)).toEqual([false, true]);

    // A GPU caiu no aquecimento, e o motor seguiu na CPU: o limite de motores é o da CPU.
    const caiu = await abrirMotores(
      new ArrayBuffer(1),
      4,
      () => {
        const motor = motorFalso("cpu");
        motor.pronto = { mode: "webgpu", gpu: null, fallbackReason: null };
        return Promise.resolve(motor);
      },
      4,
    );
    expect(caiu.motores).toHaveLength(2);
    expect(caiu.motores[0]?.pronto).toEqual({
      mode: "cpu",
      gpu: null,
      fallbackReason: "a GPU falhou no primeiro cálculo",
    });
  });
});

describe("câmera da luta ao vivo", () => {
  const esvaziar = () => new Promise<void>((pronto) => setTimeout(pronto, 0));
  const capturado = (capturadoMs: number, largura = 4, altura = 2): QuadroDaCamera => ({
    capturadoMs,
    pixels: () => ({ pixels: new ArrayBuffer(largura * altura * 4), largura, altura }),
  });

  /** Vaga com um motor que só responde quando o teste manda. */
  function vagaManual() {
    const pendentes: { pedido: PedidoDeQuadro; responder: (pessoas?: number) => void; falhar: () => void }[] = [];
    const vaga: Vaga = {
      ocupado: false,
      cliente: {
        infer: (pedido) =>
          new Promise<InferResult>((resolver, rejeitar) => {
            pendentes.push({
              pedido,
              responder: (pessoas = 1) => {
                resolver({
                  frame: quadro(pedido.frameIndex, pedido.timestampMs, pessoas),
                  mode: "webgpu",
                  timings: TEMPOS,
                });
              },
              falhar: () => {
                rejeitar(new Error("motor caiu"));
              },
            });
          }),
      },
    };
    return { vaga, pendentes };
  }

  const montar = (vaga: Vaga, inicioMs = 1000) => {
    const enviados: { quadro: PoseFrameV1; capturadoMs: number }[] = [];
    const pular = vi.fn();
    const aoMedir = vi.fn();
    const aoFalhar = vi.fn();
    const camera = criarCamera({
      vaga,
      sourceId: "camera-1",
      inicioMs,
      enviar: (q, capturadoMs) => {
        enviados.push({ quadro: q, capturadoMs });
      },
      pular,
      aoMedir,
      aoFalhar,
    });
    return { camera, enviados, pular, aoMedir, aoFalhar };
  };

  it("motor ocupado: o quadro é pulado; o tempo vem da captura, a partir do início comum", async () => {
    const { vaga, pendentes } = vagaManual();
    const { camera, enviados, pular } = montar(vaga);
    camera.aoQuadro(capturado(1500.1234));
    camera.aoQuadro(capturado(1533));
    expect(pular).toHaveBeenCalledTimes(1);
    expect(pendentes[0]?.pedido).toMatchObject({ frameIndex: 0, timestampMs: 500.123, sourceId: "camera-1" });
    pendentes[0]?.responder(0);
    await camera.parar();
    expect(enviados).toHaveLength(1);
    expect(enviados[0]?.capturadoMs).toBe(1500.1234);
    expect(camera.medidas()).toMatchObject({ quadros: 1, comPessoa: 0, pulados: 1, modo: "webgpu", largura: 4 });
    camera.aoQuadro(capturado(1600));
    expect(pendentes).toHaveLength(1);
  });

  it("mede o fps nos instantes dos quadros calculados e ignora o quadro de outro tamanho", async () => {
    const { vaga, pendentes } = vagaManual();
    const { camera, pular } = montar(vaga, 0);
    camera.aoQuadro(capturado(0));
    expect(camera.medidas().fps).toBeNull();
    for (let i = 0; i < 4; i += 1) {
      pendentes.at(-1)?.responder();
      await esvaziar();
      camera.aoQuadro(capturado((i + 1) * 100));
    }
    pendentes.at(-1)?.responder();
    await camera.parar();
    expect(camera.medidas()).toMatchObject({ quadros: 5, comPessoa: 5, fps: 10 });

    const outra = vagaManual();
    const segunda = montar(outra.vaga, 0);
    segunda.camera.aoQuadro(capturado(0));
    outra.pendentes[0]?.responder();
    await segunda.camera.parar().then(() => undefined);
    const terceira = montar(outra.vaga, 0);
    terceira.camera.aoQuadro(capturado(0, 4, 2));
    outra.pendentes[1]?.responder();
    await esvaziar();
    terceira.camera.aoQuadro(capturado(5000, 8, 2));
    expect(terceira.pular).toHaveBeenCalledTimes(1);
    // A tela fica sabendo na hora; de volta ao tamanho do começo, os quadros entram de novo (#264).
    expect(terceira.aoMedir).toHaveBeenLastCalledWith(expect.objectContaining({ tamanhoMudou: true, largura: 4 }));
    terceira.camera.aoQuadro(capturado(5100, 4, 2));
    outra.pendentes[2]?.responder();
    await esvaziar();
    expect(terceira.aoMedir).toHaveBeenLastCalledWith(expect.objectContaining({ tamanhoMudou: false, quadros: 2 }));
    expect(pular).not.toHaveBeenCalled();
  });

  it("a janela do fps descarta os instantes antigos; tempo parado não mede fps", async () => {
    const { vaga, pendentes } = vagaManual();
    const { camera } = montar(vaga, 0);
    for (const t of [0, 0, 3000, 3100]) {
      camera.aoQuadro(capturado(t));
      pendentes.at(-1)?.responder();
      await esvaziar();
    }
    expect(camera.medidas().fps).toBe(10);
    const parada = vagaManual();
    const segunda = montar(parada.vaga, 0);
    for (const t of [0, 0]) {
      segunda.camera.aoQuadro(capturado(t));
      parada.pendentes.at(-1)?.responder();
      await esvaziar();
    }
    expect(segunda.camera.medidas().fps).toBeNull();
  });

  it("erro do motor para a câmera e avisa uma vez", async () => {
    const { vaga, pendentes } = vagaManual();
    const { camera, aoFalhar, enviados } = montar(vaga);
    camera.aoQuadro(capturado(1000));
    pendentes[0]?.falhar();
    await esvaziar();
    await camera.parar();
    expect(aoFalhar).toHaveBeenCalledTimes(1);
    expect(enviados).toHaveLength(0);
    expect(vaga.ocupado).toBe(false);
    camera.aoQuadro(capturado(1100));
    expect(pendentes).toHaveLength(1);
  });
});
