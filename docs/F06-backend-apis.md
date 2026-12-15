# Fase 06: backend e APIs

- **Issue:** #103, com as etapas em issues próprias (F06-01: #104)
- **Requisitos:** PR-01, PR-04, PR-05, PR-06 e PR-07
- **Gate:** AC-04, AC-05 e AC-10:
  - fluxos permitidos e negados testados;
  - nenhuma fuga de dados entre dojos;
  - contratos e erros documentados.
- **Entregáveis do kit:** APIs reais, migrações, documentação OpenAPI, testes unitários e de integração, matriz de permissões e logs sanitizados.

## Ponto de partida (observado em 2026-12-14)

- **Banco:** PostgreSQL 17 com o esquema `app` da F05 (dojo, usuário, vínculo, sessão, vídeo, análise, referências de pose e de features, evento, avaliação, perfil de regras, revisão, consentimento e auditoria) e o legado importado no schema `legado` ([ADR 0009](adr/0009-banco-e-migracao-do-legado.md)).
- **Contratos:** JSON Schemas em `packages/schemas` (`pose.v1`, `match-analysis.v1`, `training-analysis.v1` e o envelope de features).
- **Regras:** `packages/kendo-rules`, em Python, com as regras do [ADR 0001](adr/0001-regras-kendo-medicao-explicita.md).
- **Inferência:** só no navegador ([ADR 0006](adr/0006-inferencia-somente-no-navegador.md)).
- **Pendências recebidas:**
  - da F02: healthchecks e contratos de API e eventos;
  - da F05: armazenamento de objetos (G5), RLS (I5) e o `id_legado` com nome de vídeo (L8).

## Decisões do responsável (2026-12-14)

| # | Decisão |
|---|---|
| N1 | **Identidade própria, no backend:**<br>• e-mail e senha com hash argon2id;<br>• MFA por TOTP **obrigatório para todos**, com códigos de recuperação;<br>• sessões opacas no PostgreSQL, em cookie HttpOnly, Secure e SameSite=Strict, revogáveis pelo usuário;<br>• recuperação por e-mail com token curto e de uso único.<br>O Keycloak foi avaliado e não adotado. |
| N2 | **E-mail:** adaptador com implementação local, que grava as mensagens numa pasta fora do repositório. Provedor real só na F12, com aprovação |
| N3 | **Autorização em duas barreiras:**<br>• no serviço, a matriz de permissões abaixo, testada endpoint a endpoint, com casos permitidos e negados;<br>• no PostgreSQL, **RLS** por `dojo_id`, com um usuário de banco só da aplicação, que não é dono das tabelas (o `senpai` fica para as migrações).<br>O dojo técnico do legado fica **sem acesso** pela API |
| N4 | **Fila no PostgreSQL** (`SKIP LOCKED`), pequena e nossa: idempotência por chave, retentativas com limite, cancelamento e auditoria. Progresso por WebSocket autenticado. Sem Redis na F06; Redis ou Celery voltam a ser avaliados no treinamento (F09) |
| N5 | **Armazenamento de objetos** (G5): interface própria com implementação em pasta local (volume do Compose). Cada objeto tem SHA-256, os caminhos são segregados por dojo, e as **URLs temporárias** são assinadas (HMAC) e servidas pelo backend. Armazenamento compatível com S3 só na F08 ou F12, depois de verificar licença e distribuição |
| N6 | **Contratos:** FastAPI com Pydantic v2, rotas em `/api/v1/<domínio>`. Erros no formato RFC 9457 (`application/problem+json`), com códigos estáveis. O OpenAPI fica versionado no Git, e o CI falha se ele divergir do código. Os contratos de `packages/schemas` são validados na entrada |
| N7 | **Regras no servidor:** o navegador envia a `pose.v1`; os keypoints completos vão para o armazenamento (G7). Uma tarefa na fila roda o `kendo-rules` e grava a análise. Revisões criam registro novo e nunca sobrescrevem o original |
| N8 | **Menores e consentimento:**<br>• data de nascimento no cadastro e idade-limite configurável por país, com padrão de 18 anos;<br>• conta de menor só ativa com o consentimento do responsável, confirmado por e-mail;<br>• consentimento para treino separado do serviço e desligado por padrão;<br>• exportação, correção e exclusão dos próprios dados.<br>**Nenhuma afirmação de conformidade legal:** a validação jurídica (LGPD, GDPR e idades por jurisdição) fica pendente, com especialista |
| N9 | **L8:** o `id_legado` com nome de vídeo fica no banco. O original em `jsonb` tem os mesmos nomes, e trocar só a coluna quebraria a imutabilidade do legado sem tirar o dado do banco. Com RLS e sem rota, ninguém o lê pela aplicação. A decisão definitiva fica com o ADR de retenção |
| N10 | **Ambiente:** serviço `senpai_api` (uvicorn) no Compose, perfil `core`, com `/health` e `/ready`. Variáveis novas no `.env.example` ([ADR 0007](adr/0007-ambientes-e-segredos.md)). Dependências novas com versão fixa e licença verificada, cada uma na etapa que a usa |

