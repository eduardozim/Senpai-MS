# Fase 07: frontend e experiência

- **Issue:** #133, com as etapas em issues próprias (F07-01: #134)
- **Requisitos:** PR-01, PR-02 e PR-03
- **Gate:** AC-03 e AC-10:
  - fluxos completos de Lutas e Treinos no desktop;
  - tema do sistema operacional, idiomas PT/EN/JA e menu retrátil;
  - dashboard com dados reais, timeline e overlays alinhados ao timestamp;
  - nenhuma tela decorativa sem integração;
  - testes E2E de fluxos e de estados de falha.
- **Entregáveis do kit:** design system, telas funcionais, integração, testes de componentes e E2E e manual de uso inicial.

## Ponto de partida (observado em 2026-12-16)

- **Frontend:** `apps/frontend` só tem o README. Existe o `packages/browser-engine` (F04): YOLO26 Pose em ONNX Runtime Web, WebGPU com fallback para CPU, num worker ([ADR 0006](adr/0006-inferencia-somente-no-navegador.md) e [ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md)).
- **API:** 78 operações da F06 ([ADR 0010](adr/0010-backend-e-apis.md)), com cookie de sessão `Secure`, `Origin` conferido, WebSocket de progresso e erros RFC 9457 com `codigo` estável. O contrato está em `apps/backend/openapi.json`.
- **Lacunas na API para a F07:**
  - leitura dos keypoints guardados, para os overlays no histórico;
  - correção de Aka e Shiro;
  - exportação do resultado.
