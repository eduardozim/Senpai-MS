# Registro de progresso

**Atualizado em:** 2026-12-16.

Este registro resume onde o projeto está e o que vem a seguir. Ele não substitui o aceite formal de fase ([ROADMAP.md](ROADMAP.md)) nem as evidências detalhadas de cada fase. Deve ser atualizado em todo PR que mude a situação de uma fase.

## Situação por fase

| Fase | Situação | Detalhes |
| --- | --- | --- |
| F00 Engenharia reversa | Concluída: inventário, achados e issues #1–#23 | [backlog/BACKLOG.md](backlog/BACKLOG.md) |
| F01 Baseline | Baseline dos testes do legado concluída (581/581 pelo executor seguro). **Falta** medir a baseline com YOLO26 em vídeo de Kendo autorizado (#24): os vídeos ainda não foram fornecidos. | [baseline/F01-baseline-legado.md](baseline/F01-baseline-legado.md) |
| F02 Fundação | **Aceita em 2026-12-11.** Monorepo, lockfile com hashes e kit de governança prontos. Ambiente de contêineres validado em 2026-12-10: Docker, GPU no contêiner e Kubernetes (ADR 0005). Imagem do motor (PR #60) e Compose (PR #61) incorporados. Kubernetes incorporado (PR #62), sem GPU no cluster (E12; inferência só no navegador, ADR 0006). CI incorporado (PR #65) e exigido no merge do `main`. Ambientes e segredos no ADR 0007 (PR #66). Pendências transferidas para F06, F11 e F12. | [F02-relatorio-aceite.md](F02-relatorio-aceite.md), [F02-fundacao.md](F02-fundacao.md), [manual/01-visao-geral.md](manual/01-visao-geral.md) |
| F03 Motor de IA | **Aceita de forma condicional em 2026-12-10** (ADR 0004): pendências transferidas para #24, F04, F02 (#6) e F05 | [F03-relatorio-aceite.md](F03-relatorio-aceite.md), [F03-desacoplamento.md](F03-desacoplamento.md) |
| F04 POC no navegador | **Aceita em 2026-12-14.** WebGPU com fallback para CPU, sem servidor (ADR 0006). ONNX exportado e validado (PR #70); motor do navegador (PR #72); página da POC (PR #75); benchmark em Chrome, Edge e Firefox, com a pose dentro das tolerâncias (PR #77); ADR 0008 e CI do motor do navegador (PR #79). Pendências transferidas para #24, #74, #5, o frontend e a F08 | [F04-relatorio-aceite.md](F04-relatorio-aceite.md), [F04-poc-navegador.md](F04-poc-navegador.md), [ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md) |
| F05 Banco e migração | **Aceita em 2026-12-14** (#85). Etapas F05-01 a F05-05 incorporadas (PRs #87, #89, #91, #95 e #97), com o banco e o contêiner `senpai_db` (PRs #93 e #99). Legado importado (6.255 registros, sem duplicatas), rollback, restauração e exportações demonstrados. Pendências transferidas para F06 (object storage, RLS e L8), F10/F12 (criptografia do backup) e o ADR de retenção | [F05-relatorio-aceite.md](F05-relatorio-aceite.md), [ADR 0009](adr/0009-banco-e-migracao-do-legado.md), [F05-banco-migracao.md](F05-banco-migracao.md), [F05-erd.md](F05-erd.md) |
| F06 Backend e APIs | **Em andamento** (#103). F06-01 incorporada (PR #105): decisões N1 a N10, mapa de endpoints e matriz de permissões. F06-02 incorporada (PR #107): esqueleto da API e serviço `senpai_api`. F06-03 incorporada (PR #109): identidade. F06-04 incorporada (PR #111): dojos, convites, vínculos e RLS. F06-05 incorporada (PR #113): armazenamento de objetos cifrado, vídeos e keypoints. F06-06 incorporada (PR #115): fila, tarefas, WebSocket e análises. F06-07 aprovada em 3 partes; F06-07a incorporada (PR #119): compartilhamento, revisão de eventos e auditoria do dojo. F06-07b incorporada (PR #120): atividades, metas e pareceres. F06-07c1 incorporada (PR #121): consentimentos, declaração sobre terceiros e responsável pelo menor. F06-07c2 em revisão (#118): exportação e exclusão da conta | [F06-backend-apis.md](F06-backend-apis.md) |
| F07–F12 | Não iniciadas | [ROADMAP.md](ROADMAP.md) |

**Aceite de fase:**

- **F03:** aceite condicional registrado em 2026-12-10, no [relatório](F03-relatorio-aceite.md) e no [ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md).
- **F02:** aceite registrado em 2026-12-11, no [relatório](F02-relatorio-aceite.md).
- **F04:** aceite registrado em 2026-12-14, no [relatório](F04-relatorio-aceite.md).
- **F05:** aceite registrado em 2026-12-14, no [relatório](F05-relatorio-aceite.md).
- **Demais fases:** nenhuma tem aceite.
- **Checklist do ROADMAP:** marcado pelo responsável em 2026-12-14 (M3): F00, F02, F03 (condicional) e F04; a F01 fica sem marca até a #24. Notas no fim do [ROADMAP](ROADMAP.md).

## F03: o que já foi entregue

| Entrega | Conteúdo | Situação |
| --- | --- | --- |
| Commits iniciais em `main` | Regras de Kendo (`kendo-rules`), contratos `pose.v1` e `strike-evaluation.v1/v2`, inferência YOLO26 estrita, biomecânica com medição explícita, ADR 0001, executor seguro do legado e lockfile | incorporados |
| PR #26 | Versão `1.0.0-alpha.1`: manual, versionamento, kit de governança, ADRs 0002 e 0003 | incorporado |
| PR #27 | Rastreamento Aka/Shiro e shinai | incorporado |
| PR #28 | Detecção de golpes e Action Spotting | incorporado |
| PR #29 | Detecção do Sonkyō (limites da luta) | incorporado |
| PR #30 | Rastreamento do modo treino e ReID | incorporado |
| PR #31 | Avaliação multimodal e câmera | incorporado |
| PR #32 | `video-engine`: leitura de vídeo, cancelamento e envelope de features | incorporado |
| PR #33 | Análise de luta de ponta a ponta (`pipeline`) e contrato `match-analysis.v1` | incorporado (merge `9e780ad`) |
| PR #35 | Análise do modo treino (`training`) e contrato `training-analysis.v1` (schemas 0.4.0) | incorporado (merge `9c1d47c`) |
| PR #37 | Diagnóstico pedagógico do treino e catálogo de exercícios; campo `diagnosis` no `training-analysis.v1` (schemas 0.5.0) | incorporado (merge `a4a11e4`) |
| PR #39 | Lint (ruff) e tipos (mypy), sem mudança de comportamento | incorporado (merge `b0a933a`) |
| PR #40 | Relatório de aceite da F03 e ADR 0004 | incorporado (merge `86fd6a1`) |

Cada entrega tem teste diferencial contra o legado (tolerância 0, ou 1e-6 nos valores float do ReID) e o modo explícito aprovado no ADR 0001 e seus adendos.

## F03: pendências transferidas no aceite condicional

- **Equivalência em vídeo de Kendo real:** depende dos vídeos autorizados (#24, F01). Se mostrar divergência acima das tolerâncias, a F03 volta a ficar pendente nesse ponto.
- **Equivalência legado × WebGPU × CPU:** feita na F04 para a pose, pela cadeia PyTorch × ONNX × navegador, porque o legado roda outro modelo (D1; ADR 0008, E5). Em vídeo de Kendo real, segue no #24.
- **Revisão automatizada em CI:** F02 (#59): incorporada no PR #65 e exigida no merge do `main` desde 2026-12-11.
- **Gravação das features:** o envelope está pronto; armazenamento e retenção ficam para a F05.
- **Itens do treino fora da F03:** ver [Pendências futuras](#pendências-futuras).

## Testes (última execução: 2026-12-10, todos os alvos, depois do lint e dos tipos)

| Alvo | Resultado |
| --- | --- |
| `packages/kendo-rules` | 138 aprovados, 100% de linhas e ramos |
| `packages/schemas` | 89 aprovados, 100% |
| `services/ai-engine` | 1.361 aprovados, 100% (inclui testes com GPU); mutação do `training`: 36 de 36 detectadas; do diagnóstico: 30 de 30 |
| `services/video-engine` | 53 aprovados, 100% |
| Legado (`tools/legacy/run_legacy_tests.py`) | 581/581 aprovados |
| Lint e tipos (ruff e mypy, nos quatro componentes) | sem achados |

As cenas dos testes do motor são sintéticas. Nenhum resultado em vídeo de Kendo real foi medido ainda.

## Decisões que esperam o responsável

| Item | Decisão | Onde |
| --- | --- | --- |
| P6 | Manter ou não o sub-limiar de 0,76 do Hasuji na versão 1 dos perfis | [F03-desacoplamento.md](F03-desacoplamento.md), #17 |
| M3 | Limite fixo de Ku-totsu de 0,52 (distância entre quadris), fora do monitoramento da #13 | [F03-desacoplamento.md](F03-desacoplamento.md) |
| Maai | Normalizar pelo tamanho do corpo em vez da fração da imagem (mudança de regra; depende de vídeo real) | [F03-desacoplamento.md](F03-desacoplamento.md) |
| S8, T8, C3 | Verificação em vídeo real | #24 |
| V10 | Placar sanbon-shobu | F07 |
| Achados preservados sem decisão | 19 achados só documentados (R3, R5, S4, S5, S6, S9, S10, K5, K10, T7, T9, M6, D3, D6, D7 e L1 a L4); agrupados por área nas issues #52 (rastreamento e ReID), #53 (golpes), #54 (Sonkyō e tempos), #55 (multimodal e câmera) e #56 (diagnóstico) | [F03-relatorio-aceite.md](F03-relatorio-aceite.md), seção 9 |
| #5 | Caminho de licença do YOLO; tornar o repositório privado; LICENSE e CLA | [manual/06-governanca.md](manual/06-governanca.md) |
| #8 | Tabela de pesos por Dan | idem |
| #24 | Fornecer clipes autorizados de luta e treino | idem |

Outras issues abertas: #7 (vídeos do YouTube sem licença), #18 (drift com baseline sintética), #21 (CORS/XSRF no Streamlit), #42 a #51 (pendências futuras) e #52 a #56 (achados preservados). A #12 e a #25 foram fechadas no aceite da F03. A #63 registra o ADR 0006 (inferência só no navegador, decidida em 2026-12-11).

## Pendências futuras

Itens fora do escopo da F03, registrados para desenvolvimento futuro. Cada um precisa de proposta e aprovação próprias.

| Pendência | Origem no legado | Quando | Observação |
| --- | --- | --- | --- |
| Texto em Markdown do diagnóstico do treino (#42) | `training_feedback.diagnosis_markdown` | F07 | apresentação |
| Narrativa do Sensei por IA (#43) | `training_narrative` | F07 | |
| Evolução entre sessões de treino (#44) | `training_progress` | F05 | depende do histórico armazenado |
| Perfil cinestésico por praticante (#45) | `kenshi_style_model.KinestheticProfileManager` | F09 | grava dados de cada pessoa: exige autorização específica |
| Princípios aprendidos e fontes da web por modalidade (#46) | `TrainingAnalyzer._get_modality_knowledge` | F09 | fontes sem licença (ADR 0003) |
| Edição e gravação do catálogo de exercícios pelo sensei, com versão e aprovador (#47) | `save_exercise_catalog` | F05/F07 | D5 |
| Revisão do catálogo de exercícios por um sensei (#48) | `config/exercise_catalog.json` | antes do uso com alunos | hoje `reviewed: false` |
| Filtro de exercícios por nível e equipamento do praticante (#49) | `build_diagnosis` | F04/F06 | D2: depende do cadastro do praticante |
| Classificador treinado de modalidade (#50) | `modality_classifier` | F09 | dados licenciados (ADR 0003) |
| Vídeo anotado, cache, PDF, modo ao vivo e edição de nomes do treino (#51) | `pipeline`, telas do Streamlit | F05/F07 | |

## Passagem de contexto

- **Branch de trabalho:** `feat/f06-06-analises` (#114); `main` está em `05313c7` (merge do PR #113).
- **Último commit de código:** `a6328ab` (CI e ajuste do mypy do ai-engine, sem mudança de comportamento).
- **Aprovações:** regras do modo treino aprovadas em 2026-12-09 (G1 a G9 e K1); regras do diagnóstico aprovadas em 2026-12-10 (D1 a D7 e as cinco recomendações; adendos ao ADR 0001).
- **Aceite condicional da F03 em 2026-12-10:** registrado pelo responsável. Ações no GitHub feitas no mesmo dia: #25 e #12 fechadas, issues #42 a #56 criadas e espelhadas em [backlog/BACKLOG.md](backlog/BACKLOG.md).
- **Issues ativas:** #103 (F06), #118 (F06-07c) e #74 (benchmark no equipamento do cliente). #104 (F06-01), #106 (F06-02), #108 (F06-03), #110 (F06-04), #112 (F06-05), #114 (F06-06), #116 (F06-07a) e #117 (F06-07b) fechadas pelos PRs #105, #107, #109, #111, #113, #115, #119 e #120. #85 (F05) fechada com o registro do aceite; #92, #94, #96, #98 e #100 fechadas pelos PRs #93, #95, #97, #99 e #101. #68 e #78 fechadas em 2026-12-14, com o aceite da F04; #81 fechada pelo PR #82; #83 fechada pelo PR #84; #86 fechada pelo PR #87; #88 fechada pelo PR #89; #90 fechada pelo PR #91.
- **F02 aceita em 2026-12-11:** #59 fechada. Ambiente instalado pelo responsável e validado em 2026-12-10 (etapa F02-01, ADR 0005).
- **F02-02 (imagem do motor):** incorporada (PR #60, merge `3f3ce6a`).
- **F02-03 (Compose):** incorporada (PR #61, merge `b61efd1`).
- **F02-04 (Kubernetes):** incorporada (PR #62, merge `031a321`). GPU no Kubernetes fora do escopo (E12, ADR 0006, merge `5e5c689`).
- **F02-05 (CI):** incorporada (PR #65, merge `f84330b`). Desde 2026-12-11 o `main` exige o check do CI; desde 2026-12-14 exige também os jobs do motor do navegador e de `tools/model` (#81).
- **F02-06:** incorporada (PR #66, merge `05daff2`): ADR 0007, `.env.example` e [relatório de aceite da F02](F02-relatorio-aceite.md).
- **F04-01:** incorporada (PR #69, merge `ae4ce86`). Decisões D1 a D3 aprovadas em 2026-12-11 ([F04-poc-navegador.md](F04-poc-navegador.md)).
- **F04-02:** incorporada (PR #70, merge `7020ee5`). ONNX validado contra o PyTorch em CPU, no mesmo modo do `ai-engine` (até 0,0003 px).
- **F04-03:** incorporada (PR #72, merge `c7af77d`); #71 fechada. Motor do navegador com redimensionamento igual ao do OpenCV (D4, aprovada em 2026-12-11); em CPU, igual ao ONNX em Python (até 0,0003 px).
- **F04-04:** incorporada (PR #75, merge `9ef81ab`); #73 fechada. Achados Q1 a Q7 em [F04-poc-navegador.md](F04-poc-navegador.md).
- **F04-05:** incorporada (PR #77, merge `5f3100d`); #76 fechada. Decisões D5 a D8 aprovadas em 2026-12-11. Parte A (página de benchmark e `compare_browser.py`). Parte B (rodadas do responsável em Chrome 159, Edge 159 e Firefox 162, em 2026-12-14) e Parte C (análise, achados B1 a B8 e matriz de compatibilidade em [F04-poc-navegador.md](F04-poc-navegador.md)). Os JSONs das rodadas ficam fora do Git.
- **Correção na F04-05:** o teste `test_versioned_reference_is_up_to_date` de `tools/model` falhava desde a F04-03: o `reference.json` versionado tinha o mesmo conteúdo do gerador, mas outra formatação. O arquivo foi gerado de novo, sem mudar nenhum caso (aprovado em 2026-12-11). Desde a F04-06, o CI roda `tools/model` (P5).
- **F04-06:** incorporada (PR #79, merge `55f30ae`); #78 fechada. Decisões E1 a E6 aprovadas em 2026-12-14 ([ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md)); jobs `browser-engine` e `ferramentas-modelo` no CI; [relatório de aceite da F04](F04-relatorio-aceite.md).
- **F04 aceita em 2026-12-14:** #68 fechada; pendências transferidas na seção 12 do [relatório](F04-relatorio-aceite.md).
- **Remoção do código CUDA:** incorporada (PR #84, merge `1af8605`); #83 fechada. Decisões R1 a R4 aprovadas em 2026-12-14. O carregador saiu do `ai-engine` e virou a referência PyTorch em CPU de `tools/model/torch_pose.py`; os testes com o modelo real foram junto. A imagem usa o lockfile do CI, sem torch; o Compose não reserva GPU nem monta os pesos; o Kubernetes não tem mais o volume do modelo. Pendência do ADR 0006 concluída.
- **F05-01:** incorporada (PR #87, merge `a88ec9f`); #86 fechada. Decisões G1 a G7 aprovadas em 2026-12-14 ([F05-banco-migracao.md](F05-banco-migracao.md)). Dicionário gerado por `tools/legacy/inventory_json.py`, sem valores; achados L1 a L7. Decisão pendente para a F05-03: o fuso das datas do legado sem fuso (L4).
- **F05-02:** incorporada (PR #89, merge `eb4b430`); #88 fechada. Decisões H1 a H4 aprovadas em 2026-12-14 ([F05-banco-migracao.md](F05-banco-migracao.md)). PostgreSQL 17 fixado por digest no perfil `core`; `apps/backend` com conexão, `verificar` e Alembic sem revisões; job Python do CI com banco próprio. O `.env` local e o volume `senpai-pgdata` existem nesta máquina, fora do Git.
- **F05-03:** incorporada (PR #91, merge `39d7a28`); #90 fechada. decisões I1 a I6 e L4 (America/Sao_Paulo) aprovadas em 2026-12-14. Revisão `d47c711ce662`: 14 tabelas em `app`, 8 em `legado`, a view `configuracao_vigente`, triggers de imutabilidade e o dojo técnico. Aplicada no banco local, ainda sem dados.
- **Nome do banco:** incorporado (PR #93, merge `adfb003`); #92 fechada. `senpai_db`, a pedido do responsável em 2026-12-14 (maiúsculas descartadas: o PostgreSQL as converte sem aspas). O usuário continua `senpai`. No banco local, o `senpai_db` foi criado com o esquema e o `senpai` (sem dados) foi apagado.
- **F05-04:** incorporada (PR #95, merge `fbeb671`); #94 fechada. Decisões J1 a J7 aprovadas em 2026-12-14. Importador `python -m senpai_backend importar-legado`. No `senpai_db`: dry-run e duas execuções reais em 2026-12-14, com 6.255 registros de 39 arquivos, 0 rejeições, a segunda execução com 0 importados e 6.255 repetidos, e todos os arquivos reconciliados e remontados. Relatórios fora do Git, em `D:\Projetos\Senpai-MS\test-runs\f05-04\`.
- **F05-05:** incorporada (PR #97, merge `592eac6`); #96 fechada. decisões K1 a K6 aprovadas em 2026-12-14; achado L8 (o `id_legado` de `revisao_golpe` e `rotulo` tem nomes de vídeo) decidido no mesmo dia: hash no CSV. Revisão `a467db8067c2` aplicada no `senpai_db`. Demonstração num banco restaurado do backup: rollback do lote "real 1" (6.255 registros), conferência, reimportação e conferência de novo; exportação do `senpai_db` igual à origem nos 39 documentos. O banco restaurado foi apagado; o backup fica em `D:\Projetos\Senpai-MS\backups\db\`, fora do Git.
- **Nome do contêiner:** incorporado (PR #99, merge `b297d35`); #98 fechada. O contêiner do banco se chama `senpai_db`; convenção `senpai_<função>` para os serviços contínuos.
- **F05-06 (#100):** decisões M1 a M3 aprovadas em 2026-12-14. [Relatório de aceite da F05](F05-relatorio-aceite.md) e [ADR 0009](adr/0009-banco-e-migracao-do-legado.md). A interface de armazenamento de objetos (G5) foi transferida para a F06 (M1).
- **F05-06:** incorporada (PR #101, merge `ade83db`); #100 fechada.
- **F05 aceita em 2026-12-14:** pendências transferidas na seção 12 do [relatório](F05-relatorio-aceite.md); #85 fechada.
- **F06-01:** incorporada (PR #105, merge `f52cbd2`); #104 fechada. Decisões N1 a N10 aprovadas em 2026-12-14 ([F06-backend-apis.md](F06-backend-apis.md)): identidade própria com MFA obrigatório, RLS por dojo, fila no PostgreSQL, armazenamento local com URLs temporárias, FastAPI com RFC 9457, regras no servidor, menores sem afirmação de conformidade, `id_legado` mantido e serviço `senpai_api`.
- **F06-02:** incorporada (PR #107, merge `47ba79b`); #106 fechada. Decisões O1 a O4 aprovadas em 2026-12-14 ([F06-backend-apis.md](F06-backend-apis.md)): FastAPI 0.163.2 (compatível com o Starlette do legado), `/api/v1/health` e `/api/v1/ready`, imagem própria e banco só no `/ready` até a F06-04. Em 2026-12-15, o responsável decidiu passar a CA do Norton ao build como segredo opcional do BuildKit (API e motor), porque o antivírus intercepta o HTTPS da VM do Docker Desktop. O `senpai_api` subiu saudável no Docker local, com `/ready` pronto contra o `senpai_db`. A porta 8000 desta máquina está ocupada por outro programa; a validação usou `SENPAI_API_PORT=8080`.
- **F06-03:** incorporada (PR #109, merge `6d915ea`); #108 fechada. Decisões P1 a P8 aprovadas em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `087507b56aad` aplicada no `senpai_db`, sem mexer no legado. O `.env` local ganhou `SENPAI_CHAVE_SEGREDOS` (gerada, nunca mostrada) e `SENPAI_EMAIL_DIR` (`D:\Projetos\Senpai-MS\emails`). Demonstração de ponta a ponta no `senpai_api` (porta 8080) com uma conta de teste `demo-f0603-*@example.invalid`, que ficou no banco; nenhum segredo apareceu no log.
- **F06-04:** incorporada (PR #111, merge `c4691d4`); #110 fechada. Decisões Q1 a Q8 aprovadas em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `57a81cceaa61` aplicada no `senpai_db`, sem mexer no legado (6.255 registros). O `.env` local ganhou `SENPAI_APP_DB_PASSWORD` (gerada, nunca mostrada), e o login do `senpai_app` foi ligado com `banco senha-app`. O `senpai_api` (porta 8080) agora conecta como `senpai_app`, com `/ready` pronto. Demonstração com contas `demo-f0604-*@example.invalid` (uma delas administradora) e dois dojos de demonstração, que ficaram no banco; nenhum segredo nem e-mail apareceu no log.
- **F06-05:** incorporada (PR #113, merge `05313c7`); #112 fechada. decisões R1 a R9 aprovadas em 2026-12-15, com vídeos e keypoints cifrados na aplicação ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `6a273a868f7c` aplicada no `senpai_db`, sem mexer no legado (6.255 registros). O `.env` local ganhou `SENPAI_OBJETOS_DIR` e `SENPAI_POSE_PESOS_SHA256` (o SHA-256 do ONNX aprovado), e a pasta `D:\Projetos\Senpai-MS\objetos` guarda os objetos cifrados. O `senpai_api` (porta 8080) foi reconstruído, com `/ready` pronto. Demonstração só com arquivos sintéticos, sem vídeo real nem pessoa: envio, conclusão, leitura com Range, keypoints com gzip, recusas por papel, por dojo, por URL e por conteúdo, e descarte. As contas `demo-f0605-*@example.invalid` (uma delas administradora), dois dojos de demonstração e os registros desses envios ficaram no banco. O vídeo descartado não deixou arquivo; ficaram na pasta só os keypoints sintéticos cifrados, e o segundo vídeo declarado continua pendente, até a limpeza (`objetos limpar`) expirá-lo. Nenhum segredo nem e-mail apareceu no log.
- **F06-06:** incorporada (PR #115, merge `93eccd2`); #114 fechada. Decisões S1 a S10 e pontos 1 a 3 aprovados em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)); a dependência `websockets` foi aprovada à parte no mesmo dia, depois que a demonstração mostrou o WebSocket recusado (404) no contêiner. Revisão `1dbbb6926ea1` aplicada no `senpai_db`, sem mexer no legado (6.255 registros); os 3 perfis do legado registrados como versão 1, aprovados pelo "responsável pelo produto". `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar. O Docker Desktop estava fechado depois de a máquina reiniciar: foi aberto, e só o `senpai_db` foi reiniciado. Demonstração só com poses sintéticas (cenas do `ai-engine`, sem vídeo nem pessoa): idempotência (428, 202, 200, 409), progresso pelo WebSocket até `concluida`, análise com o aviso `sem_imagem`, eventos e avaliações, reprocessamento com o perfil `rigido`, golpe indeterminado sem avaliação, treino, `fila-cheia` (429), cancelamento e recusas por papel, por dojo e no WebSocket (handshake recusado com 403). Ficaram no banco 17 contas `demo-f0606-*@example.invalid` de três execuções (duas delas administradoras), 4 dojos de demonstração, 4 keypoints sintéticos cifrados e 7 análises. Nenhum segredo nem e-mail apareceu nos logs. O limite de 10 cadastros por IP em 15 minutos (P4) barrou a segunda tentativa; a demonstração esperou a janela.
- **F06-07:** decisões T0 a T11 aprovadas em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)), em três partes, cada uma com issue, PR e merge próprios: F06-07a (#116), F06-07b (#117) e F06-07c (#118).
- **F06-07a:** incorporada (PR #119, merge `2271c7e`); #116 fechada. Decisões T1 a T4. Revisão `3c5e8f0a7b21` aplicada no `senpai_db` (a tabela `revisao` estava vazia), sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Demonstração só com dados sintéticos (cena 1 do `ai-engine` e um vídeo que é só cabeçalho MP4 e zeros, sem pessoa): leitura negada sem compartilhamento (403), recusas ao conceder (outro kendoca e gestor de outro dojo, 422; professor concedendo, 403), leitura de sessão, análise, eventos, sessões e histórico com o compartilhamento, URL do vídeo negada sem o escopo e liberada com ele (bytes iguais ao enviado), professor sem pedir análise nem descartar (403), revisões `confirma` e `discorda` com as avaliações originais intactas, gestor sem revisar (403), auditoria do dojo para gestor e administrador (40 itens, só metadados) e negada ao professor (403) e ao gestor de outro dojo (404), revogação com efeito na requisição seguinte e segunda revogação recusada (409). Ficaram no banco 7 contas `demo-f0607-*@example.invalid` (uma administradora), 2 dojos de demonstração, 2 compartilhamentos (um revogado na troca de escopo, outro na revogação), 2 revisões, 1 vídeo sintético e 1 análise; na pasta de objetos, o vídeo e os keypoints sintéticos, cifrados. Nenhum segredo, e-mail ou texto de nota apareceu nos logs.
- **F06-07b:** incorporada (PR #120, merge `35737ad`); #117 fechada. Decisão T5. Revisão `8b2d4f6e1a93` aplicada no `senpai_db` em 2026-12-16, sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Demonstração só com dados sintéticos (keypoints da cena 1 do `ai-engine`, textos de demonstração): atividades criadas por professor e gestor e negadas ao kendoca (403) e a outro dojo (404), cancelamento pelo gestor e o repetido recusado (409); metas negadas sem compartilhamento e ao gestor (403), lidas pelo aluno e negadas a outro aluno (403), concluídas só pelo professor que criou e recusadas depois de encerradas (409); pareceres ligados à análise e à sessão, com as recusas de ligação dupla (422) e de tipo fora da lista (422); depois da revogação, o professor não escreve nem altera (403) e o aluno continua vendo tudo; o administrador da plataforma não vê (404). Ficaram no banco 7 contas `demo-f0607b-*@example.invalid` (uma administradora), 2 dojos de demonstração, 2 atividades, 2 metas, 2 pareceres e 1 análise sintética. Nenhum segredo, e-mail ou texto de demonstração apareceu nos logs.
- **F06-07c:** respostas do responsável em 2026-12-16 ([F06-backend-apis.md](F06-backend-apis.md)): o responsável vê o perfil, os vínculos, os consentimentos e a exportação do menor; só ele concede os consentimentos do menor; dois PRs na #118, F06-07c1 (T6, T7 e T9) e F06-07c2 (T8 e T10), cada um com migração e merge próprios.
- **F06-07c1:** incorporada (PR #121, merge `7420d47`); a #118 continua aberta para a F06-07c2. decisões T6, T7 e T9. Revisão `5e7a9c1d3f40` aplicada no `senpai_db` em 2026-12-16 (sem consentimentos antes), sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Demonstração só com contas e arquivos sintéticos (um vídeo que é só cabeçalho MP4 e zeros): termos públicos (6, todos rascunho); vídeo recusado sem consentimento (403) e com declaração antiga (409); consentimento com versão antiga recusado (409), concedido (201) e repetido sem mudança (200); gestor (403) e pessoa sem vínculo (404) recusados; vídeo aceito, com o consentimento e a declaração guardados; revogação, segunda revogação recusada (409) e vídeo recusado depois dela (403). Menor: cadastro sem o e-mail do responsável recusado (403), login esperando o responsável (403), confirmação por outra conta recusada (403) e pelo responsável aceita, link reusado recusado (400); o menor não consente (403) nem envia vídeo sem o consentimento (403); o responsável vê o menor, concede, e o vídeo do menor é aceito; a revogação encerra a sessão do menor (401) e suspende a conta (403 no login); conceder de novo reativa; outra conta não vê o menor (404). A correção da data de nascimento pela linha de comando encerrou a tutela: o responsável perdeu o acesso (404) e o ex-menor consentiu por conta própria. Ficaram no banco 6 contas `demo-f0607c1-*@example.invalid` (uma administradora), 1 dojo de demonstração, 5 consentimentos (2 revogados), 1 pedido de responsável encerrado e 2 vídeos sintéticos cifrados. O consentimento de serviço que o responsável concedeu continua vigente depois da maioridade, até o titular revogar ou conceder outro. Nenhum segredo, e-mail ou traceback apareceu nos logs.
- **F06-07c2 (#118, em revisão):** decisões T8 e T10, com as recomendações P1 a P5 aprovadas em 2026-12-16 ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `7c2e4a9b1d60` aplicada no `senpai_db` em 2026-12-16 (sem exportações antes; 10 tarefas, todas de análise), sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Testes do backend: 413 aprovados, cobertura 100%; legado 581/581 pelo executor seguro, dados idênticos à foto. Demonstração só com contas e arquivos sintéticos: keypoints recusados sem consentimento de serviço (403, P4); exportação com mídia pedida (202), segunda recusada enquanto a primeira estava aberta (409) e link recusado antes de ficar pronta (409); o ZIP baixado pelo link de 5 minutos veio como anexo `application/zip`, com 15 arquivos JSON, o vídeo igual ao enviado, manifesto com SHA-256 conferido e sem caminho interno do armazenamento; outra conta não abre o link (404). Exclusão: único gestor recusado (409, P2); senha errada recusada (403); pedido com senha e MFA aceito (202), com a sessão encerrada (401) e o login recusado durante o prazo (403); cancelamento pelo link do e-mail (200) e link reusado recusado (400); novo pedido e, com o prazo de 7 dias antecipado pela linha de comando só para essa tarefa, a conta foi excluída: login (401), link de cancelamento (400) e o professor sem os compartilhamentos dela (0). Responsável: exporta o menor (o ZIP traz o perfil do menor, sem o e-mail do responsável), pede a exclusão do menor (a sessão do menor cai, a do responsável continua), pedido repetido recusado (409), cancela e o menor entra de novo; outra conta recusada (404) nas duas ações. Ficaram no banco 6 contas `demo-f0607c2-*@example.invalid` ativas (uma administradora), 1 conta excluída e 1 exportação do menor, que a limpeza apaga quando expirar. Nenhum segredo, e-mail ou traceback apareceu nos logs.
- **Próxima alteração proposta:** depois do merge da F06-07c2, fechar a #118 e preparar a F06-08. Mudar o contrato `pose.v1` para tirar `cuda` dos valores de `runtime` também exige proposta própria. Mudar o contrato `pose.v1` para tirar `cuda` dos valores de `runtime` também exige proposta própria.
