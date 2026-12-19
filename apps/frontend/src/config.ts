/**
 * Configuração por ambiente (F07-03, #138; decisões Y7 e AA4).
 *
 * O mesmo build serve todos os ambientes: `config.json`, servido junto do sistema, diz qual é o ambiente e onde está o
 * site institucional. Sem o arquivo, ou com ele inválido, o sistema não abre: não há valor padrão.
 *
 * O bloco `modelo` (F07-05a, #147; decisão DD2) diz onde está o modelo de pose e qual o SHA-256 dele. Ele só existe
 * no servidor de desenvolvimento (`plugins/modelo-local.ts`): enquanto a licença não for decidida (#5, decisão D3 da
 * F04), nenhum ambiente publicado recebe o modelo, e a análise fica indisponível.
 */

export const AMBIENTES = ["dev", "test", "homologacao", "prod"] as const;
export type Ambiente = (typeof AMBIENTES)[number];

export interface ModeloConfig {
  /** Nome do modelo, como no `manifest.json` (vai no `pose.v1`). */
  nome: string;
  /** Caminho na mesma origem do sistema. */
  url: string;
  /** SHA-256 do arquivo `.onnx`, conferido antes de abrir o modelo. */
  sha256: string;
  /** SHA-256 dos pesos de origem (`.pt`), registrado nos parâmetros do `pose.v1`; `null` se não informado. */
  origemSha256: string | null;
}

export interface Config {
  ambiente: Ambiente;
  /** Endereço do site institucional, para o link "Voltar ao site". */
  site: string;
  /** Ausente: a análise com pose não está disponível neste ambiente. */
  modelo?: ModeloConfig;
}

type Buscar = (endereco: string) => Promise<Response>;

function enderecoSeguro(valor: unknown): string | null {
  if (typeof valor !== "string") {
    return null;
  }
  try {
    const url = new URL(valor);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

const SHA256 = /^[0-9a-f]{64}$/;

const objeto = (valor: unknown): valor is Record<string, unknown> =>
  typeof valor === "object" && valor !== null && !Array.isArray(valor);

/** `undefined`: sem modelo; `null`: bloco inválido, que invalida a configuração inteira. */
function validarModelo(valor: unknown): ModeloConfig | null | undefined {
  if (valor === undefined) {
    return undefined;
  }
  if (!objeto(valor)) {
    return null;
  }
  const { nome, url, sha256, origem_sha256: origem } = valor;
  const mesmaOrigem = typeof url === "string" && url.startsWith("/") && !url.startsWith("//");
  const origemValida = origem === undefined || origem === null || (typeof origem === "string" && SHA256.test(origem));
  if (typeof nome !== "string" || nome === "" || !mesmaOrigem || typeof sha256 !== "string" || !SHA256.test(sha256)) {
    return null;
  }
  if (!origemValida) {
    return null;
  }
  return { nome, url, sha256, origemSha256: typeof origem === "string" ? origem : null };
}

export function validarConfig(dados: unknown): Config | null {
  if (!objeto(dados)) {
    return null;
  }
  const { ambiente, site } = dados;
  const endereco = enderecoSeguro(site);
  const modelo = validarModelo(dados.modelo);
  if (!(AMBIENTES as readonly unknown[]).includes(ambiente) || endereco === null || modelo === null) {
    return null;
  }
  const config: Config = { ambiente: ambiente as Ambiente, site: endereco };
  if (modelo !== undefined) {
    config.modelo = modelo;
  }
  return config;
}

export async function carregarConfig(buscar: Buscar = fetch): Promise<Config | null> {
  try {
    const resposta = await buscar("/config.json");
    return resposta.ok ? validarConfig(await resposta.json()) : null;
  } catch {
    return null;
  }
}

export const ehProducao = (config: Config): boolean => config.ambiente === "prod";
