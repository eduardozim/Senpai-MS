/**
 * Só no worker do benchmark (F04-05, #76): repassa à página as linhas do console do worker, onde o
 * ONNX Runtime escreve os logs. Precisa ser importado antes do motor. Limite de linhas por worker para não
 * inundar a página com o modo detalhado.
 */
import { stringify } from "./benchProtocol";

const LIMIT = 3000;
const scope = self as unknown as { postMessage(msg: unknown): void };
let sent = 0;

for (const level of ["log", "info", "warn", "error", "debug"] as const) {
  const original = console[level].bind(console);
  console[level] = (...args: unknown[]): void => {
    original(...args);
    if (sent >= LIMIT) return;
    sent++;
    scope.postMessage({ type: "bench-log", level, line: args.map(stringify).join(" "), truncated: sent === LIMIT });
  };
}
