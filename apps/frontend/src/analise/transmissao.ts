/**
 * Transmissão ao vivo dos pontos de uma câmera (F08-06b, #225; decisões V4, V5 e V8), pelo WebSocket
 * `/api/v1/ws/transmissoes/{id}` da F08-06a (#223).
 *
 * - **Relógio (V4):** ao conectar, e de novo a cada reconexão, 5 trocas de relógio; vale a de menor ida e volta. O
 *   instante da captura vai no relógio do servidor, calculado na hora do envio.
 * - **Lotes (V5):** um lote a cada 500 ms ou 30 quadros, um por vez, esperando a confirmação. Até 300 quadros sem
 *   confirmação; passou disso, sai o mais antigo que ainda não foi enviado, e ele conta como descartado.
 * - **Reconexão (V5):** espera de 1 s, dobrando até 10 s. Ao voltar, o servidor diz o último quadro aceito, e o resto
 *   é reenviado. Sem conexão por 2 minutos, a câmera para com um aviso.
 *
 * O socket e o relógio entram por parâmetro: os testes usam um WebSocket falso e os temporizadores falsos do Vitest.
 */
import type { PoseFrameV1 } from "@senpai/browser-engine";

/** Fechamentos do servidor (F08-06a). */
export const FECHAMENTO = { normal: 1000, naoAutenticado: 4401, recusado: 4403, inativa: 4408, encerrada: 4409 };

export interface SocketVivo {
  onopen: (() => void) | null;
  onmessage: ((evento: { data: unknown }) => void) | null;
  onclose: ((evento: { code: number }) => void) | null;
  onerror: (() => void) | null;
  send(dados: string): void;
  close(): void;
}

export type FaseTransmissao =
  | "conectando"
  | "sincronizando"
  | "ao-vivo"
  | "reconectando"
  | "encerrando"
  | "concluida"
  | "cancelada"
  | "parada"
  | "falhou";

export interface EstadoTransmissao {
  fase: FaseTransmissao;
  /** Quadros que o servidor já aceitou. */
  aceitos: number;
  /** Quadros esperando confirmação, no navegador. */
  pendentes: number;
  descartados: number;
  pulados: number;
  reconexoes: number;
  /** Código do erro, quando parou ou falhou. */
  erro: string | null;
}

export class ErroTransmissao extends Error {
  constructor(readonly codigo: string) {
    super(codigo);
    this.name = "ErroTransmissao";
  }
}

export interface OpcoesTransmissao {
  abrir: () => SocketVivo;
  aoMudar: (estado: EstadoTransmissao) => void;
  /** Relógio da página, em ms (o mesmo da captura). */
  agora?: () => number;
  intervaloMs?: number;
  loteMaximo?: number;
  bufferMaximo?: number;
  amostrasRelogio?: number;
  recuoMinimoMs?: number;
  recuoMaximoMs?: number;
  semConexaoMaximoMs?: number;
}

interface Pendente {
  quadro: PoseFrameV1;
  capturadoMs: number;
}

interface Mensagem {
  tipo?: unknown;
  [campo: string]: unknown;
}

const FINAIS: readonly FaseTransmissao[] = ["concluida", "cancelada", "parada", "falhou"];

export interface Transmissao {
  /** Um quadro calculado, com o instante da captura no relógio da página. */
  enviar(quadro: PoseFrameV1, capturadoMs: number): void;
  /** Um quadro que o motor não pôde calcular (motor ocupado). */
  pular(): void;
  /** Envia o que falta e conclui; devolve o id da pose. Erro do vídeo não encerra: pode concluir de novo sem ele. */
  concluir(videoId: string | null): Promise<string>;
  /** Cancela pelo WebSocket; o servidor apaga os quadros. */
  cancelar(): Promise<void>;
  /** Fecha sem avisar o servidor (a tela saiu). */
  fechar(): void;
  estado(): EstadoTransmissao;
  /** Diferença entre o relógio do servidor e o da página, ou `null` antes da primeira troca de relógio. */
  diferencaMs(): number | null;
}