- **Pendências recebidas:**
  - da F06: correção manual de Aka e Shiro, E2E, manual de uso e guia administrativo;
  - da F03: placar sanbon-shobu (V10), texto do diagnóstico do treino (#42) e vídeo anotado e relatório do treino (#51).
- **Sem vídeo real de Kendo:** a #24 continua aberta. Testes e demonstrações usam vídeos sintéticos.

## Decisões do responsável (2026-12-16)

| # | Decisão |
| --- | --- |
| Y1 | **Três partes:**<br>• `apps/site`: site institucional, estático, sem API e sem cookies, com CSP estrita;<br>• `apps/frontend`: o sistema;<br>• `packages/ui`: design system compartilhado (tema, componentes, fontes e base do i18n).<br>Vite, React e TypeScript nos três. Em desenvolvimento, o Vite do sistema encaminha `/api` e o WebSocket para a API na porta 8080, na mesma origem |
| Y2 | **Design system:** Tailwind 4 e shadcn/ui (componentes no repositório, sobre o Radix), ícones lucide, fontes Noto Sans JP e Inter servidas pela aplicação, sem CDN. Paleta inicial: sumi (tinta), washi (papel), aka (vermelho) e ai (índigo). Tema do sistema operacional, com escolha manual (claro, escuro ou sistema) guardada só no navegador. Menu lateral retrátil no sistema |
| Y3 | **i18n:** i18next, PT-BR padrão, EN e JA. Nenhum texto fixo nos componentes; os erros da API são traduzidos pelo `codigo` |
| Y4 | **Homepage:** apresentação do produto (o que faz, para quem, como funciona) e botão "Entrar", que leva à tela de acesso de produção. Sem promessa de desempenho nem de conformidade legal. Sem fotos de Kendo sem licença. Indexável pelos buscadores |
| Y5 | **Subpágina de ambientes** (`/ambientes`): sem link no site, com `noindex`, fora do sitemap e do `robots.txt`. Lista os ambientes fora de produção, lidos da configuração do site |
| Y6 | **Tela de acesso** (`/entrar`, no sistema): login, MFA, recuperação e cadastro, com link de volta ao site. Fora de produção, uma faixa fixa mostra o nome do ambiente em todas as telas, e o sistema fica com `noindex` |
| Y7 | **Configuração por ambiente** ([ADR 0007](adr/0007-ambientes-e-segredos.md): diferenças só em configuração): o sistema lê um `config.json` servido junto dele (nome do ambiente, endereço do site, se é produção). O mesmo build serve todos os ambientes. Os domínios reais ficam para a F12 |
| Y8 | **Fluxo de análise, player e resultado:** pose no navegador com o modo (WebGPU ou CPU) e o motivo do fallback na tela; envio do vídeo opcional e desligado por padrão; overlays por `timestamp_ms`, timeline clicável, quadro a quadro, pilares com VALIDO, INVALIDO ou INCONCLUSIVO, evidências e recomendações; grid de até 4 vídeos de uma sessão |
| Y9 | **Complementos no backend**, cada um com proposta própria (U10): keypoints por URL temporária; correção de Aka e Shiro, que gera uma análise nova; exportação em JSON e Markdown |
| Y10 | **Testes:** Vitest e Testing Library no site, no sistema e no `packages/ui`, com cobertura mínima de 80% em cada um; Playwright para os fluxos e as falhas, contra o Compose local com API, trabalhador e banco reais |
| Y11 | **Dados:** nenhum mock nem dado fictício no build de produção. Demonstrações e E2E com contas `demo-f07-*` e vídeos sintéticos, não versionados |
| Y12 | **Etapas:** as oito da tabela abaixo, cada uma com proposta, issue, PR e merge próprios |

**Respostas do responsável (2026-12-16):**

- **Ambientes:** o "treinamento" é o ambiente `test`, que o ADR 0007 já prevê. A subpágina lista `dev`, `test` e `homologação`, conforme forem provisionados; nenhum ambiente novo.
- **EN e JA:** os dicionários existem desde a F07-02, com as mesmas chaves do PT-BR e os valores em branco. Um valor em branco mostra o texto em PT-BR. A tradução fica para depois dos testes finais do sistema, como pendência registrada no aceite da F07.
- **Paleta:** aprovada como ponto de partida (Y2).
- **Endereços:** site no domínio principal, sistema de produção num subdomínio e os outros ambientes em subdomínios próprios; os nomes ficam para a F12 (Y7).
- **Placar (V10):** **não decidido.** É regra de Kendo; a proposta da etapa do player traz a pergunta de novo. Até lá, nenhum placar é mostrado.

**Fora da F07:**

| Assunto | Fase |
| --- | --- |
| Fontes ao vivo, sincronização e fusão entre câmeras | F08 |
| Tradução de EN e JA | depois dos testes finais (F11) |
| PDF e Excel do resultado | proposta própria |
| Domínios, hospedagem e restrição de rede dos ambientes fora de produção | F12 |
| Smartphone como cliente completo | não entra (PR-03: só como fonte) |

## Navegação

```
Site institucional (apps/site; público, sem login)
├── /            homepage e botão "Entrar" → tela de acesso de produção
└── /ambientes   sem link, noindex: dev, test e homologação, conforme provisionados

Sistema (apps/frontend; um por ambiente, mesmo build)
├── /entrar      tela de acesso
└── demais telas (mapa abaixo)
```

Um link que só aparece numa subpágina reduz quem encontra o ambiente, mas não o protege. A proteção é o login com MFA, em todos os ambientes. Uma restrição de rede para os ambientes fora de produção fica para a F12, com proposta própria.

## Mapa de telas do sistema (proposto)

| Tela | Rota | API |
| --- | --- | --- |
| Acesso | `/entrar` | `POST /auth/login`, `/auth/mfa/configurar`, `/auth/mfa/ativar`, `/auth/mfa/verificar` |
| Cadastro | `/cadastro` | `POST /auth/cadastro`, `GET /termos` |
| Links dos e-mails | `/confirmar-email`, `/recuperar-senha`, `/convite`, `/responsavel/confirmar`, `/cancelar-exclusao` | `POST /auth/email/confirmar`, `/auth/recuperacao/concluir`, `/convites/aceitar`, `/responsaveis/confirmar`, `/auth/exclusao/cancelar` |
| Recuperação | `/recuperar` | `POST /auth/recuperacao` |
| Início | `/` | `GET /me`, `/dojos/{id}/historico`, `/metas`, `/atividades` |
| Nova luta e novo treino | `/lutas/nova`, `/treinos/nova` | `POST /dojos/{id}/sessoes`, `.../videos`, `.../poses`, `.../analises`; `GET /dojos/{id}/consentimentos`, `/termos`; WebSocket `/ws` |
| Resultado | `/analises/{id}` | `GET /dojos/{id}/analises/{id}`, `.../eventos`, `.../revisoes`, `/videos/{id}/url`; `POST .../revisoes`; complementos da Y9 |
| Histórico | `/historico` | `GET /dojos/{id}/historico`, `/dojos/{id}/sessoes` |
| Dashboard | `/desempenho` | `GET /dojos/{id}/historico` e análises |
| Dojo | `/dojo/...` | membros, convites, vínculos, atividades, metas, pareceres, compartilhamentos e auditoria |
| Conta | `/conta/...` | `GET`/`PATCH /me`, `/auth/sessoes`, consentimentos, compartilhamentos, exportação, exclusão e responsável |
| Administração | `/admin/...` | `/admin/dojos`, `POST /dojos`, suspensão e reativação |

- **Links dos e-mails:** os caminhos são os que a API já envia (`SENPAI_APP_URL` + caminho + `?token=`). A tela lê o token, tira-o da barra de endereços na hora e não o registra em lugar nenhum. As páginas saem com `Referrer-Policy: no-referrer`.
- **Papéis:** o menu esconde o que o papel não permite; a autorização continua no backend.
- **Em desenvolvimento:** `SENPAI_API_ORIGENS` e `SENPAI_APP_URL` passam a apontar para a origem do Vite do sistema.

## Etapas

| Etapa | Conteúdo | Situação |
| --- | --- | --- |
| F07-01 | Este plano: decisões Y1 a Y12, navegação, mapa de telas e testes | em revisão (#134) |
| F07-02 | `packages/ui` (design system, tema e i18n com os dicionários de EN e JA), `apps/site` (homepage e `/ambientes`) e CI do frontend | proposta |
| F07-03 | Base do sistema (configuração por ambiente, faixa, menu, cliente tipado da API) e tela de acesso | proposta |
| F07-04 | Conta, dojo e ensino | proposta |
| F07-05 | Fluxo de análise com pose no navegador | proposta |
| F07-06 | Player, resultado, revisão, grid, keypoints por URL e correção de Aka e Shiro; decisão do placar (V10) | proposta |
| F07-07 | Histórico, dashboard, administração e exportação | proposta |
| F07-08 | E2E completos, `senpai_site` e `senpai_web` no Compose, manual de uso inicial, guia administrativo e relatório de aceite | proposta |

## Testes (Y10)

- **Componentes:** Vitest, Testing Library e jsdom, com cobertura mínima de 80% em `apps/site`, `apps/frontend` e `packages/ui`, separadamente.
- **i18n:** um teste confere que os três dicionários têm as mesmas chaves e que o PT-BR não tem valor em branco; outro procura texto literal nos componentes.
- **Contrato:** os tipos do cliente são gerados do `openapi.json`, e o CI falha se divergirem.
- **E2E:** Playwright contra o Compose local, com API, trabalhador e banco reais. Fluxos completos e falhas: sem rede, sessão expirada, 503 `servidor-ocupado`, tarefa que falhou, WebGPU indisponível e dados insuficientes. Também a homepage, o botão "Entrar", o `noindex` da subpágina e a faixa de ambiente.
- **Modelo:** o `.onnx` não está no Git. No CI, o E2E injeta keypoints pré-calculados num ponto de teste que só existe no build de teste, nunca no de produção. O E2E com o modelo real roda localmente.
- **Navegadores do Playwright:** ficam no D:, fora do C:.

## Dependências novas (previstas; versão fixada e licença conferida na etapa que as usa)

| Pacote | Licença | Etapa |
| --- | --- | --- |
| react, react-dom, @vitejs/plugin-react | MIT | F07-02 |
| tailwindcss, @tailwindcss/vite | MIT | F07-02 |
| radix-ui, clsx, tailwind-merge | MIT | F07-02 |
| class-variance-authority | Apache-2.0 | F07-02 |
| lucide-react | ISC | F07-02 |
| i18next, react-i18next, i18next-browser-languagedetector | MIT | F07-02 |
| @fontsource/noto-sans-jp, @fontsource-variable/inter | OFL-1.1 | F07-02 |
| @testing-library/react, user-event, jest-dom; jsdom | MIT | F07-02 |
| react-router | MIT | F07-03 |
| @tanstack/react-query, openapi-fetch, openapi-typescript | MIT | F07-03 |
| recharts | MIT | F07-07 |
| @playwright/test | Apache-2.0 | F07-02 ou F07-08 |
| Imagem nginx, fixada por digest | BSD-2-Clause | F07-08 |

## Riscos

- **Pose de vídeo longo sem WebGPU:** no fallback para CPU, o tempo cresce muito. A tela mostra o modo, o motivo e o andamento, e permite cancelar.
- **Cookie `Secure` em `localhost` (S5):** inferido que funciona; é o primeiro teste da F07-03.
- **Fontes japonesas:** o pacote é grande, mas o navegador baixa só os trechos usados.
- **Correção de Aka e Shiro:** depende de como o motor identifica os lados; a investigação vem antes da proposta.
- **Aceite sem vídeo real de Kendo:** depende da #24. O aceite registra o que foi visto só com vídeos sintéticos.
- **EN e JA sem tradução:** a interface nesses idiomas mostra PT-BR até a tradução, registrada como pendência.
