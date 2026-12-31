/**
 * A cor da fita nas costas de um lutador (LR3, #320): que parte do recorte é vermelha e que parte é branca. As contas
 * são as da medição de 2026-12-31, com matiz, saturação e brilho na escala do OpenCV (0 a 179 e 0 a 255).
 */
export interface Cor {
  vermelho: number;
  branco: number;
}

/** O recorte das costas é reduzido a este tamanho antes de contar. */
export const LARGURA = 64;
export const ALTURA = 96;

export function corDaFita(pixels: Uint8ClampedArray): Cor {
  let vermelho = 0;
  let branco = 0;
  for (let i = 0; i < pixels.length; i += 4) {
    const r = pixels[i] ?? 0;
    const g = pixels[i + 1] ?? 0;
    const b = pixels[i + 2] ?? 0;
    const maior = Math.max(r, g, b);
    const faixa = maior - Math.min(r, g, b);
    const saturacao = maior === 0 ? 0 : (faixa * 255) / maior;
    if (saturacao <= 45 && maior >= 165) {
      branco += 1;
    } else if (saturacao >= 130 && maior >= 80 && maior === r) {
      // Vermelho é o matiz de até 16 graus para cada lado do zero.
      const graus = (60 * (g - b)) / faixa;
      vermelho += graus >= -16 && graus <= 17 ? 1 : 0;
    }
  }
  const total = pixels.length / 4;
  return { vermelho: vermelho / total, branco: branco / total };
}
