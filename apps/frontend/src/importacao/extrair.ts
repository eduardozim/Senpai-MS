/**
 * Extração das poses de um vídeo da pasta (F09-03b, #299; decisões LE4 a LE9 e LF4 a LF8). Lê todos os quadros, calcula
 * as poses e as manda em pedaços de cerca de 1 minuto de vídeo. Só um pedaço fica na memória: ao parar, perde-se no
 * máximo o que ainda não foi enviado, e a próxima vez continua do último pedaço recebido.
 */
import type { InferResult, Mode } from "@senpai/browser-engine";

import { comprimir } from "../analise/envio";
import { ErroFonte } from "../analise/fonte-video";
import { Cancelado, type Inferir } from "../analise/processar";
import { exigir, type Cliente } from "../api/cliente";
import type { LabExtracao, LabVideo } from "../laboratorio";
import type { VideoAberto } from "./video";

const LAB = "/api/v1/admin/laboratorio";
/** Um pedaço fecha com 1 minuto de vídeo ou com este tamanho, bem abaixo do limite de 32 MiB do servidor. */
const PEDACO_MS = 60_000;
const PEDACO_TAMANHO = 16 * 1024 * 1024;

/** O motor trocou a GPU pela CPU (ou o contrário) no meio da extração: só dá para recomeçar o vídeo (LF8). */
export class TrocaDeMotor extends Error {
  constructor(
    readonly extracaoId: string,
    readonly para: Mode,
  ) {
    super(`o motor passou para ${para}`);
    this.name = "TrocaDeMotor";
  }
}

export interface AndamentoExtracao {
  /** Até onde o vídeo foi lido. */
  tempoMs: number;
  duracaoMs: number | null;
  /** Estimativa para este vídeo, pelo ritmo desta vez; `null` enquanto não dá para medir. */
  restanteMs: number | null;
}

interface Pedido {
  cliente: Cliente;
  video: LabVideo;
  abrir: () => Promise<VideoAberto>;
  inferir: Inferir;
  sinal: AbortSignal;
  aoAndar?: (andamento: AndamentoExtracao) => void;
  agora?: () => number;
}

const naExtracao = (id: string) => ({ params: { path: { extracao_id: id } } });

export const cancelarExtracao = (cliente: Cliente, id: string): Promise<LabExtracao> =>
  exigir(cliente.POST(`${LAB}/extracoes/{extracao_id}/cancelar`, naExtracao(id)));

function iniciar(cliente: Cliente, videoId: string, duracaoMs: number | null): Promise<LabExtracao> {
  return exigir(
    cliente.POST(`${LAB}/videos/{video_id}/extracao`, {
      params: { path: { video_id: videoId } },
      body: { duracao_ms: duracaoMs !== null && duracaoMs > 0 ? duracaoMs : null },
    }),
  );
}

async function enviarPedaco(cliente: Cliente, extracao: LabExtracao, linhas: string[]): Promise<LabExtracao> {
  const corpo = await comprimir(new Blob(linhas, { type: "application/x-ndjson" }));
  return exigir(
    cliente.PUT(`${LAB}/extracoes/{extracao_id}/pedacos/{numero}`, {
      params: { path: { extracao_id: extracao.id, numero: extracao.pedacos } },
      body: "",
      bodySerializer: () => corpo,
      headers: { "Content-Type": "application/x-ndjson", "Content-Encoding": "gzip" },
    }),
  );
}

/** Extrai o vídeo até o fim e devolve a extração, concluída ou recusada. */
export async function extrairVideo(pedido: Pedido): Promise<LabExtracao> {
  const { cliente, video, abrir, inferir, sinal, aoAndar = () => undefined, agora = () => performance.now() } = pedido;
  const ilegivel = async () => {
    const { id } = await iniciar(cliente, video.id, null);
    return exigir(cliente.POST(`${LAB}/extracoes/{extracao_id}/arquivo-ilegivel`, naExtracao(id)));
  };

  let aberto: VideoAberto;
  try {
    aberto = await abrir();
  } catch (erro) {
    if (erro instanceof ErroFonte) {
      return ilegivel();
    }
    throw erro;
  }
  try {
    const { duracaoMs } = aberto;
    let extracao = await iniciar(cliente, video.id, duracaoMs);
    let modo: Mode | null = extracao.execucao;
    let indice = (extracao.ultimo_quadro ?? -1) + 1;
    let ultimoMs = extracao.fim_ms ?? -1;
    if (extracao.fim_ms !== null) {
      aberto.retomar(extracao.fim_ms);
    }
    const inicio = { em: agora(), ms: Math.max(ultimoMs, 0) };
    let linhas: string[] = [];
    let tamanho = 0;
    let pedacoMs = 0;

    const enviar = async () => {
      extracao = await enviarPedaco(cliente, extracao, linhas);
      linhas = [];
      tamanho = 0;
    };

    for (;;) {
      const quadro = await aberto.proximo();
      if (quadro === null) {
        break;
      }
      // Na retomada, o navegador entrega de novo os quadros até o último guardado.
      if (quadro.tempoMs <= ultimoMs) {
        continue;
      }
      const resultado: InferResult = await inferir({
        pixels: quadro.pixels,
        width: aberto.largura,
        height: aberto.altura,
        sourceId: video.id,
        frameIndex: indice,
        timestampMs: quadro.tempoMs,
      });
      if (sinal.aborted) {
        throw new Cancelado();
      }
      if (modo !== null && resultado.mode !== modo) {
        throw new TrocaDeMotor(extracao.id, resultado.mode);
      }
      modo = resultado.mode;
      if (linhas.length === 0) {
        pedacoMs = quadro.tempoMs;
      }
      const linha = `${JSON.stringify(resultado.frame)}\n`;
      linhas.push(linha);
      tamanho += linha.length;
      indice += 1;
      ultimoMs = quadro.tempoMs;
      const feitoMs = ultimoMs - inicio.ms;
      aoAndar({
        tempoMs: ultimoMs,
        duracaoMs,
        restanteMs:
          duracaoMs === null || feitoMs <= 0
            ? null
            : Math.max(0, ((agora() - inicio.em) / feitoMs) * (duracaoMs - ultimoMs)),
      });
      if (ultimoMs - pedacoMs >= PEDACO_MS || tamanho >= PEDACO_TAMANHO) {
        await enviar();
      }
    }
    if (linhas.length > 0) {
      await enviar();
    }
    return await exigir(
      cliente.POST(`${LAB}/extracoes/{extracao_id}/concluir`, {
        ...naExtracao(extracao.id),
        body: { pedacos: extracao.pedacos },
      }),
    );
  } catch (erro) {
    if (erro instanceof ErroFonte) {
      return await ilegivel();
    }
    throw erro;
  } finally {
    aberto.encerrar();
  }
}
