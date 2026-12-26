/**
 * Vídeo da fonte RTSP pelo gateway (F08-08c, #237; decisões W3 e W6; ADR 0016): leitura WHEP só de vídeo, sem
 * dependência nova. A oferta vai inteira, depois da coleta ICE (sem trickle), com o token de leitura no
 * `Authorization: Bearer`. A conexão só é dada como pronta quando chega mídia (a trilha deixa de estar muda).
 *
 * Quando a câmera não dá vídeo ao gateway (F08-08e, #244), ele responde 400 depois de uns 10 s, igual para senha errada,
 * caminho errado, IP sem câmera e porta fechada (medido no MediaMTX 1.23.0). A tela não tem como dizer qual foi, e nem
 * deve, para não servir de sonda da rede: é `fonte-sem-resposta`. `whep-indisponivel` é o gateway fora do ar.
 *
 * A perda avisa uma vez; quem reconecta é a tela, com uma leitura nova (`reconexao.ts`, #253). A perda vem da falta de vídeo (#247; Q1 a Q3), conferida uma vez
 * por segundo, porque o navegador leva cerca de 5 s para notar a queda da conexão. A queda do ICE por mais de
 * `perdaMs` e o fim da trilha também contam.
 */

export class ErroWhep extends Error {
  constructor(readonly motivo: "whep-recusado" | "whep-indisponivel" | "fonte-sem-resposta" | "sem-video") {
    super(motivo);
    this.name = "ErroWhep";
  }
}

/** O pedaço do `RTCPeerConnection` que a leitura usa, para os testes trocarem por um falso. */
export interface ConexaoPar {
  connectionState: string;
  iceGatheringState: string;
  localDescription: { sdp: string } | null;
  onconnectionstatechange: (() => void) | null;
  onicegatheringstatechange: (() => void) | null;
  ontrack: ((evento: { track: MediaStreamTrack }) => void) | null;
  addTransceiver(tipo: "video", opcoes: { direction: "recvonly" }): unknown;
  createOffer(): Promise<{ type: string; sdp?: string }>;
  setLocalDescription(descricao: { type: string; sdp?: string }): Promise<void>;
  setRemoteDescription(descricao: { type: "answer"; sdp: string }): Promise<void>;
  /** As estatísticas do WebRTC; delas só se usam os quadros de vídeo recebidos. */
  getStats(): Promise<{ forEach(ver: (item: unknown) => void): void }>;
  close(): void;
}

export interface OpcoesWhep {
  url: string;
  token: string;
  /** Chamada uma vez, se a conexão cair depois de pronta. */
  aoPerder?: () => void;
  /** O vídeo parou de chegar (`false`) ou voltou (`true`), antes de a fonte ser dada como perdida (Q2). */
  aoSinal?: (comSinal: boolean) => void;
  criarConexao?: () => ConexaoPar;
  criarFluxo?: (trilhas: MediaStreamTrack[]) => MediaStream;
  buscar?: typeof fetch;
  esperaIceMs?: number;
  esperaVideoMs?: number;
  perdaMs?: number;
}

/** Conferências seguidas sem quadro novo, uma por segundo: aviso provisório (Q2) e perda (Q3). */
const CONFERENCIA_MS = 1_000;
const CONFERENCIAS_SEM_SINAL = 2;
const CONFERENCIAS_PERDIDA = 5;

export interface LeituraWhep {
  fluxo: MediaStream;
  /** Fecha a conexão e encerra a sessão no gateway. Pode ser chamada mais de uma vez. */
  fechar: () => Promise<void>;
}

const padraoConexao = () => new RTCPeerConnection() as unknown as ConexaoPar;
const padraoFluxo = (trilhas: MediaStreamTrack[]) => new MediaStream(trilhas);

function esperar<T>(promessa: Promise<T>, ms: number, falha: () => Error): Promise<T> {
  let tempo: ReturnType<typeof setTimeout> | undefined;
  return Promise.race([
    promessa,
    new Promise<never>((_, rejeitar) => {
      tempo = setTimeout(() => {
        rejeitar(falha());
      }, ms);
    }),
  ]).finally(() => {
    clearTimeout(tempo);
  });
}

/** A coleta ICE termina, ou passa o limite: a oferta segue com os candidatos que houver. */
function coletaIce(conexao: ConexaoPar, ms: number): Promise<void> {
  if (conexao.iceGatheringState === "complete") {
    return Promise.resolve();
  }
  return new Promise((resolver) => {
    const tempo = setTimeout(resolver, ms);
    conexao.onicegatheringstatechange = () => {
      if (conexao.iceGatheringState === "complete") {
        clearTimeout(tempo);
        resolver();
      }
    };
  });
}

/** Os quadros de vídeo recebidos até agora, ou `null` se o navegador não os informa. */
async function quadrosRecebidos(conexao: ConexaoPar): Promise<number | null> {
  let quadros: number | null = null;
  (await conexao.getStats()).forEach((item) => {
    const rtp = item as { type?: string; kind?: string; framesReceived?: number };
    if (rtp.type === "inbound-rtp" && rtp.kind === "video") {
      quadros = rtp.framesReceived ?? null;
    }
  });
  return quadros;
}

