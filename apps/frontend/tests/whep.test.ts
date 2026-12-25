import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ErroWhep, lerWhep, type ConexaoPar, type OpcoesWhep } from "../src/analise/whep";

const URL_WHEP = "http://127.0.0.1:8889/t-abc-123/whep";

class TrilhaFalsa extends EventTarget {
  constructor(public muted = true) {
    super();
  }
  chegar() {
    this.muted = false;
    this.dispatchEvent(new Event("unmute"));
  }
  terminar() {
    this.dispatchEvent(new Event("ended"));
  }
}

class ConexaoFalsa implements ConexaoPar {
  connectionState = "new";
  iceGatheringState = "new";
  localDescription: { sdp: string } | null = null;
  onconnectionstatechange: (() => void) | null = null;
  onicegatheringstatechange: (() => void) | null = null;
  ontrack: ((evento: { track: MediaStreamTrack }) => void) | null = null;
  transceptores: unknown[] = [];
  remota: { type: string; sdp: string } | null = null;
  fechada = false;
  trilha = new TrilhaFalsa();

  constructor(private readonly coleta: "imediata" | "evento" | "nunca" = "evento") {}

  addTransceiver(tipo: "video", opcoes: { direction: "recvonly" }) {
    this.transceptores.push([tipo, opcoes]);
    return {};
  }
  createOffer() {
    return Promise.resolve({ type: "offer", sdp: "v=0 oferta" });
  }
  setLocalDescription(descricao: { type: string; sdp?: string }) {
    this.localDescription = { sdp: `${descricao.sdp ?? ""} com candidatos` };
    if (this.coleta === "imediata") {
      this.iceGatheringState = "complete";
    } else if (this.coleta === "evento") {
      setTimeout(() => {
        this.iceGatheringState = "gathering";
        this.onicegatheringstatechange?.();
        this.iceGatheringState = "complete";
        this.onicegatheringstatechange?.();
      }, 0);
    }
    return Promise.resolve();
  }
  setRemoteDescription(descricao: { type: "answer"; sdp: string }) {
    this.remota = descricao;
    queueMicrotask(() => {
      this.ontrack?.({ track: this.trilha as unknown as MediaStreamTrack });
    });
    return Promise.resolve();
  }
  close() {
    this.fechada = true;
  }
  mudar(estado: string) {
    this.connectionState = estado;
    this.onconnectionstatechange?.();
  }
}

type Chamada = { url: string; init: RequestInit };

function buscador(resposta: () => Response | Promise<Response>) {
  const chamadas: Chamada[] = [];
  const buscar = vi.fn((url: string, init?: RequestInit) => {
    chamadas.push({ url, init: init ?? {} });
    return Promise.resolve(init?.method === "DELETE" ? new Response(null, { status: 200 }) : resposta());
  });
  return { chamadas, buscar: buscar as unknown as typeof fetch };
}

const resposta201 = (local: string | null = "/t-abc-123/whep/sessao-1") =>
  new Response("v=0 resposta", { status: 201, headers: local === null ? {} : { Location: local } });

function opcoes(conexao: ConexaoFalsa, buscar: typeof fetch, extra: Partial<OpcoesWhep> = {}): OpcoesWhep {
  return {
    url: URL_WHEP,
    token: "token-de-leitura",
    criarConexao: () => conexao,
    criarFluxo: (trilhas) => ({ trilhas }) as unknown as MediaStream,
    buscar,
    ...extra,
  };
}

