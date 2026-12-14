# F05: ERD inicial

- **Etapa:** F05-01 (#86), dentro da #85.
- **Situação:** proposta. Os nomes, tipos e índices finais saem na F05-03, com as migrações do Alembic, e cada tabela nova passa por aprovação.
- **Decisões aplicadas:** G1 a G7, em [F05-banco-migracao.md](F05-banco-migracao.md).

Convenções:
- **Chaves:** UUID em toda tabela.
- **Tenant:** toda linha com dado de dojo tem `dojo_id`.
- **Datas:** `timestamptz`.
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
    ANALISE ||--o{ POSE_REF : "keypoints em"
    ANALISE ||--o{ EVENTO : tem
    EVENTO ||--o{ AVALIACAO : tem
    PERFIL_REGRA_VERSAO ||--o{ AVALIACAO : "aplicado em"
    AVALIACAO ||--o{ REVISAO : "revisada em"
    USUARIO ||--o{ REVISAO : faz
    USUARIO ||--o{ CONSENTIMENTO : concede
    VIDEO }o--o| CONSENTIMENTO : "coberto por"
    DOJO ||--o{ AUDITORIA : registra

    DOJO {
        uuid id PK
        text nome
        text tipo "real | tecnico_legado (G1)"
        timestamptz criado_em
    }
    USUARIO {
        uuid id PK
        text email "único; F06 define identidade e MFA"
        text nome
        text graduacao
        timestamptz criado_em
    }
    VINCULO_DOJO {
        uuid usuario_id FK
        uuid dojo_id FK
        text papel "administrador | gestor | professor | kendoca"
        text situacao "pendente | ativo | encerrado"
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
        int largura
        int altura
        numeric fps "fps real (ADR 0001)"
        text origem "proprio | internet | legado"
        text licenca
        uuid consentimento_id FK
        text storage_ref "nulo depois do descarte (ADR 0003)"
        timestamptz descartado_em
    }
    ANALISE {
        uuid id PK
        uuid dojo_id FK
        uuid sessao_id FK
        uuid video_id FK
        text esquema "match-analysis.v1 | training-analysis.v1 (G7)"
        text modelo_sha256
        text perfil_versao
        jsonb documento
        uuid substitui_id FK "reprocessamento sem sobrescrita"
        timestamptz criada_em
    }
    POSE_REF {
        uuid id PK
        uuid analise_id FK
        text storage_ref "keypoints completos no armazenamento (G5)"
        text sha256
        int quadros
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
        text decisao
        text notas
        timestamptz criada_em
    }
    CONSENTIMENTO {
        uuid id PK
        uuid titular_id FK
        text finalidade "servico | treino (separados, PR-05)"
        uuid responsavel_id FK "menor de idade"
        timestamptz concedido_em
        timestamptz revogado_em
    }
    AUDITORIA {
        uuid id PK
        uuid dojo_id FK
        uuid ator_id FK
        text acao
        text alvo_tipo
        uuid alvo_id
        timestamptz em "sem conteúdo privado"
    }
```

- **Revisões humanas:** preservam a avaliação original (PR-04): a revisão é uma linha nova e nunca altera a avaliação.
- **Reprocessamento:** cria outra `ANALISE` que aponta para a anterior (`substitui_id`), sem sobrescrever (PR-07).
- **Fora da F05:** as sessões de login (sessões revogáveis do PR-04) dependem do provedor de identidade e entram na F06.

## 2. Importação do legado

```mermaid
erDiagram
    LOTE_IMPORTACAO ||--o{ REGISTRO_LEGADO : importa
    LOTE_IMPORTACAO ||--o{ REJEICAO_IMPORTACAO : rejeita
    DOJO ||--o{ REGISTRO_LEGADO : "dono (dojo técnico, G1)"
    REGISTRO_LEGADO ||--o| LEGADO_TIPADO : "colunas principais"

    LOTE_IMPORTACAO {
        uuid id PK
        text modo "dry-run | real"
        text commit_legado
        text sha256_arquivos "dos arquivos de origem"
        timestamptz iniciado_em
        timestamptz concluido_em
        text situacao "concluido | revertido | falhou"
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
    LEGADO_TIPADO {
        uuid registro_id FK
        text familia "revisao_golpe, curadoria, rotulo, ..."
        jsonb colunas "colunas principais por família (F05-03)"
    }
```

- **Chave idempotente:** a combinação `(arquivo, posicao, sha256)` é única. Importar de novo o mesmo conteúdo não cria linha; conteúdo diferente na mesma posição vira uma versão nova, ligada ao lote. Os `id` do legado não servem sozinhos como chave: `active_learning_curated_history.json` tem 2 repetidos (achado L1).
- **Colunas principais:** cada família do legado ganha uma tabela tipada na F05-03, com as colunas que o produto consulta (por exemplo, tipo de golpe, decisão, Dan do revisor, instante no vídeo). O `original` em `jsonb` guarda o resto, sem perder campos.
- **Configuração** (`config/`): perfis de calibração, catálogo de exercícios, fontes e base de conhecimento viram tabelas de referência versionadas, ligadas ao lote.
- **Rollback de um lote:** apaga só as linhas daquele lote, em uma transação, e marca o lote como revertido. Nunca toca nos arquivos do legado (F05-05).
