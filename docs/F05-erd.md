# F05: ERD inicial

- **Etapa:** F05-01 (#86), dentro da #85.
- **Situação:** implementado na F05-03 (#90), revisão `d47c711ce662` do Alembic; a identidade entrou na F06-03 (#108), revisão `087507b56aad` (seção 1a). A fonte da verdade são os modelos em `apps/backend/src/senpai_backend/models/` e a revisão; este documento os resume.
- **Decisões aplicadas:** G1 a G7 e I1 a I6, em [F05-banco-migracao.md](F05-banco-migracao.md).
- **Schemas** (I1): `app` para o domínio e `legado` para a importação.

Convenções:
- **Chaves:** UUID em toda tabela.
- **Tenant:** toda linha com dado de dojo tem `dojo_id`.
- **Datas:** `timestamptz`. As do legado sem fuso são lidas como America/Sao_Paulo (L4).
- **Enumerações:** `text` com `CHECK`.
- **Documentos originais:** em `jsonb`.

## 1. Domínio do produto

```mermaid
erDiagram
    DOJO ||--o{ VINCULO_DOJO : tem
    USUARIO ||--o{ VINCULO_DOJO : tem
    DOJO ||--o{ SESSAO_ANALISE : tem
    SESSAO_ANALISE ||--o{ VIDEO : tem
    SESSAO_ANALISE ||--o{ ANALISE : tem
    VIDEO ||--o{ ANALISE : "analisado em"
    ANALISE ||--o| ANALISE : substitui
    POSE_REF ||--o{ ANALISE : "analisados em (F06-06)"
    SESSAO_ANALISE ||--o{ POSE_REF : "keypoints da sessão (F06-05)"
    VIDEO |o--o{ POSE_REF : "keypoints do vídeo (F06-05)"
    VIDEO ||--o{ FEATURES_REF : "features em"
    ANALISE ||--o{ EVENTO : tem
    EVENTO ||--o{ AVALIACAO : tem
    PERFIL_REGRA_VERSAO ||--o{ AVALIACAO : "aplicado em"
    PERFIL_REGRA_VERSAO ||--o{ ANALISE : "aplicado em"
    AVALIACAO ||--o{ REVISAO : "revisada em"
    USUARIO ||--o{ REVISAO : faz
    USUARIO ||--o{ CONSENTIMENTO : concede
    VIDEO }o--o| CONSENTIMENTO : "coberto por"
    DOJO ||--o{ AUDITORIA : registra
    USUARIO ||--o{ TAREFA : solicita
    DOJO ||--o{ TAREFA : "fila (F06-06)"
    TAREFA |o--o| ANALISE : "resultado"
    USUARIO ||--o{ COMPARTILHAMENTO : "concede (titular, F06-07a)"
    USUARIO ||--o{ COMPARTILHAMENTO : "recebe (destinatário)"
    DOJO ||--o{ COMPARTILHAMENTO : "no dojo"
    DOJO ||--o{ ATIVIDADE : "atividades (F06-07b)"
    USUARIO ||--o{ META : "aluno e professor"
    USUARIO ||--o{ PARECER : "aluno e autor"
    SESSAO_ANALISE |o--o{ PARECER : "sobre a sessão"
    ANALISE |o--o{ PARECER : "sobre a análise"
    USUARIO ||--o{ RESPONSAVEL : "menor e responsável (F06-07c1)"

    DOJO {
        uuid id PK
        text nome
        text tipo "real | tecnico_legado (G1)"
        bool privado
        bool somente_leitura "tecnico_legado: sempre privado e somente leitura"
        timestamptz criado_em
    }
    USUARIO {
        uuid id PK
        text email "único, em minúsculas"
        text nome
        text graduacao
        date data_nascimento "F06-03"
        text situacao "pendente_email | pendente_responsavel | ativa | suspensa | suspensa_responsavel | exclusao_pendente | excluida (F06-03, F06-07c1, F06-07c2)"
        timestamptz email_confirmado_em "F06-03"
        timestamptz criado_em
        timestamptz atualizado_em "F06-03"
    }
    VINCULO_DOJO {
        uuid id PK
        uuid usuario_id FK
        uuid dojo_id FK
        text papel "gestor | professor | kendoca (F06-04)"
        text situacao "pendente | ativo | encerrado"
        timestamptz encerrado_em
    }
    SESSAO_ANALISE {
        uuid id PK
        uuid dojo_id FK
        text tipo "luta | treino"
        uuid criada_por FK
        timestamptz inicio
    }
    VIDEO {
        uuid id PK
        uuid dojo_id FK
        uuid sessao_id FK
        text sha256
        bigint tamanho_bytes "F06-05"
        text tipo_midia "video/mp4 | video/webm (F06-05)"
        text situacao "pendente | disponivel | descartado | expirado (F06-05)"
        int largura
        int altura
        numeric fps "fps real (ADR 0001)"
        text origem "proprio | internet | legado"
        text licenca
        bool bloqueado_treino "internet: sempre true (ADR 0003)"
        uuid consentimento_id FK "de serviço, no envio (F06-07c1)"
        text versao_declaracao_terceiros "F06-07c1"
        text storage_ref "só com o vídeo disponível (ADR 0003; F06-05)"
        timestamptz enviado_em "F06-05"
        timestamptz descartado_em
    }
    ANALISE {
        uuid id PK
        uuid dojo_id FK
        uuid sessao_id FK
        uuid video_id FK
        uuid pose_id FK "keypoints analisados (F06-06)"
        text esquema "match-analysis.v1 | training-analysis.v1 (G7)"
        text modelo_sha256
        uuid perfil_id FK
        jsonb documento
        uuid substitui_id FK "reprocessamento sem sobrescrita"
        timestamptz criada_em
    }
    POSE_REF {
        uuid id PK
        uuid sessao_id FK "F06-05"
        uuid video_id FK "opcional (F06-05)"
        text storage_ref "keypoints completos no armazenamento (G5)"
        text sha256 "do NDJSON sem compressão"
        int quadros
        text modelo_sha256 "pesos do modelo (F06-05)"
    }
    FEATURES_REF {
        uuid id PK
        uuid video_id FK
        text envelope "feature-envelope.v1 (G7); gravação na F06"
        text key_digest "único por vídeo"
        text storage_ref
        text sha256
    }
    EVENTO {
        uuid id PK
        uuid analise_id FK
        text tipo "golpe, sonkyo, ..."
        int quadro
        numeric instante_ms
        jsonb dados
    }
    AVALIACAO {
        uuid id PK
        uuid evento_id FK
        uuid perfil_id FK
        text esquema "strike-evaluation.v2"
        text veredito "VALIDO | INVALIDO | INCONCLUSIVO"
        jsonb pilares
    }
    PERFIL_REGRA_VERSAO {
        uuid id PK
        text nome
        int versao
        jsonb parametros
        text aprovador
        date aprovado_em
    }
    REVISAO {
        uuid id PK
        uuid avaliacao_id FK
        uuid revisor_id FK
        text decisao "confirma | discorda | falso_positivo"
        text veredito "só com discorda"
        text graduacao_revisor "no momento da revisão"
        text notas "até 2000"
        timestamptz criada_em
    }
    ATIVIDADE {
        uuid id PK
        uuid dojo_id FK
        uuid criada_por FK
        text titulo "1 a 200"
        text descricao "até 4000"
        date data
        timestamptz cancelada_em
    }
    META {
        uuid id PK
        uuid dojo_id FK
        uuid kendoca_id FK
        uuid professor_id FK
        text titulo
        text descricao
        date prazo
        text situacao "aberta | concluida | cancelada"
        timestamptz encerrada_em
    }
    PARECER {
        uuid id PK
        uuid dojo_id FK
        uuid kendoca_id FK
        uuid autor_id FK
        text tipo "avaliacao | feedback"
        text texto "1 a 4000"
        uuid sessao_id FK "ou analise_id, nunca os dois"
        uuid analise_id FK
    }
    COMPARTILHAMENTO {
        uuid id PK
        uuid dojo_id FK
        uuid titular_id FK
        uuid destinatario_id FK
        bool videos
        timestamptz concedido_em
        timestamptz revogado_em
    }
    CONSENTIMENTO {
        uuid id PK
        uuid dojo_id FK
        uuid titular_id FK
        text finalidade "servico | treino (separados, PR-05)"
        uuid responsavel_id FK "menor de idade"
        text versao_termo "F06-07c1"
        timestamptz concedido_em
        timestamptz revogado_em
    }
    AUDITORIA {
        uuid id PK
        uuid dojo_id FK "nulo fora de um dojo"
        uuid ator_id FK "nulo para o sistema"
        text acao
        text alvo_tipo
        uuid alvo_id
        timestamptz em "sem conteúdo privado"
    }
```

- **Tenant:** toda tabela do domínio com dado de dojo tem `dojo_id NOT NULL` (omitido no diagrama); só a `auditoria` aceita nulo. O RLS entra na F06 (I5).
- **Revisões humanas:** preservam a avaliação original (PR-04): a revisão é uma linha nova, e a `avaliacao` não aceita `UPDATE` (trigger, I4).
- **Auditoria:** só inserção; `UPDATE`, `DELETE` e `TRUNCATE` são recusados (I4). A revisão `a6d1f8c37e25` (#281) acrescenta o índice `ix_auditoria_em` e a função `app.auditoria_da_plataforma` (SECURITY DEFINER), que lê a trilha toda só para o administrador da plataforma.
- **Reprocessamento:** cria outra `ANALISE` que aponta para a anterior (`substitui_id`), sem sobrescrever (PR-07).
- **Fora da F05:** as sessões de login (sessões revogáveis do PR-04) entraram na F06-03 (seção 1a).

## 1a. Identidade (F06-03)

Revisão `087507b56aad` (#108; decisões N1 e P2 em [F06-backend-apis.md](F06-backend-apis.md)). As tabelas são da conta, não de um dojo: não têm `dojo_id`.

```mermaid
erDiagram
    USUARIO ||--|| CREDENCIAL : tem
    USUARIO ||--o{ CODIGO_RECUPERACAO : tem
    USUARIO ||--o{ SESSAO_USUARIO : abre
    USUARIO ||--o{ TOKEN_USO_UNICO : recebe
    USUARIO ||--o{ CELULAR_CONFIAVEL : registra
    CELULAR_CONFIAVEL |o--o{ SESSAO_USUARIO : "abre ou é registrado por"

    CREDENCIAL {
        uuid usuario_id PK
        text senha_hash "argon2id"
        timestamptz senha_alterada_em
        bytea mfa_segredo_cifrado "AES-GCM; nulo até configurar"
        timestamptz mfa_ativado_em
        bigint mfa_ultimo_passo "TOTP: o mesmo passo não vale duas vezes"
    }
    CODIGO_RECUPERACAO {
        uuid id PK
        uuid usuario_id FK
        text codigo_hmac "HMAC-SHA256"
        timestamptz usado_em
    }
    SESSAO_USUARIO {
        uuid id PK
        uuid usuario_id FK
        text token_sha256 "único"
        text estado "pendente_mfa | ativa"
        int tentativas_mfa
        timestamptz ultimo_uso_em
        timestamptz expira_em
        timestamptz revogada_em
        text fator "codigo | recuperacao | celular; nulo antes de c4e8b2d95f17"
        uuid celular_id FK "nulo"
        text desafio "só na pré-sessão, uso único"
        timestamptz desafio_expira_em
    }
    CELULAR_CONFIAVEL {
        uuid id PK
        uuid usuario_id FK
        text nome
        bytea chave_publica "EC P-256, 91 bytes"
        timestamptz criado_em
        timestamptz ultimo_uso_em
        timestamptz expira_em
        timestamptz removido_em
    }
    TOKEN_USO_UNICO {
        uuid id PK
        uuid usuario_id FK
        text finalidade "confirmacao_email | recuperacao | cancelar_exclusao (F06-07c2)"
        text token_sha256 "único"
        timestamptz expira_em
        timestamptz usado_em
    }
    LIMITE_TENTATIVA {
        text chave PK "conta:<uuid> ou ip-*:<hmac>"
        timestamptz janela_inicio
        int contagem
    }
```

- **Sem segredo em claro:** o banco guarda hashes dos tokens e códigos, o hash argon2id da senha e o segredo do MFA cifrado. O IP só entra como HMAC.
- **Validade do MFA** (revisão `e7c1a94b2d60`, #316, [ADR 0010](adr/0010-backend-e-apis.md), adendo MFA-3): `navegador_confirmado` guarda o SHA-256 do cookie e a hora do código; `ajuste_identidade`, uma linha com o prazo, que só o administrador muda (RLS). `app.excluir_titular` apaga as confirmações do titular.
- **Celular confiável** (revisão `c4e8b2d95f17`, #287, [ADR 0011](adr/0011-autenticacao-cliente-movel.md)): só a chave pública. O `senpai_app` não apaga a linha; `app.excluir_titular` a apaga com a conta. O downgrade apaga os registros, e as pessoas voltam a usar o código.
- **Perfis de acesso** (revisão `d3a9f6b27c14`, #281, [ADR 0010](adr/0010-backend-e-apis.md)): `perfil_acesso` (nome, papel de origem, se é do sistema, arquivamento) e `perfil_permissao` (perfil, permissão, ligada, data da mudança). São da plataforma, sem `dojo_id`. Todos leem; só o administrador altera, e só `ligada` e `alterada_em`. Desde a revisão `f1c8a47d3e90`, o administrador também cria perfis e renomeia os criados; o arquivamento é só pela função `app.arquivar_perfil`, que confere o uso em todos os dojos. `app.uso_dos_perfis` conta pessoas e convites pendentes por perfil.

## 1b. Dojos, convites e RLS (F06-04)

Revisão `57a81cceaa61` (#110; decisões Q1 a Q7 em [F06-backend-apis.md](F06-backend-apis.md)).

```mermaid
erDiagram
    DOJO ||--o{ CONVITE : tem
    USUARIO ||--o{ CONVITE : "cria e aceita"
    USUARIO ||--o| ADMINISTRADOR_PLATAFORMA : "pode ser"

    CONVITE {
        uuid id PK
        uuid dojo_id FK
        text email "minúsculas"
        text papel "gestor | professor | kendoca"
        uuid perfil_id FK "nulo: o original do papel"
        text token_sha256 "único"
        uuid criado_por FK
        timestamptz expira_em "7 dias"
        timestamptz aceito_em
        uuid aceito_por FK
        timestamptz revogado_em
    }
    TAREFA {
        uuid id PK
        uuid dojo_id FK
        uuid solicitante_id FK
        text tipo "analise"
        text situacao "pendente | executando | concluida | falhou | cancelada"
        text chave_idempotencia "única por solicitante"
        text pedido_sha256
        jsonb parametros
        int tentativas
        timestamptz disponivel_em
        timestamptz reservada_ate
        int progresso
        text erro "código, sem conteúdo"
        uuid analise_id FK
    }
    ADMINISTRADOR_PLATAFORMA {
        uuid usuario_id PK
        timestamptz concedido_em
    }
```

- **Papéis:** `administrador` saiu de `vinculo_dojo.papel`; é papel da plataforma, em `administrador_plataforma` (Q1).
- **Vínculos:** índice único parcial `uq_vinculo_dojo_kendoca_ativo` (um vínculo ativo de kendoca por pessoa) e `uq_vinculo_dojo_papel_vigente` (um vínculo pendente ou ativo por pessoa, dojo e papel) (Q7).
- **Perfil do vínculo e do convite** (revisão `f1c8a47d3e90`, #281): `perfil_id` aponta um perfil criado, do mesmo papel (chave composta com `papel_base`); nulo quer dizer Sensei ou Gestor originais. O gatilho `perfil_ativo` recusa um perfil arquivado, inclusive durante o arquivamento.
- **RLS:** ligado na `dojo` e nas 12 tabelas com `dojo_id` (13 com a `tarefa`, F06-06), com as funções `app.usuario_atual()`, `app.dojo_declarado()`, `app.dojo_atual()`, `app.dojos_do_usuario()` e `app.dojo_do_convite()` (Q3 e Q4). O papel `senpai_app` é o usuário de banco da API (Q2).

## 1c. Vídeos e keypoints (F06-05)

Revisão `6a273a868f7c` (#112; decisões R3, R4, R8 e R9 em [F06-backend-apis.md](F06-backend-apis.md)). Sem tabelas novas; as colunas estão no diagrama da seção 1.

- **Vídeo:** `situacao`, `tamanho_bytes`, `tipo_midia` e `enviado_em`. CHECKs: o arquivo (`storage_ref`) só existe com o vídeo `disponivel`, que tem `enviado_em`; o vídeo `descartado`, e só ele, tem `descartado_em`.
- **Keypoints:** a `pose_ref` pertence à sessão e, se houver, ao vídeo; `analise_id` passou a opcional, porque os keypoints chegam antes da análise (na F06-06, a ligação se inverteu: ver 1d). `modelo_sha256` guarda os pesos que geraram os quadros.
- **Arquivos:** ficam no armazenamento de objetos, cifrados (R6); o banco guarda só a chave do objeto e o SHA-256 do conteúdo.

## 1d. Fila e análises (F06-06)

Revisão `1dbbb6926ea1` (#114; decisões S1, S3, S4 e S8 em [F06-backend-apis.md](F06-backend-apis.md)).

- **Tarefa:** a fila de análises, com RLS por dojo. CHECKs de situação, tentativas, progresso, reserva (só em execução), resultado (só concluída tem análise), erro (só falhou tem código) e encerramento (só as finais têm `concluida_em`). Índice parcial `ix_tarefa_fila` nas pendentes. A chave de idempotência é única por solicitante.
- **Reserva:** a função `app.reservar_tarefa(agora, segundos)`, `SECURITY DEFINER`, devolve as reservas vencidas à fila (ou as encerra) e reserva a próxima pendente com `FOR UPDATE SKIP LOCKED`. O `senpai_app` só a executa; não lê a fila de outros dojos.
- **Teto global da IA (A4b, Senpai_Mobile_Android#4; revisão `8c2e5a1f9d34`):** a função `app.contar_tarefas_ia(desde)`, `SECURITY DEFINER`, devolve só quantas tarefas `ia-ficha` e `ia-leitura` foram criadas desde o instante dado, de todas as pessoas. O `senpai_app` só a executa, para aplicar `SENPAI_LLM_LIMITE_GLOBAL_DIA`.
- **Análise e keypoints:** `analise.pose_id` aponta os keypoints analisados; `pose_ref.analise_id` saiu, porque os mesmos keypoints podem ter várias análises (reprocessamento).
- **Resultado:** na luta, cada golpe vira um `evento` com uma `avaliacao` imutável; o golpe indeterminado, um `evento` sem avaliação. O treino fica só no `documento`.

## 1e. Compartilhamento e revisão (F06-07a)

Revisão `3c5e8f0a7b21` (#116; decisões T1 a T3 em [F06-backend-apis.md](F06-backend-apis.md)).

- **Compartilhamento:** o titular (kendoca) concede ao destinatário (professor ou gestor do mesmo dojo) a leitura das próprias análises; `videos` liga também a URL dos vídeos. RLS por dojo. CHECKs: titular diferente do destinatário e `revogado_em` depois de `concedido_em`. Índice único parcial `uq_compartilhamento_vigente`: um só vigente por titular, destinatário e dojo. O `senpai_app` lê, grava e revoga (`UPDATE`); não apaga. Os vínculos que sustentam o compartilhamento são conferidos pela API a cada leitura, não pelo banco.
- **Revisão:** CHECKs das decisões, do veredito (só e sempre com `discorda`) e das notas (1 a 2000 caracteres). O trigger `recusa_update_revisao` recusa `UPDATE`, e o `senpai_app` não tem `UPDATE` nela: corrigir é revisar de novo.
- **RLS:** 15 tabelas no total (`dojo` e 14 com `dojo_id`).

## 1f. Ensino (F06-07b)

Revisão `8b2d4f6e1a93` (#117; decisão T5 em [F06-backend-apis.md](F06-backend-apis.md)).

- **Atividade:** do dojo; cancelar preenche `cancelada_em`. CHECKs de título, descrição e período.
- **Meta:** CHECKs de situação, título, descrição, autor (o professor não é o aluno) e encerramento (só a meta aberta fica sem `encerrada_em`).
- **Parecer:** CHECKs de tipo, texto, autor e ligação (`num_nonnulls(sessao_id, analise_id) <= 1`). O trigger `recusa_update_parecer` recusa `UPDATE`.
- **Permissões:** RLS por dojo nas três; o `senpai_app` lê e grava, altera só `atividade` e `meta`, e não apaga. RLS em 18 tabelas no total (`dojo` e 17 com `dojo_id`).

## 1g. Consentimentos e responsável (F06-07c1)

Revisão `5e7a9c1d3f40` (#118; decisões T6, T7 e T9 em [F06-backend-apis.md](F06-backend-apis.md)).

- **Usuário:** `situacao` ganha `pendente_responsavel` (menor esperando a confirmação do responsável) e `suspensa_responsavel` (o responsável revogou o consentimento de serviço).
- **Consentimento:** `versao_termo` obrigatória (1 a 40 caracteres); CHECK de que o responsável não é o titular; índice único parcial `uq_consentimento_vigente`: um só vigente por titular, dojo e finalidade.
- **Vídeo:** `versao_declaracao_terceiros`, nula nos vídeos de antes da F06-07c1; `consentimento_id` passa a ser preenchido no envio.
- **Responsável:** tabela da conta, sem `dojo_id` e sem RLS, como as da identidade: `menor_id`, `email` (em minúsculas), `token_sha256` e `expira_em` (os dois ou nenhum), `responsavel_id` e `confirmado_em` (os dois ou nenhum), `encerrado_em`, `criado_em`. Índice único parcial `uq_responsavel_vigente`: um pedido ou vínculo vigente por menor. O `senpai_app` lê, grava e altera; não apaga.
- **Função `app.dojos_do_menor(menor)`:** SECURITY DEFINER; devolve os dojos com vínculo ativo do menor só a quem é o responsável confirmado e vigente dele. A API declara cada dojo antes de ler vínculos e consentimentos.

```mermaid
erDiagram
    USUARIO ||--o{ RESPONSAVEL : "menor"
    USUARIO |o--o{ RESPONSAVEL : "responsável"
    RESPONSAVEL {
        uuid id PK
        uuid menor_id FK
        text email "indicado pelo menor"
        text token_sha256 "só o SHA-256"
        timestamptz expira_em
        uuid responsavel_id FK
        timestamptz confirmado_em
        timestamptz encerrado_em
        timestamptz criado_em
    }
```

## 1h. Exportação e exclusão (F06-07c2)

Revisão `7c2e4a9b1d60` (#118; decisões T8 e T10 e recomendações P1 a P5 em [F06-backend-apis.md](F06-backend-apis.md)).

- **Usuário:** `situacao` ganha `exclusao_pendente` (pedido feito, cancelável por 7 dias) e `excluida` (dados apagados; linha anonimizada, para a auditoria e a autoria de conteúdo sobre outras pessoas continuarem válidas).
- **Token:** finalidade `cancelar_exclusao`.
- **Tarefa:** tipos `exportacao` e `exclusao`, da conta. `dojo_id` passa a aceitar nulo e `titular_id` é novo; os CHECKs `ck_tarefa_dojo` e `ck_tarefa_titular` exigem dojo só na análise e titular só nas da conta; `ck_tarefa_resultado` vale só para a análise. A política `tarefa_dojo` mostra a tarefa da conta a quem pediu e ao titular. O RLS continua em 18 tabelas.
- **Exportação:** tabela da conta, sem RLS: `titular_id`, `solicitante_id` (o titular ou o responsável), `tarefa_id` (único), `incluir_midia`, `storage_ref`, `sha256` e `tamanho_bytes` do ZIP em claro, `concluida_em`, `expira_em` (7 dias), `apagada_em`. CHECKs de arquivo completo e de que a apagada não tem arquivo. O `senpai_app` lê, grava e altera; não apaga.
- **Funções** (SECURITY DEFINER): `app.dojos_do_titular()`, os dojos (fora o técnico do legado) com dados do usuário declarado; `app.unico_gestor(titular)`, para o titular ou o responsável; `app.conferir_exclusao(titular)`, `app.arquivos_do_titular(titular)` e `app.excluir_titular(titular, agora)`, que só agem com o titular declarado, em `exclusao_pendente` e com a tarefa de exclusão em execução. A exclusão apaga revisões das avaliações do titular, avaliações, eventos, pareceres e metas sobre ele, exportações, tarefas (menos as de exclusão), análises, `features_ref`, keypoints, vídeos, sessões, compartilhamentos, consentimentos, o pedido de responsável dele, convites aceitos ou pendentes para o e-mail, vínculos, credenciais, códigos, sessões de login, tokens, o papel de administrador e o limite de tentativas; encerra, sem o e-mail, os vínculos em que ele é o responsável; e anonimiza a linha do usuário. Ficam a auditoria, as atividades, as metas, os pareceres e as revisões que ele escreveu sobre outras pessoas e os convites que criou.

```mermaid
erDiagram
    USUARIO ||--o{ EXPORTACAO : "titular"
    USUARIO ||--o{ EXPORTACAO : "solicitante"
    TAREFA ||--|| EXPORTACAO : "gera"
    USUARIO |o--o{ TAREFA : "titular (conta)"
    EXPORTACAO {
        uuid id PK
        uuid titular_id FK
        uuid solicitante_id FK
        uuid tarefa_id FK "único"
        boolean incluir_midia
        text storage_ref "contas/{titular}/exportacoes/{id}"
        text sha256 "do ZIP em claro"
        bigint tamanho_bytes
        timestamptz concluida_em
        timestamptz expira_em "7 dias"
        timestamptz apagada_em
        timestamptz criada_em
    }
```

## 1i. Administração da plataforma (F06-08b)

Revisão `9d4b2f7a6c18` (#126; recomendações V1 a V7 em [F06-backend-apis.md](F06-backend-apis.md)).

- **Suspensão:** tabela da conta, sem RLS. Guarda quem foi suspenso, o `motivo` (`seguranca`, `uso_indevido` ou `pedido_do_titular`, sem texto livre), quem suspendeu e quando, e quem reativou e quando. `suspensa_por` nulo quer dizer linha de comando. O índice parcial `uq_suspensao_aberta` permite uma suspensão aberta por conta; os CHECKs exigem a reativação completa e depois da suspensão. O `senpai_app` lê, grava e altera; não apaga.
- **Funções** (SECURITY DEFINER): `app.dojos_da_plataforma(antes, antes_id, limite, agora)` devolve metadados e contagens dos dojos reais só ao administrador da plataforma. `app.excluir_titular` passa a suspender (`suspensa_responsavel`) o menor cujo responsável é o titular, encerrando as sessões dele, e a apagar as suspensões do titular.

```mermaid
erDiagram
    USUARIO ||--o{ SUSPENSAO : "suspenso"
    USUARIO |o--o{ SUSPENSAO : "suspendeu ou reativou"
    SUSPENSAO {
        uuid id PK
        uuid usuario_id FK
        text motivo "seguranca | uso_indevido | pedido_do_titular"
        uuid suspensa_por FK "nulo: linha de comando"
        timestamptz suspensa_em
        uuid reativada_por FK
        timestamptz reativada_em "nulo: aberta (uma por conta)"
    }
```

## 2. Importação do legado

```mermaid
erDiagram
    LOTE_IMPORTACAO ||--o{ REGISTRO_LEGADO : importa
    LOTE_IMPORTACAO ||--o{ REJEICAO_IMPORTACAO : rejeita
    DOJO ||--o{ REGISTRO_LEGADO : "dono (dojo técnico, G1)"
    REGISTRO_LEGADO ||--o| REVISAO_GOLPE : "feedback_dataset"
    REGISTRO_LEGADO ||--o| CURADORIA : "active_learning_curated_history"
    REGISTRO_LEGADO ||--o| ROTULO : "label_bank"
    REGISTRO_LEGADO ||--o| OTIMIZACAO_PERFIL : "training_history"
    REGISTRO_LEGADO ||--o| VIDEO_INTERNET : "internet/catalogo"

    LOTE_IMPORTACAO {
        uuid id PK
        text modo "dry-run | real"
        text commit_legado
        jsonb sha256_arquivos "por arquivo de origem"
        timestamptz iniciado_em
        timestamptz concluido_em
        text situacao "em_andamento | concluido | revertido | falhou"
        jsonb contagens "por arquivo: lidos, importados, repetidos, rejeitados"
    }
    REGISTRO_LEGADO {
        uuid id PK
        uuid lote_id FK
        uuid dojo_id FK
        text arquivo "caminho relativo ao legado"
        text posicao "índice na lista ou chave do mapa"
        text sha256 "do conteúdo canônico"
        jsonb original "registro completo, sem perda de campo (G2)"
        text origem "legado | internet (ADR 0003)"
        text licenca "desconhecida para internet"
        bool bloqueado_treino "ADR 0003"
        bool dado_pessoal "G3"
        text retencao "pendente_politica (G4)"
    }
    REJEICAO_IMPORTACAO {
        uuid id PK
        uuid lote_id FK
        text arquivo
        text posicao
        text motivo "sem valores do registro"
    }
    REVISAO_GOLPE {
        uuid registro_id PK, FK
        text id_legado
        text golpe
        int instante_video_ms "MM:SS.mmm do legado (L5)"
        numeric nota_total
        int dan_revisor
        timestamptz revisado_em
    }
    CURADORIA {
        uuid registro_id PK, FK
        text id_legado "sem unicidade (L1)"
        text golpe
        text decisao
        text rotulo_curado
        int dan_curador
        timestamptz curado_em
    }
    ROTULO {
        uuid registro_id PK, FK
        text id_legado
        bool valor_bool "no máximo um dos dois (L2)"
        text valor_texto
        numeric instante_s
        numeric confianca
    }
    OTIMIZACAO_PERFIL {
        uuid registro_id PK, FK
        text id_legado
        text perfil
        text metodo
        numeric f1
        numeric acuracia
    }
    VIDEO_INTERNET {
        uuid registro_id PK, FK
        text id_legado
        int duracao_s
        text situacao
        timestamptz encontrado_em
    }
```

- **Chave idempotente:** a combinação `(arquivo, posicao, sha256)` é única. Importar de novo o mesmo conteúdo não cria linha; conteúdo diferente na mesma posição vira uma versão nova, ligada ao lote. Os `id` do legado não servem sozinhos como chave: `active_learning_curated_history.json` tem 2 repetidos (achado L1).
- **Tabelas tipadas** (I2): só as 5 famílias grandes, 1:1 com o registro, e **sem colunas pessoais**, com uma exceção: o `id_legado` de `revisao_golpe` e de `rotulo` contém nomes de arquivos de vídeo (achado L8, F05-05). O diagrama mostra parte das colunas; a lista completa está em `models/legado.py`. Nomes, kenshis, notas e textos livres ficam só no `original`, que guarda tudo, sem perder campos. Os outros 22 grupos ficam só no `registro_legado`.
- **Imutável** (I4): os registros e as linhas tipadas não aceitam `UPDATE`. Apagar um registro leva junto a linha tipada (`ON DELETE CASCADE`).
- **Configuração** (`config/`, I3): cada arquivo é um registro com posição `$`. A view `legado.configuracao_vigente` mostra a versão mais nova de cada arquivo, só de lotes concluídos.
- **Rollback de um lote:** apaga só as linhas daquele lote, em uma transação, e marca o lote como revertido. Nunca toca nos arquivos do legado (F05-05). Fora desse rollback, o `registro_legado` e as tabelas tipadas recusam DELETE e TRUNCATE (K1).
