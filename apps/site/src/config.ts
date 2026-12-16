/**
 * Endereços lidos em tempo de execução (F07-02, #136; decisões Z4 e Z6).
 *
 * O mesmo build serve qualquer ambiente: `config.json` diz onde está o sistema de produção e `ambientes.json` (lido só
 * pela subpágina) lista os outros. Um arquivo ausente ou inválido não quebra a página: o botão Entrar fica desligado
 * com um aviso, e a lista de ambientes fica vazia.
 */

export const IDS_AMBIENTES = ["dev", "test", "homologacao"] as const;
export type IdAmbiente = (typeof IDS_AMBIENTES)[number];

export interface Ambiente {
  id: IdAmbiente;
  url: string;
}

type Buscar = (endereco: string) => Promise<Response>;

/** Só aceita endereço absoluto http(s); devolve a forma normalizada ou null. */
export function enderecoSeguro(valor: unknown): string | null {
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

async function lerJson(buscar: Buscar, endereco: string): Promise<unknown> {
  try {
    const resposta = await buscar(endereco);
    if (!resposta.ok) {
      return null;
    }
    return (await resposta.json()) as unknown;
  } catch {
    return null;
  }
}

function ehObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === "object" && valor !== null && !Array.isArray(valor);
}

/** O endereço da tela de entrada do sistema de produção, ou null se a configuração faltar ou for inválida. */
export async function carregarEntrada(buscar: Buscar = fetch): Promise<string | null> {
  const dados = await lerJson(buscar, "/config.json");
  const sistema = ehObjeto(dados) ? enderecoSeguro(dados.sistema) : null;
  return sistema === null ? null : new URL("entrar", sistema.endsWith("/") ? sistema : `${sistema}/`).href;
}

/** Os ambientes conhecidos e com endereço válido; o resto é ignorado. */
export async function carregarAmbientes(buscar: Buscar = fetch): Promise<Ambiente[]> {
  const dados = await lerJson(buscar, "/ambientes.json");
  if (!ehObjeto(dados) || !Array.isArray(dados.ambientes)) {
    return [];
  }
  const saida: Ambiente[] = [];
  for (const item of dados.ambientes as unknown[]) {
    if (!ehObjeto(item)) {
      continue;
    }
    const id = item.id;
    const url = enderecoSeguro(item.url);
    if ((IDS_AMBIENTES as readonly unknown[]).includes(id) && url !== null) {
      saida.push({ id: id as IdAmbiente, url });
    }
  }
  return saida;
}