describe("lerWhep", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("envia a oferta completa com o token e só fica pronta quando chega mídia", async () => {
    const conexao = new ConexaoFalsa();
    const { chamadas, buscar } = buscador(() => resposta201());
    let pronta = false;
    const leitura = lerWhep(opcoes(conexao, buscar)).then((l) => {
      pronta = true;
      return l;
    });
    await vi.advanceTimersByTimeAsync(0);
    expect(pronta).toBe(false);
    expect(conexao.transceptores).toEqual([["video", { direction: "recvonly" }]]);
    expect(chamadas[0]?.url).toBe(URL_WHEP);
    expect(chamadas[0]?.init.method).toBe("POST");
    expect(chamadas[0]?.init.body).toBe("v=0 oferta com candidatos");
    expect(chamadas[0]?.init.headers).toEqual({
      "Content-Type": "application/sdp",
      Authorization: "Bearer token-de-leitura",
    });
    expect(conexao.remota).toEqual({ type: "answer", sdp: "v=0 resposta" });

    conexao.trilha.chegar();
    const { fluxo, fechar } = await leitura;
    expect((fluxo as unknown as { trilhas: unknown[] }).trilhas).toEqual([conexao.trilha]);

    await fechar();
    await fechar();
    expect(conexao.fechada).toBe(true);
    const apagar = chamadas.filter((c) => c.init.method === "DELETE");
    expect(apagar).toHaveLength(1);
    expect(apagar[0]?.url).toBe("http://127.0.0.1:8889/t-abc-123/whep/sessao-1");
    expect(apagar[0]?.init.headers).toEqual({ Authorization: "Bearer token-de-leitura" });
  });

  it("aceita a trilha que já chega com mídia e a coleta ICE já completa; sem Location, não apaga", async () => {
    const conexao = new ConexaoFalsa("imediata");
    conexao.trilha = new TrilhaFalsa(false);
    const { chamadas, buscar } = buscador(() => resposta201(null));
    const { fechar } = await lerWhep(opcoes(conexao, buscar));
    await fechar();
    expect(chamadas.map((c) => c.init.method)).toEqual(["POST"]);
  });

  it("sem o fim da coleta ICE, a oferta segue depois do limite", async () => {
    const conexao = new ConexaoFalsa("nunca");
    conexao.trilha = new TrilhaFalsa(false);
    const { chamadas, buscar } = buscador(() => resposta201());
    const leitura = lerWhep(opcoes(conexao, buscar, { esperaIceMs: 2_000 }));
    await vi.advanceTimersByTimeAsync(1_999);
    expect(chamadas).toHaveLength(0);
    await vi.advanceTimersByTimeAsync(1);
    await leitura;
    expect(chamadas).toHaveLength(1);
  });

  it.each([401, 403, 404])("%i do gateway: recusado, e a conexão fecha", async (status) => {
    const conexao = new ConexaoFalsa();
    const { buscar } = buscador(() => new Response(null, { status }));
    const falha = lerWhep(opcoes(conexao, buscar)).catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(0);
    const erro = await falha;
    expect(erro).toBeInstanceOf(ErroWhep);
    expect((erro as ErroWhep).motivo).toBe("whep-recusado");
    expect(conexao.fechada).toBe(true);
  });

  it("gateway fora do ar é indisponível; gateway que responde com erro é a câmera sem resposta", async () => {
    for (const [buscar, motivo] of [
      [buscador(() => new Response(null, { status: 400 })).buscar, "fonte-sem-resposta"],
      [buscador(() => new Response(null, { status: 500 })).buscar, "fonte-sem-resposta"],
      [vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))) as unknown as typeof fetch, "whep-indisponivel"],
    ] as const) {
      const falha = lerWhep(opcoes(new ConexaoFalsa(), buscar)).catch((e: unknown) => e);
      await vi.advanceTimersByTimeAsync(0);
      expect(((await falha) as ErroWhep).motivo).toBe(motivo);
    }
  });

  it("uma falha inesperada vira indisponível", async () => {
    const conexao = new ConexaoFalsa();
    conexao.createOffer = () => Promise.reject(new Error("sem codec"));
    const erro = await lerWhep(opcoes(conexao, buscador(() => resposta201()).buscar)).catch((e: unknown) => e);
    expect((erro as ErroWhep).motivo).toBe("whep-indisponivel");
    expect(conexao.fechada).toBe(true);
  });

  it("sem mídia no limite: sem vídeo, e a sessão é apagada", async () => {
    const conexao = new ConexaoFalsa();
    const { chamadas, buscar } = buscador(() => resposta201());
    const falha = lerWhep(opcoes(conexao, buscar, { esperaVideoMs: 20_000 })).catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(20_000);
    expect(((await falha) as ErroWhep).motivo).toBe("sem-video");
    expect(conexao.fechada).toBe(true);
    expect(chamadas.map((c) => c.init.method)).toEqual(["POST", "DELETE"]);
  });

  describe("depois de pronta", () => {
    async function pronta(aoPerder: () => void) {
      const conexao = new ConexaoFalsa("imediata");
      conexao.trilha = new TrilhaFalsa(false);
      const leitura = await lerWhep(
        opcoes(conexao, buscador(() => resposta201()).buscar, { aoPerder, perdaMs: 5_000 }),
      );
      return { conexao, leitura };
    }

    it("uma queda curta que volta não avisa; uma longa avisa uma vez", async () => {
      const aoPerder = vi.fn();
      const { conexao } = await pronta(aoPerder);
      conexao.mudar("disconnected");
      await vi.advanceTimersByTimeAsync(4_000);
      conexao.mudar("connected");
      await vi.advanceTimersByTimeAsync(10_000);
      expect(aoPerder).not.toHaveBeenCalled();
      conexao.mudar("disconnected");
      await vi.advanceTimersByTimeAsync(5_000);
      conexao.mudar("failed");
      expect(aoPerder).toHaveBeenCalledTimes(1);
    });

    it.each(["failed", "closed"])("%s avisa na hora", async (estado) => {
      const aoPerder = vi.fn();
      const { conexao } = await pronta(aoPerder);
      conexao.mudar(estado);
      expect(aoPerder).toHaveBeenCalledTimes(1);
    });

    it("o fim da trilha avisa; depois de fechar, nada avisa", async () => {
      const aoPerder = vi.fn();
      const { conexao } = await pronta(aoPerder);
      conexao.trilha.terminar();
      expect(aoPerder).toHaveBeenCalledTimes(1);

      const outro = vi.fn();
      const segunda = await pronta(outro);
      segunda.conexao.mudar("disconnected");
      await segunda.leitura.fechar();
      await vi.advanceTimersByTimeAsync(10_000);
      segunda.conexao.trilha.terminar();
      expect(outro).not.toHaveBeenCalled();
    });
  });
});
