/**
 * Download do modelo de pose com o SHA-256 conferido antes de abrir (F07-05a, #147; decisão DD2). O arquivo não fica
 * em cache no navegador: a requisição pede `no-store`.
 */
import type { ModeloConfig } from "../config";

export type MotivoModelo = "download" | "divergente";

export class ErroModelo extends Error {
  constructor(
    readonly motivo: MotivoModelo,
    detalhe: string,
  ) {
    super(detalhe);
    this.name = "ErroModelo";
  }
}

export interface Progresso {
  recebidos: number;
  /** `null` quando o servidor não informa o tamanho. */
  total: number | null;
}

type Buscar = (url: string, init: RequestInit) => Promise<Response>;
type Resumo = (bytes: ArrayBuffer) => Promise<ArrayBuffer>;

interface Opcoes {
  buscar?: Buscar;
  progresso?: (p: Progresso) => void;
  sinal?: AbortSignal;
  resumo?: Resumo;
}

const buscarPadrao: Buscar = (url, init) => fetch(url, init);
const resumoPadrao: Resumo = (bytes) => crypto.subtle.digest("SHA-256", bytes);

export function hex(bytes: ArrayBuffer): string {
  return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, "0")).join("");
}

async function lerCorpo(resposta: Response, progresso: (p: Progresso) => void): Promise<ArrayBuffer> {
  const cabecalho = resposta.headers.get("content-length");
  const total = cabecalho === null ? null : Number(cabecalho) || null;
  if (resposta.body === null) {
    return resposta.arrayBuffer();
  }
  const leitor = resposta.body.getReader();
  const partes: Uint8Array[] = [];
  let recebidos = 0;
  for (;;) {
    const { done, value } = await leitor.read();
    if (done) {
      break;
    }
    partes.push(value);
    recebidos += value.byteLength;
    progresso({ recebidos, total });
  }
  const tudo = new Uint8Array(recebidos);
  let posicao = 0;
  for (const parte of partes) {
    tudo.set(parte, posicao);
    posicao += parte.byteLength;
  }
  return tudo.buffer;
}

/** Baixa o modelo e confere o SHA-256. Recusa o arquivo se o resumo não bater com a configuração. */
export async function baixarModelo(modelo: ModeloConfig, opcoes: Opcoes = {}): Promise<ArrayBuffer> {
  const { buscar = buscarPadrao, progresso = () => undefined, sinal, resumo = resumoPadrao } = opcoes;
  let resposta: Response;
  try {
    resposta = await buscar(modelo.url, {
      cache: "no-store",
      credentials: "same-origin",
      ...(sinal ? { signal: sinal } : {}),
    });
  } catch (erro) {
    throw new ErroModelo("download", erro instanceof Error ? erro.message : String(erro));
  }
  if (!resposta.ok) {
    throw new ErroModelo("download", `HTTP ${String(resposta.status)}`);
  }
  const bytes = await lerCorpo(resposta, progresso);
  const obtido = hex(await resumo(bytes));
  if (obtido !== modelo.sha256) {
    throw new ErroModelo("divergente", `esperado ${modelo.sha256.slice(0, 12)}…, recebido ${obtido.slice(0, 12)}…`);
  }
  return bytes;
}
