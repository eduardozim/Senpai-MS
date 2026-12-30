/**
 * Keypoints guardados da análise (F07-06b, #150; decisões EE2 e EE6): a URL temporária vem da API
 * (`GET /poses/{id}/url`); o arquivo é NDJSON com um quadro `pose.v1` por linha, servido com `Content-Encoding: gzip`
 * (o navegador descomprime). Para desenhar, cada instante do vídeo usa o quadro de `timestamp_ms` mais próximo.
 */
import type { PoseFrameV1 } from "@senpai/browser-engine";

import { ErroApi, exigir, SEM_CONEXAO, type Cliente } from "../api/cliente";

type Buscar = (endereco: string, init?: RequestInit) => Promise<Response>;

/**
 * O mesmo critério do adaptador do ai-engine (`legacy_adapter.py`, regra do legado): fica de fora o ponto com
 * confiança abaixo de 0,20 ou no canto (até 3 px nos dois eixos). Assim o desenho mostra o que a análise usou.
 */
export const CONFIANCA_MINIMA = 0.2;
const CANTO_PX = 3;

/**
 * Só para o desenho (#187; ADR 0015, decisão 10): a ligação com um ponto de confiança abaixo deste valor sai tracejada.
 * Não muda a análise nem o modelo. Provisório: calibrar com vídeos reais autorizados (#24).
 */
export const CONFIANCA_BAIXA = 0.5;

/** Ligações do esqueleto COCO 17, pelos nomes dos pontos. */
export const LIGACOES: readonly (readonly [string, string])[] = [
  ["LEFT_SHOULDER", "RIGHT_SHOULDER"],
  ["LEFT_SHOULDER", "LEFT_ELBOW"],
  ["LEFT_ELBOW", "LEFT_WRIST"],
  ["RIGHT_SHOULDER", "RIGHT_ELBOW"],
  ["RIGHT_ELBOW", "RIGHT_WRIST"],
  ["LEFT_SHOULDER", "LEFT_HIP"],
  ["RIGHT_SHOULDER", "RIGHT_HIP"],
  ["LEFT_HIP", "RIGHT_HIP"],
  ["LEFT_HIP", "LEFT_KNEE"],
  ["LEFT_KNEE", "LEFT_ANKLE"],
  ["RIGHT_HIP", "RIGHT_KNEE"],
  ["RIGHT_KNEE", "RIGHT_ANKLE"],
  ["NOSE", "LEFT_EYE"],
  ["NOSE", "RIGHT_EYE"],
  ["LEFT_EYE", "LEFT_EAR"],
  ["RIGHT_EYE", "RIGHT_EAR"],
];

export interface Ponto {
  x: number;
  y: number;
  conf: number;
}

export interface Ligacao {
  de: Ponto;
  para: Ponto;
  /** Um dos dois pontos tem confiança abaixo de `CONFIANCA_BAIXA`: o trecho sai tracejado. */
  baixa: boolean;
}

/** Pontos visíveis de cada pessoa do quadro, em coordenadas normalizadas, com a confiança. */
export function pontosVisiveis(quadro: PoseFrameV1): Map<string, Ponto>[] {
  const { width, height } = quadro.image;
  return quadro.persons.map((pessoa) => {
    const pontos = new Map<string, Ponto>();
    for (const ponto of pessoa.keypoints) {
      const canto = ponto.x * width <= CANTO_PX && ponto.y * height <= CANTO_PX;
      if (ponto.conf >= CONFIANCA_MINIMA && !canto) {
        pontos.set(ponto.name, { x: ponto.x, y: ponto.y, conf: ponto.conf });
      }
    }
    return pontos;
  });
}

/** Ligações desenháveis de uma pessoa: só as que têm os dois pontos visíveis. */
export function ligacoesVisiveis(pontos: ReadonlyMap<string, Ponto>): Ligacao[] {
  const ligacoes: Ligacao[] = [];
  for (const [a, b] of LIGACOES) {
    const de = pontos.get(a);
    const para = pontos.get(b);
    if (de !== undefined && para !== undefined) {
      ligacoes.push({ de, para, baixa: Math.min(de.conf, para.conf) < CONFIANCA_BAIXA });
    }
  }
  return ligacoes;
}

/** O quadro tem algum trecho tracejado (de qualquer pessoa)? É o que liga o aviso de baixa confiança do player. */
export function temBaixaConfianca(quadro: PoseFrameV1 | undefined): boolean {
  return (
    quadro !== undefined &&
    pontosVisiveis(quadro).some((pontos) => ligacoesVisiveis(pontos).some((ligacao) => ligacao.baixa))
  );
}

/** Lê o NDJSON; linhas em branco são ignoradas. Os quadros saem em ordem de tempo. */
export function lerNdjson(texto: string): PoseFrameV1[] {
  const quadros: PoseFrameV1[] = [];
  for (const linha of texto.split("\n")) {
    if (linha.trim() !== "") {
      quadros.push(JSON.parse(linha) as PoseFrameV1);
    }
  }
  return quadros.sort((a, b) => a.timestamp_ms - b.timestamp_ms);
}

/** Índice do quadro com o `timestamp_ms` mais próximo de `tempoMs` (busca binária); -1 sem quadros. */
export function indiceMaisProximo(quadros: readonly { timestamp_ms: number }[], tempoMs: number): number {
  if (quadros.length === 0) {
    return -1;
  }
  let baixo = 0;
  let alto = quadros.length - 1;
  while (baixo < alto) {
    const meio = (baixo + alto) >> 1;
    if (quadros[meio].timestamp_ms < tempoMs) {
      baixo = meio + 1;
    } else {
      alto = meio;
    }
  }
  // Entre o quadro achado e o anterior, fica o mais perto; no empate, o anterior.
  if (baixo > 0 && tempoMs - quadros[baixo - 1].timestamp_ms <= quadros[baixo].timestamp_ms - tempoMs) {
    return baixo - 1;
  }
  return baixo;
}

/** Baixa os keypoints da análise. Erros da API e do armazenamento saem como `ErroApi`. */
export async function baixarKeypoints(
  cliente: Cliente,
  dojoId: string,
  poseId: string,
  buscar: Buscar = (endereco, init) => fetch(endereco, init),
): Promise<PoseFrameV1[]> {
  const url = await exigir(
    cliente.GET("/api/v1/dojos/{dojo_id}/poses/{pose_id}/url", {
      params: { path: { dojo_id: dojoId, pose_id: poseId } },
    }),
  );
  let resposta: Response;
  try {
    resposta = await buscar(url.url, { credentials: "same-origin" });
  } catch {
    throw new ErroApi(0, SEM_CONEXAO);
  }
  if (!resposta.ok) {
    throw new ErroApi(resposta.status, "keypoints-indisponiveis");
  }
  try {
    return lerNdjson(await resposta.text());
  } catch {
    throw new ErroApi(resposta.status, "keypoints-ilegiveis");
  }
}
