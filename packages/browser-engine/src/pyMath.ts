/**
 * Aritmética que precisa sair igual à do Python, do numpy e do OpenCV.
 *
 * - `round()` do Python e `cvRound` do OpenCV arredondam a metade para o par; `Math.round` arredonda
 *   para cima.
 * - O numpy faz contas em float32. `Math.fround(a op b)` dá o mesmo resultado para +, -, * e / com
 *   operandos float32, porque o double tem bits de sobra para não arredondar duas vezes.
 */

/** Arredonda para o inteiro mais próximo; na metade exata, para o par. */
export function roundHalfEven(x: number): number {
  const floor = Math.floor(x);
  const diff = x - floor;
  if (diff > 0.5) return floor + 1;
  if (diff < 0.5) return floor;
  return floor % 2 === 0 ? floor : floor + 1;
}

/** Resto não negativo, como o `%` do Python com divisor positivo. */
export function pyMod(a: number, b: number): number {
  return ((a % b) + b) % b;
}

export const f32 = Math.fround;
