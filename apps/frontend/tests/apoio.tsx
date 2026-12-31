/**
 * API falsa para os testes de componentes (decisão AA10): um `fetch` injetado no cliente, que responde por método e
 * caminho e guarda as chamadas. Só existe nos testes; o build usa o `fetch` do navegador.
 */
import { render } from "@testing-library/react";

import { criarCliente } from "../src/api/cliente";
import { criarSistema, Sistema } from "../src/app";
import type { Config } from "../src/config";
import { iniciarI18nSistema } from "../src/i18n";
import PERFIS from "../src/perfis-de-usuario.json";

export interface Chamada {
  metodo: string;
  caminho: string;
  corpo: unknown;
  /** A query string, sem o "?"; ausente quando não há (o `toEqual` ignora o campo indefinido). */
  consulta?: string | undefined;
}

type Resposta = { status: number; corpo?: unknown } | "rede";
type Manipulador = Resposta | ((chamada: Chamada) => Resposta | Promise<Resposta>);

export function json(status: number, corpo?: unknown): Response {
  if (corpo === undefined) {
    return new Response(null, { status });
  }
  const tipo = status >= 400 ? "application/problem+json" : "application/json";
  return new Response(JSON.stringify(corpo), { status, headers: { "content-type": tipo } });
}

export const problema = (status: number, codigo: string) => ({
  status,
  corpo: { type: "about:blank", title: codigo, status, codigo, request_id: "req-teste" },
});

/** JSON quando o corpo é JSON; o texto cru nos outros casos (como os keypoints em gzip). */
function lerCorpo(texto: string): unknown {
  try {
    return JSON.parse(texto) as unknown;
  } catch {
    return texto;
  }
}

/** As permissões de cada papel com tudo ligado, como o servidor as devolve em `GET /me` (#281, etapa 4b). */
export function permissoesPadrao(papel: string): string[] {
  const linhas = Object.values(PERFIS).flat() as { permissao?: string; respostas: Record<string, string> }[];
  return linhas.flatMap(({ permissao, respostas }) =>
    papel !== "kendoca" && permissao !== undefined && respostas[papel] !== "nao" ? [permissao] : [],
  );
}

/** Completa os vínculos de `GET /me` com o padrão; o teste que muda permissões as informa. */
function comPermissoes(corpo: unknown): unknown {
  const perfil = corpo as { vinculos?: { papel: string; permissoes?: string[] }[] } | undefined;
  return perfil?.vinculos === undefined
    ? corpo
    : { ...perfil, vinculos: perfil.vinculos.map((v) => ({ permissoes: permissoesPadrao(v.papel), ...v })) };
}

/** Os perfis que a pessoa pode atribuir no dojo, quando o teste não os informa: os dois originais (#281, etapa 4c). */
const ATRIBUIVEIS = [
  { id: "00000000-0000-4000-8000-000000000011", nome: "Sensei", papel_base: "professor", sistema: true },
  { id: "00000000-0000-4000-8000-000000000012", nome: "Gestor", papel_base: "gestor", sistema: true },
];

export function apiFalsa(rotas: Record<string, Manipulador | Manipulador[]>) {
  const chamadas: Chamada[] = [];
  const filas = new Map(Object.entries(rotas).map(([rota, m]) => [rota, Array.isArray(m) ? [...m] : [m]]));
  const buscar = async (entrada: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const pedido = new Request(entrada, init);
    const endereco = new URL(pedido.url);
    const caminho = endereco.pathname;
    const texto = await pedido.text();
    const chamada: Chamada = {
      metodo: pedido.method,
      caminho,
      corpo: texto === "" ? undefined : lerCorpo(texto),
      consulta: endereco.search === "" ? undefined : endereco.search.slice(1),
    };
    chamadas.push(chamada);
    const fila = filas.get(`${pedido.method} ${caminho}`);
    if (fila === undefined && pedido.method === "GET" && /^\/api\/v1\/dojos\/[^/]+\/perfis$/.test(caminho)) {
      return json(200, ATRIBUIVEIS);
    }
    if (fila === undefined || fila.length === 0) {
      throw new Error(`rota não prevista no teste: ${pedido.method} ${caminho}`);
    }
    const manipulador = (fila.length > 1 ? fila.shift() : fila[0]) as Manipulador;
    const resposta = typeof manipulador === "function" ? await manipulador(chamada) : manipulador;
    if (resposta === "rede") {
      throw new TypeError("Failed to fetch");
    }
    const corpo = caminho === "/api/v1/me" ? comPermissoes(resposta.corpo) : resposta.corpo;
    return json(resposta.status, corpo);
  };
  return { buscar, chamadas };
}

export const CONFIG_DEV: Config = { ambiente: "dev", site: "https://site.exemplo/" };

export const PERFIL = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "pessoa@exemplo.invalid",
  nome: "Pessoa Teste",
  graduacao: null,
  data_nascimento: "1990-01-01",
  mfa_ativo: true,
  criado_em: "2026-12-01T10:00:00Z",
  administrador: false,
  vinculos: [] as unknown[],
};

/** O bloco da busca na internet sem nada: a página do laboratório sempre faz estas consultas (F09-2c, #299). */
export const BUSCA_VAZIA = {
  "GET /api/v1/admin/laboratorio/buscas": { status: 200, corpo: [] },
  "GET /api/v1/admin/laboratorio/canais": { status: 200, corpo: [] },
  "GET /api/v1/admin/laboratorio/coletor": {
    status: 200,
    corpo: { tem_chave: true, criada_em: "2026-12-28T12:00:00Z", usada_em: null },
  },
  "GET /api/v1/admin/laboratorio/ajustes": {
    status: 200,
    corpo: {
      consultas: ["kendo shiai", "kendo ippon"],
      resultados: 10,
      videos_por_rodada: 3,
      duracao_maxima_min: 20,
      limite_gb: 10,
      reserva_gb: 10,
    },
  },
  "GET /api/v1/admin/laboratorio/regulamentos": { status: 200, corpo: [] },
};

export async function montarSistema(
  rotas: Parameters<typeof apiFalsa>[0],
  { historico = ["/"], config = CONFIG_DEV }: { historico?: string[]; config?: Config } = {},
) {
  const api = apiFalsa(rotas);
  const i18n = await iniciarI18nSistema("pt-BR");
  const sistema = criarSistema(historico);
  const cliente = criarCliente(api.buscar, "http://localhost");
  const resultado = render(<Sistema config={config} cliente={cliente} i18n={i18n} {...sistema} />);
  return { ...resultado, ...sistema, ...api };
}

export const local = (roteador: { state: { location: { pathname: string; search: string } } }) =>
  `${roteador.state.location.pathname}${roteador.state.location.search}`;
