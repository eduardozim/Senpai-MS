/**
 * SHA-256 em partes (F09-03b, #299; decisões LE3 e LF4). O `crypto.subtle` só calcula com o arquivo inteiro na
 * memória; aqui o arquivo entra aos pedaços, sem limite de tamanho. É o algoritmo da FIPS 180-4, sem dependência, e os
 * testes o comparam com o `crypto.subtle`.
 */

/** Os 32 primeiros bits da parte fracionária da raiz (quadrada ou cúbica) dos primeiros primos. */
function constantes(quantas: number, raiz: (n: number) => number): Int32Array {
  const saida = new Int32Array(quantas);
  let achadas = 0;
  for (let n = 2; achadas < quantas; n += 1) {
    let primo = true;
    for (let d = 2; d * d <= n; d += 1) {
      if (n % d === 0) {
        primo = false;
        break;
      }
    }
    if (primo) {
      const r = raiz(n);
      saida[achadas] = (r - Math.floor(r)) * 2 ** 32;
      achadas += 1;
    }
  }
  return saida;
}

const K = constantes(64, Math.cbrt);
const INICIO = constantes(8, Math.sqrt);
const BLOCO = 64;

export class Sha256 {
  private readonly h = Int32Array.from(INICIO);
  private readonly w = new Int32Array(64);
  private readonly resto = new Uint8Array(BLOCO);
  private noResto = 0;
  private total = 0;

  acrescentar(dados: Uint8Array): this {
    this.total += dados.length;
    let i = 0;
    if (this.noResto > 0) {
      i = Math.min(BLOCO - this.noResto, dados.length);
      this.resto.set(dados.subarray(0, i), this.noResto);
      this.noResto += i;
      if (this.noResto < BLOCO) {
        return this;
      }
      this.bloco(this.resto, 0);
      this.noResto = 0;
    }
    for (; i + BLOCO <= dados.length; i += BLOCO) {
      this.bloco(dados, i);
    }
    this.resto.set(dados.subarray(i));
    this.noResto = dados.length - i;
    return this;
  }

  /** O hash em hexadecimal. Depois dele, o objeto não aceita mais dados. */
  fim(): string {
    const bits = this.total * 8;
    const cauda = new Uint8Array(this.noResto < 56 ? BLOCO : 2 * BLOCO);
    cauda.set(this.resto.subarray(0, this.noResto));
    cauda[this.noResto] = 0x80;
    const visao = new DataView(cauda.buffer);
    visao.setUint32(cauda.length - 8, Math.floor(bits / 2 ** 32));
    visao.setUint32(cauda.length - 4, bits >>> 0);
    for (let i = 0; i < cauda.length; i += BLOCO) {
      this.bloco(cauda, i);
    }
    return Array.from(this.h, (parte) => (parte >>> 0).toString(16).padStart(8, "0")).join("");
  }

  private bloco(dados: Uint8Array, inicio: number): void {
    const { h, w } = this;
    for (let i = 0, p = inicio; i < 16; i += 1, p += 4) {
      w[i] = (dados[p] << 24) | (dados[p + 1] << 16) | (dados[p + 2] << 8) | dados[p + 3];
    }
    for (let i = 16; i < 64; i += 1) {
      const x = w[i - 15];
      const y = w[i - 2];
      const s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3);
      const s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
    }
    // Um a um: a desestruturação passaria pelo iterador a cada bloco, bem mais devagar.
    let a = h[0];
    let b = h[1];
    let c = h[2];
    let d = h[3];
    let e = h[4];
    let f = h[5];
    let g = h[6];
    let z = h[7];
    for (let i = 0; i < 64; i += 1) {
      const s1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
      const t1 = (z + s1 + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
      const s0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
      const t2 = (s0 + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      z = g;
      g = f;
      f = e;
      e = (d + t1) | 0;
      d = c;
      c = b;
      b = a;
      a = (t1 + t2) | 0;
    }
    h[0] += a;
    h[1] += b;
    h[2] += c;
    h[3] += d;
    h[4] += e;
    h[5] += f;
    h[6] += g;
    h[7] += z;
  }
}
