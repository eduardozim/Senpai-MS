# Fase 05: banco PostgreSQL e migração do JSON do legado

- **Issue:** #85, com as etapas em issues próprias
- **Requisitos:** PR-06 (dados), PR-04 (dojo e auditoria) e PR-10 (migração incremental)
- **Gate (AC-05):**
  - duas execuções sem duplicatas;
  - integridade e contagens reconciliadas;
  - rollback comprovado.
- **Entregáveis do kit:** ERD, dicionário, migrações, importador, relatório de reconciliação, script de rollback e exportações iniciais.

Documentos da fase:
- [F05-dicionario-legado.md](F05-dicionario-legado.md): dicionário dos JSON do legado, gerado por `tools/legacy/inventory_json.py`, sem valores;
- [F05-erd.md](F05-erd.md): ERD inicial.

## Etapas

| Etapa | Conteúdo | Situação |
| --- | --- | --- |
| F05-01 | Plano, decisões G1 a G7, dicionário dos JSON do legado e ERD inicial | incorporada (PR #87, merge `a88ec9f`) |
| F05-02 | PostgreSQL 17 no perfil `core` do Compose, pacote `apps/backend` (SQLAlchemy, Alembic, psycopg), lockfiles e job de CI com Postgres | incorporada (PR #89, merge `eb4b430`) |
| F05-03 | Esquema e migrações: domínio do produto (ERD, seção 1), tabelas do legado (seção 2) e configuração vigente | incorporada (PR #91, merge `39d7a28`) |
| F05-04 | Importador: staging, dry-run, chaves idempotentes, transações, SHA-256, relatório de rejeições e reconciliação; duas execuções | incorporada (PR #95, merge `fbeb671`) |
| F05-05 | Rollback por lote, backup e restauração do banco, exportações iniciais (JSON e CSV) | incorporada (PR #97, merge `592eac6`) |
| F05-06 | Relatório de aceite, ADR e aceite da fase | incorporada (PR #101, merge `ade83db`); F05 aceita em 2026-12-14; decisões M1 a M3; [relatório](F05-relatorio-aceite.md) e [ADR 0009](adr/0009-banco-e-migracao-do-legado.md) |

Cada etapa tem proposta e aprovação próprias. Toda dependência nova (SQLAlchemy, Alembic, psycopg, imagem do PostgreSQL) entra com versão fixa e licença registrada, na etapa que a usa.

## Decisões do responsável (2026-12-14)

| # | Decisão |
| --- | --- |
| G1 | **Dono dos dados do legado:** um dojo técnico "Legado v0.4.2.0", privado e somente leitura, recebe todo o histórico. Nenhum usuário real ganha acesso a ele sem decisão própria na F06 |
| G2 | **O que importar:** todos os arquivos JSON do legado, sem perder campos. Cada registro guarda as colunas principais e o original completo em `jsonb`, com SHA-256, arquivo e posição de origem. A configuração vira tabelas de referência versionadas. Os metadados de modelos entram como histórico; o destino deles é decidido na F09 |
| G3 | **Dados pessoais do legado** (nomes de revisores e de kenshis, textos livres): importados como estão, marcados como pessoais, só no dojo técnico. Nenhum valor em logs ou relatórios: só contagens e IDs |
| G4 | **Retenção:** o histórico do legado fica marcado "retenção pendente de política", sem exclusão automática, até o ADR de retenção. A F05 não define prazos |
| G5 | **Armazenamento de objetos:** interface própria com implementação em sistema de arquivos local, para desenvolvimento e testes. MinIO ou S3 entram quando houver keypoints ou vídeos de verdade (F06/F08), depois de verificar a licença e a distribuição do MinIO. **Transferida para a F06 em 2026-12-14 (M1):** a interface entra junto com o primeiro uso real |
| G6 | **Banco:** PostgreSQL 17, imagem oficial fixada por digest, só no Compose local. Nada na nuvem (F12) |
| G7 | **Resultados do sistema novo:** o esquema da F05-03 inclui `match-analysis.v1`, `training-analysis.v1` e o envelope de features, com referência para os keypoints no armazenamento. A gravação pela aplicação entra com a API (F06) |

Decisões já aprovadas que valem nesta fase:
- **ADR 0003:** material da internet entra com origem `internet`, licença `desconhecida` e bloqueado para treino; `feedback_dataset` e `label_bank` ficam só como histórico.
- **ADR 0001:** o envelope de features só é gravado com retenção e armazenamento definidos.
- **ADR 0007:** cada variável de ambiente nova entra no `.env.example` junto com o código que a lê, sem segredos no Git.

Decisões da F05-02 (2026-12-14, #88):

| # | Decisão |
| --- | --- |
| H1 | **Driver:** psycopg 3 (LGPL-3.0), usado sem modificação. A alternativa permissiva avaliada foi o pg8000 (BSD-3) |
| H2 | **CI:** o backend roda no job Python obrigatório, com um PostgreSQL 17 do próprio job; a proteção do `main` não muda |
| H3 | **Ambiente Windows:** os pacotes entram no `.venv-baseline`, com o lockfile gerado de novo |
| H4 | **Variável:** `SENPAI_DATABASE_URL`, só com `postgresql+psycopg://` |

Decisões da F05-03 (2026-12-14, #90):

| # | Decisão |
| --- | --- |
| I1 | **Schemas:** `app` para o domínio e `legado` para a importação |
| I2 | **Tabelas tipadas:** só as 5 famílias grandes (`revisao_golpe`, `curadoria`, `rotulo`, `otimizacao_perfil` e `video_internet`), sem colunas pessoais; o resto só no `original`. **Exceção encontrada na F05-05 (L8):** o `id_legado` de `revisao_golpe` e de `rotulo` contém nomes de arquivos de vídeo |
| I3 | **Configuração:** registros comuns no `registro_legado`, com a view `legado.configuracao_vigente` |
| I4 | **Imutabilidade:** triggers recusam `UPDATE` no legado e na `avaliacao`, e `UPDATE`, `DELETE` e `TRUNCATE` na `auditoria` |
| I5 | **RLS:** fica para a F06, com os papéis de acesso |
| I6 | **Testes de esquema:** em banco temporário, nunca no banco configurado |

O esquema está resumido em [F05-erd.md](F05-erd.md).

## Dependências e licenças

Versões presas em `requirements/baseline-py311-win-cu126.txt` e `requirements/ci-py311-linux.txt`, com hashes.

| Componente | Versão | Licença | Observação |
| --- | --- | --- | --- |
| PostgreSQL (imagem oficial `postgres:17`) | 17.12, digest `sha256:97fb5337…af1a9` | PostgreSQL License (permissiva) | Só no Compose local e no CI (G6) |
| SQLAlchemy | 2.1.10 | MIT | |
| Alembic | 1.20.1 | MIT | |
| Mako | 1.4.3 | MIT | Dependência do Alembic, para o modelo das revisões |
| psycopg e psycopg-binary | 3.3.10 | LGPL-3.0 | Usados sem modificação (H1). O `psycopg-binary` traz a libpq e suas dependências compiladas. Obrigações da LGPL ao **distribuir** uma imagem com o pacote: dar acesso à licença e permitir a troca da biblioteca. Rodar como SaaS, sem distribuir a imagem, não é distribuição. Revisar com especialista antes da F12 |

## Inventário do legado (observado em 2026-12-14)

Origem: `legacy/streamlit/data` e `legacy/streamlit/config`, versionados no Git. O dicionário completo está em [F05-dicionario-legado.md](F05-dicionario-legado.md).

- **Tamanho:** 39 arquivos em 27 grupos (15 metadados de modelos com instante no nome, agrupados em 3 famílias), cerca de 7 MB.
- **Sem usuários, dojos nem sessões:** o Streamlit não tinha contas. O JSON é quase todo histórico de curadoria, revisão, rótulos e treino de modelos (G1).
- **Maiores coleções:**

| Arquivo | Itens | Conteúdo |
| --- | --- | --- |
| `data/label_bank.json` | 1.517 | rótulos por vídeo |
| `data/active_learning_curated_history.json` | 1.240 | dúvidas de golpes curadas, com revisor e Dan |
| `data/training_history.json` | 1.214 | rodadas de otimização de perfis |
| `data/feedback_dataset.json` | 1.212 | revisões de golpes, com nome e Dan do revisor |
| `data/internet/catalogo.json` | 774 | vídeos do YouTube sem licença registrada (#7) |
| `data/match_labels/gabarito_lutas.json` | 87 | gabarito de lutas |

- **Arquivos vazios:** `reviewer_trust_registry.json`, `shinpan_reviewed_videos.json` e `modality_suggestions.json` (sem itens). Entram assim mesmo, para a reconciliação contar zero.

### Achados

| # | Achado | Situação |
| --- | --- | --- |
| L1 | `active_learning_curated_history.json`: 2 dos 1.240 `id` se repetem. O `id` do legado não serve sozinho como chave idempotente | A chave é `(arquivo, posição, SHA-256)` (ERD, seção 2). Os repetidos entram como estão e vão para o relatório de reconciliação |
| L2 | `label_bank.json`: o campo `value` é booleano em 1.189 rótulos e texto em 328 | Preservado no `jsonb`; a coluna tipada da F05-03 trata os dois tipos sem converter |
| L3 | `gabarito_lutas.json`: 73 dos 87 itens são idênticos a outro item (inferido: gabaritos vazios, ainda não preenchidos) | Entram todos; a reconciliação conta os idênticos |
| L4 | Das 9.090 datas ISO do legado, só 8 têm fuso horário: as de `kenshi_baselines.json` (em UTC, `Z`) e os `last_calibrated_at` de `calibration_profiles.json` (com deslocamento). As demais, como `curated_at`, `review_date` e o `timestamp` de `training_history`, não têm fuso. Inferido: hora local da máquina do legado | **Decidido em 2026-12-14:** as datas sem fuso são lidas como **America/Sao_Paulo**; as que têm fuso são convertidas como estão. A conversão é do importador (F05-04); as colunas são `timestamptz`. O original fica no `jsonb` |
| L5 | O `timestamp` de `feedback_dataset.json` (1.212 de 1.212) e o `strike_data.timestamp` de `active_learning_curated_history.json` (1.217) não são datas: são a posição no vídeo, no formato `MM:SS.mmm`. Há também `timestamp_seconds` e `tempo_golpe_s`, em segundos | Mapeado como instante no vídeo, não como data |
| L6 | Os metadados do `pose_encoder` usam um instante compacto (`AAAAMMDDTHHMMSS`) em `treinado_em`; os outros modelos usam ISO em `trained_at` | Convertido na F05-03, com o original preservado |
| L7 | Dados pessoais: `reviewer_dan_name` (`feedback_dataset`, `training_history`) e `display_name` (`kenshi_baselines`) são nomes; `kenshi`, `aka` e `shiro` referem praticantes; `notes`, `curator_notes`, `observacoes`, `motivo` e `claim` são texto livre. Nomes de arquivos de vídeo também aparecem como chaves de mapas | Marcados como pessoais (G3). O dicionário não mostra valores nem essas chaves |
| L8 | Observado na F05-05, só por contagens: o `id_legado` (campo `id` do item) contém nome de arquivo de vídeo em todas as 1.212 linhas de `revisao_golpe` e nas 1.517 de `rotulo`. Nas outras três tabelas tipadas, nenhum. As demais colunas de texto das cinco são categóricas (no máximo 17 valores distintos), e o `id_evento` de `revisao_golpe` (1.212 distintos) não tem nome de arquivo | **Decidido em 2026-12-14:** o CSV da exportação traz só o SHA-256 do `id_legado` (`id_legado_sha256`), nas 5 tabelas. O banco fica como está; tirar ou pseudonimizar a coluna é decisão da F06, com a autorização de acesso |

## Decisões do importador (F05-04, 2026-12-14)

| # | Decisão |
| --- | --- |
| J1 | **Divisão explícita por arquivo:** uma tabela fixa diz como cada um dos 39 arquivos vira registros (lista, mapa, coleção dentro do documento, linhas do JSONL ou documento inteiro). O que não é item vai num registro-envelope, na posição `$`. Depois da carga, o importador remonta cada arquivo a partir do banco e confere o SHA-256 contra a origem. Arquivo fora da tabela, ou esperado e ausente, para a importação |
| J2 | **Dry-run:** a importação completa, numa transação desfeita no fim. Mostra exatamente o que a execução real faria |
| J3 | **Rejeição estrita:** dado que não converte (data inválida, tipo inesperado, `\u0000`) é rejeitado com arquivo, posição e motivo, sem o valor. Arquivo que não é JSON válido em UTF-8, com chave repetida ou `NaN`, para a importação. Se aparecer rejeição no legado real, a execução para e é reportada |
| J4 | **Origem e licença:** origem `internet` para `data/internet/*`, `config/internet_sources.json`, `config/ai_knowledge_base.json`, `gabarito_lutas.json` e os rótulos com `origin = internet`; o resto é `legado`. Licença `interna_legado`. Todo registro do legado entra com `bloqueado_treino = true` |
| J5 | **Dado pessoal, conservador:** o registro é marcado quando tem nome, texto livre, referência a praticante ou a arquivo de vídeo preenchidos em qualquer nível, ou quando a posição contém uma chave que não é número, nome de campo nem ID gerado |
| J6 | **Só o estado commitado:** o importador recusa a origem com alterações não commitadas, arquivos não versionados ou ignorados em `data/` e `config/`, e grava o commit do legado no lote |
| J7 | **Relatórios fora do repositório:** JSON e Markdown só com contagens, SHA-256 e motivos; a posição das rejeições aparece só como hash. O importador recusa uma pasta de relatório dentro do repositório |

## Execuções no banco local (F05-04, 2026-12-14)

Legado congelado (`legacy/streamlit`, estado commitado), banco `senpai_db` na revisão `d47c711ce662`. Relatórios em `D:\Projetos\Senpai-MS\test-runs\f05-04\`, fora do repositório.

| Execução | Lidos | Importados | Repetidos | Rejeitados | Reconciliação e remontagem |
| --- | --- | --- | --- | --- | --- |
| dry-run | 6.255 | 6.255 | 0 | 0 | 39 de 39 arquivos; nada gravado |
| real 1 | 6.255 | 6.255 | 0 | 0 | 39 de 39 arquivos |
| real 2 | 6.255 | 0 | 6.255 | 0 | 39 de 39 arquivos |

Depois das duas execuções reais:
- **Registros:** 6.255 em `registro_legado`, sem duplicatas; nenhum liberado para treino.
- **Tabelas tipadas:** `revisao_golpe` 1.212, `curadoria` 1.240, `rotulo` 1.517, `otimizacao_perfil` 1.214, `video_internet` 774.
- **Origem e dado pessoal:** internet 1.078 (1.073 marcados como pessoais); legado 5.177 (5.149 marcados como pessoais).
- **Lotes:** 2, ambos `concluido`; 2 linhas de auditoria; nenhuma rejeição.

## Rollback, backup e exportações (F05-05, 2026-12-14)

| # | Decisão |
| --- | --- |
| K1 | **DELETE protegido:** revisão `a467db8067c2`. O `registro_legado` só aceita DELETE quando a transação declara o lote revertido (`senpai.reverter_lote`) e a linha pertence a ele; as tabelas tipadas só aceitam DELETE durante um rollback (o CASCADE); nenhuma das seis aceita TRUNCATE. O downgrade só tira os triggers |
| K2 | **Rollback de lote:** `reverter-lote`, numa transação, só para lote real e concluído. Apaga os registros do lote (as linhas tipadas vão junto), marca o lote como `revertido` e grava a auditoria. As rejeições e o lote ficam, como histórico |
| K3 | **Backup e restauração:** `tools/db/backup.sh` (`pg_dump` em formato custom, pelo contêiner, com `.sha256`) e `tools/db/restore.sh` (confere o SHA-256 e restaura sempre num banco novo; recusa um banco que já existe, inclusive o `senpai_db`) |
| K4 | **Conferência:** `conferir-legado` recalcula o SHA-256 de todos os originais e compara as linhas de cada lote com as contagens gravadas nele |
| K5 | **Exportações:** `exportar-legado` grava numa pasta nova os documentos remontados (JSON), as 5 tabelas tipadas (CSV, com o `id_legado` em SHA-256, L8) e um manifesto; com `--origem`, compara cada documento com o legado pelo SHA-256 canônico |
| K6 | **Demonstração:** num banco restaurado do backup; o `senpai_db` só é lido, e o banco restaurado é apagado no fim |

Demonstração em 2026-12-14 (observada; relatórios em `D:\Projetos\Senpai-MS\test-runs\f05-05\`, backup em `D:\Projetos\Senpai-MS\backups\db\`, fora do Git):

| Passo | Banco | Resultado |
| --- | --- | --- |
| `upgrade head` | `senpai_db` | revisão `a467db8067c2`; só os triggers |
| Backup | `senpai_db` | dump de 1.242.127 bytes, 160 objetos, com `.sha256` |
| Recusas dos scripts | — | restaurar sobre o `senpai_db`, nome inválido e backup dentro do repositório: recusados, saída 2 |
| Restauração | `senpai_restauro_20261214` | SHA-256 do dump conferido |
| Conferência | restaurado | 6.255 registros em 2 lotes: confere |
| Dry-run do importador | restaurado | 6.255 lidos, 0 importados, 6.255 repetidos, 0 rejeitados |
| DELETE direto | restaurado | recusado pelo trigger da K1 (veio no dump) |
| Rollback do lote "real 1", dry-run e real | restaurado | 6.255 registros apagados |
| Conferência | restaurado | 0 registros em 2 lotes: confere |
| Rollback do mesmo lote de novo | restaurado | recusado: lote já revertido (saída 2) |
| Importação real | restaurado | 6.255 importados, 0 repetidos; tabelas tipadas com 1.212, 1.240, 1.517, 1.214 e 774 linhas |
| Conferência | restaurado | 6.255 registros em 3 lotes: confere |
| Conferência | `senpai_db` | 6.255 registros em 2 lotes: confere |
| Exportação com `--origem` | `senpai_db` | 39 documentos iguais à origem, 0 divergentes; 5 CSV (1.212, 1.240, 1.517, 1.214 e 774 linhas), nenhum com nome de arquivo de vídeo |
| Apagar o banco restaurado | — | `DROP DATABASE`; sobra só o `senpai_db` |

## Protocolo de migração (F05-04 e F05-05)

1. **Foto da origem:** SHA-256 de cada arquivo e o commit do legado, gravados no lote.
2. **Dry-run:** a importação completa, numa transação desfeita no fim (J2). O relatório mostra o que seria importado, repetido e rejeitado.
3. **Staging:** carga numa área de staging e validação de tipos, nulos, datas e chaves.
4. **Transação:** a passagem do staging para as tabelas finais ocorre numa transação por lote; uma falha desfaz o lote inteiro.
5. **Idempotência:** a chave `(arquivo, posição, SHA-256)` impede duplicatas. A segunda execução deve importar zero linhas novas.
6. **Rejeições:** cada registro rejeitado vai para `rejeicao_importacao` com arquivo, posição e motivo, sem o conteúdo.
7. **Reconciliação:** para cada arquivo, compara itens lidos = importados + repetidos + rejeitados, e confere o SHA-256 dos originais gravados contra a origem.
8. **Rollback:** por lote, numa transação, sem tocar nos arquivos do legado.
9. **Backup e restauração:** `pg_dump` e restauração num banco limpo, com a reconciliação repetida depois.
10. **Exportações iniciais:** JSON e CSV a partir do banco. Excel, PDF e formatos de datasets ficam para as fases que os usam (F07 e F09).

Os relatórios de importação e reconciliação ficam fora do repositório e só têm contagens, IDs e SHA-256, nunca valores pessoais.

## Riscos

- **Fuso horário das datas (L4):** decidido America/Sao_Paulo. Se alguma data tiver sido gravada em outro fuso, ela fica deslocada; o original continua preservado no `jsonb`.
- **Dados pessoais (G3):** o dojo técnico concentra nomes e textos livres. O acesso só existe depois da autorização no backend (F06).
- **Retenção (G4):** sem política aprovada, o histórico fica guardado sem prazo. É uma pendência explícita, não um padrão.
- **Arquivos do legado mudando:** o legado congelado não deve mudar. Se mudar, o SHA-256 no lote mostra a diferença.
- **Backup sem criptografia (K3):** o dump tem os dados pessoais do legado em texto claro, fora do Git, em `D:\Projetos\Senpai-MS\backups\db\`. A criptografia fica para F10/F12.
- **`id_legado` com nome de vídeo (L8):** a coluna está no banco; o CSV traz só o hash. A correção do esquema fica para a F06.
- **Object storage (AC-05):** o AC-05 pede arquivos grandes em object storage. O legado não tem keypoints nem vídeos em JSON; a F05 entrega a interface e a implementação local (G5), e o MinIO ou S3 fica para F06/F08. Isso é uma limitação do aceite da F05, a registrar no relatório.
- **Dependências novas:** SQLAlchemy, Alembic, psycopg e a imagem do PostgreSQL entram na F05-02, com versões fixas e licenças registradas.
