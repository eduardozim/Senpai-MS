# ADR 0009: banco PostgreSQL e migração do legado

- **Situação:** aceita (decisões aprovadas pelo responsável em 2026-12-14, etapa a etapa)
- **Data:** 2026-12-14
- **Decisão de:** responsável pelo produto.
- **Issue:** #100 (F05-06), dentro da #85 (F05).
- **Fase:** F05 aceita pelo responsável em 2026-12-14 ([relatório de aceite](../F05-relatorio-aceite.md), seção 12).

## Contexto

O legado Streamlit guarda tudo em 39 arquivos JSON em `data/` e `config/` (cerca de 7 MB; 6.255 registros depois da divisão). O PR-06 pede migrar tudo para PostgreSQL sem perder campos, de forma idempotente, auditável, validada e reversível. O AC-05 pede duas execuções sem duplicatas, contagens e checksums, relatório de rejeições, reconciliação, rollback demonstrado, arquivos grandes em object storage e exportações verificadas.

O legado tem dados pessoais (nomes de revisores e de praticantes, textos livres e nomes de arquivos de vídeo) e material da internet sem licença (ADR 0003). Os detalhes, os achados L1 a L8 e as evidências estão em [F05-banco-migracao.md](../F05-banco-migracao.md); o esquema, em [F05-erd.md](../F05-erd.md).

## Decisões

### Banco e ambiente (G6, H1 a H4)

- PostgreSQL 17, imagem oficial fixada por digest, só no Compose local (perfil `core`, contêiner `senpai_db`, banco `senpai_db`). Nada na nuvem antes da F12.
- Driver psycopg 3 (LGPL-3.0, sem modificação); SQLAlchemy e Alembic para modelos e migrações.
- O backend roda no job Python obrigatório do CI, com um PostgreSQL do próprio job.
- Conexão pela variável `SENPAI_DATABASE_URL`, só `postgresql+psycopg://`; a senha fica no `.env` local, fora do Git.

### Esquema (G1, G7, I1 a I6)

- Schemas `app` (domínio do produto, 14 tabelas) e `legado` (importação, 8 tabelas e a view `configuracao_vigente`).
- Todo o legado pertence a um dojo técnico "Legado v0.4.2.0", privado e somente leitura (G1).
- Cada registro do legado guarda o original completo em `jsonb`, com arquivo, posição e SHA-256 (G2). Só 5 famílias grandes ganham tabelas tipadas (I2).
- O legado e a `avaliacao` recusam `UPDATE`; a `auditoria` recusa `UPDATE`, `DELETE` e `TRUNCATE` (I4).
- RLS e papéis de acesso ficam para a F06 (I5). Testes de esquema só em banco temporário (I6).

### Importação (L4, J1 a J7)

- Datas sem fuso são lidas como America/Sao_Paulo (L4).
- Uma tabela fixa divide cada arquivo em registros, com um envelope na posição `$`. Depois da carga, cada arquivo é remontado a partir do banco e conferido contra a origem (J1).
- O dry-run é a importação completa, desfeita no fim (J2). Rejeição estrita, sem valores nas mensagens (J3).
- Origem `internet` para o material da internet; todo o legado entra bloqueado para treino (J4). Dado pessoal marcado de forma conservadora (J5).
- Só o estado commitado do legado é importado (J6). Relatórios fora do repositório, com contagens e hashes (J7).
- Chave idempotente `(arquivo, posição, SHA-256)`: conteúdo novo numa posição vira uma versão nova; nada é sobrescrito.

### Rollback, backup e exportação (K1 a K6, L8)

- O legado só aceita `DELETE` no rollback do próprio lote, e nunca `TRUNCATE` (K1). O rollback é por lote, numa transação, com auditoria; as rejeições e o lote ficam como histórico (K2).
- Backup com `pg_dump` pelo contêiner, com SHA-256; restauração sempre num banco novo (K3).
- A conferência recalcula o SHA-256 dos originais e as linhas de cada lote (K4).
- Exportação em JSON (documentos remontados, comparados com a origem) e CSV (tabelas tipadas) (K5). No CSV, o `id_legado` sai só como SHA-256, porque em `revisao_golpe` e `rotulo` ele contém nomes de arquivos de vídeo (L8).

### Armazenamento de objetos (G5, M1)

- A interface própria de armazenamento, com implementação em pasta local, fica para a F06, junto com o primeiro uso real (upload de vídeo ou de keypoints). O esquema já tem as referências (`storage_ref`). MinIO ou S3 só depois de verificar licença e distribuição.

## Consequências

- O AC-05 fica cumprido, exceto o object storage, que é pendência explícita da F06.
- O dojo técnico concentra dados pessoais. Ninguém tem acesso a ele pela aplicação até a autorização da F06.
- O `id_legado` com nome de vídeo continua no banco (L8). Tirá-lo ou pseudonimizá-lo é decisão da F06.
- O backup não é criptografado; fica fora do Git, na máquina local. A criptografia fica para F10/F12.
- O histórico do legado fica sem prazo de retenção até o ADR de retenção (G4).
- Toda mudança de esquema passa por revisão do Alembic, testada em banco temporário.

## Rollback

- **Código e documentação:** reverter os merges da F05 (PRs #87, #89, #91, #93, #95, #97 e #99).
- **Banco local:** `alembic downgrade d47c711ce662` tira só os triggers da K1. `alembic downgrade base` apaga todas as tabelas e os dados importados; só com backup e aprovação do responsável.
- **Dados:** os arquivos do legado nunca são alterados. O banco pode ser reconstruído do legado com `importar-legado` ou restaurado do backup.
