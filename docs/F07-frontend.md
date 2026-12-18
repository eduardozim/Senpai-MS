# Fase 07: frontend e experiência

- **Issue:** #133, com as etapas em issues próprias (F07-01: #134; F07-02: #136; F07-03: #138)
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
| F07-01 | Este plano: decisões Y1 a Y12, navegação, mapa de telas e testes | incorporada (#134, PR #135) |
| F07-02 | `packages/ui` (design system, tema e i18n com os dicionários de EN e JA), `apps/site` (homepage e `/ambientes`) e CI do frontend | incorporada (#136, PR #137) |
| F07-03 | Base do sistema (configuração por ambiente, faixa, menu, cliente tipado da API) e tela de acesso, em duas partes (AA1) | F07-03a incorporada (#138, PR #139); F07-03b em revisão |
| F07-04 | Conta, dojo e ensino | proposta |
| F07-05 | Fluxo de análise com pose no navegador | proposta |
| F07-06 | Player, resultado, revisão, grid, keypoints por URL e correção de Aka e Shiro; decisão do placar (V10) | proposta |
| F07-07 | Histórico, dashboard, administração e exportação | proposta |
| F07-08 | E2E completos, `senpai_site` e `senpai_web` no Compose, manual de uso inicial, guia administrativo e relatório de aceite | proposta |

## F07-02: design system e site institucional (#136)

Recomendações Z1 a Z8 aprovadas pelo responsável em 2026-12-16.

| # | Decisão |
| --- | --- |
| Z1 | **npm workspaces na raiz:** `packages/ui` e `apps/site` (e `apps/frontend` a partir da F07-03), com um `package-lock.json` só. O `packages/browser-engine` continua com o lockfile próprio |
| Z2 | **`packages/ui`:** tema claro, escuro ou do sistema, com a escolha só no `localStorage`; paleta sumi, washi, aka e ai como variáveis do Tailwind 4, com contraste AA conferido por teste; Inter e Noto Sans JP (400 e 700) pelos pacotes `@fontsource`, sem CDN; componentes no estilo do shadcn/ui escritos à mão, sem a CLI: `Botao`, `SeletorTema`, `SeletorIdioma` e `Marca` |
| Z3 | **i18n:** i18next com PT-BR padrão e de reserva e `returnEmptyString: false`; detecção pelo `localStorage` (`senpai.idioma`) e pelo navegador, levada a `pt-BR`, `en` ou `ja`; `<html lang>` atualizado. Os três dicionários têm as mesmas chaves, com EN e JA em branco. Testes: mesmas chaves, PT-BR sem branco e nenhum texto literal no JSX nem em `aria-label`, `title`, `alt` e `placeholder` |
| Z4 | **`apps/site`:** duas páginas do Vite, sem roteador; `/ambientes/` com `noindex, nofollow` e sem link; `config.json` e `ambientes.json` lidos em tempo de execução; `robots.txt` sem ambientes e sem sitemap; CSP como `<meta>` só no build; porta 5175 |
| Z5 | **Conteúdo da homepage:** cabeçalho (marca, idioma, tema e Entrar), apresentação, o que faz, como funciona em quatro passos, privacidade e rodapé com "não substitui a decisão dos shinpans". Ilustração original de esqueleto de pose, sem fotos. Sem promessa de desempenho nem de conformidade |
| Z6 | **Entrar:** leva a `<sistema>/entrar`; sem configuração válida, o botão fica desligado com aviso |
| Z7 | **Testes:** `tsc`, ESLint, Prettier e Vitest com jsdom, cobertura mínima de 80% em cada pacote; o Playwright entra na F07-03 |
| Z8 | **CI:** job novo "frontend (ui e site)" e `npm audit` da raiz no job de segurança. Nenhum dos dois vira check obrigatório na `main` sem autorização |

**Feito (observado em 2026-12-16):**

- **`packages/ui`:** 53 testes; cobertura de 100% das linhas e 96,2% dos ramos. O teste de contraste confere seis pares de cor nos dois temas.
- **`apps/site`:** 42 testes; cobertura de 100% das linhas e 96,66% dos ramos. Os testes conferem a configuração ausente ou inválida, a lista de ambientes, o `noindex` só na subpágina, a ausência de link e de sitemap e a CSP.
- **Mutação:** um texto literal e um link para `/ambientes/` postos na homepage fizeram três testes falharem; o arquivo foi restaurado.
- **Build:** `npm run build` termina com `scripts/conferir-dist.mjs`, que passou. Numa cópia do `dist` sem a CSP, com `noindex` na homepage e com um sitemap, ele reprovou os três.
- **`vite preview`:** `/`, `/ambientes/`, `config.json`, `ambientes.json` e `robots.txt` respondem 200; caminho desconhecido e `/sitemap.xml` respondem 404 (`appType: "mpa"`).
- **Dependências:** `npm audit` sem vulnerabilidades; licenças conferidas no lockfile. A `lightningcss` (MPL-2.0) e a `caniuse-lite` (CC-BY-4.0) são ferramentas de build do Tailwind e não vão para o bundle.

**Observações:**

- **Ids dos ambientes:** `dev`, `test` e `homologacao`, como no ADR 0007; o nome mostrado vem do dicionário.
- **`/ambientes` sem a barra:** dá 404 no `vite preview`. O redirecionamento para `/ambientes/` fica para a hospedagem (F12).
- **Pasta `plugins/`:** o plugin da CSP ficaria em `build/`, mas o `.gitignore` ignora `build/` em qualquer nível.
- **Matchers do jest-dom:** com `@testing-library/jest-dom/vitest`, os testes que importam `@senpai/ui` falharam de forma intermitente ("Invalid Chai property"). Com `expect.extend(matchers)` no setup, foram 30 execuções sem falha. A causa é inferida, não confirmada.

## F07-03: base do sistema e tela de acesso (#138)

Recomendações AA1 a AA12 aprovadas pelo responsável em 2026-12-17, com o pacote `qrcode`. O responsável quer deixar aberta a opção de fazer o MFA pelo futuro aplicativo SenpAI Mobile.

| # | Decisão |
| --- | --- |
| AA1 | **Duas partes:**<br>• F07-03a: base, `/entrar` com MFA e Playwright;<br>• F07-03b: cadastro, recuperação e as telas dos links `/confirmar-email`, `/recuperar-senha` e `/cancelar-exclusao`.<br>`/convite` e `/responsavel/confirmar` ficam para a F07-04 |
| AA2 | **`apps/frontend` nos workspaces:** porta 5173; o Vite encaminha `/api`, WebSocket incluído, para a API na 8080 |
| AA3 | **Cliente tipado:** tipos gerados do `openapi.json` (`openapi-typescript`), chamadas com `openapi-fetch` e dados do servidor no React Query. O CI falha se os tipos divergirem |
| AA4 | **`config.json`:** com `ambiente` (`dev`, `test`, `homologacao` ou `prod`) e `site`; sem ele, ou com ele inválido, o sistema não abre |
| AA5 | **Faixa e indexação:** faixa fora de produção; `noindex, nofollow` fixo no HTML em todos os ambientes |
| AA6 | **Estrutura:** rotas, cabeçalho com idioma, tema e Sair, e menu retrátil só com telas que existem. Início com dados de `GET /me`. Sem sessão, vai para `/entrar?volta=…`, aceitando só destino interno |
| AA7 | **`/entrar`:** login; no primeiro acesso, QR code (gerado no navegador) e segredo, ativação e códigos de recuperação mostrados uma vez; depois, verificação; link de volta ao site |
| AA8 | **Erros:** texto por `erros.<codigo>`, com mensagem genérica para código desconhecido; teste de que todo código do contrato tem texto; 401 de sessão leva a `/entrar` |
| AA9 | **Links de e-mail (F07-03b):** token tirado da barra de endereços na hora; `Referrer-Policy: no-referrer` (a meta já entrou na F07-03a) |
| AA10 | **Testes de componentes:** Vitest e Testing Library, mínimo de 80%; `fetch` injetado no cliente, sem MSW |
| AA11 | **E2E local:** Playwright contra o Compose; contas `demo-f07-*`; navegadores no D:. CI só na F07-08 |
| AA12 | **Configuração local e documentação**, com as correções do markdownlint no README |

**Decisão do responsável no caminho (2026-12-17):** o `openapi-typescript` 7.13.0, a versão mais recente, só aceita o TypeScript 5. O TypeScript 5.9.3 fica só no gerador. Como o TypeScript é dependência *peer*, o `overrides` do npm não resolve; o gerador ficou em `tools/openapi-ts/`, com lockfile próprio, fora dos workspaces.

**Feito na F07-03a (observado em 2026-12-18):**

- **`apps/frontend`:** 66 testes; cobertura de 98,96% das linhas e 96,52% dos ramos. Os testes passam por:
  - configuração válida, ausente e inválida;
  - cliente e erros, inclusive sem conexão;
  - destino do `?volta=`;
  - faixa, rota protegida e sessão que vence no meio do uso;
  - Início, menu e Sair;
  - o fluxo de `/entrar`: senha errada, primeiro acesso com QR code, código errado, códigos de recuperação e verificação;
  - dicionários e códigos do contrato;
  - CSP e `noindex`.
- **E2E (Chromium, contra o Compose local):** 5 testes passaram:
  - a homepage leva a `/entrar`;
  - rota protegida sem sessão;
  - senha errada;
  - primeiro acesso com MFA, com o TOTP calculado no teste e conferido pelos vetores da RFC 6238;
  - acesso seguinte com verificação.

  O cookie `senpai_sessao` ficou guardado com `Secure`, `HttpOnly`, `SameSite=Strict` e `Path=/api` em `http://localhost` (S5). Os logs da API não têm o e-mail da conta de teste.
- **Mutação:** sem a proteção que evita redirecionar quando já se está em `/entrar`, o teste correspondente falhou; o arquivo foi restaurado.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram. O `npm audit` não achou vulnerabilidades, nem na raiz nem em `tools/openapi-ts`.

**Observações:**

- **Tamanho:** o JavaScript do sistema tem 516 KB (164 KB com gzip), e o Vite avisa do tamanho. Dividir o código por rota fica para quando houver mais telas.
- **Declaração do `qrcode`:** a declaração de tipos é local (`src/tipos/qrcode.d.ts`); o `@types/qrcode` não entrou.
- **Navegadores do Playwright:** cerca de 1 GB no D: (Chromium, *headless shell* e ffmpeg), mais do que o estimado na proposta.
- **Origens da API:** vão no comando que sobe o Compose, sem mudar o `.env`.

**Feito na F07-03b (observado em 2026-12-18):**

- **Telas novas:**
  - `/cadastro`: nome, e-mail, senha, data de nascimento e, opcional, o e-mail do responsável. O campo do responsável fica sempre visível, porque a idade mínima é configurada no servidor (`idade_minima`); um menor sem ele recebe 403 `menor-requer-responsavel`, mostrado na tela;
  - `/recuperar`: pede o link e mostra a mesma mensagem com ou sem conta;
  - `/confirmar-email`, `/recuperar-senha` e `/cancelar-exclusao`: as telas dos links dos e-mails (AA9). O token sai da barra de endereços na hora, e nada é enviado antes do clique. Sem token, a tela avisa que o link é inválido e não mostra a ação. A nova senha é digitada duas vezes e conferida no navegador.
- **Tela de acesso:** ganhou os links "Criar conta" e "Esqueci a senha". As telas públicas usam o mesmo cabeçalho e rodapé (`TelaPublica`).
- **Termos:** o cadastro não chama `GET /termos`. Os consentimentos são por dojo e entram com o convite, na F07-04.
- **`apps/frontend`:** 82 testes; cobertura de 99,23% das linhas e 96,47% dos ramos. Os testes novos passam por cadastro de adulto e de menor, três recusas do servidor, recuperação, os três links com e sem token, link usado, exclusão já em execução, senhas diferentes e senha fraca.
- **E2E (Chromium, contra o Compose local):** 7 testes passaram, os 5 da F07-03a e 2 novos:
  - cadastro pela tela, confirmação pelo link do `.eml` (o token sai da barra) e link usado recusado;
  - recuperação pela tela, nova senha pelo link do `.eml`, senha antiga recusada e a nova aceita.

  Na primeira execução, o teste da homepage passou do limite de 30 s esperando o link "Entrar" do site; na seguinte, sem mudança nesse teste, passou. Os logs da API não têm o e-mail das contas de teste nem tokens.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram. O JavaScript tem 526 KB (166 KB com gzip).

**Pendências da F07-03b:**

- **Cancelar a exclusão no E2E:** a tela tem teste de componente, mas não E2E. Pedir a exclusão exige sessão com MFA e bloqueia a conta por 7 dias; fica para a F07-07, com a tela de exclusão.
- **Teste da homepage no E2E:** se o tempo limite voltar a estourar na primeira execução, aquecer o site antes dos testes.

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
| qrcode | MIT | F07-03 (AA7) |
| recharts | MIT | F07-07 |
| @playwright/test | Apache-2.0 | F07-03 (Z7) |
| Imagem nginx, fixada por digest | BSD-2-Clause | F07-08 |

**Fixadas na F07-02** (no `package-lock.json` da raiz, com as licenças conferidas):

- **Execução:** react e react-dom 19.3.1, radix-ui 1.9.0, clsx 2.1.1, tailwind-merge 3.7.3, class-variance-authority 0.7.1, lucide-react 1.93.0, i18next 27.2.13, react-i18next 18.0.3, i18next-browser-languagedetector 8.3.1, @fontsource/noto-sans-jp e @fontsource-variable/inter 5.3.2, tailwindcss e @tailwindcss/vite 4.3.5.
- **Desenvolvimento:** vite 8.4.2, @vitejs/plugin-react 6.3.1, vitest e @vitest/coverage-v8 5.1.2, jsdom 31.3.0, @testing-library/react 16.3.3, user-event 14.6.15, jest-dom 8.0.0 e dom 10.4.2, typescript 6.0.3 (Apache-2.0), eslint 10.16.0, @eslint/js 10.0.1, typescript-eslint 8.75.0, eslint-plugin-react-hooks 7.1.1, prettier 3.10.2, @types/react 19.3.4 e @types/react-dom 19.3.0, todas MIT salvo indicação.

## Riscos

- **Pose de vídeo longo sem WebGPU:** no fallback para CPU, o tempo cresce muito. A tela mostra o modo, o motivo e o andamento, e permite cancelar.
- **Cookie `Secure` em `localhost` (S5):** conferido no Chromium pelo E2E da F07-03a, em 2026-12-18. Firefox e Safari não foram testados.
- **Fontes japonesas:** o pacote é grande. Medido no build da F07-02: 248 arquivos woff2 (6,1 MB) e 248 woff (7,4 MB) no `dist`, e 255 regras `@font-face` num CSS de 70,6 KB com gzip, carregado em toda página. O navegador baixa só os trechos com caracteres usados (inferido, não medido num navegador). Carregar a Noto Sans JP só com o idioma japonês pede proposta própria.
- **Correção de Aka e Shiro:** depende de como o motor identifica os lados; a investigação vem antes da proposta.
- **Aceite sem vídeo real de Kendo:** depende da #24. O aceite registra o que foi visto só com vídeos sintéticos.
- **EN e JA sem tradução:** a interface nesses idiomas mostra PT-BR até a tradução, registrada como pendência.
