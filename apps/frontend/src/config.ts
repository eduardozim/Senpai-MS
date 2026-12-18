/**
 * Configuração por ambiente (F07-03, #138; decisões Y7 e AA4).
 *
 * O mesmo build serve todos os ambientes: `config.json`, servido junto do sistema, diz qual é o ambiente e onde está o
 * site institucional. Sem o arquivo, ou com ele inválido, o sistema não abre: não há valor padrão.
 */

export const AMBIENTES = ["dev", "test", "homologacao", "prod"] as const;
export type Ambiente = (typeof AMBIENTES)[number];

export interface Config {
  ambiente: Ambiente;
  /** Endereço do site institucional, para o link "Voltar ao site". */
  site: string;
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

export function validarConfig(dados: unknown): Config | null {
  if (typeof dados !== "object" || dados === null || Array.isArray(dados)) {
    return null;
  }
  const { ambiente, site } = dados as Record<string, unknown>;
  const endereco = enderecoSeguro(site);
  if (!(AMBIENTES as readonly unknown[]).includes(ambiente) || endereco === null) {
    return null;
  }
  return { ambiente: ambiente as Ambiente, site: endereco };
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
