/**
 * Acompanhamento da tarefa da análise (F07-05b, #147; decisão DD10): pelo WebSocket da API (`/api/v1/ws`, assinatura
 * da tarefa) e, se ele falhar ou fechar antes do fim, por consulta à tarefa a cada 2 s.
 */
import type { Tarefa } from "./envio";

export const FINAIS: readonly Tarefa["situacao"][] = ["concluida", "falhou", "cancelada"];

export const encerrada = (tarefa: Tarefa): boolean => FINAIS.includes(tarefa.situacao);

export interface SocketLike {
  onopen: (() => void) | null;
  onmessage: ((evento: { data: unknown }) => void) | null;
  onclose: (() => void) | null;
  onerror: (() => void) | null;
  send(dados: string): void;
  close(): void;
}

interface Opcoes {
  dojoId: string;
  tarefaId: string;
  abrir: () => SocketLike;
  consultar: () => Promise<Tarefa>;
  aoMudar: (tarefa: Tarefa) => void;
  aoFalhar: (erro: unknown) => void;
  intervaloMs?: number;
}

/** Começa a acompanhar e devolve a função que para. */
export function acompanharTarefa(opcoes: Opcoes): () => void {
  const { dojoId, tarefaId, abrir, consultar, aoMudar, aoFalhar, intervaloMs = 2000 } = opcoes;
  let parado = false;
  let socket: SocketLike | null = null;
  let relogio: ReturnType<typeof setTimeout> | null = null;

  const parar = () => {
    parado = true;
    if (relogio !== null) {
      clearTimeout(relogio);
    }
    if (socket !== null) {
      socket.onclose = null;
      socket.close();
      socket = null;
    }
  };

  const receber = (tarefa: Tarefa) => {
    if (parado) {
      return;
    }
    aoMudar(tarefa);
    if (encerrada(tarefa)) {
      parar();
    }
  };

  const consultarDeTempos = () => {
    if (parado || relogio !== null) {
      return;
    }
    const rodada = () => {
      relogio = null;
      consultar()
        .then((tarefa) => {
          receber(tarefa);
          if (!parado) {
            relogio = setTimeout(rodada, intervaloMs);
          }
        })
        .catch((erro: unknown) => {
          if (!parado) {
            parar();
            aoFalhar(erro);
          }
        });
    };
    relogio = setTimeout(rodada, 0);
  };

  try {
    socket = abrir();
  } catch {
    consultarDeTempos();
    return parar;
  }
  socket.onopen = () => {
    socket?.send(JSON.stringify({ assinar: { dojo_id: dojoId, tarefa_id: tarefaId } }));
  };
  socket.onmessage = (evento) => {
    let mensagem: { tipo?: unknown; tarefa?: Tarefa; tarefa_id?: unknown } = {};
    try {
      mensagem = JSON.parse(String(evento.data)) as typeof mensagem;
    } catch {
      return;
    }
    if (mensagem.tipo === "tarefa" && mensagem.tarefa?.id === tarefaId) {
      receber(mensagem.tarefa);
    } else if (mensagem.tipo === "erro") {
      socket?.close();
    }
  };
  const recorrer = () => {
    if (socket !== null) {
      socket.onclose = null;
      socket.onerror = null;
    }
    socket = null;
    consultarDeTempos();
  };
  socket.onclose = recorrer;
  socket.onerror = recorrer;
  // Uma consulta logo de início: a tarefa pode já ter mudado antes da assinatura.
  consultar()
    .then(receber)
    .catch(() => undefined);
  return parar;
}

/** O WebSocket real, na mesma origem do sistema. */
export function abrirSocket(origem: string = window.location.origin): SocketLike {
  return new WebSocket(`${origem.replace(/^http/, "ws")}/api/v1/ws`) as unknown as SocketLike;
}
