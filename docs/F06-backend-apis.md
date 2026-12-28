# Fase 06: backend e APIs

- **Situação:** **aceita** pelo responsável em 2026-12-16 ([relatório de aceite](F06-relatorio-aceite.md), seção 12)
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
| --- | --- |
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
| --- | --- |
| Interface | F07 |
| Streaming e multicâmera | F08 |
| Quotas e cobrança (AC-09) | F10 |
| Nuvem | F12 |
| Inferência no servidor | não entra (ADR 0006) |
| Acesso ao dojo do legado | decisão própria |

## Etapas

| Etapa | Conteúdo | Situação |
| --- | --- | --- |
| F06-01 | Este plano: decisões N1 a N10, mapa de endpoints e matriz de permissões | incorporada (#104, PR #105) |
| F06-02 | Esqueleto da API: app, configuração, `/health` e `/ready`, erros RFC 9457, logs sanitizados, OpenAPI conferido no CI, serviço `senpai_api` | incorporada (#106, PR #107); decisões O1 a O4 abaixo |
| F06-03 | Identidade: cadastro, confirmação de e-mail, login, MFA, sessões, recuperação e e-mail local | incorporada (#108, PR #109); decisões P1 a P8 abaixo |
| F06-04 | Dojos, convites, vínculos e papéis; usuário de banco da aplicação; RLS; testes de isolamento entre dois dojos | incorporada (#110, PR #111); decisões Q1 a Q8 abaixo |
| F06-05 | Armazenamento de objetos e URLs temporárias; vídeos e keypoints | incorporada (#112, PR #113); decisões R1 a R9 abaixo |
| F06-06 | Fila, tarefas e WebSocket; sessões, análises (regras no servidor), eventos e histórico | incorporada (#114, PR #115); decisões S1 a S10 abaixo; a revisão de eventos passou para a F06-07 |
| F06-07 | Metas, atividades e feedback; consentimento, menores, compartilhamento revogável, exportação e exclusão; revisão de eventos e acesso de professor e gestor às análises | aprovada em 3 partes (decisões T0 a T11 abaixo): F06-07a, compartilhamento, revisão e auditoria, incorporada (#116, PR #119); F06-07b, ensino, incorporada (#117, PR #120); F06-07c, privacidade (#118): F06-07c1 incorporada (PR #121), F06-07c2 incorporada (PR #122) |
| F06-08 | Segurança (dependências e código), testes de autorização em massa, carga básica, relatório de aceite | aprovada em 3 partes (decisões U1 a U10 abaixo): F06-08a, segurança, incorporada (#124, PR #125); F06-08b, administração e autorização em massa, incorporada (#126, PR #127); F06-08c, carga e relatório de aceite, incorporada (#128, PR #129); decisões W1 a W8 abaixo |

Cada etapa tem proposta, aprovação e PR próprios. O isolamento entre dojos (F06-04) é testado antes de qualquer endpoint com dados de dojo.

### F06-02: decisões do responsável (2026-12-14)

| # | Decisão |
| --- | --- |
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

**Pendente:** a documentação em `/api/v1/docs` baixa o Swagger UI de um CDN (desde a F06-08a, só liga com `SENPAI_API_DOCS=1`; U5). O `opentelemetry-api` entra como dependência do FastAPI, sem uso.

### F06-03: decisões do responsável (2026-12-15)

| # | Decisão |
| --- | --- |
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

**Pendente:** lista de senhas vazadas (feita na F06-08a); troca de e-mail; reconfigurar o MFA com a sessão completa; rotação da chave (F12); provedor de e-mail real (F12).

### F06-04: decisões do responsável (2026-12-15)

| # | Decisão |
| --- | --- |
| Q1 | **Administrador da plataforma:** tabela `administrador_plataforma`, fora dos vínculos; o papel `administrador` sai do CHECK de `vinculo_dojo` (a migração para se houver vínculo com ele). Concedido e revogado só pela linha de comando (`python -m senpai_backend admin conceder\|revogar --email`), com o usuário dono e auditoria sem e-mail. Nenhuma rota cria administradores |
| Q2 | **Usuário de banco da aplicação:** papel `senpai_app`, criado pela migração sem login.<br>• `SELECT`, `INSERT` e `UPDATE` nas tabelas do `app`; `DELETE` só em `limite_tentativa`; na `auditoria`, só `SELECT` e `INSERT`. Sem DDL e sem acesso ao schema `legado`.<br>• Senha em `SENPAI_APP_DB_PASSWORD`, aplicada por `python -m senpai_backend banco senha-app`, que manda ao servidor só o verificador SCRAM-SHA-256.<br>• O `senpai_api` conecta como `senpai_app` e não recebe a senha do dono.<br>• O `/ready` responde 503 `banco-usuario-dono` com superusuário, `BYPASSRLS` ou dono das tabelas do `app`.<br>• O `senpai` fica para migrações e importação, sem `FORCE ROW LEVEL SECURITY` |
| Q3 | **Contexto do RLS:** cada transação declara `senpai.usuario_id` e `senpai.dojo_id` com `set_config(..., true)`, de novo no começo de cada transação. `app.dojo_atual()` devolve o dojo declarado, ou nulo se for o dojo técnico do legado. Sem contexto, nenhuma linha de dojo aparece. O serviço confere a permissão antes de declarar o dojo; não há bandeira de administrador no banco |
| Q4 | **Políticas:** RLS na `dojo` e nas 12 tabelas com `dojo_id`.<br>• Conteúdo (`convite`, sessões, vídeos, análises, referências, eventos, avaliações, revisões, consentimentos): `dojo_id = app.dojo_atual()` para ler e gravar.<br>• `dojo`: o dojo declarado ou os dojos com vínculo ativo do próprio usuário; criar só com o ID declarado e tipo `real`.<br>• `vinculo_dojo`: os do dojo declarado ou os do próprio usuário.<br>• `auditoria`: grava sem dojo ou no dojo declarado; lê só o dojo declarado.<br>• Identidade e `usuario`: sem RLS, porque não são de um dojo.<br>• Um teste-guarda falha se uma tabela com `dojo_id` ficar sem RLS ou sem política |
| Q5 | **Criação de dojo:** só o administrador. O primeiro gestor recebe um convite na mesma chamada. Cadastro livre de dojos fica para a F10, com proposta |
| Q6 | **Convites:** token de uso único, válido por 7 dias, guardado só como SHA-256. Aceite só com a sessão completa e pela conta com o e-mail convidado. A resposta a quem convida é igual com ou sem conta. O gestor convida qualquer papel; o professor, só kendocas. Um convite novo para o mesmo e-mail e papel substitui o pendente. `app.dojo_do_convite()` (`SECURITY DEFINER`) devolve só o dojo do token, para a API declarar o contexto |
| Q7 | **Vínculos:** um vínculo ativo de kendoca por pessoa e um vínculo vigente por pessoa, dojo e papel, com índices únicos (valem também em corrida). Professor e gestor podem estar em vários dojos. Trocar o papel encerra o vínculo e cria outro; encerrar não apaga a linha. O gestor e o administrador encerram qualquer vínculo; cada pessoa, os próprios. O último gestor não sai (409 `ultimo-gestor`) |
| Q8 | **Negações:** dojo de que a pessoa não participa responde 404 `nao-encontrado`, sem revelar se existe; no próprio dojo, sem o papel, 403 `sem-permissao`. Toda negação gera `acesso.negado` na auditoria |

**Feito na F06-04** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacote `senpai_backend.dojos` (domínio, sem FastAPI) e rotas `api/rotas/dojos.py` e `api/rotas/convites.py`: 10 rotas novas. O `GET /me` ganha `administrador` e `vinculos`.
- Convites e vínculos ficam sob o caminho do dojo (`/dojos/{id}/convites/{convite_id}` e `/dojos/{id}/vinculos/{vinculo_id}`), e não em `/convites/{id}` e `/vinculos/{id}`: o serviço precisa do dojo para conferir o acesso e declarar o contexto antes de ler a linha.
- Revisão `57a81cceaa61`, aplicada no `senpai_db` em 2026-12-15 sem mexer no legado (6.255 registros).
- A auditoria passa a ser gravada sem `RETURNING` (`senpai_backend.auditoria`): com o RLS, a linha sem dojo não passaria na política de leitura.
- Testes de isolamento entre dois dojos em cada rota, e testes do RLS conectados como um papel membro do `senpai_app`.

**Pendente:** suspensão de contas e listagem de dojos pelo administrador (feitas na F06-08b); auditoria do dojo pela API (feita na F06-07a); limite de convites por pessoa (feito na F06-08a); transferência de dojo e convites para menores (F06-07); cadastro livre de dojos (F10); conferir o "Try it out" do Swagger com o cookie `Secure` em `http://127.0.0.1` (F06-08a: ainda pendente, S5 em [F06-seguranca.md](F06-seguranca.md)).

### F06-05: decisões do responsável (2026-12-15)

Na proposta, três pontos do plano não fechavam: o envio de vídeo precisava de sessão, prevista só para a F06-06; a `pose_ref` exigia uma análise, que só existe depois dos keypoints; e o PR-02 cita o MinIO, enquanto a N5 escolheu uma pasta local. As decisões abaixo resolvem os dois primeiros; a N5 prevalece no terceiro.

| # | Decisão |
| --- | --- |
| R1 | **Sessão:** `POST /dojos/{id}/sessoes` e `GET /dojos/{id}/sessoes/{sessao_id}` entram na F06-05. Só o kendoca cria, e cada um vê só as próprias. Listagem, análises e o acesso de professor e gestor (que depende do compartilhamento) ficam na F06-06 e na F06-07 |
| R2 | **Caminhos:** todas as rotas ficam sob `/dojos/{dojo_id}`, como na F06-04: o serviço confere o acesso ao dojo antes de ler a linha. A exceção são as URLs temporárias (`/objetos/{token}`) |
| R3 | **Envio do vídeo em três passos**, no formato do S3, para trocar a pasta pelo S3 sem mudar o navegador: (1) o navegador declara SHA-256, tamanho, tipo, largura, altura e fps, e recebe a URL de envio; o vídeo fica `pendente`. (2) `PUT /objetos/{token}` grava um temporário, sem tocar no banco, e recusa arquivo maior, de outro tipo ou com outro SHA-256. (3) `POST /dojos/{id}/videos/{video_id}/concluir`, com login, decifra o temporário, confere tamanho e SHA-256 de novo e move para o lugar definitivo; o vídeo fica `disponivel` |
| R4 | **Formatos e limites:** só `video/mp4` (`ftyp` nos bytes 4 a 8) e `video/webm` (cabeçalho EBML). Tamanho máximo em `SENPAI_VIDEO_MAX_BYTES` (padrão 1 GiB). Origem `proprio`, licença `propria` e treino bloqueado, sempre. Largura, altura e fps são **declarados pelo navegador e não conferidos** (conferir exigiria o ffprobe, dependência nova) |
| R5 | **URLs temporárias:** token `base64url(JSON).base64url(HMAC-SHA256)`, com subchave da `SENPAI_CHAVE_SEGREDOS`; leva operação, chave e contexto do objeto, validade, tipo e, no envio, tamanho e SHA-256. Envio por 15 min; leitura por 5 min, com `Range`. Vale sem cookie, como no S3; com o cookie, o `Origin` precisa estar em `SENPAI_API_ORIGENS`. Respostas com `no-store`, `nosniff`, `Referrer-Policy: no-referrer` e `Content-Disposition: inline`, sem nome de arquivo. O log grava o modelo da rota, nunca o token |
| R6 | **Armazenamento:** pacote `senpai_backend.armazenamento`, com implementação em pasta local (`SENPAI_OBJETOS_DIR`, fora do repositório). Chaves só com UUIDs: `dojos/{dojo}/videos/{video}`, `dojos/{dojo}/poses/{pose}` e `tmp/{id}`; conferidas por expressão regular e presas à raiz. Gravação atômica: o objeto só aparece quando termina.<br>**Cifra na aplicação** (decisão do responsável): cada objeto tem uma chave AES-256-GCM aleatória, embrulhada no cabeçalho por uma subchave da `SENPAI_CHAVE_SEGREDOS`, com o ID do objeto como dado associado. O conteúdo vai em blocos de 64 KiB cifrados à parte, com o índice e a marca de último bloco no dado associado: o `Range` decifra só os blocos pedidos, e um arquivo cortado, trocado ou alterado não decifra. O conteúdo em claro nunca vai para o disco. Sem a pasta, 503 `armazenamento-nao-configurado`; o `/ready` confere a pasta quando ela está configurada |
| R7 | **Keypoints:** `POST /dojos/{id}/sessoes/{sessao_id}/poses`, NDJSON com um quadro `pose.v1` por linha, com ou sem gzip, até `SENPAI_POSE_MAX_BYTES` (padrão 200 MiB). Validados enquanto chegam: JSON Schema `pose.v1`; um só `source_id`, modelo e tamanho de imagem; `frame_index` crescente e tempo que não volta; números finitos; pesos na lista `SENPAI_POSE_PESOS_SHA256` (sem ela, 503 `pose-nao-configurada`); e, com `video_id`, o tamanho da imagem igual ao do vídeo. O erro diz o quadro e o motivo, nunca o conteúdo. Guardados comprimidos e cifrados; o SHA-256 é o do NDJSON sem compressão. Nenhuma regra de Kendo roda aqui |
| R8 | **Esquema:** revisão `6a273a868f7c`. `video` ganha `situacao` (`pendente`, `disponivel`, `descartado`, `expirado`), `tamanho_bytes`, `tipo_midia` e `enviado_em`, com CHECKs (arquivo só com o vídeo disponível; descarte com data). `pose_ref` ganha `sessao_id` (obrigatório), `video_id` e `modelo_sha256`; `analise_id` deixa de ser obrigatório, e a ligação com a análise fica para a F06-06. A revisão e o downgrade param se as tabelas tiverem linhas. O backend passa a depender de `senpai-schemas[validate]` (o `jsonschema` já estava no lockfile) |
| R9 | **Descarte e limpeza:** `DELETE /dojos/{id}/videos/{video_id}`, só pelo dono: o banco registra o descarte e depois o arquivo é apagado; ficam o hash, a data e a auditoria (ADR 0003). `python -m senpai_backend objetos limpar` expira o vídeo pendente com mais de 24 h e apaga temporários com mais de 1 h que não sejam de vídeo pendente. Sem retenção automática dos vídeos disponíveis: depende da política por plano (PR-06, F10) |

Também decidido: o vídeo fica sem `consentimento_id` até a F06-07, que traz os consentimentos de serviço e de terceiros filmados; o treino continua bloqueado em todos os vídeos, e menores ainda não se cadastram (P7).

**Feito na F06-05** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacotes `senpai_backend.armazenamento` e `senpai_backend.midia` (domínio, sem FastAPI) e rotas `api/rotas/sessoes.py`, `api/rotas/videos.py` e `api/rotas/objetos.py`: 9 rotas novas.
- O administrador da plataforma não tem acesso a sessões, vídeos e keypoints, conforme a matriz: o serviço de dojos ganha `abrir(..., administrador=False)`.
- Auditoria: `sessao.criada`, `video.criado`, `video.enviado`, `video.recusado`, `video.descartado`, `video.expirado`, `pose.enviada`, `pose.recusada` e `acesso.negado`, só com IDs.
- O `senpai_api` ganha a pasta `/objetos` (a `SENPAI_OBJETOS_DIR` do Ubuntu, ou o volume `senpai-objetos`), e a imagem passa a instalar o `senpai-schemas`.

**Pendente:** conferir largura, altura e fps no servidor (exige avaliar o ffprobe); validar os keypoints numa tarefa da fila, se a medição mostrar envios longos demais (F06-06); renovar a URL de envio sem criar outro vídeo; retenção por plano (F10); armazenamento compatível com S3 (F08 ou F12); rotação da chave mestra, que agora também recifra as chaves dos objetos (F12); consentimento no envio (F06-07).

### F06-06: decisões do responsável (2026-12-15)

| # | Decisão |
| --- | --- |
| S1 | **Fila no banco:** tabela `tarefa`, com RLS por dojo. O trabalhador reserva a próxima tarefa pela função `app.reservar_tarefa` (`SECURITY DEFINER`, `FOR UPDATE SKIP LOCKED`), a única que enxerga todos os dojos; depois de reservar, ele declara o usuário e o dojo da tarefa e segue sujeito ao RLS |
| S2 | **Trabalhador separado:** `python -m senpai_backend trabalhador`, serviço `senpai_worker` do Compose (perfil `core`), na mesma imagem da API, sem porta |
| S3 | **Reserva e tentativas:** reserva de 60 s, renovada a cada lote de 64 quadros. Até 3 tentativas, com espera de 30 s, 2 min e 8 min, só para falha de banco ou de disco. Erro de conteúdo falha na hora, com código. Até 30 min por tentativa. No máximo 3 tarefas abertas por pessoa; a quarta recebe 429 `fila-cheia` |
| S4 | **Idempotência:** o cabeçalho `Idempotency-Key` é obrigatório (428 sem ele). A mesma chave com o mesmo corpo devolve a mesma tarefa (200); com outro corpo, 409 `idempotencia-conflito`. A chave vale por pessoa |
| S5 | **Cancelamento:** tarefa pendente é cancelada na hora; em execução, para no próximo lote |
| S6 | **WebSocket:** `WS /api/v1/ws`, com o cookie de sessão e o `Origin` conferido. O cliente assina as próprias tarefas; o servidor consulta o banco a cada 1 s e manda só o que mudou. Uma instância basta para a F06 |
| S7 | **Análise sobre os keypoints** guardados (`pose_ref`), pelo `ai-engine`, sem a imagem. Luta gera `match-analysis.v1`, com o perfil de regras escolhido; treino gera `training-analysis.v1`, com modalidade e trechos opcionais. O fps vem dos tempos dos quadros (`measure_fps`), com o fps declarado do vídeo ao lado |
| S8 | **Resultado:** `analise.pose_id` entra e `pose_ref.analise_id` sai. Na luta, cada golpe vira um `evento` com uma `avaliacao` imutável; o golpe indeterminado vira `evento` sem avaliação. O resultado do treino fica só no documento. Reprocessar cria outra análise |
| S9 | **Acesso:** rotas sob `/dojos/{id}`. O kendoca vê só os próprios dados; outra pessoa do dojo recebe 403, e outro dojo e o administrador, 404 |
| S10 | **Auditoria** sem keypoints nem notas: `analise.solicitada`, `analise.concluida`, `analise.falhou`, `analise.cancelada`, `analise.cancelamento_pedido`, `perfil.registrado` e `acesso.negado` |

Pontos fechados na mesma aprovação:
1. **Análise sem imagem:** aceita, com o aviso `sem_imagem` nos dois contratos (`senpai-schemas` 0.6.0). O efeito foi medido nas 16 lutas sintéticas do `ai-engine` (abaixo).
2. **Perfis:** `python -m senpai_backend perfis registrar` grava os 3 perfis do legado (`permissivo`, `normal`, `rigido`) como versão 1, aprovados pelo "responsável pelo produto". Perfil padrão: `normal`. A descrição do legado fica de fora.
3. **Revisão de eventos** e acesso de professor e gestor às análises passam para a F06-07, com o compartilhamento.

**Medição sem imagem** (observado em 2026-12-15, só com dados sintéticos: `random_scene` de 0 a 7, incompletas e completas):
- Sem a imagem, o rastreador não vê a fita vermelha e põe Aka, por padrão, no lado direito. Aka e Shiro saíram trocados em 15 das 16 cenas.
- Desfeita a troca, os 52 golpes e os vereditos coincidem com os da análise com imagem; 4584 dos 4812 quadros ficam com a mesma identidade.
- **Não medido:** o efeito no rastreio do shinai (as imagens sintéticas não têm shinai) e no treino (as cenas de treino não têm imagem; sem ela, a reidentificação usa só a biometria).
- **Consequência:** sem imagem, quem é Aka e quem é Shiro não é confiável. A correção manual dos lados fica para a F07; até lá, o aviso `sem_imagem` acompanha o documento e o histórico.

**Feito na F06-06** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacote `senpai_backend.analises` (`motor`, `fila`, `perfis`, `servico`, `erros`), rotas `api/rotas/analises.py` (7 rotas) e `api/rotas/ws.py`.
- Revisão `1dbbb6926ea1`: tabela `tarefa`, função `app.reservar_tarefa`, `analise.pose_id`; sai `pose_ref.analise_id`. A revisão para se houver `pose_ref` ligada a análise; o downgrade, se houver tarefas ou análises com pose.
- Comandos `perfis registrar` e `trabalhador [--uma-vez]`. O log do trabalhador tem uma linha JSON por tarefa, só com o ID, a situação, o código do erro e o tipo da exceção.
- A imagem da API passa a instalar `kendo-rules`, `video-engine` e `ai-engine`, e as bibliotecas de sistema do OpenCV.
- Dependência nova, aprovada à parte em 2026-12-15: `websockets` 16.1.1 (BSD-3-Clause) no lockfile do CI e no `pyproject` do backend. Sem ela, o uvicorn do contêiner respondia 404 ao WebSocket; os testes não pegavam isso, porque o cliente de teste não passa pelo uvicorn.

**Pendente:** correção manual de Aka e Shiro (F07); revisão de eventos e acesso de professor e gestor (feitos na F06-07a); WebSocket com mais de uma instância (aviso entre instâncias); reavaliar a fila se o volume crescer (N4).

### F06-07: decisões do responsável (2026-12-15)

| # | Decisão |
| --- | --- |
| T0 | **Três partes**, cada uma com issue, migração, PR e merge próprios: F06-07a (#116), compartilhamento, acesso de professor e gestor, revisão de eventos e auditoria do dojo; F06-07b (#117), ensino; F06-07c (#118), privacidade. O merge de cada parte tem autorização própria |
| T1 | **Compartilhamento:** tabela `compartilhamento`. O kendoca concede a uma pessoa do próprio dojo com vínculo ativo de professor ou gestor, sem a opção "todos os professores". Escopos: `analises` (sessões, análises, eventos, revisões e histórico) e `videos` (URL de leitura), este desligado por padrão. A revogação vale na hora, conferida a cada requisição; o acesso também acaba quando termina o vínculo de quem recebeu |
| T2 | **Acesso:** quem recebe só lê; não pede análise, não cancela, não descarta. Sem compartilhamento, 403; outro dojo e o administrador da plataforma, 404 |
| T3 | **Revisão:** o professor com o compartilhamento revisa a avaliação de um golpe: `confirma`, `discorda` (com o veredito dele: VALIDO, INVALIDO ou INCONCLUSIVO) ou `falso_positivo`, com notas opcionais de até 2000 caracteres. Imutável; a avaliação original fica; a graduação de quem revisou é guardada (ADR 0003). O titular vê as revisões que recebeu. A revisão não alimenta treino; vários juízes e o modo shinpan ficam para a PR-08 |
| T4 | **Auditoria do dojo:** `GET /dojos/{id}/auditoria`, para gestor e administrador, só com metadados (ação, ator, tipo e ID do alvo, data), filtros de período e ação e paginação. **Alterada em 2026-12-27 (AU2 e AV1, [ADR 0010](adr/0010-backend-e-apis.md)):** só o administrador, por `GET /admin/auditoria` |
| T5 | **Ensino** (F06-07b; recurso novo, o legado não tem): `atividade` do dojo, criada por professor ou gestor e vista pelos membros ativos; `meta` por aluno que compartilhou com o professor (título, descrição, prazo, situação aberta, concluída ou cancelada); `parecer` do tipo `avaliacao` ou `feedback`, imutável, com ligação opcional a uma sessão ou análise. Sem notas nem escalas inventadas; as metas automáticas do diagnóstico do legado ficam como estão |
| T6 | **Consentimentos** (F06-07c): `servico`, com a versão do termo, exigido para enviar vídeo (o vídeo ganha `consentimento_id`); `treino`, separado, desligado por padrão, revogável, só registrado (o treino continua bloqueado); no envio, a declaração de que terceiros filmados autorizaram o uso no serviço. Os termos são rascunhos sem validação jurídica (N8) |
| T7 | **Menores** (F06-07c): abaixo do limite de idade, a conta fica `pendente_responsavel` e pede o e-mail do responsável, uma conta adulta com MFA, que confirma por e-mail (tabela `responsavel`). O responsável vê os dados do menor, concede e revoga consentimentos, exporta e exclui; só ele concede o de treino. Revogar o consentimento de serviço do menor suspende a conta. Ao atingir o limite, a ligação acaba no próximo login, com auditoria. Texto adequado à idade, também como rascunho |
| T8 | **Exportação** (F06-07c): `POST /me/exportacao` cria uma tarefa na mesma fila; ZIP de JSON (perfil, vínculos, sessões, análises, eventos, revisões recebidas, metas, pareceres, consentimentos), com vídeos e keypoints opcionais; cifrado, URL temporária de 5 min, expira em 7 dias |
| T9 | **Correção:** `PATCH /me` já corrige nome e graduação; a data de nascimento, só o administrador, pela linha de comando |
| T10 | **Exclusão** (F06-07c): `POST /me/exclusao` com senha e MFA de novo; a conta é desativada na hora, com 7 dias para cancelar. Depois, uma tarefa apaga tudo (vídeos e keypoints, sessões, análises, eventos, avaliações por uma função do banco, metas, pareceres, compartilhamentos, credenciais e sessões de login). A linha do usuário fica anonimizada; a auditoria guarda só IDs; os dados do legado não mudam. Os backups guardam os dados até a rotação (documentado) |
| T11 | **Fora da F06-07:** transferência de dojo (proposta própria, depois); suspensão de contas e listagem de dojos pelo administrador (F06-08) |

**F06-07c: respostas do responsável (2026-12-16):**
- **O que o responsável vê:** o perfil do menor, os vínculos, os consentimentos e, na F06-07c2, a exportação completa. A leitura das sessões e análises do menor pelas rotas de sempre fica para outra etapa.
- **Quem concede pelo menor:** só o responsável, os dois consentimentos (`servico` e `treino`). O menor não concede nem revoga.
- **Divisão:** dois PRs na #118, cada um com migração e merge próprios: F06-07c1 (T6, T7 e T9: consentimentos, declaração sobre terceiros, menores com responsável e correção da data de nascimento) e F06-07c2 (T8 e T10: exportação e exclusão).

**Feito na F06-07a** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacote `senpai_backend.compartilhamento` (`acesso`, `servico`, `erros`) e rotas `api/rotas/compartilhamentos.py` (7 rotas). `GET /dojos/{id}/auditoria` em `api/rotas/dojos.py`.
- Leitura compartilhada nas rotas que já existiam: `GET /dojos/{id}/sessoes/{sessao_id}`, `GET /dojos/{id}/analises/{analise_id}`, `.../eventos`, e `kendoca_id` em `GET /dojos/{id}/sessoes` e `GET /dojos/{id}/historico`. A URL do vídeo só com o escopo `videos`. Pedir análise, cancelar, enviar e descartar continuam só do titular.
- Conceder de novo à mesma pessoa revoga o compartilhamento anterior e cria outro: assim se muda o escopo, com o histórico completo. O destinatário é indicado pelo e-mail; a recusa (`destinatario-invalido`) não diz se o e-mail tem conta, só que não é professor nem gestor ativo do dojo.
- Revisão `3c5e8f0a7b21`: tabela `compartilhamento` (RLS por dojo; um só vigente por titular, destinatário e dojo); `revisao` ganha `veredito` e `graduacao_revisor`, as checagens das decisões e o trigger que recusa `UPDATE`, e o `senpai_app` perde o `UPDATE` nela. A revisão para se `revisao` já tiver linhas; o downgrade, se houver compartilhamentos ou revisões.
- Auditoria: `compartilhamento.concedido`, `compartilhamento.revogado`, `compartilhamento.lido` (cada leitura pelo compartilhamento, com o alvo), `revisao.criada` e `auditoria.consultada`. Nunca o e-mail nem o texto das notas.
- A auditoria do dojo pagina pelo último item (`antes` e `antes_id`): várias linhas da mesma transação têm o mesmo instante.

**Feito na F06-07b** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacote `senpai_backend.ensino` (`servico`, `erros`) e rotas `api/rotas/ensino.py` (8 rotas).
- **Atividade:** professor e gestor criam (título, descrição e data opcionais); todo membro ativo vê, canceladas inclusive. Cancela quem criou, ou um gestor; cancelar não apaga.
- **Meta:** só o professor com o compartilhamento vigente do aluno cria (título, descrição e prazo opcionais). Só a situação muda, de `aberta` para `concluida` ou `cancelada`, pelo professor que criou e enquanto o compartilhamento valer.
- **Parecer:** `avaliacao` ou `feedback` em texto, do professor com o compartilhamento vigente, com ligação opcional a uma sessão ou a uma análise do próprio aluno (nunca as duas). Não se altera: corrigir é escrever outro.
- Metas e pareceres são lidos pelo aluno e por quem tem o compartilhamento vigente (`kendoca_id` nas listas); essas leituras geram `compartilhamento.lido`. Nenhuma nota nem escala.
- Revisão `8b2d4f6e1a93`: tabelas `atividade`, `meta` e `parecer`, com RLS por dojo; o `senpai_app` não apaga em nenhuma, e no `parecer` também não altera (trigger `recusa_update_parecer`). O downgrade para se houver linhas nelas.
- Auditoria: `atividade.criada`, `atividade.cancelada`, `meta.criada`, `meta.alterada` e `parecer.criado`, sem títulos nem textos.
- Os nomes do mapa de endpoints mudaram: `POST /dojos/{id}/kendocas/{kendoca_id}/metas` e `.../pareceres` no lugar de `/kendocas/{id}/metas` e `/kendocas/{id}/avaliacoes`, porque tudo do dojo fica sob `/dojos/{id}`; "avaliação" virou um tipo de parecer (T5).

**Feito na F06-07c1** (observado; como usar: [SETUP.md](SETUP.md), seção 14):
- Pacote `senpai_backend.privacidade` (`termos`, `servico`, `tutela`, `erros`) e rotas `api/rotas/privacidade.py` (9 rotas): `GET /termos`, os consentimentos do titular em `/dojos/{id}/consentimentos` e as rotas do responsável em `/responsaveis`.
- **Termos:** cinco textos (serviço e treino, para o titular e para o responsável; a declaração sobre terceiros) e um texto informativo para o menor, todos na versão `2026-12-16-rascunho`, marcados como rascunho sem validação jurídica (N8). O pedido de consentimento traz a versão; outra versão responde `termo-desatualizado`.
- **Consentimentos:** por dojo, só do kendoca. Conceder de novo na mesma versão não muda nada (200); em outra situação, revoga o vigente e cria outro. O de treino só fica registrado: todo vídeo continua `bloqueado_treino`.
- **Vídeo:** criar o vídeo exige o consentimento de serviço vigente no dojo (`consentimento-ausente`) e `declaracao_terceiros` com a versão vigente. O vídeo guarda `consentimento_id` e `versao_declaracao_terceiros`.
- **Menor:** o cadastro exige `responsavel_email` (outro e-mail, válido). Depois da confirmação do e-mail do menor, a conta fica `pendente_responsavel` e o responsável recebe o link (7 dias); o login do menor responde `aguardando-responsavel` e reenvia o link se ele venceu. A confirmação exige uma conta adulta, com a sessão completa (MFA), do e-mail indicado. O responsável lista os menores, vê o perfil, os vínculos ativos e os consentimentos, e concede ou revoga. Revogar o serviço suspende a conta do menor (`suspensa_responsavel`, com as sessões encerradas); conceder de novo a reativa. Uma suspensão da administração não muda com essas ações.
- **Maioridade:** o responsável perde o acesso quando o menor atinge a idade mínima; no login seguinte do menor, o vínculo termina e a conta deixa de depender do responsável (`privacidade.tutela_encerrada`).
- **T9:** `python -m senpai_backend admin data-nascimento --email <e-mail> --data AAAA-MM-DD`, com o usuário dono. Não transforma um adulto em menor; se o menor passa a adulto, a tutela termina. `PATCH /me` continua corrigindo nome e graduação.
- Revisão `5e7a9c1d3f40`: `usuario.situacao` ganha `pendente_responsavel` e `suspensa_responsavel`; `consentimento` ganha `versao_termo` (obrigatória) e um só vigente por titular, dojo e finalidade; `video` ganha `versao_declaracao_terceiros`; tabela `responsavel` (da conta, sem RLS, como as da identidade; o `senpai_app` não apaga); função `app.dojos_do_menor`, SECURITY DEFINER, que só devolve os dojos do menor ao responsável confirmado. A revisão para se já houver consentimentos; o downgrade, se houver dado que ele perderia.
- Auditoria: `consentimento.concedido`, `consentimento.revogado`, `identidade.responsavel_convidado`, `responsavel.confirmado`, `responsavel.menor_lido`, `privacidade.conta_suspensa`, `privacidade.conta_reativada`, `privacidade.tutela_encerrada` e `plataforma.data_nascimento_corrigida`. Nunca e-mail, nome, data de nascimento ou token.
- Os nomes do mapa de endpoints mudaram: os consentimentos ficaram sob o dojo (`/dojos/{id}/consentimentos`), porque são por dojo; o responsável usa `/responsaveis/...` no lugar de `POST /responsaveis/consentir`.

**Feito na F06-07c2** (observado; como usar: [SETUP.md](SETUP.md), seção 14; recomendações P1 a P5 aprovadas em 2026-12-16):
- Módulos `privacidade.conta` (pedido, lista e URL da exportação) e `privacidade.trabalho` (montagem do ZIP e exclusão no trabalhador); rotas `api/rotas/conta.py` (8 rotas) e `POST /auth/exclusao/cancelar`.
- **Exportação (T8):** `POST /me/exportacao` (`{"incluir_midia": false}`) cria uma tarefa da conta na mesma fila, sem dojo, e uma linha em `exportacao`; uma aberta por titular e quem pede (`exportacao-em-andamento`). O trabalhador age como o titular, percorre os dojos dele (fora o técnico do legado) e grava um ZIP cifrado em `contas/{titular}/exportacoes/{id}`: `dados/*.json` (perfil, pedido de responsável sem o e-mail, dojos, vínculos, consentimentos, compartilhamentos, sessões, vídeos, keypoints, análises, eventos, avaliações, revisões recebidas, metas e pareceres, sem o caminho interno do armazenamento), `midia/` com os vídeos e os keypoints decifrados, se pedidos, e `manifesto.json` com as contagens e a mídia indisponível. `GET /me/exportacoes` lista; `GET /me/exportacoes/{id}/url` dá a URL de 5 minutos, servida como anexo. O arquivo vale 7 dias; `objetos limpar` apaga o vencido. As tarefas da conta não contam no limite de 3 análises abertas.
- **Exclusão (T10):** `POST /me/exclusao` com `{"senha", "codigo"}` (código do MFA ou de recuperação), com o limite de tentativas da conta. A conta fica `exclusao_pendente` na hora, as sessões terminam, o cookie é apagado e o login responde `exclusao-pendente`. O e-mail traz o link de cancelamento (7 dias): `POST /auth/exclusao/cancelar` devolve a situação anterior, enquanto a tarefa não começou (`exclusao-em-execucao` depois). Passado o prazo, o trabalhador apaga os arquivos (vídeos, temporários, keypoints e exportações) e chama `app.excluir_titular`, que apaga os dados do titular e anonimiza a linha do usuário (`excluida-{id}@excluida.invalid`, "Conta excluída", sem graduação, nascimento 1900-01-01, situação `excluida`); o e-mail fica livre para um cadastro novo.
- **P1:** metas, pareceres, revisões e atividades que a pessoa escreveu sobre outras ficam, com o autor "Conta excluída". **P2:** o único gestor ativo de um dojo não pede a exclusão (`ultimo-gestor`); gestor com exclusão agendada não conta como gestor, também ao sair de um dojo. **P3:** a exclusão tira o papel de administrador da plataforma. **P4:** o envio de keypoints passa a exigir o consentimento de serviço vigente, como o de vídeo. **P5:** sem mudança no e-mail ao responsável, no responsável único e no consentimento depois da maioridade.
- **Responsável:** as mesmas rotas em `/responsaveis/menores/{id}/exportacao`, `.../exportacoes`, `.../exportacoes/{eid}/url` e `.../exclusao`; a exclusão do menor exige a senha e o MFA do responsável, e o link de cancelamento vai para ele. A exclusão do responsável encerra o vínculo com os outros menores, sem o e-mail dele.
- Revisão `7c2e4a9b1d60`: `usuario.situacao` ganha `exclusao_pendente` e `excluida`; o token ganha a finalidade `cancelar_exclusao`; `tarefa` ganha os tipos `exportacao` e `exclusao`, `titular_id`, `dojo_id` nulo só nelas e a política que as mostra a quem pediu e ao titular; tabela `exportacao` (da conta, sem RLS; o `senpai_app` não apaga); funções `app.dojos_do_titular`, `app.unico_gestor`, `app.conferir_exclusao`, `app.arquivos_do_titular` e `app.excluir_titular` (SECURITY DEFINER; as da exclusão exigem o titular declarado, em `exclusao_pendente`, com a tarefa de exclusão em execução). O downgrade para se houver dado que ele perderia.
- Auditoria: `privacidade.exportacao_solicitada`, `privacidade.exportacao_concluida`, `privacidade.exportacao_baixada`, `exportacao.apagada`, `identidade.reautenticacao_recusada`, `identidade.exclusao_solicitada`, `identidade.exclusao_cancelada`, `privacidade.conta_excluida`, `exportacao.falhou` e `exclusao.falhou`. Só IDs; a auditoria antiga fica, com os IDs da conta excluída.
- Os nomes do mapa de endpoints mudaram: `GET /me/exportacoes` e `GET /me/exportacoes/{id}/url` se juntaram a `POST /me/exportacao`; o cancelamento ficou em `POST /auth/exclusao/cancelar`, sem sessão, pelo token do e-mail.

**Pendente:** as cópias de segurança guardam os dados excluídos até a rotação delas (ainda não há política de backup do volume: F09/F10); uma exclusão que falhe de vez (`exclusao.falhou`) deixa a conta em `exclusao_pendente` e precisa da operação; o menor cujo responsável foi excluído continua com os consentimentos concedidos por ele e sem responsável vigente (desde a F06-08b, a conta fica `suspensa_responsavel`, U8 e V7; falta o fluxo de novo responsável); `features_ref` não tem arquivo no armazenamento novo, então a exclusão apaga só as linhas; a exportação usa o tempo máximo da tarefa (30 min), o que limita mídia muito grande; os termos continuam rascunho; o e-mail ao responsável não diz o nome do menor, e não há uma prévia antes da confirmação; um menor tem um só responsável; a recusa de login `aguardando-responsavel` não fica na auditoria; a pessoa que recebeu não pode recusar o compartilhamento, só o titular revoga; paginação por instante nas outras listas (sessões, histórico, revisões recebidas), que pode pular itens criados no mesmo instante.

### F06-08: decisões do responsável (2026-12-16)

| # | Decisão |
| --- | --- |
| U1 | `pip-audit` e `bandit` como ferramentas de desenvolvimento e CI, com versão fixa depois de verificar a licença |
| U2 | O `pip-audit` consulta uma base pública de vulnerabilidades, só com nomes e versões dos pacotes |
| U3 | Lista local de senhas vazadas, versionada com SHA-256, de fonte pública com licença verificada (SecLists, MIT); não a API do Have I Been Pwned |
| U4 | No máximo 50 convites pendentes por dojo e 20 convites por hora por pessoa; acima disso, 429 `limite-convites` |
| U5 | Swagger só com `SENPAI_API_DOCS=1`; o `openapi.json` continua servido |
| U6 | Testar o "Try it out" com o cookie `Secure` em `http://127.0.0.1` no Chrome e no Firefox |
| U7 | Suspensão de contas pela API (sessão com MFA, motivo de uma lista fechada, auditoria; o administrador não suspende a si mesmo) e pela linha de comando (F06-08b) |
| U8 | O menor cujo responsável foi excluído fica `suspensa_responsavel` (F06-08b) |
| U9 | Carga sem metas: o relatório traz o medido como linha de base; as metas ficam para a F11 (F06-08c) |
| U10 | Achado que mude comportamento ou contrato vira proposta própria |

Achados das ferramentas, decididos no mesmo dia:

| # | Decisão |
| --- | --- |
| D1 | `starlette` 0.52.1 → 1.10.0, mantendo o FastAPI 0.163.2 |
| D2 | `setuptools` 78.1.0 → 84.1.0 |
| D3 | `pillow`, `filelock` e `protobuf`, só no ambiente de referência: sem troca, com o risco aceito e registrado |
| D4 | Job de segurança no CI, que falha com qualquer achado; vira check obrigatório depois de 1 ou 2 PRs estáveis |

**Feito na F06-08a (#124, PR #125):**

- Revisão em [F06-seguranca.md](F06-seguranca.md): ferramentas, dependências, análise estática, revisão manual e achados pendentes (S1 a S7).
- `pip-audit` 2.10.1 e `bandit` 1.9.4 no lockfile novo `requirements/seguranca-py311-linux.txt`, fora da imagem da API.
- Job `segurança (pip-audit, bandit e npm audit)` no CI.
- Dependências: `starlette` 1.10.0 e `setuptools` 84.1.0 nos dois lockfiles.
- Lista de senhas vazadas no cadastro e na recuperação: 46.146 senhas de 12 a 128 caracteres, com o SHA-256 conferido. `SENPAI_SENHAS_VAZADAS=0` desliga.
- Limite de convites:
  - 429 `limite-convites`, com `Retry-After` no limite por hora;
  - registro `convite.limite` na auditoria;
  - `SENPAI_CONVITES_PENDENTES_MAX` e `SENPAI_CONVITES_POR_HORA`.
- Swagger desligado por padrão (`SENPAI_API_DOCS`).

**Pendente:**

- os achados S1 a S7 de [F06-seguranca.md](F06-seguranca.md), cada um com proposta própria;
- tornar o job de segurança obrigatório no `main`.

Recomendações da F06-08b, aprovadas em 2026-12-16:

| # | Decisão |
| --- | --- |
| V1 | `GET /admin/dojos`, só para o administrador: metadados de cada dojo, contagens de membros ativos por papel e de convites pendentes, sem nomes nem e-mails. Função `app.dojos_da_plataforma` (SECURITY DEFINER), 50 por página (até 100), do mais novo para o mais antigo, sem o dojo técnico do legado |
| V2 | `POST /admin/usuarios/{id}/suspender`, com `motivo` de uma lista fechada (`seguranca`, `uso_indevido`, `pedido_do_titular`), e `POST /admin/usuarios/{id}/reativar` |
| V3 | Tabela `suspensao` (quem, motivo, quando, quem reativou e quando) e auditoria `plataforma.conta_suspensa` e `plataforma.conta_reativada` |
| V4 | Só `ativa` → `suspensa` e `suspensa` → `ativa`; o resto responde 409 `situacao-incompativel`. Pela API, ninguém suspende a si mesmo nem outro administrador (403 `sem-permissao`). A `suspensa_responsavel` continua decisão do responsável |
| V5 | A suspensão encerra todas as sessões; dados, compartilhamentos e tarefas na fila ficam. Sem reautenticação |
| V6 | Linha de comando: `admin suspender --email --motivo` e `admin reativar --email`, também para administradores |
| V7 | U8: o menor cujo responsável exclui a conta fica `suspensa_responsavel` (sessões encerradas, auditoria). Volta a `ativa` na maioridade, no login, mesmo sem vínculo, ou pela linha de comando. O fluxo de novo responsável fica para proposta própria |
| V8 | Teste de autorização em massa gerado do OpenAPI: cada operação com nove personas, contra uma tabela versionada no repositório; operação sem linha, ou linha sem operação, falha o teste |
| V9 | [F06-matriz-autorizacao.md](F06-matriz-autorizacao.md) gerado da mesma tabela e conferido por teste; a matriz proposta abaixo aponta para ele, com as divergências conhecidas |

**Feito na F06-08b (#126, PR #127):**

- Revisão `9d4b2f7a6c18`:
  - tabela `suspensao`, da conta, sem RLS; uma suspensão aberta por conta; o `senpai_app` não apaga;
  - função `app.dojos_da_plataforma`, que recusa quem não é administrador;
  - `app.excluir_titular` passa a suspender o menor do titular e a apagar as suspensões dele.
- Rotas `/api/v1/admin` (V1, V2, V4 e V5) e comandos `admin suspender` e `admin reativar` (V6).
- Menor sem responsável (V7): suspenso na exclusão do responsável; reativado na maioridade, no login, ou pela linha de comando.
- Teste de autorização em massa (V8): 78 operações × 9 personas, em `apps/backend/tests/test_autorizacao.py`, com a tabela em `tests/matriz_autorizacao.py`. Não achou acesso indevido; as divergências da matriz proposta já eram decisões registradas.
- [F06-matriz-autorizacao.md](F06-matriz-autorizacao.md), gerado e conferido (V9).

**Pendente:**

- o fluxo de novo responsável para o menor suspenso (V7), com proposta própria;
- ver os dados do menor pelas rotas do dojo, pelo responsável (divergência registrada na matriz);
- a lista de suspensões pela API (hoje, só no banco e na auditoria).

Recomendações da F06-08c, aprovadas em 2026-12-16:

| # | Decisão |
| --- | --- |
| W1 | Ferramenta própria em `tools/carga/carga.py`, com `httpx`, `asyncio` e `websockets`, sem dependência nova |
| W2 | Alvo: o Compose local (`senpai_api` na porta 8080, um `senpai_worker`, `senpai_db`), sem mudar a configuração; o equipamento fica registrado |
| W3 | Cenários: leitura autenticada misturada; 20 logins seguidos; 40 análises de 4 kendocas, até 3 abertas por pessoa; 10 e depois 50 conexões WebSocket mantidas por 60 s |
| W4 | Níveis de 1, 10 e 50 conexões; aquecimento de 15 s, descartado; 3 repetições de 60 s; pausa de 10 s |
| W5 | p50, p95 e p99, req/s, falhas por status e código, CPU e memória do `docker stats` a cada 2 s. Resultados brutos fora do repositório, em `D:\Projetos\Senpai-MS\test-runs\carga_<data>\`. Sem metas (U9) |
| W6 | 7 contas sintéticas `demo-f0608c-*` (1 administrador, 1 gestor, 1 professor e 4 kendocas). Os dados ficam no `senpai_db`; nada é apagado |
| W7 | Este relatório de aceite ([F06-relatorio-aceite.md](F06-relatorio-aceite.md)) e o [ADR 0010](adr/0010-backend-e-apis.md); o checklist do ROADMAP só é marcado com o aceite do responsável |
| W8 | Testes da estatística da ferramenta em `tools/carga/tests`, no job `tools/model` do CI; a carga não roda no CI |

**Feito na F06-08c (#128, PR #129):**

- Ferramenta [tools/carga](../tools/carga/README.md), com os 4 cenários, o `docker stats` e o resumo em JSON e Markdown.
- Linha de base medida e registrada na seção 3.4 do [relatório de aceite](F06-relatorio-aceite.md).
- [ADR 0010](adr/0010-backend-e-apis.md), com as decisões da fase.

**Pendente:** o achado C1: com 50 conexões, o pool de conexões do SQLAlchemy esgota e a API responde 500 depois de 30 s. A correção pede proposta própria (U10).

### Correção do achado C1 (#131): decisões do responsável (2026-12-16, depois do aceite da F06)

**Causa** (inferida do código; a carga depois da correção e o teste de regressão são coerentes com ela):
- O `autenticar` lia a sessão com `FOR UPDATE` e segurava o lock até o commit, no fim da requisição.
- As requisições da mesma conta esperavam o lock ocupando uma conexão e uma thread do Starlette. Quem tinha o lock não conseguia thread para a etapa seguinte, e nada andava até o pool desistir.
- Mesmo sem o lock, o travamento voltaria com cerca de 55 requisições, porque a sessão do banco fica com a conexão entre as etapas do threadpool.

| # | Decisão |
| --- | --- |
| X1 | A sessão completa é lida sem `FOR UPDATE`, no HTTP e no WebSocket. A pré-sessão do MFA mantém o lock: ele protege o contador de tentativas e a troca pela sessão completa |
| X2 | O `ultimo_uso_em` só é gravado se tiver mais de 60 s, por um `UPDATE` condicional com `SKIP LOCKED`, que nunca espera. A inatividade conta com até 60 s de folga |
| X3 | Uma revogação, suspensão ou exclusão gravada durante uma requisição já autenticada vale a partir da requisição seguinte |
| X4 | Limite de admissão: no máximo `SENPAI_API_CONEXOES_DB` requisições (padrão 20, de 2 a 80) usam o banco ao mesmo tempo, com espera assíncrona; as consultas do WebSocket entram no mesmo limite. O pool da API tem exatamente esse tamanho, sem conexões extras. Depois de 10 s de espera, 503 `servidor-ocupado` com `Retry-After: 1`. O `/health` fica de fora; o trabalhador não muda |
| X5 | Se o pool ainda assim esgotar (10 s), 503 `servidor-ocupado`, e não 500 `erro-interno` |
| X6 | Testes automatizados e nova execução da carga, com os níveis 1, 10, 50 e 100 |

**Feito (#131):**

- `identidade/servico.py` (X1 a X3); `api/admissao.py`, `api/app.py`, `api/config.py`, `db.py` e `api/rotas/ws.py` (X4); `api/erros.py` (X5). Código de erro novo no contrato: `servidor-ocupado`.
- Variável `SENPAI_API_CONEXOES_DB` no `.env.example` e no Compose.
- **Testes:**
  - a sessão completa não trava a linha;
  - o registro de uso não espera;
  - a pré-sessão continua travando;
  - limite de admissão e 503;
  - WebSocket sem vaga;
  - pool da API;
  - regressão pelo uvicorn: 60 requisições simultâneas da mesma sessão, com pool de 20. Sem o middleware de admissão, esse teste falha.
- **Carga** (2026-12-16, das 15:51 às 16:09, Compose local, parâmetros da W4; resultados em `D:\Projetos\Senpai-MS\test-runs\carga_c1_20261216_155113\`):

| Conexões | req/s | p50 (ms) | p95 (ms) | Falhas | Antes da correção |
| --- | --- | --- | --- | --- | --- |
| 1 | 28,8 a 29,4 | 33,7 a 34,8 | 47,3 a 48,5 | 0 | 26,4 a 28,5 req/s; 1 falha |
| 10 | 73,1 a 73,9 | 133,4 a 134,7 | 175,2 a 176,2 | 0 | 66,2 a 69,5 req/s; p95 de cerca de 295 ms |
| 50 | 77,6 a 78,7 | 628,6 a 641,5 | 770,7 a 787,1 | 0 | 6,5 a 29,4 req/s; 118 respostas 500 |
| 100 | 70,5 a 78,0 | 1.285,7 a 1.316,1 | 1.440,6 a 2.142,4 | 0 | não medido |

  - Nenhuma resposta 500 nem 503 em nenhum cenário. Os logs da API só têm status 200, 201 e 202.
  - Com 50 e 100 conexões, a API fica limitada pela CPU (cerca de 135% de p50, um processo), e a latência cresce com a fila.
  - Com 100 conexões, a primeira repetição teve p99 de 5,0 s e máximo de 10,4 s; as outras duas, máximo abaixo de 3,5 s.
  - Login: p50 de 73 ms, 0 falhas. Fila: 40 de 40 concluídas. WebSocket: 10 de 10 e 50 de 50 vivas no fim.
  - Os logs foram conferidos contra os 118 segredos da execução: 0 encontrados. O arquivo de segredos foi apagado.
  - A execução criou mais 7 contas `demo-f0608c-*` (21 no total); nada foi apagado. O legado continua com 6.255 registros.

## Papéis

| Papel | Quem é | Observação |
| --- | --- | --- |
| **Administrador** | Opera a plataforma (dojos, suspensões, auditoria) | Não vê conteúdo privado de sessões. Desde a F06-04, é papel da plataforma (`administrador_plataforma`), concedido só pela linha de comando (Q1) |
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
| --- | --- | --- |
| Sistema | `GET /health`, `GET /ready` (sem autenticação, sem dados) | F06-02 |
| Identidade | `POST /auth/cadastro`, `POST /auth/email/confirmar`, `POST /auth/login`, `POST /auth/mfa/verificar`, `POST /auth/mfa/configurar`, `POST /auth/mfa/ativar`, `POST /auth/recuperacao`, `POST /auth/recuperacao/concluir`, `POST /auth/logout`, `GET /auth/sessoes`, `DELETE /auth/sessoes/{id}` | F06-03 |
| Perfil | `GET /me`, `PATCH /me` | F06-03 |
| Dojos | `POST /dojos`, `GET /dojos/{id}`, `PATCH /dojos/{id}` | F06-04 |
| Convites e vínculos | `POST /dojos/{id}/convites`, `GET /dojos/{id}/convites`, `DELETE /dojos/{id}/convites/{convite_id}`, `POST /convites/aceitar`, `GET /dojos/{id}/membros`, `PATCH /dojos/{id}/vinculos/{vinculo_id}`, `DELETE /dojos/{id}/vinculos/{vinculo_id}` | F06-04 |
| Sessões, vídeos e keypoints | `POST /dojos/{id}/sessoes`, `GET /dojos/{id}/sessoes/{sessao_id}`, `POST /dojos/{id}/sessoes/{sessao_id}/videos` (devolve URL temporária de envio), `POST /dojos/{id}/videos/{video_id}/concluir` (confere SHA-256), `GET /dojos/{id}/videos/{video_id}/url` (URL temporária de leitura), `DELETE /dojos/{id}/videos/{video_id}`, `POST /dojos/{id}/sessoes/{sessao_id}/poses` | F06-05 |
| Objetos | `PUT /objetos/{token}` (envio), `GET /objetos/{token}` (leitura, com `Range`) | F06-05 |
| Tarefas | `GET /dojos/{id}/tarefas/{tarefa_id}`, `POST /dojos/{id}/tarefas/{tarefa_id}/cancelar`, `WS /ws` (progresso) | F06-06 |
| Sessões e análises | `GET /dojos/{id}/sessoes` (listagem das próprias), `POST /dojos/{id}/sessoes/{sessao_id}/analises` (com `Idempotency-Key`), `GET /dojos/{id}/analises/{analise_id}`, `GET /dojos/{id}/analises/{analise_id}/eventos`; criar e ver a própria sessão entraram na F06-05 (R1) | F06-06 |
| Compartilhamento | `POST /dojos/{id}/compartilhamentos`, `GET /dojos/{id}/compartilhamentos` (os concedidos), `GET /dojos/{id}/compartilhamentos/recebidos`, `DELETE /dojos/{id}/compartilhamentos/{compartilhamento_id}` (revoga, sem apagar) | F06-07a |
| Revisão | `POST /dojos/{id}/eventos/{evento_id}/revisoes`, `GET /dojos/{id}/eventos/{evento_id}/revisoes`, `GET /dojos/{id}/revisoes/recebidas` | F06-07a (ponto 3 da F06-06) |
| Histórico | `GET /dojos/{id}/historico` (o próprio; o de outro kendoca com `kendoca_id`, pelo compartilhamento da F06-07a); filtros `esquema`, `desde` e `ate`, paginação `antes` e `antes_id` e as notas do treino desde a F07-07a | F06-06 |
| Ensino | `POST /dojos/{id}/atividades`, `GET /dojos/{id}/atividades`, `DELETE /dojos/{id}/atividades/{atividade_id}` (cancela), `POST /dojos/{id}/kendocas/{kendoca_id}/metas`, `GET /dojos/{id}/metas` (`kendoca_id` opcional), `PATCH /dojos/{id}/metas/{meta_id}` (situação), `POST /dojos/{id}/kendocas/{kendoca_id}/pareceres`, `GET /dojos/{id}/pareceres` (`kendoca_id` opcional) | F06-07b |
| Privacidade | `GET /termos`, `POST /dojos/{id}/consentimentos`, `GET /dojos/{id}/consentimentos`, `DELETE /dojos/{id}/consentimentos/{consentimento_id}`, `POST /responsaveis/confirmar`, `GET /responsaveis/menores`, `GET /responsaveis/menores/{menor_id}`, `POST /responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos`, `DELETE /responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos/{consentimento_id}`; o compartilhamento ficou sob o dojo (F06-07a) | F06-07c1 |
| Exportação e exclusão | `POST /me/exportacao`, `GET /me/exportacoes`, `GET /me/exportacoes/{exportacao_id}/url`, `POST /me/exclusao`, `POST /auth/exclusao/cancelar`; pelo menor, `POST /responsaveis/menores/{menor_id}/exportacao`, `GET .../exportacoes`, `GET .../exportacoes/{exportacao_id}/url` e `POST .../exclusao` | F06-07c2 |
| Auditoria | `GET /admin/auditoria`, só do administrador (metadados com nomes; filtros por período, grupo, ação, dojo e pessoa; paginação `antes` e `antes_id`). A `GET /dojos/{id}/auditoria`, da F06-07a, saiu na #281 | #281 |
| Perfis e permissões | `GET` e `POST /admin/perfis`, `PATCH` e `DELETE /admin/perfis/{id}` e `PUT /admin/perfis/{id}/permissoes/{permissao}`, só do administrador; `GET /dojos/{id}/perfis`, os que a pessoa pode atribuir (PC1 a PC12 e PD1 a PD10, [ADR 0010](adr/0010-backend-e-apis.md)) | #281 |

## Matriz de permissões (proposta)

A matriz conferida na API, operação por operação, está em [F06-matriz-autorizacao.md](F06-matriz-autorizacao.md) (F06-08b, V9), com as divergências conhecidas desta proposta.

Legenda:
- **S:** sim.
- **N:** não.
- **próprio:** só os próprios dados.
- **autorizado:** só de kendocas que compartilharam com quem pede.
- **menor:** só os dados do menor sob sua responsabilidade.

Todas as linhas valem só dentro do dojo do vínculo ativo, exceto identidade e perfil.

| Ação | Administrador | Gestor | Professor | Kendoca | Responsável | Sem vínculo |
| --- | --- | --- | --- | --- | --- | --- |
| Identidade, MFA e sessões | próprio | próprio | próprio | próprio | próprio | próprio |
| Ver e editar perfil | próprio | próprio | próprio | próprio | próprio e menor | próprio |
| Criar dojo | S | N | N | N | N | N |
| Editar dados do dojo | S | S | N | N | N | N |
| Convidar e gerir vínculos e papéis | S | S | convidar kendocas | N | N | N |
| Aceitar convite para o próprio e-mail | S | S | S | S | S | S |
| Listar membros do dojo | S (metadados e situação da conta, desde a F07-07d) | S (metadados) | S (nomes e graduações) | N | N | N |
| Criar sessão e enviar vídeo e pose | N | N | N | próprio | N | N |
| Ver sessões, análises e eventos | N | autorizado | autorizado | próprio | menor | N |
| Revisar evento | N | N | autorizado | N | N | N |
| Criar atividade do dojo | N | S | S | N | N | N |
| Criar meta, avaliação e feedback | N | N | autorizado | N | N | N |
| Ver metas, avaliações e histórico | N | autorizado | autorizado | próprio | menor | N |
| Compartilhar e revogar | N | N | N | próprio | menor | N |
| Consentimentos (serviço e treino) | próprio | próprio | próprio | próprio | menor | próprio |
| Exportar e excluir dados | próprio | próprio | próprio | próprio | menor | próprio |
| Ver auditoria do dojo (sem conteúdo) | S | N | N | N | N | N |
| Acessar o dojo técnico do legado | N | N | N | N | N | N |

Pontos a fechar nas etapas, com proposta:
- **Criação de dojo:** fechado na F06-04: só o administrador (Q5).
- **Administrador:** fechado na F06-04: papel da plataforma (Q1).
- **Professor em mais de um dojo:** fechado na F06-04: permitido; só o kendoca fica limitado a um dojo (Q7).
- **Consentimentos e responsável:** na F06-07c1, os consentimentos ficaram por dojo e só do kendoca, porque só ele envia vídeo; os do menor, só pelo responsável. O responsável vê o perfil, os vínculos e os consentimentos do menor; ver as sessões, análises e metas do menor pelas rotas de sempre ficou para outra etapa (respostas de 2026-12-16).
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
- **Cifra dos objetos (F06-05, R6):** perder a `SENPAI_CHAVE_SEGREDOS` torna ilegíveis todos os vídeos e keypoints. A chave vai no backup, separada do backup da pasta. A cifra em blocos é código de segurança nosso, sobre o AES-GCM da `cryptography`; entra na revisão de segurança da F06-08.