/** A trilha com mídia: a remota nasce muda e deixa de estar quando chegam os primeiros pacotes. */
function midiaChegou(trilha: MediaStreamTrack): Promise<void> {
  if (!trilha.muted) {
    return Promise.resolve();
  }
  return new Promise((resolver) => {
    trilha.addEventListener(
      "unmute",
      () => {
        resolver();
      },
      { once: true },
    );
  });
}

export async function lerWhep(opcoes: OpcoesWhep): Promise<LeituraWhep> {
  const {
    url,
    token,
    aoPerder,
    aoSinal,
    criarConexao = padraoConexao,
    criarFluxo = padraoFluxo,
    buscar = fetch,
    esperaIceMs = 2_000,
    esperaVideoMs = 20_000,
    perdaMs = 5_000,
  } = opcoes;
  const conexao = criarConexao();
  let sessao: string | null = null;
  let fechada = false;
  let perdida = false;
  let espera: ReturnType<typeof setTimeout> | undefined;
  let conferencia: ReturnType<typeof setTimeout> | undefined;
  let comSinal = true;

  const sinalizar = (novo: boolean) => {
    if (comSinal !== novo) {
      comSinal = novo;
      aoSinal?.(novo);
    }
  };

  const fechar = async () => {
    if (fechada) {
      return;
    }
    fechada = true;
    clearTimeout(espera);
    clearTimeout(conferencia);
    sinalizar(true);
    conexao.onconnectionstatechange = null;
    conexao.close();
    if (sessao !== null) {
      // Melhor esforço: sem o DELETE, o gateway encerra a sessão quando o ICE cai.
      await buscar(sessao, { method: "DELETE", headers: { Authorization: `Bearer ${token}` } }).catch(() => undefined);
    }
  };

  const perder = () => {
    if (perdida || fechada) {
      return;
    }
    perdida = true;
    clearTimeout(espera);
    clearTimeout(conferencia);
    aoPerder?.();
  };

  /**
   * Confere se chegou quadro novo. Conta conferências, e não o relógio: se o navegador segurar os temporizadores (a
   * máquina suspensa, por exemplo), a volta não é tomada por perda.
   */
  const vigiar = (anterior: number | null, paradas: number) => {
    conferencia = setTimeout(() => {
      void quadrosRecebidos(conexao)
        .catch(() => null)
        .then((atual) => {
          if (fechada || perdida) {
            return;
          }
          // Sem a contagem não há o que comparar: vale só o estado da conexão.
          const seguidas = atual !== null && atual === anterior ? paradas + 1 : 0;
          if (seguidas >= CONFERENCIAS_PERDIDA) {
            perder();
            return;
          }
          sinalizar(seguidas < CONFERENCIAS_SEM_SINAL);
          vigiar(atual, seguidas);
        });
    }, CONFERENCIA_MS);
  };

  try {
    const trilha = new Promise<MediaStreamTrack>((resolver) => {
      conexao.ontrack = ({ track }) => {
        resolver(track);
      };
    });
    conexao.addTransceiver("video", { direction: "recvonly" });
    await conexao.setLocalDescription(await conexao.createOffer());
    await coletaIce(conexao, esperaIceMs);
    const oferta = conexao.localDescription?.sdp ?? "";

    let resposta: Response;
    try {
      resposta = await buscar(url, {
        method: "POST",
        headers: { "Content-Type": "application/sdp", Authorization: `Bearer ${token}` },
        body: oferta,
      });
    } catch {
      throw new ErroWhep("whep-indisponivel");
    }
    if (resposta.status === 401 || resposta.status === 403 || resposta.status === 404) {
      throw new ErroWhep("whep-recusado");
    }
    if (!resposta.ok) {
      throw new ErroWhep("fonte-sem-resposta");
    }
    const local = resposta.headers.get("Location");
    sessao = local === null ? null : new URL(local, url).href;
    await conexao.setRemoteDescription({ type: "answer", sdp: await resposta.text() });

    const recebida = await esperar(
      trilha.then(async (t) => {
        await midiaChegou(t);
        return t;
      }),
      esperaVideoMs,
      () => new ErroWhep("sem-video"),
    );

    conexao.onconnectionstatechange = () => {
      const estado = conexao.connectionState;
      if (estado === "failed" || estado === "closed") {
        perder();
      } else if (estado === "disconnected") {
        clearTimeout(espera);
        espera = setTimeout(perder, perdaMs);
      } else if (estado === "connected") {
        clearTimeout(espera);
      }
    };
    recebida.addEventListener("ended", perder, { once: true });
    vigiar(null, 0);
    return { fluxo: criarFluxo([recebida]), fechar };
  } catch (erro) {
    await fechar();
    throw erro instanceof ErroWhep ? erro : new ErroWhep("whep-indisponivel");
  }
}
