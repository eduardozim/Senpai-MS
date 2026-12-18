import { ProvedorTema } from "@senpai/ui";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { i18n } from "i18next";
import { I18nextProvider } from "react-i18next";
import { createBrowserRouter, createMemoryRouter, Outlet, RouterProvider, type RouteObject } from "react-router";

import { semSessao, type Cliente } from "./api/cliente";
import { ProvedorSistema } from "./api/contexto";
import { Faixa } from "./componentes/faixa";
import { RotaProtegida } from "./componentes/rota-protegida";
import type { Config } from "./config";
import { enderecoEntrar } from "./navegacao";
import { Cadastro } from "./paginas/cadastro";
import { Entrar } from "./paginas/entrar";
import { Inicio } from "./paginas/inicio";
import { CancelarExclusao, ConfirmarEmail, RecuperarSenha } from "./paginas/links";
import { NaoEncontrado } from "./paginas/nao-encontrado";
import { Recuperar } from "./paginas/recuperar";

function Raiz() {
  return (
    <>
      <Faixa />
      <Outlet />
    </>
  );
}

export const ROTAS: RouteObject[] = [
  {
    element: <Raiz />,
    children: [
      { path: "/entrar", element: <Entrar /> },
      { path: "/cadastro", element: <Cadastro /> },
      { path: "/recuperar", element: <Recuperar /> },
      // Links dos e-mails da API (SENPAI_APP_URL + caminho + ?token=).
      { path: "/confirmar-email", element: <ConfirmarEmail /> },
      { path: "/recuperar-senha", element: <RecuperarSenha /> },
      { path: "/cancelar-exclusao", element: <CancelarExclusao /> },
      { path: "/", element: <RotaProtegida />, children: [{ index: true, element: <Inicio /> }] },
      { path: "*", element: <NaoEncontrado /> },
    ],
  },
];

type Roteador = ReturnType<typeof createBrowserRouter>;

/**
 * Roteador e cache de consultas. Uma consulta que recebe 401 de sessão leva a /entrar e volta depois (decisão AA8).
 * `historico` cria um roteador em memória, para os testes.
 */
export function criarSistema(historico?: string[]): { roteador: Roteador; consultas: QueryClient } {
  const roteador =
    historico === undefined ? createBrowserRouter(ROTAS) : createMemoryRouter(ROTAS, { initialEntries: historico });
  const consultas = new QueryClient({
    queryCache: new QueryCache({
      onError: (erro) => {
        const { pathname, search } = roteador.state.location;
        if (semSessao(erro) && pathname !== "/entrar") {
          void roteador.navigate(enderecoEntrar(`${pathname}${search}`), { replace: true });
        }
      },
    }),
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  });
  return { roteador, consultas };
}

export interface PropsSistema {
  config: Config;
  cliente: Cliente;
  i18n: i18n;
  roteador: Roteador;
  consultas: QueryClient;
}

export function Sistema({ config, cliente, i18n, roteador, consultas }: PropsSistema) {
  return (
    <I18nextProvider i18n={i18n}>
      <ProvedorTema>
        <ProvedorSistema cliente={cliente} config={config}>
          <QueryClientProvider client={consultas}>
            <RouterProvider router={roteador} />
          </QueryClientProvider>
        </ProvedorSistema>
      </ProvedorTema>
    </I18nextProvider>
  );
}
