/**
 * Envio da análise (F07-05b, #147; decisões DD9 e DD10): sessão, vídeo opcional nos três passos da API, keypoints em
 * NDJSON comprimido com gzip e o pedido da análise com `Idempotency-Key`. Erros da API saem como `ErroApi`, com o
 * `codigo` para a tela traduzir.
 */
import type { PoseFrameV1 } from "@senpai/browser-engine";

import { ErroApi, exigir, SEM_CONEXAO, type Cliente } from "../api/cliente";
import type { components } from "../api/esquema";
import { hex } from "../motor/modelo";

export type Tipo = "luta" | "treino";
export type Tarefa = components["schemas"]["TarefaSaida"];
export type Analise = components["schemas"]["AnaliseSaida"];
/** Lado do kendoca na luta (#194); `null` quer dizer "não sei". */
export type Lado = NonNullable<components["schemas"]["SessaoSaida"]["lado"]>;

export const TIPOS_DE_VIDEO = ["video/mp4", "video/webm"] as const;
export type TipoDeVideo = (typeof TIPOS_DE_VIDEO)[number];

export const ehTipoDeVideo = (tipo: string): tipo is TipoDeVideo =>
  (TIPOS_DE_VIDEO as readonly string[]).includes(tipo);

export async function sha256DoArquivo(arquivo: Blob): Promise<string> {
  return hex(await crypto.subtle.digest("SHA-256", await arquivo.arrayBuffer()));
}

/** Um quadro `pose.v1` por linha. */
export function ndjson(quadros: readonly PoseFrameV1[]): Blob {
  return new Blob(
    quadros.map((quadro) => `${JSON.stringify(quadro)}\n`),
    { type: "application/x-ndjson" },
  );
}

/** Bytes em gzip. Lê e devolve bytes, e não Blob: assim o corpo é o mesmo no navegador e no jsdom dos testes. */
export async function comprimir(corpo: Blob): Promise<Uint8Array<ArrayBuffer>> {
  const fluxo = new Response(await corpo.arrayBuffer()).body;
  if (fluxo === null) {
    throw new Error("corpo vazio");
  }
  return new Uint8Array(await new Response(fluxo.pipeThrough(new CompressionStream("gzip"))).arrayBuffer());
}

export async function criarSessao(
  cliente: Cliente,
  dojoId: string,
  tipo: Tipo,
  lado: Lado | null = null,
): Promise<string> {
  const sessao = await exigir(
    cliente.POST("/api/v1/dojos/{dojo_id}/sessoes", {
      params: { path: { dojo_id: dojoId } },
      body: { tipo, inicio: null, lado: tipo === "luta" ? lado : null },
    }),
  );
  return sessao.id;
}

export interface VideoParaEnviar {
  arquivo: Blob;
  tipo: TipoDeVideo;
  largura: number;
  altura: number;
  fps: number;
  declaracao: string;
}

type Buscar = (endereco: string, init: RequestInit) => Promise<Response>;

export type VideoDeclarado = components["schemas"]["VideoEnvio"];

/** Declara o vídeo (fica pendente); a luta ao vivo declara antes do fim da transmissão e envia depois (F08-06b). */
export async function declararVideo(
  cliente: Cliente,
  dojoId: string,
  sessaoId: string,
  video: VideoParaEnviar,
): Promise<VideoDeclarado> {
  return exigir(
    cliente.POST("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/videos", {
      params: { path: { dojo_id: dojoId, sessao_id: sessaoId } },
      body: {
        sha256: await sha256DoArquivo(video.arquivo),
        tamanho_bytes: video.arquivo.size,
        tipo_midia: video.tipo,
        largura: video.largura,
        altura: video.altura,
        fps: video.fps,
        declaracao_terceiros: video.declaracao,
      },
    }),
  );
}

/** Envia o arquivo pela URL temporária e conclui o vídeo declarado. */
export async function subirVideo(
  cliente: Cliente,
  dojoId: string,
  criado: VideoDeclarado,
  video: Pick<VideoParaEnviar, "arquivo" | "tipo">,
  buscar: Buscar = (endereco, init) => fetch(endereco, init),
): Promise<void> {
  let resposta: Response;
  try {
    resposta = await buscar(criado.envio.url, {
      method: criado.envio.metodo,
      body: video.arquivo,
      headers: { "Content-Type": video.tipo },
      credentials: "same-origin",
    });
  } catch {
    throw new ErroApi(0, SEM_CONEXAO);
  }
  if (!resposta.ok) {
    const corpo = (await resposta.json().catch(() => null)) as { codigo?: unknown } | null;
    throw new ErroApi(resposta.status, typeof corpo?.codigo === "string" ? corpo.codigo : "erro-http");
  }
  await exigir(
    cliente.POST("/api/v1/dojos/{dojo_id}/videos/{video_id}/concluir", {
      params: { path: { dojo_id: dojoId, video_id: criado.video.id } },
    }),
  );
}

/** Declara o vídeo, envia o arquivo pela URL temporária e conclui. Devolve o id do vídeo. */
export async function enviarVideo(
  cliente: Cliente,
  dojoId: string,
  sessaoId: string,
  video: VideoParaEnviar,
  buscar: Buscar = (endereco, init) => fetch(endereco, init),
): Promise<string> {
  const criado = await declararVideo(cliente, dojoId, sessaoId, video);
  await subirVideo(cliente, dojoId, criado, video, buscar);
  return criado.video.id;
}

/** Envia os keypoints em NDJSON com gzip. Devolve o id da pose guardada. */
export async function enviarPoses(
  cliente: Cliente,
  dojoId: string,
  sessaoId: string,
  quadros: readonly PoseFrameV1[],
  videoId: string | null,
): Promise<string> {
  const corpo = await comprimir(ndjson(quadros));
  const pose = await exigir(
    cliente.POST("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/poses", {
      params: { path: { dojo_id: dojoId, sessao_id: sessaoId }, query: { video_id: videoId } },
      body: "",
      bodySerializer: () => corpo,
      headers: { "Content-Type": "application/x-ndjson", "Content-Encoding": "gzip" },
    }),
  );
  return pose.id;
}

/** Pede a análise; a mesma chave devolve a mesma tarefa se o pedido for repetido. */
export async function pedirAnalise(
  cliente: Cliente,
  dojoId: string,
  sessaoId: string,
  poseId: string,
  chave: string,
): Promise<Tarefa> {
  return exigir(
    cliente.POST("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/analises", {
      params: { path: { dojo_id: dojoId, sessao_id: sessaoId }, header: { "Idempotency-Key": chave } },
      body: { pose_id: poseId, perfil: null, modalidade: null, trechos_ms: null },
    }),
  ) as Promise<Tarefa>;
}

/** Pede a análise fundida dos ângulos da luta (F08-05, #219 e #221); o perfil é o padrão do sistema. */
export async function pedirFusao(cliente: Cliente, dojoId: string, sessaoId: string, chave: string): Promise<Tarefa> {
  return exigir(
    cliente.POST("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/analise-fundida", {
      params: { path: { dojo_id: dojoId, sessao_id: sessaoId }, header: { "Idempotency-Key": chave } },
      body: { perfil: null },
    }),
  ) as Promise<Tarefa>;
}

export async function cancelarTarefa(cliente: Cliente, dojoId: string, tarefaId: string): Promise<void> {
  await exigir(
    cliente.POST("/api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}/cancelar", {
      params: { path: { dojo_id: dojoId, tarefa_id: tarefaId } },
    }),
  );
}