**Fora da F06:**

| Assunto | Fase |
|---|---|
| Interface | F07 |
| Streaming e multicâmera | F08 |
| Quotas e cobrança (AC-09) | F10 |
| Nuvem | F12 |
| Inferência no servidor | não entra (ADR 0006) |
| Acesso ao dojo do legado | decisão própria |

## Etapas

| Etapa | Conteúdo | Situação |
|---|---|---|
| F06-01 | Este plano: decisões N1 a N10, mapa de endpoints e matriz de permissões | incorporada (#104, PR #105) |
| F06-02 | Esqueleto da API: app, configuração, `/health` e `/ready`, erros RFC 9457, logs sanitizados, OpenAPI conferido no CI, serviço `senpai_api` | incorporada (#106, PR #107); decisões O1 a O4 abaixo |
| F06-03 | Identidade: cadastro, confirmação de e-mail, login, MFA, sessões, recuperação e e-mail local | em revisão (#108); decisões P1 a P8 abaixo |
| F06-04 | Dojos, convites, vínculos e papéis; usuário de banco da aplicação; RLS; testes de isolamento entre dois dojos | proposta pendente |
| F06-05 | Armazenamento de objetos e URLs temporárias; vídeos e keypoints | proposta pendente |
| F06-06 | Fila, tarefas e WebSocket; sessões, análises (regras no servidor), eventos, revisão e histórico | proposta pendente |
| F06-07 | Metas, atividades e feedback; consentimento, menores, compartilhamento revogável, exportação e exclusão | proposta pendente |
| F06-08 | Segurança (dependências e código), testes de autorização em massa, carga básica, relatório de aceite | proposta pendente |

Cada etapa tem proposta, aprovação e PR próprios. O isolamento entre dojos (F06-04) é testado antes de qualquer endpoint com dados de dojo.

### F06-02: decisões do responsável (2026-12-14)

| # | Decisão |
|---|---|
| O1 | **FastAPI 0.163.2**, com Pydantic 2.14.4: a versão mais nova compatível com o Starlette 0.52.1 e o uvicorn 0.56.0 que o Streamlit do legado fixa no ambiente de referência. A 0.168.1 exige o Starlette 1.10. Atualizar quando o ambiente do backend se separar do ambiente do legado |
| O2 | `/api/v1/health`: o processo está de pé, sem banco. `/api/v1/ready`: o banco responde e está na revisão mais nova do Alembic; senão, 503 com `banco-nao-configurado`, `banco-indisponivel` ou `esquema-desatualizado` |
| O3 | Imagem própria (`infrastructure/docker/api/Dockerfile`), no modelo da do motor: base fixada por digest, lockfile do CI com hashes e usuário sem privilégios (uid 1000). Um lockfile só de execução fica para depois |
| O4 | Até a F06-04, a API usa a `SENPAI_DATABASE_URL` atual só no `/ready`, com o usuário dono do banco. Nenhuma rota lê dados |

**Feito na F06-02** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacote `senpai_backend.api`: `create_app()`, configuração, erros RFC 9457 com `codigo` estável, log JSON por requisição sem caminho bruto, query, cabeçalhos, cookies ou corpo, e cabeçalhos `X-Request-ID`, `X-Content-Type-Options` e `Cache-Control: no-store` nos erros.
- Telemetria do FastAPI (OpenTelemetry) desligada no código: quando ligada, registra mensagens de exceção e stack traces.
- Contrato `apps/backend/openapi.json`, com o comando `python -m senpai_backend openapi [--conferir]` e um teste que o compara com o código.
- Serviço `api` no Compose (contêiner `senpai_api`, perfis `core` e `full`, porta em `127.0.0.1`).
- **Achado do build:** o Norton intercepta o HTTPS da VM do Docker Desktop. Decisão do responsável (2026-12-15): segredo opcional `ca_local` do BuildKit, nos Dockerfiles da API e do motor, com a CA do antivírus. A verificação continua ligada e a CA não fica na imagem (SETUP, seção 7).

**Pendente:** a documentação em `/api/v1/docs` baixa o Swagger UI de um CDN; decidir na F06-08 se ela fica desligada fora do desenvolvimento. O `opentelemetry-api` entra como dependência do FastAPI, sem uso.

### F06-03: decisões do responsável (2026-12-15)

| # | Decisão |
|---|---|
| P1 | **Bibliotecas:** `argon2-cffi` 25.1.0 (argon2id, perfil da RFC 9106 para pouca memória: 64 MiB, 3 iterações, 4 threads), `pyotp` 2.12.5 (TOTP, conferido com os vetores da RFC 6238) e `cryptography` 51.0.1 (já no ambiente; AES-GCM e HKDF). Licenças MIT e Apache-2.0/BSD-3 |
| P2 | **Modelo:** `usuario` ganha data de nascimento, situação, confirmação de e-mail e `atualizado_em`, e o e-mail fica em minúsculas. Tabelas novas: `credencial` (senha e MFA, separados do perfil), `codigo_recuperacao`, `sessao_usuario`, `token_uso_unico` e `limite_tentativa`. Só hashes; o segredo do MFA, cifrado |
| P3 | **Login e sessões:** senha → pré-sessão de 5 min, só para o MFA → sessão completa, com token novo. MFA obrigatório, configurado no primeiro login, com 10 códigos de recuperação. Cookie `senpai_sessao` HttpOnly, Secure, SameSite=Strict, `Path=/api`. Sessão: 1 h sem uso ou 12 h no total. Recuperar a senha revoga todas. TOTP de 30 s, 6 dígitos e SHA-1, ±1 passo, sem reuso |
| P4 | **Enumeração e força bruta:** cadastro e recuperação respondem 202 com ou sem conta; login com erro genérico e tempo igual. Limites: 5 falhas por conta (senha ou MFA), 20 por IP, 10 e-mails por IP, em 15 min; 5 códigos por pré-sessão. O IP só entra como HMAC |
| P5 | **CSRF:** SameSite=Strict e `Origin` conferido contra `SENPAI_API_ORIGENS` nos métodos que alteram estado; obrigatório com o cookie |
| P6 | **E-mail local:** interface `EnviadorEmail`; `EmailEmPasta` grava `.eml` em `SENPAI_EMAIL_DIR`, recusada dentro de um repositório Git. Links de confirmação por 24 h e de recuperação por 30 min, uso único |
| P7 | **Menores:** abaixo de `SENPAI_IDADE_MINIMA` (18), o cadastro é recusado sem gravar nada, até o fluxo do responsável (F06-07) |
| P8 | **Chave:** `SENPAI_CHAVE_SEGREDOS` (32 bytes, base64), com subchaves por HKDF para o AES-GCM do MFA e o HMAC. Sem ela, 503 `identidade-nao-configurada`. Rotação na F12 |

**Feito na F06-03** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacote `senpai_backend.identidade` (domínio, sem FastAPI) e rotas `api/rotas/auth.py` e `api/rotas/perfil.py`: 11 rotas de identidade e `GET`/`PATCH /me`.
- Revisão `087507b56aad`, aplicada no `senpai_db` em 2026-12-15 sem mexer no legado (6.255 registros) nem na auditoria anterior.
- Auditoria de cada evento (cadastro, confirmação, login aceito e recusado, MFA ativado e recusado, código de recuperação usado, recuperação, senha redefinida, logout, sessão revogada e perfil alterado), só com o ID do usuário.
- Toda resposta da API passa a sair com `Cache-Control: no-store`.
- As tabelas de identidade ficam fora da regra do `dojo_id`: são da conta.

**Pendente:** lista de senhas vazadas (F06-08); troca de e-mail; reconfigurar o MFA com a sessão completa; rotação da chave (F12); provedor de e-mail real (F12).

## Papéis

| Papel | Quem é | Observação |
|---|---|---|
| **Administrador** | Opera a plataforma (dojos, suspensões, auditoria) | Não vê conteúdo privado de sessões. No esquema da F05 ele é um papel do vínculo; a F06-04 propõe como tratá-lo como papel da plataforma |
| **Gestor** | Administra um dojo: convites, vínculos e papéis | Vê metadados do dojo, não o conteúdo privado das sessões, salvo compartilhamento |
| **Professor** | Cria atividades, metas, avaliações e feedback | Só para alunos que o **autorizaram** (privado por padrão; PR-04) |
| **Kendoca** | Praticante | Um único dojo ativo (PR-04). Dono dos próprios dados |
| **Responsável** | Responsável legal de um kendoca menor | Não é papel de dojo: é uma ligação com o menor (N8) |
| **Sem vínculo** | Conta criada, sem dojo confirmado | Só identidade, perfil e aceitar convite |

Regras gerais:
- **Vínculo obrigatório:** sessões, análises e tudo o que é de dojo exigem vínculo **ativo** no dojo.
- **Privado por padrão:** os dados de um kendoca só são vistos por outros com compartilhamento explícito e revogável. A revogação vale na hora.
- **Escopo do dojo:** nenhum papel vê dados de outro dojo. O RLS garante isso também no banco (N3).
- **Dojo técnico do legado:** nenhum papel tem acesso pela API.
- **Auditoria:** todo acesso negado, alteração, avaliação e operação administrativa gera registro, sem conteúdo privado.

## Mapa de endpoints (proposto)

Prefixo `/api/v1`. Os nomes podem mudar na etapa que implementa, sempre com o OpenAPI atualizado.

| Domínio | Endpoints | Etapa |
|---|---|---|
| Sistema | `GET /health`, `GET /ready` (sem autenticação, sem dados) | F06-02 |
| Identidade | `POST /auth/cadastro`, `POST /auth/email/confirmar`, `POST /auth/login`, `POST /auth/mfa/verificar`, `POST /auth/mfa/configurar`, `POST /auth/mfa/ativar`, `POST /auth/recuperacao`, `POST /auth/recuperacao/concluir`, `POST /auth/logout`, `GET /auth/sessoes`, `DELETE /auth/sessoes/{id}` | F06-03 |
| Perfil | `GET /me`, `PATCH /me` | F06-03 |
| Dojos | `POST /dojos`, `GET /dojos/{id}`, `PATCH /dojos/{id}` | F06-04 |
| Convites e vínculos | `POST /dojos/{id}/convites`, `GET /dojos/{id}/convites`, `DELETE /convites/{id}`, `POST /convites/aceitar`, `GET /dojos/{id}/membros`, `PATCH /vinculos/{id}`, `DELETE /vinculos/{id}` | F06-04 |
| Objetos | `POST /sessoes/{id}/videos` (devolve URL temporária de envio), `POST /videos/{id}/concluir` (confere SHA-256), `GET /videos/{id}/url` (URL temporária de leitura), `POST /sessoes/{id}/poses` | F06-05 |
| Tarefas | `GET /tarefas/{id}`, `POST /tarefas/{id}/cancelar`, `WS /ws` (progresso) | F06-06 |
| Sessões e análises | `POST /sessoes`, `GET /sessoes`, `GET /sessoes/{id}`, `POST /sessoes/{id}/analises` (com `Idempotency-Key`), `GET /analises/{id}`, `GET /analises/{id}/eventos` | F06-06 |
| Revisão | `POST /eventos/{id}/revisoes`, `GET /eventos/{id}/revisoes` | F06-06 |
| Histórico | `GET /kendocas/{id}/historico` | F06-06 |
| Ensino | `POST /dojos/{id}/atividades`, `GET /dojos/{id}/atividades`, `POST /kendocas/{id}/metas`, `GET /kendocas/{id}/metas`, `POST /kendocas/{id}/avaliacoes`, `GET /kendocas/{id}/avaliacoes` | F06-07 |
| Privacidade | `GET /me/consentimentos`, `POST /me/consentimentos`, `DELETE /me/consentimentos/{id}`, `POST /me/compartilhamentos`, `DELETE /me/compartilhamentos/{id}`, `POST /me/exportacao`, `POST /me/exclusao`, `POST /responsaveis/consentir` | F06-07 |
| Auditoria | `GET /dojos/{id}/auditoria` (metadados) | F06-07 |

## Matriz de permissões (proposta)

Legenda:
- **S:** sim.
- **N:** não.
- **próprio:** só os próprios dados.
- **autorizado:** só de kendocas que compartilharam com quem pede.
- **menor:** só os dados do menor sob sua responsabilidade.

Todas as linhas valem só dentro do dojo do vínculo ativo, exceto identidade e perfil.

| Ação | Administrador | Gestor | Professor | Kendoca | Responsável | Sem vínculo |
|---|---|---|---|---|---|---|
| Identidade, MFA e sessões | próprio | próprio | próprio | próprio | próprio | próprio |
| Ver e editar perfil | próprio | próprio | próprio | próprio | próprio e menor | próprio |
| Criar dojo | S | N | N | N | N | N |
| Editar dados do dojo | S | S | N | N | N | N |
| Convidar e gerir vínculos e papéis | S | S | convidar kendocas | N | N | N |
| Aceitar convite | — | — | — | — | — | S |
| Listar membros do dojo | S (metadados) | S (metadados) | S (nomes e graduações) | N | N | N |
| Criar sessão e enviar vídeo e pose | N | N | N | próprio | N | N |
| Ver sessões, análises e eventos | N | autorizado | autorizado | próprio | menor | N |
| Revisar evento | N | N | autorizado | N | N | N |
| Criar atividade do dojo | N | S | S | N | N | N |
| Criar meta, avaliação e feedback | N | N | autorizado | N | N | N |
| Ver metas, avaliações e histórico | N | autorizado | autorizado | próprio | menor | N |
| Compartilhar e revogar | N | N | N | próprio | menor | N |
| Consentimentos (serviço e treino) | próprio | próprio | próprio | próprio | menor | próprio |
| Exportar e excluir dados | próprio | próprio | próprio | próprio | menor | próprio |
| Ver auditoria do dojo (sem conteúdo) | S | S | N | N | N | N |
| Acessar o dojo técnico do legado | N | N | N | N | N | N |

Pontos a fechar nas etapas, com proposta:
- **Criação de dojo:** quem pode criar e se exige aprovação do administrador (F06-04).
- **Administrador:** papel da plataforma ou do vínculo, com ajuste do esquema (F06-04).
- **Professor em mais de um dojo:** o PR-04 limita só o kendoca a um dojo (F06-04).
- **Transferência de dojo** com preservação de privacidade e histórico, "a validar" no PR-04 (F06-07).

## Riscos

- **Identidade própria (N1):** código de segurança nosso. Mitigações:
  - bibliotecas consolidadas para hash e TOTP;
  - limite de tentativas;
  - testes negativos;
  - revisão de segurança na F06-08.
- **Conformidade legal (N8):** sem validação jurídica, nada é declarado conforme a LGPD ou a GDPR.
- **RLS (N3):** exige que toda conexão da aplicação declare o usuário e o dojo da requisição. Um erro de configuração vira fuga; por isso há testes de isolamento entre dois dojos em cada endpoint.
- **Fila própria (N4):** volume baixo na F06. Se o treinamento (F09) exigir mais, a fila é reavaliada.
- **Armazenamento local (N5):** não é durável como um serviço S3. Serve a desenvolvimento e testes; vale o backup do volume.
