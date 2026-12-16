# Relatório de aceite da Fase 05: banco PostgreSQL e migração do JSON do legado

- **Data:** 2026-12-14
- **Issues:** #85 (F05), com as etapas #86 (F05-01), #88 (F05-02), #90 (F05-03), #92 (nome do banco), #94 (F05-04), #96 (F05-05), #98 (nome do contêiner) e #100 (F05-06)
- **Situação:** **aceita** pelo responsável em 2026-12-14, com as pendências da seção 8 transferidas (seção 12)

Este relatório segue o "Modelo de aceite da fase" do [ROADMAP](ROADMAP.md). Neste documento:
- **Observado** é o que foi executado e medido.
- **Inferido** é o que vem da leitura do código ou da configuração.
- **Pendente** é o que não foi feito.

Os detalhes de cada etapa, os achados L1 a L8 e as tabelas das execuções estão em [F05-banco-migracao.md](F05-banco-migracao.md). As decisões estão consolidadas no [ADR 0009](adr/0009-banco-e-migracao-do-legado.md).

## 1. Fase e escopo aprovado

O prompt da fase (`prompts/05_FASE_BANCO_MIGRACAO_JSON.md`) pede:
- inventariar os esquemas JSON e preservar campos, identificadores, unidades e datas;
- modelar o PostgreSQL com dojo, usuários, sessões, vídeos, eventos, avaliações, versões, revisões, consentimento e auditoria;
- usar Alembic, staging, dry-run, chaves idempotentes, transações, checksums, relatório de rejeições e reconciliação;
- guardar os keypoints completos no armazenamento, com referências e consolidados no banco;
- demonstrar rollback e restauração sem apagar fontes.

Entregáveis: ERD, dicionário, migrações, importador, relatório de reconciliação, script de rollback e exportações iniciais. Gate: AC-05, com duas execuções sem duplicatas, integridade e contagens reconciliadas e rollback comprovado. Requisitos: PR-04, PR-06 e PR-10.

## 2. Alterações autorizadas

