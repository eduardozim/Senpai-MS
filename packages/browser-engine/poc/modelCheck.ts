/** O que a página usa do `models/pose/yolo26/manifest.json`. */
export interface ManifestLike {
  readonly name: string;
  readonly sha256: string;
  readonly exports?: { readonly onnx?: { readonly file: string; readonly sha256: string } };
}

export interface ModelCheck {
  readonly ok: boolean;
  readonly expected: string | null;
  readonly got: string;
  readonly message: string;
}

export function toHex(digest: ArrayBuffer): string {
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

export interface DigestLike {
  digest(algorithm: "SHA-256", data: ArrayBuffer): Promise<ArrayBuffer>;
}

export async function sha256Hex(data: ArrayBuffer, subtle: DigestLike = crypto.subtle): Promise<string> {
  return toHex(await subtle.digest("SHA-256", data));
}

/** O arquivo escolhido só é aceito se o SHA-256 bater com o bloco `exports.onnx` do manifesto. */
export function checkModel(got: string, manifest: ManifestLike): ModelCheck {
  const onnx = manifest.exports?.onnx;
  if (onnx === undefined) {
    return { ok: false, expected: null, got, message: "o manifesto não tem o bloco exports.onnx" };
  }
  if (got !== onnx.sha256) {
    return {
      ok: false,
      expected: onnx.sha256,
      got,
      message: `SHA-256 diferente do manifesto: esperado ${onnx.sha256.slice(0, 12)}…, recebido ${got.slice(0, 12)}…`,
    };
  }
  return { ok: true, expected: onnx.sha256, got, message: `${onnx.file} conferido (${got.slice(0, 12)}…)` };
}
