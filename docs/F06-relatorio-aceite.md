# Relatório de aceite da Fase 06: backend e APIs

- **Data:** 2026-12-16
- **Issues:** #103 (F06), com as etapas:
  - #104 (F06-01), #106 (F06-02), #108 (F06-03), #110 (F06-04), #112 (F06-05) e #114 (F06-06);
  - #116, #117 e #118 (F06-07);
  - #124, #126 e #128 (F06-08).
- **Situação:** **aceita** pelo responsável em 2026-12-16, com as pendências da seção 8 transferidas (seção 12)

Este relatório segue o "Modelo de aceite da fase" do [ROADMAP](ROADMAP.md). Neste documento:
- **Observado** é o que foi executado e medido.
- **Inferido** é o que vem da leitura do código ou da configuração.
- **Pendente** é o que não foi feito.

Os detalhes de cada etapa, as decisões e o que ficou pendente estão em [F06-backend-apis.md](F06-backend-apis.md). As decisões estão consolidadas no [ADR 0010](adr/0010-backend-e-apis.md).

## 1. Fase e escopo aprovado

O prompt da fase (`prompts/06_FASE_BACKEND_APIS.md`) pede:
- FastAPI por domínios, contratos OpenAPI, autenticação com MFA e autorização no servidor;
- vínculo obrigatório a um dojo, convites, papéis e privacidade;
- APIs de sessões, análises, eventos, revisão, metas, atividades e histórico;
- filas para trabalhos finitos, WebSocket para o progresso, idempotência, cancelamento, retentativas e auditoria;
- URLs temporárias e segregação de objetos;
- isolamento validado antes de expor endpoints.

Entregáveis: APIs reais, migrações, documentação OpenAPI, testes unitários e de integração, matriz de permissões e logs sanitizados. Gate: AC-04, AC-05 e AC-10, com fluxos válidos e negados testados, nenhuma fuga entre dojos e contratos e erros documentados. Requisitos: PR-01, PR-04, PR-05, PR-06 e PR-07.

## 2. Alterações autorizadas

