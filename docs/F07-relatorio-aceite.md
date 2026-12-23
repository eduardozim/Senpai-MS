# Relatório de aceite da Fase 07: frontend e experiência

- **Data:** 2026-12-22
- **Issues:** #133 (F07), com as etapas #134 (F07-01), #136 (F07-02), #138 (F07-03), #141 (F07-04), #147 (F07-05), #150 (F07-06), #154 (F07-07) e #162 (F07-08)
- **Situação:** **aceita** pelo responsável em 2026-12-23, com as pendências da seção 8 e da lista da seção 10 transferidas

Este relatório segue o "Modelo de aceite da fase" do [ROADMAP](ROADMAP.md) e o formato do [relatório da F06](F06-relatorio-aceite.md). Neste documento:
- **Observado** é o que foi executado e medido.
- **Inferido** é o que vem da leitura do código ou da configuração.
- **Pendente** é o que não foi feito.

Os detalhes de cada etapa, as decisões e o que ficou pendente estão em [F07-frontend.md](F07-frontend.md).

## 1. Fase e escopo aprovado

O prompt da fase (`prompts/07_FASE_FRONTEND.md`) pede:
- React e TypeScript, tema do sistema operacional, design esportivo e japonês, menu retrátil e i18n PT, EN e JA;
- dashboard de desempenho, Lutas e Treinos com os fluxos de vídeo e o histórico;
- grade de quatro câmeras, player, timeline, overlays de keypoints, indicadores, recomendações e evidências;
- APIs reais, com progresso, erros, dados insuficientes e o modo de execução na tela;
- nenhum dado fictício em produção.

Entregáveis: design system, telas funcionais, integração, testes de componentes e E2E e manual de uso inicial. Gate: AC-03 e AC-10, com fluxos completos no desktop, idiomas e temas, dados reais e nenhuma tela decorativa sem integração. Requisitos: PR-01, PR-02 e PR-03. Também vieram da F06 o E2E, a correção manual de Aka e Shiro, o manual de usuário e o guia administrativo.

## 2. Alterações autorizadas

