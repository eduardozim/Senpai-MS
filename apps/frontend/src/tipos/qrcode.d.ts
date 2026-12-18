/**
 * Declaração mínima do pacote `qrcode` (MIT), só com o que o sistema usa: o pacote não traz tipos, e o
 * `@types/qrcode` não entrou nas dependências aprovadas (F07-03, #138).
 */
declare module "qrcode" {
  export interface OpcoesTexto {
    type: "svg";
    margin?: number;
    errorCorrectionLevel?: "L" | "M" | "Q" | "H";
  }
  export function toString(texto: string, opcoes: OpcoesTexto): Promise<string>;
  const qrcode: { toString: typeof toString };
  export default qrcode;
}
