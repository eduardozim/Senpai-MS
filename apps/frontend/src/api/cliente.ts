/**
 * Cliente tipado da API (F07-03, #138; decisão AA3). Os tipos vêm de `esquema.d.ts`, gerado do
 * `apps/backend/openapi.json` por `npm run api:gerar`. A API fica na mesma origem do sistema, e o cookie de sessão
 * (`HttpOnly`) vai sozinho: o código do navegador nunca lê o token.
 */
import createClient from "openapi-fetch";

import type { paths } from "./esquema";

export type Cliente = ReturnType<typeof createClient<paths>>;

export function criarCliente(buscar?: typeof fetch, origem: string = window.location.origin): Cliente {
  return createClient<paths>({
    baseUrl: origem,
    credentials: "same-origin",
    ...(buscar === undefined ? {} : { fetch: buscar }),
  });
}

/** Erro da API no formato RFC 9457, reduzido ao que a interface usa. `status` 0 é falha de rede. */
export class ErroApi extends Error {
  constructor(
    readonly status: number,
    readonly codigo: string,
    readonly requestId: string | null = null,
  ) {
    super(`${String(status)} ${codigo}`);
    this.name = "ErroApi";
  }
}

export const SEM_CONEXAO = "sem-conexao";

function erroDaResposta(resposta: Response, corpo: unknown): ErroApi {
  const problema = typeof corpo === "object" && corpo !== null ? (corpo as Record<string, unknown>) : {};
  const codigo = typeof problema.codigo === "string" ? problema.codigo : "erro-http";
  const requestId = typeof problema.request_id === "string" ? problema.request_id : null;
  return new ErroApi(resposta.status, codigo, requestId);
}

interface Resultado<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Espera a chamada e devolve os dados, ou lança `ErroApi` (inclusive sem conexão). */
export async function exigir<T>(chamada: Promise<Resultado<T>>): Promise<T> {
  let resultado: Resultado<T>;
  try {
    resultado = await chamada;
  } catch {
    throw new ErroApi(0, SEM_CONEXAO);
  }
  if (!resultado.response.ok) {
    throw erroDaResposta(resultado.response, resultado.error);
  }
  return resultado.data as T;
}

/** 403 por falta de permissão: o administrador pode ter desligado a função depois de a tela abrir (#281, PT7). */
export function semPermissao(erro: unknown): boolean {
  return erro instanceof ErroApi && erro.codigo === "sem-permissao";
}

/** 401 de sessão ausente ou vencida: a interface leva a pessoa de volta a /entrar. */
export function semSessao(erro: unknown): boolean {
  return erro instanceof ErroApi && erro.status === 401 && erro.codigo !== "codigo-mfa-invalido";
}
