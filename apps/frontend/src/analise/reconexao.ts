/**
 * Reconexão da câmera RTSP que parou de mandar vídeo durante a luta (#253; RC4 a RC7): tenta logo, e de novo 2 s depois
 * de cada falha, por até 2 minutos. O prazo vale também para a tentativa em curso.
 *
 * A tentativa recebe um `AbortSignal`: abortado (a pessoa parou, ou o prazo acabou), ela desfaz o que tiver aberto.
 */
export const INTERVALO_MS = 2_000;
export const LIMITE_MS = 120_000;

export interface OpcoesReconexao {
  /** Uma tentativa inteira, até a imagem voltar à captura. Rejeita se não deu. */
  tentar: (sinal: AbortSignal) => Promise<void>;
  /** A falha não muda com o tempo (a fonte saiu do gateway, por exemplo): desiste na hora. */
  definitiva: (erro: unknown) => boolean;
  aoVoltar: () => void;
  aoDesistir: () => void;
  intervaloMs?: number;
  limiteMs?: number;
}

/** Começa a tentar. A função devolvida cancela, sem chamar `aoVoltar` nem `aoDesistir`. */
export function reconectar(opcoes: OpcoesReconexao): () => void {
  const { tentar, definitiva, aoVoltar, aoDesistir, intervaloMs = INTERVALO_MS, limiteMs = LIMITE_MS } = opcoes;
  const controle = new AbortController();
  let espera: ReturnType<typeof setTimeout> | undefined;
  const encerrar = () => {
    clearTimeout(espera);
    clearTimeout(prazo);
    controle.abort();
  };
  const desistir = () => {
    encerrar();
    aoDesistir();
  };
  const prazo = setTimeout(desistir, limiteMs);
  const uma = () => {
    tentar(controle.signal).then(
      () => {
        if (!controle.signal.aborted) {
          clearTimeout(prazo);
          aoVoltar();
        }
      },
      (erro: unknown) => {
        if (controle.signal.aborted) {
          return;
        }
        if (definitiva(erro)) {
          desistir();
        } else {
          espera = setTimeout(uma, intervaloMs);
        }
      },
    );
  };
  uma();
  return encerrar;
}