export function criarTransmissao(opcoes: OpcoesTransmissao): Transmissao {
  const {
    abrir,
    aoMudar,
    agora = () => performance.now(),
    intervaloMs = 500,
    loteMaximo = 30,
    bufferMaximo = 300,
    amostrasRelogio = 5,
    recuoMinimoMs = 1000,
    recuoMaximoMs = 10_000,
    semConexaoMaximoMs = 120_000,
  } = opcoes;

  let fase: FaseTransmissao = "conectando";
  let erro: string | null = null;
  let socket: SocketVivo | null = null;
  let buffer: Pendente[] = [];
  let emVoo = 0;
  let numero = 0;
  let aceitos = 0;
  let descartados = 0;
  let pulados = 0;
  let contadoresEnviados = "0/0";
  let reconexoes = 0;
  let conectouAlgumaVez = false;
  let diferenca: number | null = null;
  let amostras: { idaVolta: number; diferenca: number }[] = [];
  let envioRelogio: number | null = null;
  let ultimoEnvio = agora();
  let recuo = recuoMinimoMs;
  let perdidaEm: number | null = null;
  let tempoReconexao: ReturnType<typeof setTimeout> | null = null;
  let tempoReenvio: ReturnType<typeof setTimeout> | null = null;
  const tique = setInterval(() => {
    enviarLote(false);
  }, intervaloMs);
  let fim: { videoId: string | null; resolver: (pose: string) => void; rejeitar: (e: unknown) => void } | null = null;
  let cancelamento: { resolver: () => void; rejeitar: (e: unknown) => void } | null = null;
  let fimEnviado = false;

  const estado = (): EstadoTransmissao => ({
    fase,
    aceitos,
    pendentes: buffer.length,
    descartados,
    pulados,
    reconexoes,
    erro,
  });
  const avisar = () => {
    aoMudar(estado());
  };

  const limpar = () => {
    clearInterval(tique);
    if (tempoReconexao !== null) {
      clearTimeout(tempoReconexao);
      tempoReconexao = null;
    }
    if (tempoReenvio !== null) {
      clearTimeout(tempoReenvio);
      tempoReenvio = null;
    }
    if (socket !== null) {
      socket.onclose = null;
      socket.onmessage = null;
      socket.onerror = null;
      socket.close();
      socket = null;
    }
  };

  const terminar = (final: FaseTransmissao, codigo: string | null) => {
    if (FINAIS.includes(fase)) {
      return;
    }
    fase = final;
    erro = codigo;
    limpar();
    const motivo = new ErroTransmissao(codigo ?? final);
    fim?.rejeitar(motivo);
    cancelamento?.rejeitar(motivo);
    fim = null;
    cancelamento = null;
    avisar();
  };

  const mandar = (mensagem: object) => {
    socket?.send(JSON.stringify(mensagem));
  };

  const pedirRelogio = () => {
    envioRelogio = agora();
    mandar({ tipo: "relogio", cliente_ms: envioRelogio });
  };

  function enviarLote(forcar: boolean) {
    if (fase !== "ao-vivo" && fase !== "encerrando") {
      return;
    }
    if (emVoo !== 0 || diferenca === null || fimEnviado) {
      return;
    }
    const contadores = `${String(descartados)}/${String(pulados)}`;
    const venceu = agora() - ultimoEnvio >= intervaloMs;
    if (buffer.length === 0) {
      // Sem quadros, o lote vazio leva só os contadores do navegador (V8), quando eles mudaram.
      const mudaram = contadores !== contadoresEnviados;
      if (!mudaram || !(venceu || forcar)) {
        if (fase === "encerrando" && fim !== null) {
          fimEnviado = true;
          mandar({ tipo: "fim", video_id: fim.videoId });
        }
        return;
      }
    } else if (buffer.length < loteMaximo && !venceu && !forcar) {
      return;
    }
    const lote = buffer.slice(0, loteMaximo);
    const deslocamento = diferenca;
    emVoo = lote.length === 0 ? -1 : lote.length;
    numero += 1;
    ultimoEnvio = agora();
    contadoresEnviados = contadores;
    mandar({
      tipo: "lote",
      numero,
      quadros: lote.map((p) => p.quadro),
      capturados_ms: lote.map((p) => Math.max(0, Math.round(p.capturadoMs + deslocamento))),
      descartados,
      pulados,
    });
  }

  const confirmar = (mensagem: Mensagem) => {
    if (mensagem.numero !== numero) {
      return;
    }
    const ultimo = typeof mensagem.ultimo_quadro === "number" ? mensagem.ultimo_quadro : null;
    buffer = buffer.slice(Math.max(emVoo, 0));
    if (ultimo !== null) {
      buffer = buffer.filter((p) => p.quadro.frame_index > ultimo);
    }
    if (typeof mensagem.quadros === "number") {
      aceitos = mensagem.quadros;
    }
    emVoo = 0;
    avisar();
    enviarLote(fase === "encerrando" || buffer.length >= loteMaximo);
  };

  const receberEstado = (mensagem: Mensagem) => {
    const ultimo = typeof mensagem.ultimo_quadro === "number" ? mensagem.ultimo_quadro : null;
    if (ultimo !== null) {
      buffer = buffer.filter((p) => p.quadro.frame_index > ultimo);
    }
    if (typeof mensagem.quadros === "number") {
      aceitos = mensagem.quadros;
    }
    emVoo = 0;
    if (conectouAlgumaVez) {
      reconexoes += 1;
    }
    conectouAlgumaVez = true;
    recuo = recuoMinimoMs;
    perdidaEm = null;
    fase = "sincronizando";
    amostras = [];
    avisar();
    pedirRelogio();
  };

  const receberRelogio = (mensagem: Mensagem) => {
    if (envioRelogio === null || mensagem.cliente_ms !== envioRelogio || typeof mensagem.servidor_ms !== "number") {
      return;
    }
    const chegada = agora();
    const idaVolta = chegada - envioRelogio;
    amostras.push({ idaVolta, diferenca: mensagem.servidor_ms - (envioRelogio + chegada) / 2 });
    envioRelogio = null;
    if (amostras.length < amostrasRelogio) {
      pedirRelogio();
      return;
    }
    const melhor = amostras.reduce((a, b) => (b.idaVolta < a.idaVolta ? b : a));
    diferenca = melhor.diferenca;
    fase = fim !== null ? "encerrando" : cancelamento !== null ? fase : "ao-vivo";
    avisar();
    if (cancelamento !== null) {
      mandar({ tipo: "cancelar" });
      return;
    }
    enviarLote(true);
  };

  const receberErro = (mensagem: Mensagem) => {
    const codigo = typeof mensagem.codigo === "string" ? mensagem.codigo : "erro-interno";
    if (codigo === "servidor-ocupado") {
      // O pedido não foi atendido: o mesmo lote vai de novo depois de 1 s.
      if (emVoo !== 0) {
        emVoo = 0;
        numero -= 1;
        contadoresEnviados = "";
        tempoReenvio = setTimeout(() => {
          tempoReenvio = null;
          enviarLote(true);
        }, recuoMinimoMs);
      } else if (fimEnviado) {
        fimEnviado = false;
        tempoReenvio = setTimeout(() => {
          tempoReenvio = null;
          enviarLote(true);
        }, recuoMinimoMs);
      } else if (cancelamento !== null) {
        tempoReenvio = setTimeout(() => {
          tempoReenvio = null;
          mandar({ tipo: "cancelar" });
        }, recuoMinimoMs);
      }
      return;
    }
    if (fimEnviado && fim !== null) {
      // Erro do fim (o vídeo): a transmissão continua aberta, e a tela decide se conclui sem o vídeo. Se o erro for
      // do fim mesmo (a pose não passou), o fechamento 4409 vem em seguida e encerra a câmera com este código.
      erro = codigo;
      fimEnviado = false;
      const pedido = fim;
      fim = null;
      fase = "ao-vivo";
      avisar();
      pedido.rejeitar(new ErroTransmissao(codigo));
      return;
    }
    // Os outros erros vêm antes do fechamento 4409, que encerra a câmera com este código.
    erro = codigo;
  };

  const receber = (evento: { data: unknown }) => {
    let mensagem: Mensagem;
    try {
      mensagem = JSON.parse(String(evento.data)) as Mensagem;
    } catch {
      return;
    }
    switch (mensagem.tipo) {
      case "estado":
        receberEstado(mensagem);
        break;
      case "relogio":
        receberRelogio(mensagem);
        break;
      case "confirmado":
        confirmar(mensagem);
        break;
      case "concluida":
        if (fim !== null && typeof mensagem.pose_id === "string") {
          const pedido = fim;
          fim = null;
          terminar("concluida", null);
          pedido.resolver(mensagem.pose_id);
        }
        break;
      case "cancelada":
        if (cancelamento !== null) {
          const pedido = cancelamento;
          cancelamento = null;
          terminar("cancelada", null);
          pedido.resolver();
        }
        break;
      case "erro":
        receberErro(mensagem);
        break;
    }
  };

  const agendarReconexao = () => {
    if (perdidaEm === null) {
      perdidaEm = agora();
    }
    if (agora() - perdidaEm >= semConexaoMaximoMs) {
      terminar("parada", "sem-conexao");
      return;
    }
    fase = "reconectando";
    avisar();
    const espera = recuo;
    recuo = Math.min(recuo * 2, recuoMaximoMs);
    tempoReconexao = setTimeout(() => {
      tempoReconexao = null;
      conectar();
    }, espera);
  };

  const fechou = (evento: { code: number }) => {
    socket = null;
    emVoo = 0;
    envioRelogio = null;
    fimEnviado = false;
    if (FINAIS.includes(fase)) {
      return;
    }
    switch (evento.code) {
      case FECHAMENTO.encerrada:
        terminar("falhou", erro ?? "transmissao-encerrada");
        return;
      case FECHAMENTO.naoAutenticado:
        terminar("falhou", "nao-autenticado");
        return;
      case FECHAMENTO.recusado:
        terminar("falhou", "sem-permissao");
        return;
      default:
        agendarReconexao();
    }
  };

  function conectar() {
    let novo: SocketVivo;
    try {
      novo = abrir();
    } catch {
      agendarReconexao();
      return;
    }
    socket = novo;
    novo.onmessage = receber;
    novo.onclose = fechou;
    novo.onerror = () => {
      // O fechamento vem em seguida e decide.
    };
  }

  conectar();

  return {
    enviar(quadro, capturadoMs) {
      if (FINAIS.includes(fase) || fim !== null || cancelamento !== null) {
        return;
      }
      buffer.push({ quadro, capturadoMs });
      const limite = Math.max(bufferMaximo, Math.max(emVoo, 0));
      while (buffer.length > limite) {
        // Sai o mais antigo que ainda não foi enviado; os do lote em voo esperam a confirmação.
        buffer.splice(Math.max(emVoo, 0), 1);
        descartados += 1;
      }
      if (buffer.length - Math.max(emVoo, 0) >= loteMaximo) {
        enviarLote(true);
      }
    },
    pular() {
      if (!FINAIS.includes(fase)) {
        pulados += 1;
      }
    },
    concluir(videoId) {
      if (FINAIS.includes(fase)) {
        return Promise.reject(new ErroTransmissao(erro ?? fase));
      }
      return new Promise<string>((resolver, rejeitar) => {
        fim = { videoId, resolver, rejeitar };
        fimEnviado = false;
        if (fase === "ao-vivo") {
          fase = "encerrando";
          avisar();
          enviarLote(true);
        }
      });
    },
    cancelar() {
      if (FINAIS.includes(fase)) {
        return Promise.reject(new ErroTransmissao(erro ?? fase));
      }
      return new Promise<void>((resolver, rejeitar) => {
        cancelamento = { resolver, rejeitar };
        fim?.rejeitar(new ErroTransmissao("cancelada"));
        fim = null;
        if (diferenca !== null && socket !== null && (fase === "ao-vivo" || fase === "encerrando")) {
          mandar({ tipo: "cancelar" });
        }
      });
    },
    fechar() {
      if (!FINAIS.includes(fase)) {
        fase = "parada";
        erro = null;
      }
      limpar();
      fim = null;
      cancelamento = null;
    },
    estado,
    diferencaMs: () => diferenca,
  };
}

/** Endereço do WebSocket da transmissão, na mesma origem da página. */
export function enderecoTransmissao(dojoId: string, transmissaoId: string, origem = window.location.origin): string {
  const url = new URL(`/api/v1/ws/transmissoes/${transmissaoId}`, origem);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.searchParams.set("dojo_id", dojoId);
  return url.toString();
}
