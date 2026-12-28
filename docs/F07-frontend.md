# Fase 07: frontend e experiência

- **Issue:** #133, com as etapas em issues próprias (F07-01: #134; F07-02: #136; F07-03: #138; F07-04: #141; F07-05: #147; F07-06: #150; F07-07: #154; F07-08: #162)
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
| F07-03 | Base do sistema (configuração por ambiente, faixa, menu, cliente tipado da API) e tela de acesso, em duas partes (AA1) | incorporada (#138, PRs #139 e #140) |
| F07-04 | Conta, dojo e ensino, em três partes (BB1) | incorporada (#141, PRs #142, #143 e #146) |
| F07-05 | Fluxo de análise com pose no navegador, em duas partes (DD1) | Incorporada (#147, PRs #148 e #149) |
| F07-06 | Player, resultado, revisão, grid, keypoints por URL e correção de Aka e Shiro; decisão do placar (V10), em três partes (EE1) | incorporada (#150, PRs #151, #152 e #153) |
| F07-07 | Histórico, painel, exportação e administração, em quatro partes (FF1) | incorporada (#154, PRs #155, #156, #157 e #161) |
| F07-08 | E2E completos, `senpai_site` e `senpai_web` no Compose, manual de uso inicial, guia administrativo e relatório de aceite, em três partes (HH1) | F07-08a e F07-08b incorporadas (PRs #163 e #167); F07-08c em revisão (#162) |

## F07-02: design system e site institucional (#136)

Recomendações Z1 a Z8 aprovadas pelo responsável em 2026-12-16.

| # | Decisão |
| --- | --- |
| Z1 | **npm workspaces na raiz:** `packages/ui` e `apps/site` (e `apps/frontend` a partir da F07-03), com um `package-lock.json` só. O `packages/browser-engine` continua com o lockfile próprio |
| Z2 | **`packages/ui`:** tema claro, escuro ou do sistema, com a escolha só no `localStorage`; paleta sumi, washi, aka e ai como variáveis do Tailwind 4, com contraste AA conferido por teste; Inter e Noto Sans JP (400 e 700) pelos pacotes `@fontsource`, sem CDN; componentes no estilo do shadcn/ui escritos à mão, sem a CLI: `Botao`, `SeletorTema`, `SeletorIdioma` e `Marca`. **Paleta e fontes substituídas pela [ADR 0015](adr/0015-identidade-visual-v2.md) (#175).** |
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

- **Cancelar a exclusão no E2E:** resolvida na F07-04a, com a tela de exclusão da conta (BB7).
- **Teste da homepage no E2E:** em observação na #144 (veja "Teste da homepage no E2E (#144)", abaixo da seção da F07-04).

## F07-04: conta, dojo e ensino (#141)

**Decisões aprovadas pelo responsável em 2026-12-18:**

| # | Decisão |
| --- | --- |
| BB1 | **Três partes**, cada uma com PR e merge próprios:<br>• F07-04a (conta): perfil, sessões, consentimentos, compartilhamentos, exportação, exclusão, área do responsável e `/responsavel/confirmar`;<br>• F07-04b (dojo): escolha do dojo, dados, membros, convites, vínculos, auditoria e `/convite`;<br>• F07-04c (ensino): atividades, metas e pareceres |
| BB2 | **Dojo no endereço** (`/dojo/:dojoId/...`), com seletor no cabeçalho; o navegador guarda só o id do último dojo |
| BB3 | **Menu por papel**, com a autorização no backend; a área "Menores" só aparece para quem é responsável por alguém |
| BB4 | **Perfil:** nome e graduação editáveis, a graduação em texto livre; e-mail, nascimento e MFA só para leitura; sessões ativas. A graduação foi substituída pela [ADR 0014](adr/0014-graduacao-lista-fechada.md) (#173): lista fechada, atribuída pelo gestor ou pelo administrador, e só leitura no perfil |
| BB5 | **Consentimentos** por dojo, com a versão vigente do termo e o aviso de rascunho; a revogação pede confirmação |
| BB6 | **Compartilhamentos:** concedidos pelo e-mail do professor ou gestor, com os vídeos desligados por padrão; recebidos para professor e gestor |
| BB7 | **Exportação e exclusão:** download por URL de 5 minutos, gerada no clique; exclusão com senha, código MFA e frase digitada |
| BB8 | **Responsável:** menores, consentimentos por dojo, exportação e exclusão |
| BB9 | **Links que exigem sessão** (`/convite`, `/responsavel/confirmar`): token só no `sessionStorage` da aba, por até 30 minutos, fora do endereço; apagado depois do uso ou do erro |
| BB10 | **Dojo:** renomear, membros, convites, sair do dojo e auditoria; criar dojo fica para a F07-07 |
| BB11 | **Ensino:** atividades, metas e pareceres, com prévia e confirmação antes de enviar um parecer; revisões de golpes na F07-06 |
| BB12 | **Componentes e testes:** confirmação com o `<dialog>` nativo, sem dependência nova; datas com `Intl`; Vitest com mínimo de 80%; E2E com contas `demo-f07-*` (administrador demo na F07-04b) |

**Lacunas da API fora do escopo** (cada uma com proposta própria, U10; encerrar outra sessão entrou na #287): trocar a senha estando logado, gerar novos códigos de recuperação ou redefinir o MFA.

**Feito na F07-04a (observado em 2026-12-18):**

- **Telas:**
  - `/conta`: perfil e sessões ativas. Para uma sessão que a pessoa não reconhece, a tela indica a redefinição de senha, que encerra todas as sessões;
  - `/conta/consentimentos`: por dojo em que a pessoa é kendoca (o backend só aceita esse papel);
  - `/conta/compartilhamentos`: concedidos e recebidos;
  - `/conta/dados`: exportação e exclusão. Agendada a exclusão, a tela vai para `/exclusao-agendada`, fora da sessão;
  - `/conta/menores` e `/conta/menores/:id`: só para o responsável;
  - `/responsavel/confirmar`: guarda o token na aba e leva a `/conta/responsavel`; sem sessão, passa por `/entrar?volta=%2Fconta%2Fresponsavel`, sem o token no endereço.
- **Menu:** item "Conta". As abas da conta mostram "Menores" só se `GET /responsaveis/menores` trouxer alguém.
- **`apps/frontend`:** 106 testes; cobertura de 97,97% das linhas e 94,63% dos ramos. Os testes novos passam por cada tela, recusas do servidor, o diálogo de confirmação (inclusive `showModal`, `close` e Esc, que o jsdom não implementa) e o token guardado (validade de 30 minutos, conteúdo corrompido, sem token).
- **E2E (Chromium, contra o Compose local):** 4 testes novos passaram:
  - o responsável abre o link sem sessão, faz o primeiro acesso com MFA e confirma; o token não aparece no endereço;
  - perfil: a graduação fica salva depois de recarregar; a sessão atual aparece marcada;
  - exportação pedida, preparada pelo trabalhador e baixada;
  - exclusão agendada, cancelada pelo link do `.eml`, e novo acesso com MFA.

  Os 2 testes das telas públicas também passaram.
- **Teste da homepage:** na mesma execução, o teste da homepage estourou o tempo limite de novo, e falhou também na repetição. O log do Vite do site mostrou `Invalid hook call` e `Cannot read properties of null (reading 'useCallback')`, o que indica duas cópias do React na página. Na partida, o Vite do site registra "Re-optimizing dependencies because vite config has changed". Com o servidor do site já aquecido, os 5 testes de `acesso.spec.ts` passaram. A causa provável é a otimização de dependências do site na partida a frio, sem relação com as telas da F07-04a; a correção pede proposta própria.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram. O JavaScript tem 558 KB (172 KB com gzip).
- **Sem dependência nova.**

**Feito na F07-04b (observado em 2026-12-18):**

- **Telas:**
  - `/dojo`: vai para o último dojo escolhido (só o id fica no navegador) ou para o primeiro; sem vínculo, avisa;
  - `/dojo/:dojoId`: visão geral, com os próprios vínculos, "Sair do dojo" e, para gestor e administrador, o nome do dojo;
  - `/dojo/:dojoId/membros`: o professor vê nome e graduação; gestor e administrador trocam o papel e encerram o vínculo, com confirmação;
  - `/dojo/:dojoId/convites`: o professor só convida kendocas e não vê a lista; gestor e administrador convidam qualquer papel, listam e revogam o pendente;
  - `/dojo/:dojoId/auditoria`: só metadados, com filtro por período e ação e páginas de 50 pelo cursor da API;
  - `/convite`: guarda o token na aba e leva a `/convite/aceitar`; aceito como kendoca, vai para os consentimentos (BB5), nos outros papéis, para o dojo.
- **Navegação:** item "Dojo" no menu e seletor do dojo no cabeçalho, só para quem tem vínculo (BB3). Um dojo sem vínculo mostra "sem acesso" sem chamar a API; o administrador entra pelo endereço.
- **`apps/frontend`:** 126 testes; cobertura de 97,79% das linhas e 95,34% dos ramos. A API falsa dos testes passou a registrar a query string, para conferir os filtros e o cursor da auditoria.
- **E2E (Chromium, contra o Compose local):** 4 testes novos passaram (`dojo.spec.ts`):
  - um administrador demo cria o dojo pela API (a tela de criar dojo é da F07-07) e aceita o convite de gestor pelo link do `.eml`;
  - o gestor renomeia o dojo e convida um kendoca;
  - o kendoca abre o link sem sessão, faz o primeiro acesso, aceita e concede o consentimento de serviço; o token não aparece no endereço;
  - o gestor troca o papel do kendoca, encerra o vínculo e vê os registros na auditoria.

  Sem `SENPAI_E2E_PYTHON` e `SENPAI_DATABASE_URL`, os 4 testes são pulados com o motivo (conferido). Os logs da API não têm os e-mails das contas de teste nem tokens.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram. O JavaScript tem 580 KB (177 KB com gzip).
- **Sem dependência nova.**

**Feito na F07-04c (observado em 2026-12-18):**

- **Abas de ensino** em `/dojo/:dojoId`, para quem tem vínculo com o dojo. O administrador sem vínculo não as vê, porque a API não abre o ensino a ele.
- **`/dojo/:dojoId/atividades`:**
  - todos os membros veem as atividades, as canceladas inclusive, em páginas de 50 pelo cursor da API;
  - gestor e professor criam, com título, descrição e data opcionais;
  - cancela quem criou ou um gestor, com confirmação.
- **`/dojo/:dojoId/metas`:**
  - o kendoca vê as próprias metas;
  - professor e gestor escolhem um aluno entre os compartilhamentos recebidos e veem as metas dele (BB11);
  - só o professor cria a meta e conclui ou cancela as que criou, com confirmação.
- **`/dojo/:dojoId/pareceres`:**
  - o kendoca lê os próprios, e professor e gestor leem os do aluno escolhido, em páginas de 50;
  - só o professor escreve, com o tipo (avaliação ou feedback) e o texto;
  - antes de enviar, o diálogo mostra a prévia e avisa que o parecer não se altera nem se apaga.

  A ligação do parecer a uma sessão ou análise fica para as telas de resultado (F07-06), com as revisões.
- **`apps/frontend`:** 139 testes; cobertura de 98,12% das linhas e 95,6% dos ramos; `src/paginas/ensino` com 100% das linhas.
- **E2E (Chromium, contra o Compose local):** 4 testes novos passaram (`ensino.spec.ts`):
  - o administrador demo cria o dojo como gestor, convida a si mesmo como professor, convida um kendoca e cria uma atividade;
  - o kendoca entra pelo link, concede o consentimento de serviço, compartilha com o professor e vê a atividade, sem o formulário de criar;
  - o professor escolhe o aluno, cria e conclui uma meta e envia um parecer depois de ver a prévia no diálogo;
  - o kendoca vê a meta concluída e o parecer, sem ações.

  O `dojo.spec.ts` passou a usar os auxiliares comuns de `e2e/demo.ts` e passou de novo (4 testes). Os logs da API não têm os e-mails das contas de teste nem tokens.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram. O JavaScript tem 595 KB (178 KB com gzip).
- **Sem dependência nova.**

## F07-05: análise com pose no navegador (#147)

**Ponto de partida (observado em 2026-12-19):**

- **Motor:** o `packages/browser-engine` (F04) só era usado pela página da POC, na máquina local.
- **API:** a sequência sessão → keypoints → análise na fila → WebSocket já existe. Só o kendoca cria sessões e análises. A API exige o consentimento de serviço vigente e os pesos na lista `SENPAI_POSE_PESOS_SHA256`. O treino sem modalidade é aceito: o diagnóstico sai sem exercícios recomendados, com o motivo.
- **Licença:** o YOLO26 é AGPL-3.0, e a #5 segue aberta. Pela decisão D3 da F04, o modelo não é publicado.

**Decisões aprovadas pelo responsável em 2026-12-19:**

| # | Decisão |
| --- | --- |
| DD1 | **Duas partes:** F07-05a, o motor dentro do sistema; F07-05b, nova luta e novo treino até a análise concluída |
| DD2 | **Modelo:** bloco opcional `modelo` no `config.json`, que só o servidor de desenvolvimento preenche, servindo o `.onnx` local. O build nunca leva o modelo. Sem o bloco, "análise indisponível neste ambiente". O SHA-256 é conferido antes de abrir, e o arquivo não fica em cache. Nenhum ambiente publicado recebe o modelo até a decisão da #5 |
| DD3 | **Workspaces:** o `browser-engine` entra nos npm workspaces, com o lockfile da raiz; o job de CI do motor continua com o mesmo nome. Sem dependência nova |
| DD4 | **Isolamento entre origens** (COOP e COEP) no servidor do sistema, para várias threads no WebAssembly; os cabeçalhos de produção ficam para a F12 |
| DD5 | **Modo na tela:** WebGPU ou CPU, a GPU e o motivo do fallback; troca para a CPU avisada; um worker por uso, encerrado no fim |
| DD6 | **Rotas** `/dojo/:dojoId/lutas/nova` e `/dojo/:dojoId/treinos/novo`, só para quem é kendoca no dojo |
| DD7 | **Consentimento de serviço** conferido antes de processar |
| DD8 | **Vídeo local** quadro a quadro, com o vídeo pausado durante a inferência, o tempo de cada quadro vindo do vídeo, progresso, cobertura e Cancelar |
| DD9 | **Envio do vídeo** opcional e desligado, com a declaração sobre terceiros e o SHA-256 calculado no navegador |
| DD10 | **Análise:** keypoints em NDJSON com gzip, `Idempotency-Key`, progresso pelo WebSocket com consulta de reserva, perfil padrão na luta e erros pelo `codigo` |
| DD11 | **Resumo final** com o que a análise trouxe, sem nota inventada; o resultado completo fica para a F07-06 |
| DD12 | **Testes:** Vitest com mínimo de 80%; E2E local com o modelo real e vídeo sintético gerado no navegador, pulado sem o modelo |

**Respostas do responsável:** a análise funciona só no ambiente local de desenvolvimento até a #5; o treino sai sem modalidade, e a lista de modalidades pede proposta própria do backend (U10).

**Feito na F07-05a (observado em 2026-12-19; incorporada pelo PR #148, merge `3f6a329`):**

- **Workspaces (DD3):**
  - `packages/browser-engine` entrou nos workspaces da raiz, e o lockfile próprio saiu;
  - as versões do motor já eram as da raiz, e o `onnxruntime-web` 1.31.1 e as dependências dele continuam nas mesmas versões. O `@types/node` aparece no lockfile da raiz porque já vinha, como dependência do `onnxruntime-web`, no lockfile do motor;
  - o build da POC procura o `onnxruntime-web` para cima, porque ele agora fica no `node_modules` da raiz, e o servidor da POC libera a pasta dele;
  - CI: o job do motor instala pela raiz, e o `npm audit` próprio do motor saiu, porque o da raiz o cobre. O `npm run check` da raiz passou a verificar também o motor.
- **Modelo (DD2):** `plugins/modelo-local.ts`, só no servidor de desenvolvimento, serve `/modelo/yolo26n-pose.onnx` e acrescenta o bloco `modelo` ao `/config.json`, se o `.onnx` existir. O `scripts/conferir-dist.mjs` passou a recusar um build com modelo ou com o bloco `modelo`.
- **Isolamento (DD4):** COOP `same-origin` e COEP `require-corp` no servidor de desenvolvimento do sistema.
- **Tela `/motor` (DD5):** item "Motor de análise" no menu. A tela baixa o modelo, com o progresso, confere o SHA-256 e abre o motor no worker. Ela mostra o modo, a GPU e o motivo da CPU, as trocas e os avisos do motor, e encerra o worker ao sair. Sem o modelo, avisa que a análise não está disponível.
- **CSP:** não mudou. A do build ainda não libera o WebAssembly (`'wasm-unsafe-eval'`), o que só pesa quando o modelo puder ser publicado; a mudança tem proposta própria, junto da #5.
- **Testes:**
  - `apps/frontend`: 164 testes; cobertura de 97,26% das linhas e 94,09% dos ramos;
  - `packages/browser-engine`, pela raiz: 185 testes passaram, e o teste com o modelo real foi pulado no Vitest, como antes;
  - o worker real (`src/motor/worker.ts`) fica fora da cobertura, porque o jsdom não roda workers.
- **E2E (Chromium headless, contra o Compose local):**
  - `e2e/motor.spec.ts` passou três vezes, a última com a tela carregada sob demanda. O modelo real abriu com o SHA-256 conferido e a página isolada. O modo foi CPU, com o motivo na tela, porque o Chromium headless não tem WebGPU. O caminho WebGPU não tem E2E;
  - `e2e/acesso.spec.ts` passou (5 testes) com os cabeçalhos de isolamento.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram:
  - o JavaScript principal tem 600 KB (180 KB com gzip). A tela `/motor` vem num pedaço à parte, carregado só quando aberta, porque o índice do motor puxa o ONNX Runtime: 414 KB (112 KB com gzip), mais o worker, com 422 KB (114 KB com gzip);
  - o build leva o `.wasm` do ONNX Runtime (29,5 MB, licença MIT), baixado só quando o motor abre. Não leva o modelo.
- **Sem dependência nova.**

**Feito na F07-05b (observado em 2026-12-19; incorporada pelo PR #149, merge `9e556ca`):**

- **Rotas (DD6):** abas "Nova luta" e "Novo treino" no dojo, só para quem é kendoca nele; quem acessa o endereço sem o papel vê um aviso. Sem o modelo, as duas telas dizem que a análise não está disponível neste ambiente.
- **Consentimento (DD7):** a tela lê os consentimentos da pessoa no dojo e, sem o de serviço vigente, não abre o fluxo e leva aos consentimentos.
- **Processamento (DD8):**
  - `src/analise/fonte-video.ts`: a cada quadro apresentado (`requestVideoFrameCallback`), o vídeo pausa, o quadro vai para um canvas e o tempo vem do próprio vídeo (`mediaTime`);
  - `src/analise/processar.ts`: cada quadro vai ao motor, em ordem. Um quadro que o navegador entrega de novo, com o mesmo tempo, não é analisado duas vezes (o `pose.v1` não aceita tempo que volta) e é contado na tela;
  - o fps é o medido no vídeo, pela mediana dos intervalos entre quadros (ADR 0001), e a tela mostra quantos intervalos passam de 1,5 vez essa mediana;
  - a tela mostra o andamento (tempo processado, quadros, quadros com alguém) e tem Cancelar. Sem ninguém em nenhum quadro, avisa que a análise pode sair com dados insuficientes.
- **Envio do vídeo (DD9):** desligado por padrão; só MP4 ou WebM com o fps medido. Ligado, a tela mostra a declaração sobre terceiros vigente e só envia depois do aceite. O SHA-256 é calculado no navegador, e o fps enviado é o medido.
- **Análise (DD10):**
  - sessão nova, keypoints em NDJSON com gzip (`CompressionStream`) e o pedido da análise com uma `Idempotency-Key` nova por envio;
  - perfil padrão da API, sem modalidade (resposta do responsável);
  - o progresso vem pelo WebSocket `/api/v1/ws`; se ele cair, a tela consulta a tarefa a cada 2 s;
  - erros da API e da tarefa são traduzidos pelo `codigo`, e a falha da tarefa mostra o código como detalhe técnico. Uma falha no envio permite tentar de novo sem processar outra vez.
- **Resumo (DD11):** na luta, golpes por veredito, com o aviso de que não é placar (V10 sem decisão); no treino, quantos praticantes foram encontrados; as ressalvas traduzidas, e uma desconhecida aparece pelo código. O resultado completo fica para a F07-06.
- **Organização:** o quadro com o modo do motor saiu de `src/paginas/motor.tsx` para `src/motor/situacao.tsx`, usado pela tela do motor e pelas de análise. A API falsa dos testes (`tests/apoio.tsx`) passou a aceitar corpos que não são JSON.
- **Testes:**
  - `apps/frontend`: 205 testes; cobertura de 97,19% das linhas e 92,57% dos ramos;
  - `src/analise/fonte-video.ts` fica fora da cobertura, porque o jsdom não decodifica vídeo; o E2E a exercita no Chromium.
- **E2E (Chromium headless, contra o Compose local):**
  - o `e2e/motor.spec.ts` ganhou a análise, com a mesma conta, para não passar do limite de cadastros. A conta vira administradora, cria o dojo como gestora, se convida como kendoca e vê a análise barrada sem o consentimento; depois concede o consentimento;
  - na luta, um vídeo sintético de 2 s (canvas e `MediaRecorder`, gerado na página, sem arquivo versionado) é processado, cancelado, processado de novo e enviado. No treino, o mesmo vídeo vai junto, com a declaração;
  - a primeira execução achou um defeito: o título do resumo tinha `role="status"` e deixava de ser título. Corrigido, a segunda execução passou nos 4 testes;
  - desfechos registrados no banco local: as duas lutas (uma por execução) concluíram com 30 de 30 quadros e as ressalvas `fps_variavel`, `limites_nao_detectados` e `sem_imagem`; o treino falhou com `sem-praticantes`, porque o vídeo não tem ninguém, e a tela mostrou o código. O modo foi CPU; o caminho WebGPU não tem E2E;
  - os logs da API não mostraram e-mails demo nem tokens.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram. O JavaScript principal tem 607 KB (184 KB com gzip); as telas de análise vêm num pedaço à parte, de 17 KB (6 KB com gzip), mais o motor.
- **Limitações:**
  - não há E2E com uma pessoa real no vídeo, porque não há vídeo licenciado para teste no repositório;
  - o vídeo pausa a cada quadro, então o tempo de processamento cresce com o número de quadros e com o modo (a CPU é bem mais lenta);
  - um WebM gravado pelo `MediaRecorder` pode não informar a duração; aí o andamento mostra só o tempo processado.
- **Sem dependência nova.**

## F07-06: resultado da análise (#150)

**Ponto de partida (observado em 2026-12-19):**

- **Documentos:** a luta (`match-analysis.v1`) traz os golpes com a avaliação `strike-evaluation.v2` (6 pilares, nota ou não medido com motivo, veredito, falhas e contexto), os indeterminados, os limites e o rastreamento de Aka e Shiro. O treino (`training-analysis.v1`) traz os praticantes, os pilares, as repetições e o diagnóstico estruturado.
- **API:** análise, eventos, revisões, histórico, sessão e URL do vídeo já existem. Faltam a leitura dos keypoints e a correção de Aka e Shiro (Y9).
- **Aka e Shiro:** sem a imagem, o rastreador decide pela posição na quadra e pode errar. Os keypoints de cada quadro não dizem quem é quem.
- **Sem vídeo real** (#24): o vídeo sintético não gera golpes.

**Decisões aprovadas pelo responsável em 2026-12-19:**

| # | Decisão |
| --- | --- |
| EE1 | **Três partes:** F07-06a, backend (keypoints por URL e correção de Aka e Shiro); F07-06b, tela de resultado com o player; F07-06c, revisões, correção na tela e grid |
| EE2 | **Keypoints por URL:** URL temporária de leitura (GET, 5 minutos) pela rota de objetos, com o NDJSON guardado; linha nova na matriz de autorização |
| EE3 | **Correção de Aka e Shiro:** análise nova na fila, pedida só pelo titular, com os dois praticantes trocados depois do rastreamento e antes de avaliar os golpes; a original fica como está, e a nova aponta para ela |
| EE4 | **Rota** `/dojo/:dojoId/analises/:analiseId`, com "Ver o resultado" no fim da nova análise e uma lista simples de análises; dashboard e filtros na F07-07 |
| EE5 | **Player:** vídeo enviado (URL renovada ao vencer), o arquivo local reaberto (com largura, altura e duração conferidas e o aviso de que a identidade não é garantida) ou só o esqueleto |
| EE6 | **Overlays:** esqueleto COCO 17 pelo `timestamp_ms` mais próximo, em cor neutra; a cor de cada lado só nos marcadores dos golpes |
| EE7 | **Linha do tempo clicável e quadro a quadro** pelos tempos dos keypoints |
| EE8 | **Luta:** golpes com tipo, lado, veredito e os 6 pilares; não medido com o motivo, nunca com nota (ADR 0001); contexto, ressalvas e rastreamento |
| EE9 | **Treino:** pilares, cadência, repetições e o diagnóstico estruturado do documento, com os momentos clicáveis; textos do catálogo em PT-BR; #42 e #51 fora |
| EE10 | **Revisões:** o professor com o compartilhamento confirma, discorda ou marca falso positivo, com prévia e confirmação; a avaliação original fica ao lado |
| EE11 | **Grid:** até 4 vídeos da sessão, sem sincronizar (F08), e "adicionar outro ângulo à sessão" |
| EE12 | **Testes:** Vitest com mínimo de 80%; E2E com o vídeo sintético na conta do E2E do motor; revisão coberta pelo Vitest e pelos testes do backend (#24) |

**Respostas do responsável:**

- **Placar (V10):** nenhum placar. A tela mostra os golpes por lado e por veredito, com o aviso "avaliação técnica, não decisão de arbitragem".
- **Keypoints para o professor:** só com o escopo `videos` do compartilhamento, a mesma regra do vídeo.

**Feito na F07-06a (observado em 2026-12-19; incorporada pelo PR #151, merge `d3ac1a1`):**

- **Keypoints por URL (EE2):** `GET /dojos/{id}/poses/{pose_id}/url` devolve a URL de leitura (GET, 5 minutos). A rota de objetos entrega os keypoints inteiros, sem `Range`, no gzip em que foram guardados, com `Content-Encoding: gzip`; o navegador descomprime sozinho. O titular e quem tem o compartilhamento com o escopo `videos` recebem a URL; o resto é recusado, com a auditoria.
- **Correção de Aka e Shiro (EE3):** `POST /dojos/{id}/analises/{analise_id}/correcoes`, com `{"tipo": "inverter_aka_shiro"}` e `Idempotency-Key`, pede uma análise nova da mesma luta, com os mesmos keypoints e a mesma versão do perfil.
  - **Onde troca:** a pose rastreada não guarda o lado (`TrackedPose`); o lado vem só da trilha. Por isso a troca é das duas trilhas, no backend, antes de `analyze_tracks`. O `ai-engine` e as regras dos golpes não mudaram.
  - **Registro:** a análise nova aponta para a original por `substitui_id`, a coluna do reprocessamento sem sobrescrita da F05 (PR-07), que nada preenchia. A troca fica nos parâmetros da tarefa (`inverter_lados`). Corrigir de novo desfaz a troca. **Sem migração**, menos do que a EE3 previa.
  - **Saída:** a análise ganhou `substitui_id` e `lados_invertidos`, que o professor com o compartilhamento também lê.
  - **Recusas:** só o titular pede; treino ou análise sem keypoints responde 409 `correcao-indisponivel` (código novo, traduzido no sistema).
- **Matriz de autorização:** as duas operações novas entraram em `tests/matriz_autorizacao.py`, e `docs/F06-matriz-autorizacao.md` foi regenerado.
- **Contrato:** `apps/backend/openapi.json` e `apps/frontend/src/api/esquema.d.ts` regenerados.
- **Testes:** `tests/test_api_resultado.py`, com 5 testes. Na luta sintética, a correção deu os mesmos golpes, nos mesmos quadros, com os mesmos tipos e vereditos e o atacante trocado; o rastreamento de cada lado trocou junto; corrigir de novo voltou aos golpes da original.
- **Sem dependência nova.**

**Feito na F07-06b (observado em 2026-12-19 e 2026-12-20; incorporada pelo PR #152, merge `4b29197`):**

- **Rotas (EE4):** `/dojo/:dojoId/analises` (lista das próprias análises, pela API de histórico, com "Carregar mais") e `/dojo/:dojoId/analises/:analiseId` (resultado), carregadas sob demanda. A aba "Análises" aparece só para o kendoca; o professor abre o resultado pelo link compartilhado. O fim da nova análise ganhou o botão "Ver o resultado", e o resumo perdeu o aviso de que o resultado viria depois.
- **Player (EE5 a EE7):** três fontes de imagem: o vídeo enviado, pela URL temporária, renovada até 2 vezes seguidas quando o vídeo falha (a URL vale 5 minutos), voltando ao mesmo instante; o arquivo do computador, com largura, altura e duração conferidas com a análise (tolerância de 1 s na duração) e o aviso de que a identidade do arquivo não é conferida; ou só o esqueleto, sobre fundo neutro. O esqueleto COCO 17 sai do quadro de `timestamp_ms` mais próximo, em cor neutra com contorno escuro, e esconde o ponto com confiança abaixo de 0,20 ou no canto, o mesmo critério do adaptador do `ai-engine`, para mostrar o que a análise usou. A linha do tempo é um controle deslizante com os marcadores (vermelho Aka, branco Shiro, azul repetição; indeterminado esmaecido); "Quadro anterior" e "Quadro seguinte" andam pelos tempos dos keypoints, com as setas do teclado; espaço toca e pausa. Sem os keypoints (falha ou sem permissão), o vídeo toca sem o desenho, com o aviso.
- **Luta (EE8, V10):** tabela de golpes por lado e veredito, com o aviso "avaliação técnica, não decisão de arbitragem" e sem placar; cada golpe com tipo, lado, veredito, o instante clicável e os 6 pilares. Pilar não medido mostra o motivo traduzido (um motivo desconhecido aparece pelo código, nunca como nota); "aproximação" nos pilares aproximados; nota total com o mínimo, falhas, golpe simultâneo, contra-ataque, seme, câmera (estimativa) e o atraso do fumikomi. Também os golpes sem tipo determinado, com o motivo, o acompanhamento de Aka e Shiro por origem dos quadros e os limites da luta.
- **Treino (EE9):** por praticante, presença, cadência, repetições clicáveis, nota geral e pilares de 0 a 100 (ou o motivo, como veio do documento) e o diagnóstico estruturado: achados com o que, onde e por que, a severidade e os momentos clicáveis; pontos fortes; não medidos; exercícios (ou o motivo de não haver); metas. Os textos do catálogo continuam em PT-BR.
- **Cabeçalho:** data, perfil, ressalvas traduzidas, o aviso de Aka e Shiro trocados e o link para a análise original, quando a análise é uma correção.
- **CSP:** `media-src 'self' blob:`, para o player reabrir o arquivo local (decisão do responsável em 2026-12-19); o teste da página confere que `blob:` só aparece nessa diretiva.
- **Testes:** `tests/resultado.test.tsx` (22 testes: documento, keypoints, tela da luta e do treino, fontes do player, renovação da URL, arquivo local, lista); o E2E da luta abre o resultado e a lista, e um E2E novo envia o vídeo da luta e confere que o player o abre pela URL temporária.
- **Sem dependência nova.**

**Feito na F07-06c (observado em 2026-12-20; incorporada pelo PR #153, merge `b2c5ced`):**

- **Revisões (EE10):** cada golpe da luta tem "Revisões do professor", aberto sob demanda: a lista (nome, graduação da época, data, decisão ou o veredito de quem discordou e as notas) para o titular e para quem tem o compartilhamento. O professor do dojo vê também o formulário: confirma, discorda (escolhendo um dos outros dois vereditos) ou marca falso positivo, com notas opcionais (até 2000 caracteres), a prévia do que será registrado e a confirmação no `<dialog>`; o erro da API aparece dentro do diálogo. A avaliação original fica acima, como está. O golpe do documento se liga ao evento pelo `evaluation_id` (`GET /analises/{id}/eventos`).
- **Correção de Aka e Shiro na tela (EE3):** para o kendoca, numa luta com keypoints: "Corrigir Aka e Shiro", com confirmação; a chave de idempotência vale para a tela aberta. A tarefa é acompanhada pelo WebSocket, com consulta de reserva, até o link "Ver a análise corrigida". Numa análise que já é correção, o texto avisa que a nova volta os lados ao da original.
- **Grade (EE11):** desde a F08-04a (#215), os vídeos tocam sincronizados pelos deslocamentos, com controles comuns, e o titular ajusta o deslocamento de cada um; desde a F08-04b (#217), na luta, cada vídeo mostra a sua análise e o titular analisa cada ângulo; desde a F08-05b (#221), o titular pede a análise fundida dos ângulos na grade, que tem tela própria, e o histórico e o painel contam a luta de vários ângulos pela fundida ([F08](F08-streaming-multicamera.md)). O texto abaixo descreve a versão da F07. "Vídeos da sessão", com até 4 vídeos disponíveis (do mais antigo ao mais novo), cada um pela URL temporária, renovada uma vez quando falha, sem sincronizar (F08); o que passar de 4 é contado. "Adicionar outro ângulo à sessão", só para o kendoca: o vídeo é lido no navegador para medir largura, altura e o fps pelos tempos dos quadros (ADR 0001), sem o motor, e é enviado com a declaração sobre terceiros. Ele não é analisado.
- **Quem vê o quê:** a tela não sabe quem é o titular (a API não devolve o dono da análise). O kendoca só abre as próprias análises, então o papel de kendoca liga a correção e o outro ângulo; o papel de professor liga o formulário de revisão. Quem tem os dois papéis no mesmo dojo vê os dois, e a API recusa o que não cabe (o professor não revisa o próprio golpe; só o titular corrige). Um campo de dono na API pediria proposta própria (U10).
- **Testes:** 13 testes novos em `tests/resultado.test.tsx` (revisões do titular e do professor, prévia, erro no diálogo, correção com a tarefa, grade, outro ângulo, `medirVideo`). O E2E da primeira luta pede a correção, abre a análise corrigida e volta à original; o da luta com vídeo adiciona outro ângulo e confere os dois na grade. A revisão não entra no E2E: o vídeo sintético não gera golpes (#24).
- **Sem mudança no backend e sem dependência nova.**

## F07-07: histórico, painel, exportação e administração (#154)

**Ponto de partida (observado em 2026-12-20):**

- **Histórico:** `GET /historico` pagina por `limite`, `antes` e `kendoca_id`, sem filtro de tipo nem de período. O item de treino não traz nenhuma nota.
- **Achado da paginação:** o corte era só por `criada_em`, e a ordem, `criada_em desc, id`. Duas análises do mesmo instante podiam fazer a página seguinte pular uma delas. Inferido do código e reproduzido no teste da F07-07a.
- **Lado do kendoca:** a sessão não guarda se o kendoca é Aka ou Shiro, e o treino pode ter vários kenshis. O sistema não sabe quais golpes são da pessoa.
- **Exportação do resultado:** não há endpoint. A dos dados pessoais já existe (F07-04).
- **Administração:** `GET /admin/dojos`, `POST /dojos`, suspender e reativar conta. Não há busca de usuários; o `usuario_id` só aparece na lista de membros de um dojo.

**Decisões aprovadas pelo responsável em 2026-12-20:**

| # | Decisão |
| --- | --- |
| FF1 | **Quatro partes:** F07-07a, backend; F07-07b, histórico e exportação; F07-07c, painel; F07-07d, administração |
| FF2 | **Filtros do histórico (U10):** `esquema`, `desde` (inclusive), `ate` (exclusive) e o cursor `antes_id`, que desempata o mesmo instante. Todos opcionais; sem eles, o resultado é o de antes. Sem migração |
| FF3 | **Notas do treino no histórico (U10):** `treino`, com a nota geral e a de cada pilar de cada kenshi, de 0 a 100 ou nulas, sem texto |
| FF4 | **Exportação no navegador** (altera a Y9): JSON com o documento recebido, o id, o perfil e a data; Markdown no idioma da pessoa, com a nota de arbitragem e sem placar. Sem vídeo, keypoints, PDF, Excel e CSV (PR-06 segue pendente) |
| FF5 | **Histórico** em `/dojo/:dojoId/analises`: filtros de tipo e período na query string; escolha do aluno para professor e gestor, pelos compartilhamentos recebidos; contagem por veredito ou nota geral de cada kenshi; exportação na tela de resultado |
| FF6 | **Painel** `/dojo/:dojoId/desempenho`: até as 100 análises mais recentes do período, com aviso quando há mais; lutas com os dois lados somados e o aviso de que o sistema não sabe o lado da pessoa, mais a nota de arbitragem; treinos só com um kenshi; "dados insuficientes" com menos de 2 pontos; tabela equivalente a cada gráfico; sem médias como qualidade e sem placar |
| FF7 | **Gráficos em SVG próprio**, sem dependência nova; a `recharts` sai da lista prevista |
| FF8 | **Administração:** item no menu só para o administrador; `/admin/dojos` com páginas de 50 e "Criar dojo"; suspender (motivo da lista fechada, com confirmação) e reativar conta na página de membros, só para o administrador. Conta sem vínculo fica fora da interface (limitação registrada) |
| FF9 | **O Início não muda.** O lado do kendoca na luta fica como pendência |
| FF10 | **Testes:** pytest dos filtros, do cursor com empate, de parâmetro inválido, do isolamento e do campo `treino`; contrato regenerado; Vitest com mínimo de 80%; E2E do histórico, da exportação, do painel e da administração |
| FF11 | **Documentação** deste plano, do registro de progresso, do changelog, do SETUP, do backlog e da tabela de API da F06 |
| FF12 | **Rollback:** reverter o merge de cada parte; os parâmetros novos são opcionais e não há migração |

**Feito na F07-07a (observado em 2026-12-20; incorporada pelo PR #155, merge `4296609`):**

- **Filtros (FF2):** `GET /dojos/{id}/historico` aceita `esquema` (`match-analysis.v1` ou `training-analysis.v1`), `desde`, `ate` e `antes_id`. Com `antes` e `antes_id`, o corte é pelo par (`criada_em`, `id`), e a ordem passou a `criada_em desc, id desc`. Só com `antes`, vale o corte antigo, para não mudar quem já chama assim. Valor inválido responde 422 `entrada-invalida`.
- **Notas do treino (FF3):** o item ganhou `treino` (nulo na luta): `kenshi_id`, `overall` e `pilares`, copiados do documento, sem texto.
- **Contrato:** `apps/backend/openapi.json` e `apps/frontend/src/api/esquema.d.ts` regenerados. A matriz de autorização não muda: nenhuma operação nova.
- **Testes:** `test_historico_filtros_e_cursor` (tipo, período, cursor com duas lutas no mesmo instante, o corte antigo que pula uma delas, 422 e isolamento) e o `test_treino` confere as notas contra o documento.
- **Sem migração e sem dependência nova.**

**Feito na F07-07b (observado em 2026-12-20; incorporada pelo PR #156, merge `a8f4c73`):**

- **Histórico (FF5):** `/dojo/:dojoId/analises` ganhou os filtros de tipo (lutas e treinos, só lutas, só treinos) e de período (dias do calendário local, os dois inclusive), guardados na query string (`tipo`, `desde`, `ate` e `aluno`); valor fora do formato é ignorado, e período invertido avisa sem consultar a API. "Limpar os filtros" volta à lista inteira. As páginas seguem o cursor composto (`antes` e `antes_id`). O item de treino mostra a nota geral de cada praticante.
- **Quem vê (FF5):** a aba "Análises" aparece também para professor e gestor. Eles escolhem o aluno entre os compartilhamentos vigentes recebidos; sem o papel de kendoca, a lista espera a escolha. Quem também é kendoca começa pelas próprias ("Minhas análises"). O resultado tem "Voltar para as análises" para os três papéis.
- **Exportação (FF4):** na tela de resultado, "Exportar em JSON" (a análise como a API entregou, com o documento sem mudança) e "Exportar em Markdown" (o mesmo conteúdo da tela, nos textos do idioma escolhido: contagem por lado e veredito com a nota de arbitragem, golpes com os 6 pilares e os motivos do não medido, indeterminados; no treino, notas, pilares e o diagnóstico). Sem placar. O arquivo é gerado no navegador (`Blob`), sem chamada à API, sem o vídeo e sem os keypoints; o nome tem só o tipo, o dia e o começo do ID.
- **Testes:** `tests/resultado.test.tsx` com 10 testes novos ou refeitos (filtros e query string, período invertido, professor, gestor sem alunos, kendoca e professor, `lerFiltros` e `inicioDoDia`, JSON, Markdown da luta e do treino, botões de download, esquema desconhecido). O `e2e/motor.spec.ts` ganhou o teste do histórico com filtros e da exportação, que confere o download dos dois arquivos e o conteúdo.
- **Sem mudança no backend e sem dependência nova.**

**Feito na F07-07c (observado em 2026-12-20; incorporada pelo PR #157, merge `1e7e385`):**

- **Rota e aba (FF6):** `/dojo/:dojoId/desempenho`, carregada sob demanda, com a aba "Desempenho" para os mesmos papéis do histórico. Os filtros de período e de aluno são os do histórico (o de tipo não entra) e ficam na query string.
- **Dados:** uma consulta ao histórico com `limite=100`; com a página cheia, o aviso de que pode haver análises mais antigas e de diminuir o período. A preparação (`src/analise/painel.ts`) ordena do mais antigo para o mais novo e não calcula média.
- **Indicadores:** lutas analisadas, treinos analisados e golpes avaliados nas lutas (válidos, inválidos e inconclusivos, os dois lados somados).
- **Lutas:** colunas empilhadas por veredito, uma por luta, com os avisos "os dois lados somados: o sistema não sabe qual lado é você" e "avaliação técnica, não decisão de arbitragem", sem placar. Com menos de 2 lutas, "dados insuficientes" no lugar do gráfico.
- **Treinos:** quatro pequenos múltiplos (geral, movimentação, precisão e constância), de 0 a 100, só com os treinos de um praticante; os outros são contados no aviso. Um ponto sem medida interrompe a linha e nunca vira zero; com menos de 2 medidas, "dados insuficientes".
- **Gráficos (FF7):** SVG escrito à mão, sem dependência. Legenda; descrição de cada luta ou ponto ao passar o mouse ou com o foco do teclado; tabela equivalente com link para cada análise. As cores (`--serie-1` a `--serie-4` em `src/estilos.css`) passaram no validador de paleta contra a superfície dos dois temas (separação para daltonismo e visão normal). No tema claro, três delas ficam abaixo de 3:1 contra a superfície, por isso a legenda e a tabela.
- **Conferência visual:** capturas do painel nos temas claro e escuro, com dados sintéticos interceptados só no navegador durante uma execução do E2E. Esse trecho não foi versionado.
- **Testes:** `tests/painel.test.tsx` (5 testes: preparação dos dados, trechos e eixo, tela completa, dados insuficientes e página cheia, período vazio, falha, período invertido e professor). O `e2e/motor.spec.ts` abre o painel com os dados reais da conta demo.
- **Sem mudança no backend e sem dependência nova.**

**Decisões da F07-07d aprovadas pelo responsável em 2026-12-21:**

| # | Decisão |
| --- | --- |
| GG1 | **Situação da conta na lista de membros (U10):** campo opcional `conta_situacao`, preenchido só para o administrador da plataforma; gestor e professor continuam sem ele. Sem migração |
| GG2 | **Acesso:** item "Administração" no menu só para o administrador; `/admin/dojos` carregada sob demanda; quem não é administrador vê "sem acesso" sem chamar a API |
| GG3 | **Lista de dojos:** tabela com nome (link para o dojo), data e as quatro contagens, páginas de 50 pelo cursor `antes` e `antes_id`, sem busca |
| GG4 | **Criar dojo:** nome e e-mail do primeiro gestor, com confirmação; depois, o aviso do convite enviado e o link para o dojo |
| GG5 | **Suspender e reativar:** na página de membros, só para o administrador e nunca na própria conta; motivo da lista fechada e confirmação dizendo que as sessões terminam; reativar só na conta suspensa; a recusa da API (outro administrador) aparece no diálogo |
| GG6 | **Textos** em PT-BR, com as chaves em EN e JA em branco; conta sem vínculo com dojo fica fora da interface |
| GG7 | **Testes:** pytest do campo novo, Vitest com mínimo de 80% e E2E do dojo criando pela tela e suspendendo e reativando o kendoca |
| GG8 | **Documentação** deste plano, do registro de progresso, do changelog e da tabela de permissões da F06; "Fixes #154" |

**Feito na F07-07d (observado em 2026-12-21; incorporada pelo PR #161, merge `4366555`):**

- **Backend (GG1):** `MembroSaida` ganhou `conta_situacao`, preenchido só quando quem pede é o administrador da plataforma. Contrato (`openapi.json` e `esquema.d.ts`) regenerado. A matriz de autorização não muda: nenhuma operação nova.
- **Administração (GG2 a GG4):** item "Administração" no menu, só para o administrador; `/admin/dojos`, carregada sob demanda, com "Criar dojo" (nome e e-mail do primeiro gestor, confirmação, aviso do convite e link para o dojo) e a tabela dos dojos da plataforma, com "Mais antigos".
- **Membros (GG5):** para o administrador, a situação da conta que não está ativa ("Conta: suspensa pela administração", "exclusão agendada" etc.); "Suspender a conta" com o motivo (segurança, uso indevido ou pedido do titular) e confirmação; "Reativar a conta" só na suspensa. As ações não aparecem na própria conta e aparecem uma vez por pessoa, mesmo com vários papéis.
- **Limitação (FF8):** conta sem vínculo com nenhum dojo não aparece na interface; a suspensão dela continua pela linha de comando.
- **Testes:** pytest de `test_api_dojos.py` e `test_api_admin.py` (o campo só para o administrador, `suspensa` depois da suspensão e `ativa` depois da reativação); `tests/admin.test.tsx` com 7 testes (menu, sem acesso, lista e cursor, falha, criar dojo com recusa no diálogo, suspender e reativar, gestor sem as ações); o `e2e/dojo.spec.ts` cria o dojo pela tela e suspende e reativa o kendoca.
- **Sem dependência nova.**

## F07-08: E2E completos, site e sistema no Compose, manual, guia administrativo e aceite (#162)

**Ponto de partida (observado em 2026-12-21):**

- **Compose:** só `postgres`, `api`, `worker` e o motor da F03. O site e o sistema rodam pelo Vite (5173 e 5175).
- **Análise no build:** o build não leva o modelo de pose nem libera `'wasm-unsafe-eval'` na CSP (decisão D3 da F04; #5). A análise só funciona no servidor de desenvolvimento.
- **E2E:** 26 testes, só locais (AA11). Estados de falha cobertos: senha errada, rota sem sessão, análise sem consentimento e treino sem praticantes.
- **Manual:** capítulos 01 a 06, sem o uso do sistema e sem o guia administrativo (pendência da F06, AC-10).

**Decisões aprovadas pelo responsável em 2026-12-21:**

| # | Decisão |
| --- | --- |
| HH1 | **Três partes:** F07-08a, site e sistema no Compose; F07-08b, E2E completos e no CI; F07-08c, manual, guia administrativo e relatório de aceite |
| HH2 | **Imagens:** `senpai_site` e `senpai_web`, com build Node (`npm ci` pelo lockfile da raiz) e nginx fixado por digest; o sistema encaminha `/api` e o WebSocket à API na mesma origem. Sem dependência npm nova |
| HH3 | **Cabeçalhos:** CSP com `frame-ancestors 'none'`, `X-Content-Type-Options`, `Referrer-Policy` e `noindex` no sistema como cabeçalho; cache longo só nos arquivos com hash; `config.json` por volume (Y7) |
| HH4 | **Compose:** perfil `web` (no `full`), portas em `127.0.0.1` configuráveis (`SENPAI_SITE_PORT` 8090, `SENPAI_WEB_PORT` 8091) |
| HH5 | **Análise no Compose:** indisponível, como em qualquer ambiente publicado, até a #5 |
| HH6 | **E2E completos:** matriz fluxo × teste (AC-03) e E2E das lacunas: API indisponível, sessão expirada, 429 e conta suspensa; fumaça do nginx |
| HH7 | **E2E no CI:** job com o Compose no runner, motor pulado com o motivo, relatório como artefato por 7 dias; não obrigatório no merge até 5 execuções verdes seguidas |
| HH8 | **Manual de uso inicial** (`docs/manual/07-uso-do-sistema.md`) por papel, sem capturas de tela |
| HH9 | **Guia administrativo** (`docs/manual/08-guia-administrativo.md`), remetendo ao SETUP |
| HH10 | **Relatório de aceite** no formato da F06, com as pendências explícitas; a #133 fecha só depois do aceite |

**Feito na F07-08a (observado em 2026-12-21):**

- **Imagens (HH2):** `infrastructure/docker/web/Dockerfile`, com a etapa `build` (Node 26.15.0, o mesmo do CI, fixado por digest; `npm ci --ignore-scripts` e o build dos dois apps, com as conferências do `dist`) e os alvos `site` e `sistema` sobre o nginx 1.30.9 (Alpine), fixado por digest. A CA local do antivírus (seção 7 do SETUP) vale também para o npm, só no build. O `.dockerignore` passa a levar os workspaces npm, sem `node_modules`, `dist`, cobertura, relatórios e modelos.
- **Cabeçalhos (HH3):** `cabecalhos.conf` comum (CSP do app com `frame-ancestors 'none'`, `nosniff`, `no-referrer`, `X-Frame-Options: DENY` e `Permissions-Policy` sem câmera, microfone, localização e pagamento); no sistema, `X-Robots-Tag: noindex` e COOP e COEP; no site, `noindex` só em `/ambientes/`. Cache de um ano em `/assets/`; `no-cache` nas páginas e nos `.json`.
- **Compose (HH4):** serviços `site` e `web` no perfil `web` (e no `full`), com healthcheck, portas em `127.0.0.1` e os `.json` de `infrastructure/docker/web/config/` montados só para leitura. O sistema resolve `api` pelo DNS do Docker a cada pedido e encaminha `/api` e o WebSocket sem buffer e sem limite de corpo (os limites são da API).
- **Conferido localmente:** as duas imagens construídas; o Compose com `core` e `web` saudável; os cabeçalhos no site, em `/ambientes/` e no sistema; o `config.json` montado; `/api/v1/health` pelo nginx; o login com a origem `http://localhost:8091` aceito e com outra origem recusado (`origem-recusada`); o WebSocket chegando à API pelo nginx (403 sem sessão, como esperado); cache imutável nos arquivos com hash.
- **Limitações:** análise indisponível (HH5); a API vê o IP do nginx, então os limites por IP valem para todos os acessos pelo `senpai_web` juntos; cookie `Secure` em `http://localhost` só conferido no Chromium. O E2E pelo nginx entra na F07-08b.
- **Sem dependência npm ou Python nova.** Imagens novas: `node:26.15.0-bookworm-slim` (MIT) e `nginx:1.30-alpine` (BSD-2-Clause), só no build e na execução local.

**F07-08b: matriz fluxo × E2E (AC-03; HH6).** Os arquivos ficam em `apps/frontend/e2e/`. "Local" quer dizer que o teste precisa do modelo de pose (`.onnx`, fora do Git) e é pulado no CI, com o motivo.

| Fluxo | Teste E2E | Onde roda |
| --- | --- | --- |
| Site → sistema (Entrar) | `acesso`: a homepage leva à tela de acesso; `nginx`: link do site para o sistema | CI e local |
| Cadastro e confirmação do e-mail pelo link | `publicas`: cadastro pela tela | CI e local |
| Recuperação de senha pelo link | `publicas`: recuperação e nova senha | CI e local |
| Primeiro acesso com MFA, códigos de recuperação, cookie `Secure` e Sair | `acesso`: primeiro acesso | CI e local |
| Acesso seguinte com o código, rota protegida e menu retrátil | `acesso`: acesso seguinte; rota protegida sem sessão | CI e local |
| Responsável pelo menor | `conta`: link sem sessão, primeiro acesso e confirmação | CI e local |
| Perfil, sessões, exportação e exclusão | `conta`: perfil, exportação, exclusão agendada e cancelada | CI e local |
| Dojo: criação pela administração, convites, consentimento, papéis, vínculo e auditoria | `dojo` | CI e local |
| Suspensão e reativação da conta pela administração | `dojo`: o gestor troca o papel… | CI e local |
| Ensino: atividades, compartilhamento, metas e pareceres | `ensino` | CI e local |
| Motor com o modelo real (modo e motivo) | `motor`: o motor abre o modelo real | local |
| Nova luta e novo treino: análise no navegador, cancelamento, envio e acompanhamento | `motor`: luta, luta com o vídeo enviado, treino | local |
| Resultado, player, correção de Aka e Shiro e outro ângulo | `motor`: luta e luta com o vídeo enviado | local |
| Histórico com filtros e exportação | `motor`: histórico com filtros e exportação | local |
| Painel de desempenho | `motor`: painel com os dados reais | local |
| **Falha:** API indisponível (o navegador corta os pedidos a `/api`) | `acesso`: API indisponível, no acesso e numa tela com sessão, com Tentar de novo | CI e local |
| **Falha:** sessão que deixa de valer no meio do uso | `acesso`: sessão revogada em outro navegador volta a `/entrar` com o destino | CI e local |
| **Falha:** 429 por tentativas na conta | `acesso`: depois de 5 senhas erradas, nem a senha certa entra | CI e local |
| **Falha:** conta suspensa | `dojo`: a sessão aberta cai e o acesso é recusado com o motivo | CI e local |
| **Falha:** sem consentimento de serviço | `motor`: a análise é barrada | local |
| Site e sistema pelo nginx (build de produção) | `nginx`: cabeçalhos, cache, configuração, API na mesma origem, rota protegida e acesso recusado | CI e local (com o perfil `web`) |

- **Fora do E2E**, com testes de unidade (Vitest): tema do sistema operacional, idiomas PT, EN e JA, timeline e overlays alinhados ao instante, grade e estados das telas. A expiração por tempo (inatividade e duração máxima) é testada no backend; no E2E, a sessão revogada leva a interface pelo mesmo caminho do 401.
- **Contas:** os testes novos de falha usam as contas que a suíte já cria. A suíte continua com os mesmos 10 pedidos de cadastro ou recuperação por execução.
- **MFA (MFA-1):** o E2E segue o MFA obrigatório. Com `SENPAI_MFA_OBRIGATORIO=0` na API, o preparo para com o motivo.

**F07-08b: E2E no CI (HH7).** Job `E2E (Compose e Playwright)` no `ci.yml`: sobe banco, API, trabalhador, site e sistema no runner, com senhas e chave geradas no job e mascaradas no log; aplica as migrações e liga o `senpai_app` pela linha de comando; roda a suíte com o administrador demo concedido pela linha de comando. O motor é pulado sem o modelo. O relatório e os rastros vão como artefato por 7 dias; em falha, o job mostra os últimos logs da API, do trabalhador e do sistema. O job não é obrigatório no merge até 5 execuções verdes seguidas; depois, tornar o job obrigatório tem proposta própria.

**F07-08b incorporada** (PR #167, merge `fed0080`). Na terceira execução do PR, o job de E2E do CI passou com 25 testes aprovados e os 7 do motor pulados.

**F07-08c (HH8 a HH10):** [manual de uso](manual/07-uso-do-sistema.md) por papel, sem capturas de tela; [guia administrativo](manual/08-guia-administrativo.md), remetendo ao SETUP; e o [relatório de aceite da F07](F07-relatorio-aceite.md), no formato da F06, com as pendências explícitas. A #133 fecha só depois do aceite.

## Menu por grupos e papéis (#281)

Decisões aprovadas pelo responsável em 2026-12-27. Substituem as abas do topo de "Dojo" e de "Conta". A tabela de itens por papel está no [manual, seção 7.1](manual/07-uso-do-sistema.md).

| # | Decisão |
| --- | --- |
| ME1 | O kendoca mantém as próprias atividades, metas e pareceres, no grupo "Meu acompanhamento" |
| ME2 | O professor mantém "Membros" e "Convites", só esses, em "Administração" |
| ME3 | O kendoca chega à "Visão geral" (e a "Sair do dojo") pelo cartão do dojo em "Início" |
| ME4 | "Menores" fica em "Conta", só para o responsável |
| ME5 | O motor de análise fica só para o administrador, e o Guia deixa de levar os outros até ele |
| ME6 | A auditoria do dojo continua com o gestor nesta etapa. A restrição ao administrador fica para a etapa 3, junto com o backend (feita na 3b, abaixo) |
| ME7 | Grupos que abrem e fecham. Em tela estreita, o menu começa recolhido |
| ME8 | Os endereços das telas não mudam |

- **Código:** as regras de quem vê o quê ficam em `src/menu.ts`, sem interface; `src/componentes/menu.tsx` só desenha.
- **Permissões do servidor:** não mudam nesta etapa. A tela do motor não chama a API, então a restrição ME5 é só de interface.
- **Dojo do menu:** o do endereço, senão o último escolhido, senão o primeiro vínculo. O seletor do cabeçalho mostra o mesmo.
- **Próximas etapas, cada uma com proposta própria:** auditoria da plataforma (etapa 3) e perfis de usuários (etapa 4).

### Telas de contas (etapa 2b)

Decisões aprovadas pelo responsável em 2026-12-27. As do backend (CT1 a CT8) estão no adendo do [ADR 0010](adr/0010-backend-e-apis.md).

| # | Decisão |
| --- | --- |
| CV1 | "Contas" é o primeiro item de "Administração", acima do bloco "Dojo" |
| CV2 | Quem é administrador e gestor vê um só item "Contas", com a lista completa |
| CV3 | A busca só consulta com "Buscar" ou Enter, porque cada consulta fica na auditoria |
| CV4 | O texto da busca e os filtros não vão para o endereço da página |
| CV5 | As ações não aparecem na própria conta nem na de outro administrador. "Reiniciar a verificação" só aparece com a verificação ativa |
| CV6 | As ações da conta continuam também em "Membros", com o mesmo código |
| CV7 | Em tela estreita, cada conta vira um cartão |
| CV8 | O filtro de dojo lista os 100 mais recentes |

- **Telas:** `/admin/contas` (administrador, carregada sob demanda) e `/dojo/:dojoId/contas` (gestor e administrador, só leitura). Quem não tem acesso vê o aviso, sem chamada à API.
- **Código:** `src/componentes/acoes-da-conta.tsx` (ações, também em "Membros") e `src/componentes/tabela.tsx` (tabela que vira cartões abaixo de 1024 px).
- **Testes:** `tests/contas.test.tsx` e o E2E em `e2e/dojo.spec.ts`, com as contas que ele já cria, por causa do limite de cadastros por IP.

### Tela da auditoria (etapa 3b)

Decisões aprovadas pelo responsável em 2026-12-27. As da auditoria em si (AU1 a AU9) estão no adendo do [ADR 0010](adr/0010-backend-e-apis.md).

| # | Decisão |
| --- | --- |
| AV1 | A rota antiga, `GET /dojos/{dojo_id}/auditoria`, sai da API. A nova já filtra por dojo |
| AV2 | Endereço `/admin/auditoria`, com os 50 registros mais recentes ao abrir e "Carregar mais" |
| AV3 | Tabela com horário, ação, quem fez, dojo e alvo, com texto neutro quando não há nome |
| AV4 | Os filtros só valem em "Filtrar". O grupo escolhido reduz a lista de ações às dele |
| AV5 | "Ver na auditoria" em cada linha de "Contas". O endereço leva só o identificador da conta, e a tela permite retirar o filtro |
| AV6 | Toda ação tem nome em português, conferido por teste. Uma ação desconhecida aparece pelo identificador |
| AV7 | O endereço antigo leva o administrador à tela nova, já filtrada pelo dojo. Os demais veem "sem acesso" |

- **Lista de ações:** `src/acoes-da-auditoria.json`, por grupo. Um teste do backend a compara com as ações gravadas pelo código; um do frontend, com o dicionário. Uma ação nova precisa entrar nos dois.
- **Testes:** `tests/auditoria.test.tsx` e o E2E em `e2e/dojo.spec.ts`.

### Perfis de usuários (etapa 4a)

Decisões aprovadas pelo responsável em 2026-12-27.

| # | Decisão |
| --- | --- |
| PU1 | Só leitura, dito na tela. Nenhum botão de configurar antes de a configuração existir (a 4b-2, abaixo, trouxe os interruptores) |
| PU2 | Ações em linguagem comum, em grupos, sem as rotas da API |
| PU3 | Colunas: Kendoca, Sensei, Gestor, Responsável e Administrador |
| PU4 | Respostas sempre em texto: "Sim", "Não", "Só o próprio", "Só o que compartilharem", "Só kendocas" e "Só do menor" |
| PU5 | A tabela fica no frontend, e um teste a compara com a matriz de autorização do backend |
| PU6 | A tela explica como trocar o papel de alguém |

- **Tela:** `/admin/perfis`, só para o administrador. Até a 4b-2, sem chamada própria à API.
- **Tabela:** `src/perfis-de-usuario.json`, com as operações da API de cada ação. `test_perfis_da_tela_seguem_a_matriz` confere, para cada perfil, se o acesso é permitido ou negado.
- **Limite do teste:** o complemento da resposta, como "Só o que compartilharem", não é conferido por ele; vem das regras do backend e foi escrito à mão.

### Permissões dos perfis (etapa 4b-2)

Decisões aprovadas pelo responsável em 2026-12-27. As das permissões em si (PC1 a PC12) estão no adendo do [ADR 0010](adr/0010-backend-e-apis.md).

| # | Decisão |
| --- | --- |
| PT1 | A mesma tela e a mesma tabela, com interruptor só nas células configuráveis: 6 do Sensei e 7 do Gestor |
| PT2 | Confirmação nos dois sentidos, com o efeito em linguagem comum |
| PT3 | As dependências aparecem: a confirmação diz o que para ou volta junto, e a permissão ligada sem a que ela exige mostra "Sem efeito" |
| PT4 | Um resumo antes da tabela diz quantas estão desligadas, quais e desde quando |
| PT5 | O menu e as telas escondem o que a pessoa não pode fazer |
| PT6 | Quem abre a tela pelo endereço vê "Esta função está desligada para o seu perfil" |
| PT7 | A sessão aberta se ajusta ao recarregar. Antes disso, o servidor recusa, e o site lê de novo as permissões da pessoa |
| PT8 | Aviso, sem impedir, quando nem o Sensei nem o Gestor podem convidar ou criar atividades |
| PT9 | A auditoria mostra a permissão e o perfil, como "Permissão: convidar (Sensei)" |

- **De onde vêm:** a tela usa `GET /admin/perfis` e `PUT /admin/perfis/{id}/permissoes/{permissao}`. O menu e as outras telas usam as `permissoes` de cada vínculo em `GET /me` (`temPermissao`, em `src/dojos.ts`). Quem autoriza é o servidor.
- **Telas do dojo:** `useDojo()` traz `pode` (algum papel da pessoa tem a permissão), `gere` (com o alcance do gestor, ou administrador) e `desligada` (é professor ou gestor e está sem ela). O próprio conteúdo do kendoca nunca depende delas.
- **O que continua sem a permissão:** cancelar atividades que já existem, os convites já enviados, os compartilhamentos já feitos e sair do dojo.
- **Tabela:** em `src/perfis-de-usuario.json`, `permissao` marca a linha com interruptor, e `segue`, a linha que depende de outra. `test_interruptores_da_tela_sao_as_permissoes_do_servidor` compara os interruptores com o servidor. Desde a 4c-1, o nome do perfil na auditoria vem do servidor.
- **Testes:** `tests/perfis.test.tsx`, `tests/permissoes.test.tsx` e `tests/menu.test.tsx`. O E2E não muda permissões, porque elas valem para todos os dojos e atrapalhariam os outros testes.
- **Voltar atrás:** as permissões desligadas continuam valendo no servidor mesmo sem a tela. Antes de reverter, ligue todas.

### Perfis criados (etapa 4c-2)

Decisões aprovadas pelo responsável em 2026-12-27. As regras (PD1 a PD10) estão no adendo do [ADR 0010](adr/0010-backend-e-apis.md).

| # | Decisão |
| --- | --- |
| PN1 | Mesma tela. A tabela continua com os cinco perfis fixos; abaixo, "Perfis criados", com um cartão recolhido por perfil: nome, origem, uso e interruptores |
| PN2 | Criar: nome, origem e permissões, todas desligadas no começo |
| PN3 | A permissão que depende de outra desligada avisa que não terá efeito; nada liga sozinho |
| PN4 | Renomear e excluir com confirmação. Em uso, "Excluir" fica desabilitado, com o motivo |
| PN5 | Em Convites, o campo "Perfil" traz Kendoca e o que a pessoa pode atribuir; o sensei vê só Kendoca |
| PN6 | Em Membros, a mesma lista. O gestor de perfil reduzido não vê ações no vínculo de quem tem mais permissões de gestor; o próprio, ainda pode encerrar |
| PN7 | O perfil criado aparece como "Sensei auxiliar (origem: Sensei)" em Início, no dojo, em Membros, Convites e Contas |
| PN8 | "Sensei" no lugar de "Professor" nos textos da tela e do convite. No código e no banco, o papel continua `professor` |
| PN9 | O gestor de perfil reduzido não revoga nem substitui o convite pendente que não poderia fazer, salvo o próprio |
| PN10 | Fora: duplicar perfil, perfil de um dojo só, derivado de Kendoca e traduções em inglês e japonês |

- **Onde:** `src/atribuicao.ts` (nome do perfil e lista do que a pessoa pode atribuir, de `GET /dojos/{id}/perfis`), `src/paginas/admin/perfis-criados.tsx` e `src/paginas/admin/interruptor.tsx`, comum à tabela e aos cartões.
- **Lista velha:** quando o servidor recusa o perfil, a lista é relida, e em Convites a pessoa escolhe de novo.
- **Convites:** cada um traz `pode_revogar`, calculado no servidor; o botão "Revogar" segue esse campo.
- **Testes:** `tests/perfis-criados.test.tsx` e, no servidor, `test_perfis_criados.py`. O E2E não cria perfis, porque eles valem para todos os dojos.

### Celulares confiáveis em Conta (#287, parte 2)

Decisões aprovadas pelo responsável em 2026-12-28. O registro e a entrada pela digital estão no adendo do [ADR 0011](adr/0011-autenticacao-cliente-movel.md).

| # | Decisão |
| --- | --- |
| CL1 | Seção "Celulares confiáveis" em Conta > Perfil, entre o reinício do MFA e as sessões. Sem item novo no menu |
| CL2 | Cada celular mostra nome, registro, último uso da digital e vencimento. Só os válidos, até 3 |
| CL3 | Sem celulares, a seção continua visível e explica que o registro é feito no app |
| CL4 | Remover pede confirmação e avisa o efeito, sem pedir a senha de novo |
| CL5 | "Encerrar" em cada sessão, menos na atual, com confirmação |
| CL6 | Aviso para perda ou roubo: remover o celular e encerrar as sessões que não reconhecer |
| CL7 | O e-mail de celular registrado cita também o site |

- **Onde:** `src/paginas/conta/celulares.tsx` e `src/paginas/conta/perfil.tsx`. Sem rota nova nem migração.
- **Lista velha:** o celular ou a sessão que já terminou em outro lugar gera um aviso, e a lista é relida.
- **Limite:** a lista de sessões não diz qual é de qual aparelho; isso exigiria guardar mais um dado pessoal.
- **Testes:** `tests/conta.test.tsx`. O E2E não registra um celular, porque a chave fica no Android.

## Teste da homepage no E2E (#144, em observação)

**Sintoma:** de vez em quando, o teste "a homepage leva à tela de acesso do sistema" estoura o tempo limite. O log do Vite do site mostra `Invalid hook call` e um React carregado direto de `node_modules/react/cjs/react.development.js`, fora do otimizador de dependências.

**Diagnóstico (2026-12-18), recomendações CC1 a CC4 aprovadas pelo responsável:**

| Tentativa | Condição | Falhou? |
| --- | --- | --- |
| E2E de acesso | cache do Vite do site apagado | não |
| E2E de acesso | logo depois, com o cache da anterior | sim |
| E2E de acesso, 3 vezes | cache existente | não |
| Roteiro só do site (Chromium, sem API), 3 partidas | cache apagado e depois existente | não |

- **Hipóteses descartadas:** cache frio; reotimização por mudança de configuração; testes de unidade do site rodados antes.
- **Falha intermitente:** não se reproduziu sob controle, e a condição que a dispara não foi encontrada.

**Reforço aplicado (CC1, não comprovado):** `optimizeDeps.include` em `apps/site/vite.config.ts`, com as dependências de execução do site e do `@senpai/ui`. Assim o Vite otimiza todas juntas já na partida e fecha o caminho do React carregado fora do otimizador. Só o servidor de desenvolvimento muda; o build não usa essa opção.

**Depois do reforço:**
- **Roteiro do site:** 3 partidas sem erro.
- **E2E de acesso:** passou com o cache apagado e depois com o cache existente, 5 testes em cada execução.
- **Fechamento da #144:** só depois de execuções completas sem a falha nas próximas etapas. Se ela voltar, o log completo vira o próximo diagnóstico, e a CC1 é revista ou revertida.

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
| @fontsource/sora | OFL-1.1 | #175 (ADR 0015) |
| @testing-library/react, user-event, jest-dom; jsdom | MIT | F07-02 |
| react-router | MIT | F07-03 |
| @tanstack/react-query, openapi-fetch, openapi-typescript | MIT | F07-03 |
| qrcode | MIT | F07-03 (AA7) |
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