| Etapa | Conteúdo | Decisões | PR e merge |
| --- | --- | --- | --- |
| F06-01 (#104) | Plano, mapa de endpoints e matriz de permissões proposta | N1 a N10 | PR #105, `f52cbd2` |
| F06-02 (#106) | Esqueleto da API, `/health` e `/ready`, erros RFC 9457, logs sanitizados, OpenAPI conferido no CI, `senpai_api` | O1 a O4 | PR #107, `47ba79b` |
| F06-03 (#108) | Identidade: cadastro, e-mail, login, MFA, sessões e recuperação | P1 a P8 | PR #109, `6d915ea` |
| F06-04 (#110) | Dojos, convites, vínculos, papéis, `senpai_app` e RLS | Q1 a Q8 | PR #111, `c4691d4` |
| F06-05 (#112) | Objetos cifrados, URLs temporárias, vídeos e keypoints | R1 a R9 | PR #113, `05313c7` |
| F06-06 (#114) | Fila, tarefas, WebSocket, análises com regras no servidor, eventos e histórico | S1 a S10 | PR #115, `93eccd2` |
| F06-07a (#116) | Compartilhamento revogável, revisão de eventos e auditoria do dojo | T0 a T4 | PR #119, `2271c7e` |
| F06-07b (#117) | Atividades, metas e pareceres | T5 | PR #120, `35737ad` |
| F06-07c1 (#118) | Consentimentos, declaração sobre terceiros e responsável pelo menor | T6, T7, T9 | PR #121, `7420d47` |
| F06-07c2 (#118) | Exportação dos dados e exclusão da conta | T8, T10, P1 a P5 | PR #122, `77c913c` |
| Estilo do markdownlint | Tabelas e listas (MD060 e MD032) | — | PR #123, `d8b2c27` |
| F06-08a (#124) | Revisão de segurança, senhas vazadas, limite de convites e auditoria no CI | U1 a U6, U10, D1 a D4 | PR #125, `a9c7ea3` |
| F06-08b (#126) | Administração da plataforma, menor sem responsável e autorização em massa | U7, U8, V1 a V9 | PR #127, `dc2c8e4` |
| F06-08c (#128) | Carga básica, este relatório e o ADR 0010 | U9, W1 a W8 | este PR |

Todas as alterações foram aprovadas pelo responsável de 2026-12-14 a 2026-12-16, etapa a etapa. As migrações no `senpai_db` local, as reconstruções das imagens e as demonstrações com contas sintéticas (`demo-f06*`) foram aprovadas junto com as etapas.

## 3. Evidências (observado)

### 3.1 Ambiente

- Windows 11 com Docker Desktop no WSL2 (15,6 GiB para a VM). AMD Ryzen 7 8745HS (8 núcleos, 16 threads), 31 GB de RAM.
- Compose local: `senpai_db` (PostgreSQL 17.12), `senpai_api` (uvicorn, um processo) e `senpai_worker` (um trabalhador), na porta 8080.
- Banco na revisão `9d4b2f7a6c18`. O legado continua com 6.255 registros.

### 3.2 Testes e CI

- **Backend:** 432 testes (`apps/backend`), cobertura de 100% em linhas e ramos (exigida no `pyproject.toml`), ruff e mypy limpos, no estado da F06-08b. A F06-08c não muda o backend.
- **Autorização em massa (V8):** 78 operações do OpenAPI × 9 personas, comparadas com a tabela versionada. Nenhum acesso indevido; as divergências da matriz proposta são decisões registradas em [F06-matriz-autorizacao.md](F06-matriz-autorizacao.md).
- **Isolamento entre dojos:** testes de dois dojos em cada rota com dados de dojo e testes do RLS conectados como um membro do `senpai_app`.
- **Contrato:** `openapi.json` conferido com o código no CI.
- **Legado:** suíte de caracterização 581/581, com `data/` e `config/` restaurados (execução da F06-08b).
- **Segurança:** job `segurança (pip-audit, bandit e npm audit)` sem achados nos PRs #125 e #127. Revisão manual em [F06-seguranca.md](F06-seguranca.md).
- **Ferramenta de carga:** 6 testes da estatística em `tools/carga/tests`, rodando no job `tools/model` do CI.
- **CI:** cada PR da fase passou nos checks exigidos no `main`.

### 3.3 Demonstrações no ambiente local

As etapas com código tiveram demonstrações contra o Compose local, com contas sintéticas `demo-f06*` e e-mails `example.invalid`. As respostas tiveram os códigos esperados e a auditoria, os registros esperados. Os números de cada demonstração, inclusive a conferência dos logs dos contêineres contra os segredos usados, estão nos PRs.

### 3.4 Carga básica (F06-08c, U9 e W1 a W8)

Execução de 2026-12-16, das 14:11 às 14:26, com a ferramenta `tools/carga` (W1), contra o Compose local da seção 3.1, no commit `dc2c8e4`. Parâmetros da W4: aquecimento de 15 s descartado, 3 repetições de 60 s, pausa de 10 s. Resultados brutos em `D:\Projetos\Senpai-MS\test-runs\carga_20261216_141117\`, fora do Git. **Linha de base, sem metas (U9):** os números valem só para este equipamento e esta configuração.

**Leitura autenticada misturada** (perfil, membros, sessões, histórico, análises, eventos, atividades, auditoria e lista de dojos, com kendocas, professor com compartilhamento, gestor e administrador):

| Conexões | Repetição | Requisições | req/s | p50 (ms) | p95 (ms) | p99 (ms) | Falhas |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 1.669 | 27,8 | 36,3 | 50,5 | 54,5 | 0 |
| 1 | 2 | 1.711 | 28,5 | 34,0 | 48,6 | 56,7 | 0 |
| 1 | 3 | 1.584 | 26,4 | 29,1 | 42,8 | 50,8 | 1 |
| 10 | 1 | 3.975 | 66,2 | 129,0 | 300,9 | 461,4 | 0 |
| 10 | 2 | 4.029 | 67,2 | 125,5 | 290,8 | 463,0 | 0 |
| 10 | 3 | 4.170 | 69,5 | 122,2 | 289,8 | 424,3 | 0 |
| 50 | 1 | 1.767 | 29,4 | 615,6 | 3.027,7 | 31.546,8 | 30 |
| 50 | 2 | 392 | 6,5 | 1.199,2 | 32.272,6 | 33.149,0 | 48 |
| 50 | 3 | 1.048 | 17,5 | 610,5 | 31.568,4 | 32.297,3 | 40 |

- **Login** (20 seguidos, uma conta, senha e TOTP): p50 de 87,1 ms, p95 de 124,5 ms, 0 falhas.
- **Fila** (40 análises da luta sintética do `ai-engine`, de 4 kendocas, até 3 abertas por pessoa): 40 concluídas, de 260 a 355 quadros cada. Espera na fila: p50 de 0,80 s e p95 de 2,29 s. Processamento: p50 de 0,275 s e p95 de 0,371 s. 117,7 análises por minuto, numa janela de 20,4 s.
- **WebSocket** (conexões mantidas por 60 s, cada uma assinando uma tarefa): 10 de 10 e 50 de 50 abertas e vivas no fim, sem falhas. Com 10 conexões, abertura p50 de 79 ms e primeira mensagem p50 de 72 ms; com 50, 303 ms e 402 ms.
- **Contêineres** (`docker stats` a cada 2 s; 100% equivale a um núcleo): com 10 conexões de leitura, `senpai_api` com CPU p50 de cerca de 128% e `senpai_db` com cerca de 20%. Memória de 127 a 163 MiB por contêiner em todos os cenários.
- **Logs:** os logs da `senpai_api` e do `senpai_worker` foram conferidos contra os 118 segredos de cada execução (senhas, cookies, segredos do MFA, códigos, tokens e e-mails): 0 encontrados, nenhum `example.invalid` e nenhum `Traceback`. Os arquivos de segredos foram apagados depois da conferência.

**Achado C1 (observado; a causa é inferida):** com 50 conexões, a API trava por cerca de 30 s e responde 500 `erro-interno`. Foram 118 falhas medidas, e 150 nos logs contando o aquecimento.
- **Observado:**
  - Os logs mostram `TimeoutError` com cerca de 30.064 ms, o tempo padrão de espera do pool de conexões do SQLAlchemy.
  - Na repetição 2, as primeiras 50 requisições terminam, nenhuma termina nos 25 s seguintes, e depois vem uma rajada.
  - A CPU da API fica perto de 0% (p50) nesse tempo.
- **Inferido:** o pool padrão (5 + 10 = 15 conexões) é menor que o threadpool do Starlette (40 threads). As rotas e as dependências síncronas ocupam threads enquanto esperam uma conexão. As requisições que já têm conexão ficam sem thread para terminar, até o timeout.
- **Pendente:** a correção muda a configuração e o comportamento da API, e por isso vira proposta própria (U10). Alternativas: igualar o pool ao threadpool; limitar as requisições simultâneas; ou responder 503 rápido em vez de 500 depois de 30 s.

**Atualização pós-aceite (#131):** o achado C1 foi corrigido depois do aceite (decisões X1 a X6, em [F06-backend-apis.md](F06-backend-apis.md)). Na nova execução da carga, em 2026-12-16, não houve falhas com 1, 10, 50 e 100 conexões. Com 50, a leitura ficou em cerca de 78 req/s, com p95 de cerca de 780 ms.

**Falha isolada (observada; causa não investigada):** com 1 conexão, uma requisição terminou com `RemoteProtocolError` depois de 10 s, a 1 em 4.964. O servidor não registrou nenhuma requisição longa nessa janela.

**Desvio da W6:** há 14 contas `demo-f0608c-*` no `senpai_db`, e não 7. Uma execução curta de verificação da ferramenta, com 7 contas, veio antes da execução completa. Nada foi apagado.

## 4. Cobertura

| Pacote | Cobertura | Observação |
| --- | --- | --- |
| `apps/backend` | 100% (linhas e ramos) | Exigida no `pyproject.toml`; as revisões do Alembic ficam fora da medida, mas têm testes de upgrade e downgrade |
| `tools/carga` | estatística testada (6 testes) | Os cenários dependem do Compose e não rodam no CI |

Regras críticas da fase cobertas por testes positivos e negativos:
- cadastro, login, MFA, códigos de recuperação, limites de tentativa e senhas vazadas;
- matriz de permissões em todas as operações, com as nove personas;
- RLS e isolamento entre dois dojos;
- URLs temporárias, cifra dos objetos e validação dos keypoints;
- fila: idempotência, limite de tarefas abertas, retentativas, cancelamento e WebSocket;
- compartilhamento revogável, consentimentos, menores, exportação e exclusão;
- suspensão e reativação de contas.

## 5. Testes não realizados e motivo

- **E2E pela interface:** não há interface ainda (F07).
- **Carga em hardware de produção, com HTTPS e com mais de um processo da API ou do trabalhador:** fica para F11 e F12. A carga foi medida só no Compose local (seção 3.4).
- **"Try it out" do Swagger com o cookie `Secure` (S5):** não testado em navegador.
- **Provedor de e-mail real, armazenamento compatível com S3 e rotação da chave:** fora da F06 (F08 e F12).
- **Validação jurídica** dos termos, das idades e do fluxo de menores: pendente, com especialista (N8).

## 6. Riscos

- **Identidade e cifra próprias:** código de segurança nosso, com revisão manual (F06-08a) e achados pendentes S1 a S7.
- **Perda da `SENPAI_CHAVE_SEGREDOS`:** torna ilegíveis vídeos, keypoints, exportações e segredos de MFA.
- **Termos em rascunho:** nenhuma conformidade com a LGPD ou a GDPR é declarada.
- **Sem imagem no servidor:** Aka e Shiro podem sair trocados; o aviso `sem_imagem` acompanha a análise até a correção manual (F07).
- **Pool de conexões (C1):** com 50 conexões simultâneas no Compose local, a API para por cerca de 30 s e responde 500. Com 10, funciona sem falhas.
- **Fila e WebSocket numa só instância:** o progresso não passa entre instâncias da API.
- **Dados de demonstração:** as contas `demo-f06*` continuam no `senpai_db` local; apagá-las exige aprovação.

## 7. Dependências novas

| Componente | Versão | Licença | Etapa |
| --- | --- | --- | --- |
| FastAPI | 0.163.2 | MIT | F06-02 |
| Pydantic | 2.14.4 | MIT | F06-02 |
| Starlette | 1.10.0 (era 0.52.1, do ambiente do legado) | BSD-3-Clause | F06-08a |
| uvicorn | 0.56.0 (já no ambiente do legado) | BSD-3-Clause | F06-02 |
| argon2-cffi | 25.1.0 | MIT | F06-03 |
| pyotp | 2.12.5 | MIT | F06-03 |
| cryptography | 51.0.1 (já no ambiente) | Apache-2.0 ou BSD-3-Clause | F06-03 |
| websockets | 16.1.1 | BSD-3-Clause | F06-06 |
| setuptools | 84.1.0 (era 78.1.0) | MIT | F06-08a |
| pip-audit | 2.10.1, só no CI | Apache-2.0 | F06-08a |
| bandit | 1.9.4, só no CI | Apache-2.0 | F06-08a |
| Lista de senhas vazadas (SecLists) | 46.146 senhas, SHA-256 conferido | MIT | F06-08a |

A ferramenta de carga não traz dependência nova: usa `httpx` e `websockets`, já no ambiente.

## 8. Critérios aceitos e pendentes

| Critério (AC-04, AC-05, AC-10 e prompt da fase) | Situação |
| --- | --- |
| MFA, cadastro, convite, vínculos e papéis | cumprido |
| Isolamento entre dois dojos; nenhuma fuga | cumprido nos testes (RLS e serviço) e no teste em massa |
| Compartilhamento revogável e auditoria | cumprido |
| Menores: responsável, consentimento, maioridade | cumprido; o fluxo de novo responsável está **pendente** (V7) |
| Exportação, exclusão e consentimento testados | cumprido |
| APIs de sessões, análises, eventos, revisão, metas, atividades e histórico | cumprido |
| Fila, WebSocket, idempotência, cancelamento e retentativas | cumprido |
| URLs temporárias e segregação de objetos | cumprido (AC-05: arquivos grandes no armazenamento de objetos local) |
| Contratos e erros documentados (OpenAPI e RFC 9457) | cumprido |
| Logs sanitizados | cumprido; conferidos nas demonstrações |
| Matriz de permissões | cumprido ([F06-matriz-autorizacao.md](F06-matriz-autorizacao.md)) |
| Testes de segurança | cumprido no CI; achados S1 a S7 **pendentes** |
| Carga | linha de base medida (seção 3.4); achado C1 (pool de conexões com 50 conexões) **pendente,** com proposta própria; metas **pendentes** (F11) |
| Cobertura ≥ 80% (AC-10) | cumprido no backend (100%); o frontend fica com a F07 |
| E2E, manual de usuário e guia administrativo (AC-10) | **pendente:** F07 e seguintes |
| Job de segurança obrigatório no `main` | **pendente:** exige autorização para mudar a proteção da branch |
| Responsável vendo os dados do menor pelas rotas do dojo; lista de suspensões pela API; transferência de dojo | **pendentes,** com propostas próprias |

## 9. Rollback

- **Cada etapa:** reverter o merge correspondente (seção 2).
- **Banco local:** `alembic downgrade` revisão a revisão. Cada downgrade da fase para se houver dado que ele perderia; com dados, só com backup e aprovação.
- **Dados:** o legado não foi alterado. As contas de demonstração ficam no banco; apagá-las exige aprovação.
- **Arquivos locais:** resultados da carga em `D:\Projetos\Senpai-MS\test-runs\`, e-mails em `D:\Projetos\Senpai-MS\emails\`, fora do Git.

## 10. Decisão solicitada ao responsável

Aceite da F06, com as pendências da seção 8 transferidas para as fases indicadas ou para propostas próprias.

## 11. Próxima fase proposta

Depois do aceite, com propostas próprias, cada uma com aprovação:
- **Fase seguinte do roadmap:** F07, interface, sobre esta API, incluindo a correção manual de Aka e Shiro e os testes E2E.
- **Pendências da F06:** o achado C1, S1 a S7, o job de segurança obrigatório, o fluxo de novo responsável e as demais da seção 8.

## 12. Decisão registrada (2026-12-16)

O responsável deu o **aceite da F06** em 2026-12-16, depois do merge do PR #129 (`b27754d`).

- **Pendências transferidas, cada uma com proposta própria:**
  - **Achado C1:** pool de conexões esgotado com 50 conexões simultâneas (seção 3.4).
  - **Segurança:** achados S1 a S7 ([F06-seguranca.md](F06-seguranca.md)) e o job de segurança como check obrigatório do `main`.
  - **Menores:** o fluxo de novo responsável para o menor suspenso (V7) e o responsável vendo os dados do menor pelas rotas do dojo.
  - **Administração:** a lista de suspensões pela API e a transferência de dojo.
  - **F07:** a interface, os testes E2E, a correção manual de Aka e Shiro, o manual de usuário e o guia administrativo.
  - **F11:** metas de carga e capacidade.
  - **F12:** provedor de e-mail real, TLS e HSTS, armazenamento compatível com S3 e rotação da chave.
  - **Validação jurídica** dos termos e do fluxo de menores, com especialista.
- **Ações no GitHub:** #103 (F06) fechada pelo merge deste registro. As issues das etapas (#104, #106, #108, #110, #112, #114, #116, #117, #118, #124, #126 e #128) já estavam fechadas.
- **Próxima fase:** F07, interface, com proposta própria.
