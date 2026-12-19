/**
 * Modelo de pose no servidor de desenvolvimento (F07-05a, #147; decisão DD2), só com `vite` (serve), nunca no build.
 *
 * - `/config.json` ganha o bloco `modelo` (nome, caminho e SHA-256 do `manifest.json`), mas só se o `.onnx` existir na
 *   máquina. O `public/config.json`, que vai para o build, não muda.
 * - `/modelo/<arquivo>.onnx` entrega o arquivo local de `models/pose/yolo26/`, que não é versionado, sem cache.
 *
 * Enquanto a licença não for decidida (#5, decisão D3 da F04), o modelo não vai para nenhum ambiente publicado.
 */
import { existsSync, readFileSync } from "node:fs";
import type { Plugin } from "vite";

export const PREFIXO = "/modelo/";

interface Manifesto {
  name: string;
  sha256: string;
  exports?: { onnx?: { file: string; sha256: string } };
}

export interface Pedido {
  url?: string | undefined;
  method?: string | undefined;
}

export interface Resposta {
  statusCode: number;
  setHeader(nome: string, valor: string): void;
  end(corpo?: string | Uint8Array): void;
}

export interface Leitor {
  existe(url: URL): boolean;
  ler(url: URL): Uint8Array;
  lerTexto(url: URL): string;
}

const leitorDoDisco: Leitor = {
  existe: (url) => existsSync(url),
  ler: (url) => readFileSync(url),
  lerTexto: (url) => readFileSync(url, "utf-8"),
};

function enviar(res: Resposta, tipo: string, corpo: string | Uint8Array) {
  res.statusCode = 200;
  res.setHeader("Content-Type", tipo);
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.end(corpo);
}

/**
 * Responde `/config.json` e `/modelo/...`; devolve `false` para o resto, que segue para o Vite.
 * `pasta` é a pasta do modelo (com o `manifest.json`); `publico`, o `config.json` do build.
 */
export function responder(
  pedido: Pedido,
  res: Resposta,
  pasta: URL,
  publico: URL,
  leitor: Leitor = leitorDoDisco,
): boolean {
  const caminho = (pedido.url ?? "").split("?")[0];
  if (pedido.method !== undefined && pedido.method !== "GET" && pedido.method !== "HEAD") {
    return false;
  }
  if (caminho !== "/config.json" && !caminho.startsWith(PREFIXO)) {
    return false;
  }
  const manifesto = JSON.parse(leitor.lerTexto(new URL("manifest.json", pasta))) as Manifesto;
  const onnx = manifesto.exports?.onnx;
  const arquivo = onnx === undefined ? null : new URL(onnx.file, pasta);
  const disponivel = onnx !== undefined && arquivo !== null && leitor.existe(arquivo);
  if (caminho === "/config.json") {
    const config = JSON.parse(leitor.lerTexto(publico)) as Record<string, unknown>;
    if (disponivel) {
      config.modelo = {
        nome: manifesto.name,
        url: PREFIXO + onnx.file,
        sha256: onnx.sha256,
        origem_sha256: manifesto.sha256,
      };
    }
    enviar(res, "application/json", JSON.stringify(config));
    return true;
  }
  if (!disponivel || caminho !== PREFIXO + onnx.file) {
    res.statusCode = 404;
    res.end();
    return true;
  }
  enviar(res, "application/octet-stream", leitor.ler(arquivo));
  return true;
}

export function pluginModeloLocal(
  pasta: URL = new URL("../../../models/pose/yolo26/", import.meta.url),
  publico: URL = new URL("../public/config.json", import.meta.url),
): Plugin {
  return {
    name: "senpai-modelo-local",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use((pedido: Pedido, res: Resposta, proximo: () => void) => {
        if (!responder(pedido, res, pasta, publico)) {
          proximo();
        }
      });
    },
  };
}