| Etapa | Conteúdo | Decisões | PR e merge |
| --- | --- | --- | --- |
| F07-01 (#134) | Plano, navegação, mapa de telas e testes | Y1 a Y12 | PR #135, `c8db22d` |
| F07-02 (#136) | `packages/ui` (design system, tema e i18n), `apps/site` (homepage e `/ambientes`) e CI do frontend | Z1 a Z8 | PR #137, `47fda3c` |
| F07-03a (#138) | Base do sistema, `/entrar` com MFA e Playwright | AA1 a AA12 | PR #139, `459ba72` |
| F07-03b (#138) | Cadastro, recuperação e telas dos links dos e-mails | AA1 a AA12 | PR #140, `168132b` |
| F07-04a (#141) | Conta: perfil, sessões, consentimentos, compartilhamentos, exportação, exclusão e responsável | BB1 a BB12 | PR #142, `ea600eb` |
| F07-04b (#141) | Dojo: dados, membros, convites, vínculos, auditoria e `/convite` | BB1 a BB12 | PR #143, `0722ddd` |
| F07-04c (#141) | Ensino: atividades, metas e pareceres | BB1 a BB12 | PR #146, `99ab38b` |
| F07-05a (#147) | Motor de pose dentro do sistema, com o modo e o motivo | DD1 a DD12 | PR #148, `3f6a329` |
| F07-05b (#147) | Nova luta e novo treino, até a análise concluída | DD1 a DD12 | PR #149, `9e556ca` |
| F07-06a (#150) | Backend: keypoints por URL e correção de Aka e Shiro | EE1 a EE12 | PR #151, `d3ac1a1` |
| F07-06b (#150) | Resultado com o player, overlays e timeline | EE1 a EE12 | PR #152, `4b29197` |
| F07-06c (#150) | Revisões, correção de Aka e Shiro na tela e grade de vídeos | EE1 a EE12 | PR #153, `b2c5ced` |
| F07-07a (#154) | Backend: filtros e cursor do histórico e notas do treino | FF1 a FF12 | PR #155, `4296609` |
| F07-07b (#154) | Histórico com filtros e exportação em JSON e Markdown | FF1 a FF12 | PR #156, `a8f4c73` |
| F07-07c (#154) | Painel de desempenho | FF1 a FF12 | PR #157, `1e7e385` |
| F07-07d (#154) | Administração da plataforma | GG1 a GG8 | PR #161, `4366555` |
| F07-08a (#162) | Site e sistema no Compose (nginx) | HH1 a HH5 | PR #163, `40eabf5` |
| MFA-1 (#162) | MFA opcional só em ambiente local, para os testes gerais | adendo do ADR 0010 | PR #166, `7b1adb7` |
| F07-08b (#162) | Matriz fluxo × E2E, E2E dos estados de falha, fumaça do nginx e E2E no CI | HH6 e HH7 | PR #167, `fed0080` |
| F07-08c (#162) | Manual de uso, guia administrativo e este relatório | HH8 a HH10 | este PR |

Fora da F07, no mesmo período: a correção do achado C1 da F06 (#131, PR #132) e a trilha do app SenpAI Mobile (PR #165), que mudou o backend e os dicionários do frontend. O PR #165 foi atualizado com a main antes do merge e passou no CI.

## 3. Evidências (observado)

### 3.1 Ambiente

- Windows 11 com Docker Desktop no WSL2. AMD Ryzen 7 8745HS (8 núcleos, 16 threads), 31 GB de RAM.
- Compose local: `senpai_db` (PostgreSQL 17), `senpai_api` e `senpai_worker` na porta 8080, `senpai_web` (sistema, nginx) na 8091 e `senpai_site` na 8090.
- Banco na revisão `6b1f3e8a2c47` (do PR #165).
- Navegador dos testes: Chromium do Playwright, headless. Sem WebGPU no headless: o motor roda na CPU, com o motivo na tela.
- Modelo de pose `yolo26n-pose.onnx` local, fora do Git (decisão D3 da F04), só no servidor de desenvolvimento.

### 3.2 Testes e CI (estado da `main` em `fed0080`, 2026-12-22)

| Pacote | Testes | Linhas | Ramos |
| --- | --- | --- | --- |
| `apps/frontend` (sistema) | 264 | 97,82% | 93,15% |
| `apps/site` | 42 | 100% | 96,66% |
| `packages/ui` | 53 | 100% | 96,2% |
| `packages/browser-engine` | 185 (1 pulado: o modelo real no Vitest) | 100% | 97,97% |
| `apps/backend` | 495: no CI e no local, todos aprovados | mínimo de 80% atingido no CI | mínimo de 80% atingido no CI |

- **Verificações do frontend:** `tsc`, ESLint, Prettier e Vitest com mínimo de 80% em cada pacote (`npm run check`). Testes dos dicionários: as três línguas com as mesmas chaves, o PT-BR sem valor em branco e nenhum texto literal nos componentes. Todo código de erro do contrato tem texto.
- **Contrato:** os tipos do cliente são gerados do `openapi.json`, e o CI falha se divergirem.
- **Build:** `npm run build` e `scripts/conferir-dist.mjs` passaram. O conferir recusa um build com o modelo, com o bloco `modelo` na configuração, sem a CSP ou com `noindex` na homepage. O JavaScript principal do sistema tem 634 KB (191 KB com gzip); motor, análise, resultado, painel e administração vêm em pedaços à parte, carregados sob demanda.
- **CI:** cada PR da fase passou nos checks exigidos no `main`. O CI da `main` depois do merge do PR #167 ficou verde nos 6 jobs, inclusive o E2E, na segunda execução verde seguida desse job.
- **Backend no local (2026-12-22): 2 falhas que o CI não tem.** `test_autorizacao.py::test_autorizacao_em_massa` e `test_api_preparacao.py::test_backup_concorrente` falharam duas vezes seguidas no `.venv-baseline`, com o mesmo código que passou no CI.
  - **Observado:** entre 16:57 e 17:10 desse dia, o pacote `anthropic` 2.25.0 foi instalado no `.venv-baseline` com as dependências dele (`httpx2` 2.18.1, `httpcore2`, `jiter`, `docstring_parser` e `sniffio`), fora do lockfile e fora das etapas da F07. O traceback termina no `httpx2` (`'str' object has no attribute 'name'`, nos cookies do cliente de testes do Starlette). A suíte completa rodada antes desse horário, no MFA-1, teve 474 aprovados e nenhuma falha.
  - **Inferido:** com o `httpx2` instalado, o cliente de testes do Starlette passa a usá-lo, e a diferença no tratamento dos cookies quebra os dois testes. O CI instala só o lockfile e não tem o pacote.
  - **Resolvido (2026-12-22):** a sessão mobile removeu os 6 pacotes do `.venv-baseline`. Na nova execução local, 495 aprovados e nenhuma falha (10 min 53 s). O Starlette avisa que o cliente de testes vai preferir o `httpx2`: a separação do SDK `anthropic` (plano B da A4b) resolve agora, mas os testes vão precisar migrar no futuro.
  - **Pendente:** decisão do responsável sobre o `.venv-baseline`; o ambiente não foi alterado nesta etapa.

### 3.3 E2E (Playwright, contra o Compose com API, trabalhador e banco reais)

A matriz fluxo × teste (AC-03) está em [F07-frontend.md](F07-frontend.md), seção da F07-08b. São 32 testes em 8 arquivos.

- **Local, 2026-12-22**, com o modelo, o perfil `web` no ar e a API com o MFA obrigatório:
  - **Primeira execução:** 29 aprovados, 1 falha e 2 não executados. A falha era do próprio teste novo de API indisponível: o corte de rede pegava também os módulos do Vite em `/src/api/`. Corrigido.
  - **Arquivo de acesso, de novo:** a falha seguinte foi tempo esgotado, porque cada acesso com código pode esperar o próximo passo TOTP. Com o limite de 120 s, o `acesso.spec.ts` passou com 8/8.
  - **Inclui:** o motor com o modelo real; duas lutas e um treino com vídeo sintético; o resultado, o player pela URL temporária, a correção de Aka e Shiro e outro ângulo; o histórico com filtros e a exportação; o painel; a conta suspensa; a fumaça do nginx.
- **CI, PR #167, terceira execução:** 25 aprovados e 7 pulados. Os pulados são os do motor, sem o modelo no runner (decisão HH7).
- **Estados de falha cobertos por E2E:**
  - senha errada e rota sem sessão;
  - API indisponível, no acesso e numa tela com sessão, com Tentar de novo;
  - sessão revogada em outro navegador;
  - 429 por tentativas na conta;
  - conta suspensa;
  - análise sem consentimento;
  - treino sem praticantes (tarefa que falha com `sem-praticantes`, F07-05b).
- **Logs:** nas execuções das etapas F07-03 a F07-07, os logs da API e do trabalhador não tiveram os e-mails das contas de teste nem tokens.

### 3.4 Conferências manuais

- **Painel:** capturas nos temas claro e escuro, com dados sintéticos interceptados só no navegador. Esse trecho não foi versionado (F07-07c).
- **Cores dos gráficos:** passaram no validador de paleta contra a superfície dos dois temas (F07-07c).
- **Contraste do design system:** seis pares de cor nos dois temas, conferidos por teste (F07-02).
- **Nginx:** cabeçalhos, cache, `config.json` montado, API e WebSocket pela mesma origem (F07-08a). Desde a F07-08b, também pelo E2E.

## 4. Cobertura

| Pacote | Cobertura | Observação |
| --- | --- | --- |
| `apps/frontend` | 97,82% das linhas, 93,15% dos ramos | O worker do motor e a leitura do vídeo quadro a quadro ficam fora (o jsdom não roda workers nem decodifica vídeo); o E2E os exercita no Chromium |
| `apps/site` | 100% das linhas, 96,66% dos ramos | |
| `packages/ui` | 100% das linhas, 96,2% dos ramos | |
| `packages/browser-engine` | 100% das linhas, 97,97% dos ramos | O teste com o modelo real roda só localmente |
| `apps/backend` | mínimo de 80% no CI; os 100% do `pyproject.toml` não foram medidos no local nesta etapa | As rotas novas da F07 (keypoints por URL, correção de Aka e Shiro, filtros do histórico, situação da conta para o administrador e MFA-1) têm testes positivos e negativos |

Regras críticas da fase cobertas por testes positivos e negativos:
- pilar não medido sempre com o motivo, nunca com nota (ADR 0001); veredito VALIDO, INVALIDO ou INCONCLUSIVO; nenhum placar (V10);
- overlays pelo `timestamp_ms` mais próximo e o mesmo corte de confiança do `ai-engine`;
- correção de Aka e Shiro como análise nova, sem sobrescrever a original;
- consentimento de serviço antes de processar; envio do vídeo desligado por padrão, com a declaração sobre terceiros;
- token dos links dos e-mails fora do endereço; destino do `?volta=` só interno;
- menu por papel, com a autorização no backend;
- nenhum mock nem modelo no build de produção.

## 5. Testes não realizados e motivo

- **Caminho WebGPU:** sem E2E. O Chromium headless não tem WebGPU, então o E2E cobre só a CPU, com o motivo do fallback.
- **Vídeo real de Kendo:** não há vídeo licenciado no repositório (#24). Golpes reais, revisões com golpes e o alinhamento dos overlays com uma pessoa real não foram vistos no E2E. A revisão de golpes é coberta pelo Vitest e pelos testes do backend.
- **Análise no build publicado:** o build não leva o modelo nem libera o WebAssembly na CSP, até a decisão da #5.
- **503 `servidor-ocupado` e a expiração da sessão por tempo:** sem E2E. O texto do 503 tem teste de unidade; a expiração é testada no backend, e no E2E a sessão revogada leva a interface pelo mesmo caminho do 401.
- **Keypoints pré-calculados no CI**, previstos no plano (Y10): trocados pela decisão HH7, que pula o motor no CI com o motivo. O motor roda no E2E local.
- **Firefox e Safari:** não testados. O cookie `Secure` em `http://localhost` foi conferido só no Chromium (S5).
- **Inglês e japonês:** a estrutura existe, sem tradução (resposta do responsável: depois dos testes finais).
- **Suíte do legado:** não foi rodada de novo na F07, que não muda o legado.
- **Backend completo no local, verde:** pendente da limpeza do `.venv-baseline` (seção 3.2). No CI, a suíte passou.

## 6. Riscos

- **Licença do modelo (#5):** sem decisão, a análise não pode ir para um ambiente publicado.
- **Aceite sem vídeo real (#24):** o comportamento com golpes reais não foi visto pela interface.
- **Lado do kendoca:** a sessão não guarda se a pessoa é Aka ou Shiro. O painel soma os dois lados, com aviso.
- **Pose sem WebGPU:** na CPU, o tempo cresce muito com o tamanho do vídeo. A tela mostra o modo e o andamento, e permite cancelar.
- **Fontes japonesas:** o CSS das fontes é carregado em toda página (70,6 KB com gzip, medido na F07-02).
- **Tamanho do JavaScript principal:** 634 KB (191 KB com gzip), com o aviso do Vite.
- **E2E no CI:** o job é novo e ainda não é obrigatório no merge (HH7). A suíte usa os 10 cadastros por IP da janela de 15 minutos.
- **Teste da homepage (#144):** falha intermitente em observação, com o reforço CC1, não comprovado. Não se repetiu nas execuções de 2026-12-22.
- **MFA opcional (MFA-1):** um 0 por engano num ambiente publicado desligaria o MFA para contas sem ele. A trava de endereços locais impede a API de subir assim.
- **Docker Desktop:** depois de trocar de branch, uma montagem antiga impediu o site e o sistema de subirem até o reinício do Docker Desktop (2026-12-22; [guia administrativo](manual/08-guia-administrativo.md), seção 8.9).

## 7. Dependências novas

Todas fixadas no `package-lock.json` da raiz, com as licenças conferidas. Lista completa e versões em [F07-frontend.md](F07-frontend.md), "Dependências novas".

| Componente | Licença | Etapa |
| --- | --- | --- |
| react e react-dom 19.3.1, @vitejs/plugin-react, vite | MIT | F07-02 |
| tailwindcss e @tailwindcss/vite 4.3.5, radix-ui, clsx, tailwind-merge | MIT | F07-02 |
| class-variance-authority | Apache-2.0 | F07-02 |
| lucide-react | ISC | F07-02 |
| i18next, react-i18next, i18next-browser-languagedetector | MIT | F07-02 |
| @fontsource/noto-sans-jp e @fontsource-variable/inter | OFL-1.1 | F07-02 |
| vitest, jsdom, Testing Library, ESLint, Prettier, TypeScript | MIT e Apache-2.0 | F07-02 |
| react-router, @tanstack/react-query, openapi-fetch | MIT | F07-03 |
| openapi-typescript 7.13.0, com o TypeScript 5.9.3 só no gerador (`tools/openapi-ts`) | MIT e Apache-2.0 | F07-03 |
| qrcode | MIT | F07-03 |
| @playwright/test | Apache-2.0 | F07-03 |
| Imagens `node:26.15.0-bookworm-slim` e `nginx:1.30-alpine`, fixadas por digest | MIT e BSD-2-Clause | F07-08a |
| actions/upload-artifact v7.0.2, fixada por SHA, só no CI | MIT | F07-08b |

A `recharts`, prevista no plano, não entrou (FF7): os gráficos são SVG próprio.

## 8. Critérios aceitos e pendentes

| Critério (AC-03, AC-10 e prompt da fase) | Situação |
| --- | --- |
| React e TypeScript; design system | cumprido (`packages/ui`, `apps/site`, `apps/frontend`) |
| Tema do sistema operacional, com escolha manual | cumprido |
| Menu retrátil | cumprido (E2E) |
| Idiomas PT, EN e JA | estrutura cumprida; **tradução de EN e JA pendente** (decisão do responsável: depois dos testes finais) |
| Lutas e Treinos completos no desktop, com vídeo e histórico | cumprido **no ambiente local de desenvolvimento**, com vídeo sintético; nos ambientes publicados, **pendente** da #5 |
| Dashboard de desempenho com dados reais | cumprido (dados reais da conta demo); o lado do kendoca na luta fica **pendente** |
| Player, timeline e overlays alinhados ao `timestamp_ms` | cumprido (Vitest e E2E com vídeo sintético); com pessoa real, **pendente** da #24 |
| Grade de até 4 câmeras | cumprido, sem sincronizar (a sincronização é da F08) |
| Indicadores, recomendações e evidências | cumprido: pilares com o motivo do não medido, diagnóstico do treino e momentos clicáveis |
| Progresso, erros, dados insuficientes e modo de execução na tela | cumprido; o caminho WebGPU não tem E2E |
| Nenhuma tela decorativa sem integração; nenhum dado fictício em produção | cumprido: toda tela usa a API real; o build é conferido sem mock nem modelo |
| Correção manual de Aka e Shiro (vinda da F06) | cumprido (F07-06) |
| Testes de componentes, cobertura ≥ 80% por pacote | cumprido (seção 4) |
| E2E de fluxos e de estados de falha | cumprido (seção 3.3); o job do CI fica **não obrigatório** até 5 execuções verdes seguidas |
| Manual de uso inicial e guia administrativo (AC-10, vindos da F06) | cumprido ([capítulo 7](manual/07-uso-do-sistema.md) e [capítulo 8](manual/08-guia-administrativo.md)) |
| Placar (V10) | decidido: nenhum placar, com o aviso de que é avaliação técnica |
| PDF e Excel do resultado (PR-06) | **pendente**, com proposta própria |

## 9. Rollback

- **Cada etapa:** reverter o merge correspondente (seção 2). As mudanças de backend da F07 não têm migração; os parâmetros novos da API são opcionais.
- **Compose:** os perfis `web` e `core` são independentes; tirar o `web` não afeta a API.
- **Dados:** as contas `demo-f07-*` e os dojos de demonstração ficam no `senpai_db` local; apagá-los exige aprovação.
- **Arquivos locais:** e-mails em `SENPAI_EMAIL_DIR`, relatórios do Playwright em `apps/frontend/playwright-report/` e `test-results/`, fora do Git.

## 10. Decisão solicitada ao responsável

Aceite da F07, com as pendências da seção 8 e as da lista abaixo transferidas para as fases indicadas ou para propostas próprias. Com o aceite, a #133 e a #162 são fechadas.

- **Licença e modelo:** a #5 e, junto dela, a CSP com `'wasm-unsafe-eval'` para a análise num ambiente publicado.
- **Vídeo real:** a #24, para o aceite da análise com golpes reais.
- **Tradução:** EN e JA, depois dos testes finais (F11).
- **Lado do kendoca na luta:** proposta própria, no backend e na interface.
- **Administração:** busca de contas, lista de suspensões, transferência de dojo e o MFA por usuário (#164).
- **Lacunas da API:** encerrar outra sessão, trocar a senha estando logado e gerar novos códigos de recuperação.
- **PDF e Excel do resultado** (PR-06).
- **CI:** tornar o job de E2E obrigatório depois de 5 execuções verdes seguidas.
- **Observação:** a #144, o tamanho do JavaScript principal e o carregamento das fontes japonesas só com o japonês.
- **Ambiente local:** resolvido; fica o aviso do Starlette sobre o `httpx2` (seção 3.2).

## 11. Próxima fase proposta

Depois do aceite, com propostas próprias, cada uma com aprovação:
- **Fase seguinte do roadmap:** F08, streaming e multicâmera, com a sincronização e a fusão entre câmeras que a grade da F07 ainda não faz.
- **Pendências da F07:** as da seção 10.
