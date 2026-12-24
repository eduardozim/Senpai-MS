/**
 * Sincronia dos vídeos da sessão (F08-04a, #215; II4 e decisões S1 a S3). Funções puras, sem DOM.
 *
 * Cada vídeo tem um deslocamento em milissegundos: o instante `t` do vídeo vale `t + deslocamento` no relógio comum da
 * sessão (o mesmo que o backend guarda desde a F08-03). Para tocar juntos, cada vídeo vai à posição
 * `comum − deslocamento`. A deriva tolerada é de 100 ms (S2): passou disso, o vídeo é reposicionado.
 */

/** Deriva, em ms, acima da qual o vídeo é reposicionado (S2): cerca de 3 quadros a 30 fps. */
export const DERIVA_MAXIMA_MS = 100;

/** O deslocamento aceito pelo backend: até 10 minutos para cada lado, com até 3 casas decimais. */
export const DESLOCAMENTO_MAXIMO_MS = 600_000;

export interface Faixa {
  deslocamentoMs: number;
  /** `null` enquanto o vídeo não informou a duração. */
  duracaoMs: number | null;
}

export interface LinhaDoTempo {
  inicioMs: number;
  fimMs: number;
}

/**
 * Do começo do vídeo que começa mais cedo ao fim do que termina mais tarde, no relógio comum. Vídeos sem duração
 * conhecida marcam só o começo. Sem vídeos, a linha é vazia, em 0.
 */
export function linhaDoTempo(faixas: readonly Faixa[]): LinhaDoTempo {
  if (faixas.length === 0) {
    return { inicioMs: 0, fimMs: 0 };
  }
  const inicioMs = Math.min(...faixas.map((faixa) => faixa.deslocamentoMs));
  const fins = faixas.map((faixa) =>
    faixa.duracaoMs === null ? faixa.deslocamentoMs : faixa.deslocamentoMs + faixa.duracaoMs,
  );
  return { inicioMs, fimMs: Math.max(inicioMs, ...fins) };
}

/**
 * A posição do vídeo, em ms, para o instante comum; `null` fora do trecho do vídeo (antes do começo dele ou, com a
 * duração conhecida, depois do fim).
 */
export function posicaoNoVideo(tempoComumMs: number, faixa: Faixa): number | null {
  const local = tempoComumMs - faixa.deslocamentoMs;
  if (local < 0 || (faixa.duracaoMs !== null && local > faixa.duracaoMs)) {
    return null;
  }
  return local;
}

/** Se o vídeo se afastou da posição esperada mais do que a deriva tolerada (S2). */
export function precisaReposicionar(atualMs: number, esperadoMs: number, limiteMs = DERIVA_MAXIMA_MS): boolean {
  return Math.abs(atualMs - esperadoMs) > limiteMs;
}

/** A duração de um quadro, em ms, pelo fps medido do vídeo (ADR 0001). */
export function duracaoDoQuadro(fps: number): number {
  return 1000 / fps;
}

/** Arredonda para as 3 casas decimais que o backend aceita. */
export function arredondarDeslocamento(ms: number): number {
  return Math.round(ms * 1000) / 1000;
}

/** Se o valor pode ser salvo como deslocamento: finito e dentro dos 10 minutos para cada lado. */
export function deslocamentoValido(ms: number): boolean {
  return Number.isFinite(ms) && Math.abs(ms) <= DESLOCAMENTO_MAXIMO_MS;
}
