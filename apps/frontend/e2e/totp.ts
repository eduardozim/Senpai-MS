/** TOTP (RFC 6238: SHA-1, 6 dígitos, passo de 30 s) com a WebCrypto, sem dependência. */

const BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

export function base32(texto: string): Uint8Array<ArrayBuffer> {
  const limpo = texto.replace(/[\s=]/g, "").toUpperCase();
  const bytes: number[] = [];
  let acumulado = 0;
  let bits = 0;
  for (const letra of limpo) {
    const valor = BASE32.indexOf(letra);
    if (valor < 0) {
      throw new Error("segredo fora do base32");
    }
    acumulado = (acumulado << 5) | valor;
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((acumulado >> bits) & 0xff);
    }
  }
  return new Uint8Array(bytes);
}

export const passo = (instante: number = Date.now()): number => Math.floor(instante / 30_000);

export async function totp(segredo: string, contador: number = passo()): Promise<string> {
  const chave = await crypto.subtle.importKey("raw", base32(segredo), { name: "HMAC", hash: "SHA-1" }, false, ["sign"]);
  const mensagem = new DataView(new ArrayBuffer(8));
  mensagem.setUint32(0, Math.floor(contador / 2 ** 32));
  mensagem.setUint32(4, contador >>> 0);
  const hmac = new Uint8Array(await crypto.subtle.sign("HMAC", chave, mensagem.buffer));
  const deslocamento = hmac[19] & 0x0f;
  const numero =
    ((hmac[deslocamento] & 0x7f) << 24) |
    (hmac[deslocamento + 1] << 16) |
    (hmac[deslocamento + 2] << 8) |
    hmac[deslocamento + 3];
  return String(numero % 1_000_000).padStart(6, "0");
}
