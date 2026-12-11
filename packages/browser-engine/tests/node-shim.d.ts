// Tipos mínimos do Node usados só pelo teste de integração (evita mais uma dependência: @types/node).
declare module "node:fs" {
  export function existsSync(path: URL): boolean;
  export function readFileSync(path: URL): Uint8Array;
  export function readFileSync(path: URL, encoding: "utf-8"): string;
}
