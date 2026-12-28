import { ProvedorTema } from "@senpai/ui";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { i18n } from "i18next";
import { I18nextProvider } from "react-i18next";
import { createBrowserRouter, createMemoryRouter, Outlet, RouterProvider, type RouteObject } from "react-router";

import { semPermissao, semSessao, type Cliente } from "./api/cliente";
import { CHAVE_PERFIL } from "./api/consultas";
import { ProvedorSistema } from "./api/contexto";
import { Faixa } from "./componentes/faixa";
import { GuardarLink } from "./componentes/guardar-link";
import { RotaProtegida } from "./componentes/rota-protegida";
import type { Config } from "./config";
import { enderecoEntrar } from "./navegacao";
import { AceitarConvite } from "./paginas/aceitar-convite";
import { Cadastro } from "./paginas/cadastro";
import { CompartilhamentosConta } from "./paginas/conta/compartilhamentos";
import { ConfirmarResponsavel } from "./paginas/conta/confirmar-responsavel";
import { ConsentimentosConta } from "./paginas/conta/consentimentos";
import { DadosConta } from "./paginas/conta/dados";
import { LayoutConta } from "./paginas/conta/layout";
import { Menor, Menores } from "./paginas/conta/menores";
import { PerfilConta } from "./paginas/conta/perfil";
import { Entrar } from "./paginas/entrar";
import { ExclusaoAgendada } from "./paginas/exclusao-agendada";
import { Inicio } from "./paginas/inicio";
import { CancelarExclusao, ConfirmarEmail, RecuperarSenha } from "./paginas/links";
import { AuditoriaDojo } from "./paginas/dojo/auditoria";
import { ContasDojo } from "./paginas/dojo/contas";
import { ConvitesDojo } from "./paginas/dojo/convites";
import { GeralDojo } from "./paginas/dojo/geral";
import { EscolherDojo, LayoutDojo } from "./paginas/dojo/layout";
import { MembrosDojo } from "./paginas/dojo/membros";
import { AtividadesDojo } from "./paginas/ensino/atividades";
import { MetasDojo } from "./paginas/ensino/metas";
import { PareceresDojo } from "./paginas/ensino/pareceres";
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
      // Links que exigem sessão (decisão BB9): o token fica na aba, fora do endereço.
      { path: "/responsavel/confirmar", element: <GuardarLink tipo="responsavel" destino="/conta/responsavel" /> },
      { path: "/convite", element: <GuardarLink tipo="convite" destino="/convite/aceitar" /> },
      { path: "/exclusao-agendada", element: <ExclusaoAgendada /> },
      {
        path: "/",
        element: <RotaProtegida />,
        children: [
          { index: true, element: <Inicio /> },
          { path: "convite/aceitar", element: <AceitarConvite /> },
          { path: "dojo", element: <EscolherDojo /> },
          // O motor puxa o ONNX Runtime: a tela vem num pedaço à parte, carregado só quando aberta (F07-05a).
          { path: "motor", lazy: async () => ({ Component: (await import("./paginas/motor")).Motor }) },
          // Tutorial / Guia de uso integrado (sob demanda, 100% frontend).
          { path: "guia", lazy: async () => ({ Component: (await import("./paginas/guia")).Guia }) },
          // Administração da plataforma (F07-07d, GG2): pedaço à parte, só o administrador usa.
          {
            path: "admin/dojos",
            lazy: async () => ({ Component: (await import("./paginas/admin/dojos")).AdminDojos }),
          },
          {
            path: "admin/contas",
            lazy: async () => ({ Component: (await import("./paginas/admin/contas")).AdminContas }),
          },
          {
            path: "admin/auditoria",
            lazy: async () => ({ Component: (await import("./paginas/admin/auditoria")).AdminAuditoria }),
          },
          {
            path: "admin/perfis",
            lazy: async () => ({ Component: (await import("./paginas/admin/perfis")).AdminPerfis }),
          },
          // Laboratório de IA (F09-02b, #278): pedaço à parte, só o administrador usa.
          {
            path: "admin/laboratorio",
            lazy: async () => ({ Component: (await import("./paginas/laboratorio/layout")).LayoutLaboratorio }),
            children: [
              {
                index: true,
                lazy: async () => ({ Component: (await import("./paginas/laboratorio/fontes")).FontesLaboratorio }),
              },
              {
                path: ":fonteId",
                lazy: async () => ({ Component: (await import("./paginas/laboratorio/fonte")).FonteLaboratorio }),
              },
              {
                path: ":fonteId/importar",
                lazy: async () => ({
                  Component: (await import("./paginas/laboratorio/importar")).ImportarLaboratorio,
                }),
              },
            ],
          },
          {
            path: "dojo/:dojoId",
            element: <LayoutDojo />,
            children: [
              { index: true, element: <GeralDojo /> },
              { path: "contas", element: <ContasDojo /> },
              { path: "membros", element: <MembrosDojo /> },
              { path: "convites", element: <ConvitesDojo /> },
              { path: "auditoria", element: <AuditoriaDojo /> },
              { path: "atividades", element: <AtividadesDojo /> },
              { path: "metas", element: <MetasDojo /> },
              { path: "pareceres", element: <PareceresDojo /> },
              // Análise (F07-05b): o motor puxa o ONNX Runtime, então as telas vêm sob demanda.
              {
                path: "lutas/nova",
                lazy: async () => ({ Component: (await import("./paginas/analise/nova")).NovaLuta }),
              },
              // Luta ao vivo (F08-06b, V1): câmeras do navegador, também sob demanda.
              {
                path: "lutas/ao-vivo",
                lazy: async () => ({ Component: (await import("./paginas/analise/ao-vivo")).LutaAoVivo }),
              },
              {
                path: "treinos/novo",
                lazy: async () => ({ Component: (await import("./paginas/analise/nova")).NovoTreino }),
              },
              // Resultado (F07-06b): a lista e a tela do resultado, também sob demanda.
              {
                path: "analises",
                lazy: async () => ({ Component: (await import("./paginas/analise/lista")).ListaAnalises }),
              },
              // Painel (F07-07c): também sob demanda.
              {
                path: "desempenho",
                lazy: async () => ({ Component: (await import("./paginas/analise/painel")).PainelDesempenho }),
              },
              {
                path: "analises/:analiseId",
                lazy: async () => ({ Component: (await import("./paginas/analise/resultado")).ResultadoAnalise }),
              },
            ],
          },
          {
            path: "conta",
            element: <LayoutConta />,
            children: [
              { index: true, element: <PerfilConta /> },
              { path: "consentimentos", element: <ConsentimentosConta /> },
              { path: "compartilhamentos", element: <CompartilhamentosConta /> },
              { path: "dados", element: <DadosConta /> },
              { path: "menores", element: <Menores /> },
              { path: "menores/:menorId", element: <Menor /> },
              { path: "responsavel", element: <ConfirmarResponsavel /> },
            ],
          },
        ],
      },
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
        if (semPermissao(erro)) {
          // As permissões do perfil podem ter mudado: o menu e as telas se ajustam (PT7).
          void consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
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
