/** Importação da pasta (F09-03b, #299; LE1, LE2 e LF5): quais arquivos são vídeos, o ID no nome e a separação. */
import { exigir, type Cliente } from "../api/cliente";
import type { LabVideo } from "../laboratorio";
import { LeituraParada, sha256EmPartes } from "./hash";
import { lembrado, lembrar } from "./lembrados";

const EXTENSOES = /\.(mp4|m4v|mov|webm|mkv)$/i;
/** O ID entre colchetes no fim do nome, como `Luta final [ficticio001].mp4`. */
const ID_NO_NOME = /\[([A-Za-z0-9_-]{11})\]\.[^.]+$/;
/** Hashes por busca, o limite da API. */
const BUSCA = 200;

export const ehVideo = (arquivo: File): boolean => EXTENSOES.test(arquivo.name) || arquivo.type.startsWith("video/");

/** O ID do YouTube no nome do arquivo, ou `null`; nunca é adivinhado pelo título (LE2). */
export const idNoNome = (nome: string): string | null => ID_NO_NOME.exec(nome)?.[1] ?? null;

export const caminhoDo = (arquivo: File): string => arquivo.webkitRelativePath || arquivo.name;

export interface Lido {
  arquivo: File;
  sha256: string;
}

export interface Leitura {
  lidos: Lido[];
  ilegiveis: File[];
  /** Parou antes do fim, a pedido da pessoa. */
  parada: boolean;
}

export interface AndamentoLeitura {
  prontos: number;
  total: number;
  /** De 0 a 1, pelo tamanho dos arquivos. */
  fracao: number;
}

/** O hash de cada vídeo, um por vez. O que falhar não para os outros; o que já foi lido antes não é relido. */
export async function lerPasta(
  arquivos: readonly File[],
  aoAndar: (andamento: AndamentoLeitura) => void,
  sinal: AbortSignal,
): Promise<Leitura> {
  const bytesTotais = arquivos.reduce((soma, a) => soma + a.size, 0);
  const leitura: Leitura = { lidos: [], ilegiveis: [], parada: false };
  let bytesProntos = 0;
  for (const [prontos, arquivo] of arquivos.entries()) {
    const andar = (bytes: number) => {
      aoAndar({
        prontos,
        total: arquivos.length,
        fracao: bytesTotais === 0 ? 0 : (bytesProntos + bytes) / bytesTotais,
      });
    };
    andar(0);
    try {
      if (arquivo.size === 0) {
        leitura.ilegiveis.push(arquivo);
        continue;
      }
      let sha256 = lembrado(arquivo);
      if (sha256 === null) {
        sha256 = await sha256EmPartes(arquivo, { aoAndar: andar, sinal });
        lembrar(arquivo, sha256);
      }
      leitura.lidos.push({ arquivo, sha256 });
    } catch (erro) {
      if (erro instanceof LeituraParada) {
        leitura.parada = true;
        break;
      }
      leitura.ilegiveis.push(arquivo);
    }
    bytesProntos += arquivo.size;
  }
  return leitura;
}

/** Os vídeos já registrados com esses hashes, em qualquer canal. */
export async function procurarRegistrados(cliente: Cliente, hashes: readonly string[]): Promise<Map<string, LabVideo>> {
  const achados = new Map<string, LabVideo>();
  for (let i = 0; i < hashes.length; i += BUSCA) {
    const videos = await exigir(
      cliente.POST("/api/v1/admin/laboratorio/videos/procurar", { body: { sha256: hashes.slice(i, i + BUSCA) } }),
    );
    for (const video of videos) {
      achados.set(video.sha256, video);
    }
  }
  return achados;
}

export interface Separados {
  novos: Lido[];
  registrados: { arquivo: File; video: LabVideo }[];
  /** O mesmo conteúdo de outro arquivo da pasta, que vale por todos. */
  repetidos: { arquivo: File; igualA: File }[];
}

export function separar(lidos: readonly Lido[], registrados: ReadonlyMap<string, LabVideo>): Separados {
  const primeiros = new Map<string, File>();
  const saida: Separados = { novos: [], registrados: [], repetidos: [] };
  for (const lido of lidos) {
    const igualA = primeiros.get(lido.sha256);
    if (igualA !== undefined) {
      saida.repetidos.push({ arquivo: lido.arquivo, igualA });
      continue;
    }
    primeiros.set(lido.sha256, lido.arquivo);
    const video = registrados.get(lido.sha256);
    if (video === undefined) {
      saida.novos.push(lido);
    } else {
      saida.registrados.push({ arquivo: lido.arquivo, video });
    }
  }
  return saida;
}
