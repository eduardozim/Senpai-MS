/**
 * Vídeo da fonte RTSP pelo gateway (F08-08c, #237; decisões W3 e W6; ADR 0016): leitura WHEP só de vídeo, sem
 * dependência nova. A oferta vai inteira, depois da coleta ICE (sem trickle), com o token de leitura no
 * `Authorization: Bearer`. A conexão só é dada como pronta quando chega mídia (a trilha deixa de estar muda).
 *
 * Quando a câmera não dá vídeo ao gateway (F08-08e, #244), ele responde 400 depois de uns 10 s, igual para senha errada,
 * caminho errado, IP sem câmera e porta fechada (medido no MediaMTX 1.23.0). A tela não tem como dizer qual foi, e nem
 * deve, para não servir de sonda da rede: é `fonte-sem-resposta`. `whep-indisponivel` é o gateway fora do ar.
 *
 * Sem reconexão nesta etapa (W6): uma queda do ICE por mais de `perdaMs`, ou o fim da trilha, avisa uma vez.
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
  close(): void;
}

export interface OpcoesWhep {
  url: string;
  token: string;
  /** Chamada uma vez, se a conexão cair depois de pronta. */
  aoPerder?: () => void;
  criarConexao?: () => ConexaoPar;
  criarFluxo?: (trilhas: MediaStreamTrack[]) => MediaStream;
  buscar?: typeof fetch;
  esperaIceMs?: number;
  esperaVideoMs?: number;
  perdaMs?: number;
}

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

  const fechar = async () => {
    if (fechada) {
      return;
    }
    fechada = true;
    clearTimeout(espera);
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
    aoPerder?.();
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
    return { fluxo: criarFluxo([recebida]), fechar };
  } catch (erro) {
    await fechar();
    throw erro instanceof ErroWhep ? erro : new ErroWhep("whep-indisponivel");
  }
}