| Etapa | Conteúdo | Decisões | PR e merge |
| --- | --- | --- | --- |
| F05-01 (#86) | Plano, dicionário dos JSON do legado (`tools/legacy/inventory_json.py`, sem valores) e ERD | G1 a G7 | PR #87, `a88ec9f` |
| F05-02 (#88) | PostgreSQL 17 no Compose, pacote `apps/backend`, Alembic, lockfiles e CI com banco | H1 a H4 | PR #89, `eb4b430` |
| F05-03 (#90) | Esquema inicial: `app` (14 tabelas) e `legado` (8 tabelas e uma view), triggers de imutabilidade e dojo técnico | I1 a I6, L4 | PR #91, `39d7a28` |
| Nome do banco (#92) | `senpai_db` | — | PR #93, `adfb003` |
| F05-04 (#94) | Importador `importar-legado` | J1 a J7 | PR #95, `fbeb671` |
| F05-05 (#96) | Rollback por lote, backup e restauração, conferência e exportações | K1 a K6, L8 | PR #97, `592eac6` |
| Nome do contêiner (#98) | `senpai_db` no Compose | — | PR #99, `b297d35` |
| F05-06 (#100) | Este relatório, o ADR 0009 e o checklist do ROADMAP | M1 a M3 | este PR |

Todas as alterações foram aprovadas pelo responsável em 2026-12-14, etapa a etapa. Os comandos com efeito no banco local (migrações, importações, backup, restauração, rollback no banco restaurado e a recriação do contêiner) foram aprovados junto com as etapas.

## 3. Evidências (observado)

### 3.1 Ambiente

- Windows 11, Python 3.11 (`.venv-baseline`), Docker no WSL (Ubuntu 24.04).
- PostgreSQL 17.12 (imagem fixada por digest), contêiner `senpai_db`, volume `senpai-pgdata`, porta só em `127.0.0.1`.
- Banco `senpai_db` na revisão `a467db8067c2`.

### 3.2 Inventário

- 39 arquivos JSON em `data/` e `config/`, divididos em 6.255 registros (27 planos de divisão; famílias de modelos com instante no nome).
- Sem `NaN`, `Infinity`, chaves repetidas nem `\u0000`. Achados L1 a L8 registrados e decididos.

### 3.3 Importação (F05-04)

| Execução | Lidos | Importados | Repetidos | Rejeitados |
| --- | --- | --- | --- | --- |
| dry-run | 6.255 | 6.255 | 0 | 0 |
| real 1 | 6.255 | 6.255 | 0 | 0 |
| real 2 | 6.255 | 0 | 6.255 | 0 |

- Os 39 arquivos reconciliados (lidos = importados + repetidos + rejeitados) e remontados a partir do banco com o mesmo SHA-256 da origem.
- Tabelas tipadas: `revisao_golpe` 1.212, `curadoria` 1.240, `rotulo` 1.517, `otimizacao_perfil` 1.214, `video_internet` 774.
- Nenhum registro liberado para treino; origem `internet` em 1.078 registros.

### 3.4 Rollback, backup, restauração e exportação (F05-05)

Num banco restaurado do backup do `senpai_db`:

| Passo | Resultado |
| --- | --- |
| Backup (`tools/db/backup.sh`) | dump de 1.242.127 bytes, 160 objetos, com `.sha256` |
| Restauração (`tools/db/restore.sh`) | SHA-256 conferido; banco novo `senpai_restauro_20261214` |
| Conferência | 6.255 registros em 2 lotes: confere |
| Dry-run do importador | 0 importados, 6.255 repetidos |
| DELETE direto no legado | recusado pelo trigger (K1) |
| Rollback do lote "real 1" | 6.255 registros apagados; conferência confere |
| Rollback repetido do mesmo lote | recusado |
| Reimportação | 6.255 importados; conferência confere |

- O banco restaurado foi apagado no fim; o `senpai_db` só foi lido.
- Exportação do `senpai_db` com `--origem`: 39 documentos iguais à origem, 0 divergentes; 5 CSV, sem nenhum nome de arquivo de vídeo.
- Recusas dos scripts: restaurar sobre o `senpai_db`, nome inválido e backup dentro do repositório (saída 2, nada criado).
- Depois da troca do nome do contêiner (#98), a conferência do `senpai_db` continuou: 6.255 registros em 2 lotes, confere.

### 3.5 Testes e CI

- Backend (`apps/backend`): 134 testes, cobertura de 100% (exigida no `pyproject.toml`), ruff e mypy limpos, no último estado do código (F05-05).
- Teste marcado `legacy`, fora do CI: dry-run do legado real num banco temporário, 6.255 lidos e importados, nada gravado.
- Cada PR da fase passou nos 3 checks exigidos no `main`. O job Python roda os testes do backend contra um PostgreSQL 17 do próprio job.

## 4. Cobertura

| Pacote | Cobertura | Observação |
| --- | --- | --- |
| `apps/backend` | 100% (linhas e ramos) | Exigida no `pyproject.toml`; as revisões do Alembic ficam fora da medida, mas têm testes de upgrade e downgrade |

Regras críticas da fase cobertas por testes positivos e negativos:
- idempotência, dry-run, rejeições e reconciliação;
- falhas que desfazem tudo;
- remontagem;
- recusa de origem não commitada;
- trigger de DELETE e rollback;
- conferência com adulteração;
- exportação igual à origem e CSV sem dados pessoais.

## 5. Testes não realizados e motivo

- **Scripts de backup e restauração:** não rodam no CI e não passaram por shellcheck (não instalado). Foram comprovados só na demonstração (seção 3.4).
- **Carga e tempo da importação:** não medidos formalmente. Os horários dos relatórios das execuções reais indicam cerca de 4 s por execução, com a leitura; não houve teste com volume maior.
- **Restauração noutro servidor:** testada só no mesmo PostgreSQL local, não noutra máquina nem noutra versão.
- **Excel, PDF e formatos de dataset:** fora do escopo da F05, ficam para F07 e F09.
- **Object storage:** não implementado (M1, seção 8).

## 6. Riscos

- **Dados pessoais no banco:** o dojo técnico concentra nomes, textos livres e nomes de vídeo, incluindo o `id_legado` de duas tabelas tipadas (L8). Não há acesso pela aplicação até a F06.
- **Backup sem criptografia:** o dump fica em texto claro em `D:\Projetos\Senpai-MS\backups\db\`, fora do Git.
- **Retenção:** sem política aprovada, o histórico fica guardado sem prazo (G4).
- **Licença do psycopg (LGPL-3.0):** sem efeito enquanto a imagem não for distribuída; revisar antes da F12.
- **Fuso das datas (L4):** se alguma data do legado foi gravada noutro fuso, ela fica deslocada; o original continua no `jsonb`.

## 7. Dependências novas

| Componente | Versão | Licença |
| --- | --- | --- |
| PostgreSQL (imagem oficial) | 17.12, fixada por digest | PostgreSQL License |
| SQLAlchemy | 2.1.10 | MIT |
| Alembic | 1.20.1 | MIT |
| Mako | 1.4.3 | MIT |
| psycopg e psycopg-binary | 3.3.10 | LGPL-3.0, sem modificação |
| tzdata (só no Windows) | já no lockfile | Apache-2.0 |

## 8. Critérios aceitos e pendentes

| Critério (AC-05 e prompt da fase) | Situação |
| --- | --- |
| Duas execuções sem duplicatas | cumprido (seção 3.3) |
| Contagens, checksums e validação de campos | cumprido |
| Relatório de rejeições | cumprido; 0 rejeições no legado real |
| Reconciliação e integridade | cumprido: 39 de 39 arquivos reconciliados e remontados |
| Rollback comprovado | cumprido (seção 3.4) |
| Restauração testada (PR-09) | cumprido no PostgreSQL local |
| Exportações verificadas | cumprido em JSON e CSV |
| ERD, dicionário, migrações, importador, relatório de reconciliação, script de rollback | cumprido |
| Esquema com dojo, usuários, sessões, vídeos, eventos, avaliações, versões, revisões, consentimento e auditoria | cumprido no esquema; o uso pela aplicação entra com a API (F06) |
| Arquivos grandes em object storage; keypoints no armazenamento | **pendente:** F06 (M1). O esquema já tem as referências |
| Autorização por dojo no banco (RLS) | **pendente:** F06 (I5) |
| `id_legado` com nome de vídeo (L8) | **pendente:** decisão do esquema na F06 |
| Criptografia do backup | **pendente:** F10/F12 |
| Política de retenção do legado | **pendente:** ADR de retenção (G4) |

## 9. Rollback

- **Cada etapa:** reverter o merge correspondente (seção 2).
- **Banco local:** `alembic downgrade d47c711ce662` tira só os triggers da K1. `downgrade base` apaga tudo e só com backup e aprovação.
- **Dados:** o legado nunca foi alterado; o banco pode ser refeito com `importar-legado` ou restaurado do backup.
- **Arquivos locais:** relatórios em `D:\Projetos\Senpai-MS\test-runs\` e o backup em `D:\Projetos\Senpai-MS\backups\db\`, fora do Git.

## 10. Decisão solicitada ao responsável

Aceite da F05, com as pendências da seção 8 transferidas para as fases indicadas.

## 11. Próxima fase proposta

Depois do aceite, com propostas próprias, cada uma com aprovação:
- **Fase seguinte do roadmap:** F06, backend e APIs, incluindo a autorização por dojo (RLS), a interface de armazenamento de objetos (G5) e a decisão sobre o `id_legado` (L8).
- **Pendências anteriores, ainda abertas:** #24, #74, #5 e a retirada de `cuda` dos valores de `runtime` do `pose.v1`.

## 12. Decisão registrada (2026-12-14)

O responsável deu o **aceite da F05** em 2026-12-14, depois do merge do PR #101 (`ade83db`).

- **Pendências transferidas:**
  - **F06:** interface de armazenamento de objetos e object storage do AC-05 (G5, M1); autorização por dojo no banco (RLS, I5); decisão sobre o `id_legado` com nome de vídeo em `revisao_golpe` e `rotulo` (L8).
  - **F10/F12:** criptografia do backup.
  - **ADR de retenção:** política de retenção do histórico do legado (G4).
  - **Testes não realizados (seção 5):** shellcheck e CI dos scripts de backup, medição formal da importação e restauração noutro servidor, sem fase definida.
- **Ações no GitHub:** #85 (F05) fechada pelo merge deste registro. #86, #88, #90, #92, #94, #96, #98 e #100 já estavam fechadas.
- **Próxima fase:** F06, backend e APIs, com proposta própria.
