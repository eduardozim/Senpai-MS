# Relatório de aceite da Fase 03: motor de IA desacoplado

- **Data:** 2026-12-10
- **Issue:** #25
- **Situação:** **aceite condicional** registrado pelo responsável em 2026-12-10, com as pendências abaixo transferidas para outras fases ([ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md))

Este relatório segue o "Modelo de aceite da fase" do [ROADMAP](ROADMAP.md). Neste documento:
- **Observado** é o que foi executado e medido.
- **Inferido** é o que vem da leitura do código.
- **Pendente** é o que não foi feito.

## 1. Fase e escopo aprovado

Pelo prompt da fase (`prompts/03_FASE_MOTOR_IA.md`), o objetivo é extrair a lógica do Streamlit sem alterar comportamento. Isso inclui:
- adaptadores de entrada;
- pose YOLO26;
- tracking e movimento;
- regras de Kendo e avaliação;
- persistência;
- contratos versionados.

O gate de aceite é o AC-01/06/10: equivalência dentro da tolerância aprovada e nenhuma regra crítica perdida.

Ao longo da fase, o responsável aprovou um segundo modo de cálculo, o **modo explícito** (ADR 0001 e adendos). Ele corrige problemas do legado sem perder a equivalência, porque o modo idêntico ao legado continua disponível e testado.

## 2. Alterações autorizadas

| Entrega | Commit | Merge |
| --- | --- | --- |
| PR #26: regras de Kendo (`67ce009`, `6ca21b5`, `1abe4ed`), contratos `pose.v1` e `strike-evaluation.v1/v2` e pose YOLO26 estrita (`97e934a`, `e1dfd24`), biomecânica com medição explícita (`98bb2fe`), ADR 0001 (`4d6798e`), executor seguro do legado (`82647d1`), lockfile (`a7abc7d`), kit de governança, ADRs 0002 e 0003, manual e versão `1.0.0-alpha.1` | 17 commits, de `9b6ac53` a `9b8cf94` | `cd0f1d5` |
| PR #27: rastreamento Aka/Shiro e shinai | `e5de687` | `e2d1e52` |
| PR #28: detecção de golpes e Action Spotting | `33b9861` | `0a8f664` |
| PR #29: detecção do Sonkyō | `9dae595` | `f6de425` |
| PR #30: rastreamento do modo treino e ReID | `0ae3642` | `dd43436` |
| PR #31: avaliação multimodal e câmera | `b6817a5` | `45372fa` |
| PR #32: `video-engine` (leitura, cancelamento, envelope de features) | `d45e571` | `ff33f63` |
| PR #33: análise de luta de ponta a ponta e `match-analysis.v1`, mais o registro de progresso | `1de0ccc`, `4e7abef` | `9e780ad` |
| PR #35: análise do modo treino e `training-analysis.v1` | `7c71954` | `9c1d47c` |
| PR #37: diagnóstico pedagógico do treino e catálogo de exercícios | `e84ee24` | `a4a11e4` |
| PR #39: lint (ruff) e tipos (mypy), sem mudança de comportamento | `ce98945` | `b0a933a` |
| PR #40: este relatório e o ADR 0004 | `65542e7` | `86fd6a1` |
| PRs #34, #36 e #38: registro de progresso | `a7d5594`, `30b91ee`, `ece67ea` | `4075ffb`, `a703ae9`, `a05c78a` |

Cada alteração teve proposta e aprovação próprias. As decisões de regra estão nos adendos de 2026-12-08, 2026-12-09 e 2026-12-10 ao [ADR 0001](adr/0001-regras-kendo-medicao-explicita.md).

## 3. Evidências

### 3.1 Testes (observado em 2026-12-10, no commit `ce98945`)

| Alvo | Resultado | Cobertura |
| --- | --- | --- |
| `packages/kendo-rules` | 138 aprovados | 100% de linhas e ramos |
| `packages/schemas` | 89 aprovados | 100% |
| `services/video-engine` | 53 aprovados | 100% |
| `services/ai-engine` (inclui GPU) | 1.361 aprovados | 100% |
| Legado (`tools/legacy/run_legacy_tests.py`) | 581/581 aprovados; dados restaurados e idênticos à foto | não medida nesta execução |
| ruff e mypy, nos quatro componentes | sem achados | — |

Os commits seguintes deste relatório só mudam documentação.

### 3.2 Equivalência com o legado (observado)

| Componente | Evidência | Tolerância |
| --- | --- | --- |
| Regras de decisão | mais de 150 mil casos contra o `calibrator.py` | 0 |
| Biomecânica | 4 mil históricos | 1e-9 |
| Conversão de pose para o formato do legado | saídas reais do YOLO26 | 1e-6 |
| Rastreamento, golpes, Sonkyō, multimodal | cenas sintéticas aleatórias e testes nos limiares | 0 |
| ReID | cenas sintéticas | 1e-6 nos valores float; 0 no resto |
| Leitura de vídeo | frames idênticos aos do legado | 0 |
| Luta de ponta a ponta | 16 lutas sintéticas contra a transcrição de `process_video` | 0 |
| Modo treino | 30 cenas sintéticas e um vídeo de mais de 6 minutos contra o `TrainingAnalyzer` | 0 (NaN igual a NaN) |
| Diagnóstico pedagógico | 600 combinações contra `build_diagnosis`; 230 diagnósticos nas 30 cenas | 0 |

- **Testes de mutação:**
  - pose e biomecânica: 4 de 4 detectadas;
  - `training`: 36 de 36;
  - diagnóstico: 30 de 30.
- **Caminho real com GPU:** vídeo, YOLO26 e documento final, verificado com imagens de exemplo do Ultralytics. Não são imagens de Kendo.

### 3.3 Regras críticas

- **Mapeamento:** o README do `ai-engine` mapeia cada módulo do legado para o novo.
- **Achados:** os 89 identificadores de achado da fase estão na seção 9, cada um com o seu estado. G7 e D4 são o mesmo achado.
- **Nenhuma regra perdida:** nenhuma regra do legado foi perdida. O modo idêntico ao legado reproduz todas as regras portadas.
- **Fora do motor:** R4, P3 e P4 não foram portados de propósito (seção 9). Nenhum deles é regra de avaliação de golpe.

## 4. Cobertura

- **Os quatro componentes novos:** 100% de linhas e ramos, com `fail_under = 100`. O kit exige no mínimo 80%.
- **Linhas excluídas:** 10 linhas do `ai-engine` estão marcadas como `pragma: no cover`, cada uma com o motivo:
  - 8 são inalcançáveis, entre elas as dos achados S10 e D7 (em `tracking/combatant.py:997`, o motivo está no comentário acima);
  - 1 depende do ambiente (falta do Ultralytics);
  - 1 só serve ao verificador de tipos.

## 5. Testes não realizados e motivo

| Teste | Motivo | Para onde vai |
| --- | --- | --- |
| Equivalência em vídeo de Kendo real | os vídeos autorizados ainda não foram fornecidos | #24 (F01) |
| Equivalência legado × WebGPU | o WebGPU é escopo da F04 | F04 |
| E2E, carga e benchmarks por hardware | ainda não há serviço nem interface; os benchmarks dependem dos vídeos | F06, F07, F11 e #24 |
| Segurança (varredura automatizada) | ainda não há CI nem serviço exposto | F02 (#6), F06 e F11 |
| Revisão automatizada (CI) | o ambiente Docker, WSL2 e Kubernetes ainda não está instalado | F02 (#6) |
| Sincronização e fusão multicâmera | escopo da F08 | F08 |
| Gravação das features em disco | depende da política de retenção e do armazenamento | F05 |

## 6. Riscos

- **Cenas sintéticas:** toda a equivalência foi provada com elas. O comportamento em Kendo real (oclusão, bogu, vários praticantes) não foi medido.
- **Heurísticas sem calibração:** limiares, notas e referências do legado continuam sem calibração (S1, T8, C3, D6). O modo explícito evita valores inventados, mas não calibra.
- **Fases anteriores sem aceite:**
  - a F01 está incompleta (#24);
  - a F02 está parcial (#6);
  - o prompt da fase pede o aceite da fase anterior antes de começar. O ADR 0004 registra esse desvio.
- **Achados só documentados:** 19 deles (seção 9) não têm decisão nem issue. Alguns pesam no resultado, por exemplo o S10 (o filtro de falsos disparos nunca suprime) e o R5 (lutador vira árbitro).
- **Licença do YOLO para uso comercial:** ainda está pendente (#5).

## 7. Critérios aceitos e pendentes

| Critério | Atendido nesta fase | Pendente |
| --- | --- | --- |
| **AC-01** (PR-01/10) | Inventário do legado (F00); branch `legacy/streamlit-v0.4.2.0` preservada; rastreabilidade legado → novo por módulo | Comparação Streamlit × nova solução com vídeos de referência (#24) |
| **AC-06** (PR-07) | Equivalência legado × CUDA dentro das tolerâncias aprovadas, em cenas sintéticas; tracking e troca de identidade testados nas cenas | Dataset anotado de referência (#24); WebGPU (F04); sincronização e fusão multicâmera (F08); revisão humana e reprocessamento sem sobrescrita (F05/F06) |
| **AC-10** (PR-10) | Cobertura de 100% (mínimo de 80%); regras críticas cobertas; lint e tipos; testes unitários, de integração e de regressão; documentação técnica dos componentes | E2E, segurança, carga e benchmarks (F06, F07, F11); revisão automatizada em CI (F02); API, manual de usuário, guia administrativo e runbooks (fases seguintes) |

## 8. Rollback

- **Por entrega:** cada uma é um merge em `main` e pode ser revertida isoladamente com `git revert -m 1 <merge>`.
- **Legado:** o Streamlit continua intacto na branch `legacy/streamlit-v0.4.2.0` e na cópia congelada `legacy/streamlit/`.
- **Escopo da fase:** nenhum dado, modelo ou vídeo foi apagado ou migrado.

## 9. Achados da fase: estado consolidado

**Tratado** quer dizer: corrigido no modo explícito com aprovação do responsável. O modo idêntico ao legado mantém o comportamento antigo, só para provar a equivalência. O detalhe de cada achado está em [F03-desacoplamento.md](F03-desacoplamento.md).

| Estado | Achados | Quantidade |
| --- | --- | --- |
| **Tratado** | A10, A11, A13, R1, R2, S1, S2, S3, S7, K1, K2, K3, K4, K6, K7, K8, K9 (também na cópia), T1, T2, T3, T4, T5, T6, T10, M1, M2, M4, M5, M7, M8, M9, C1, C2, C4, V1 a V9, P1, P2, P5, G1, G2, G3, G5, G6, G6b, G7 (= D4), G8, G9, D1, D4, D5 | 58 |
| **Resolvido no motor novo; issue aberta até o aceite** | A12 (#12): o motor novo tem um único `HasujiEvaluator` | 1 |
| **Decisão pendente do responsável** | P6 (#17), M3; Maai em fração da imagem (ligado a C1) | 2 + Maai |
| **Depende de vídeo real** | S8, T8, C3 (#24) | 3 |
| **Pendência futura com fase indicada** | V10 (F07), D2 (F04/F06), G4 (#7, F09) | 3 |
| **Não portado de propósito** | R4 (pessoa fabricada em vídeo demo), P3 (estilo individual, F09), P4 (resumo de câmera sem golpes) | 3 |
| **Só documentado: sem decisão e sem issue** | R3, R5, S4, S5, S6, S9, S10, K5, K10, T7, T9, M6, D3, D6, D7, L1, L2, L3, L4 | 19 |

Os achados "só documentados" estão preservados no modo idêntico ao legado. No modo explícito, alguns já não têm efeito, por exemplo o R3, porque pontos projetados não são usados. Isso não foi verificado um a um.

Por natureza, eles se dividem assim:
- **Código morto ou regra que nunca age:** S6, K5, K10, T7, T9, M6, D7, L1, L2, L3.
- **Regra que pode mudar o resultado:**
  - R5 (lutador vira árbitro);
  - S9 (laço sem avanço com espera 0; o pipeline usa 35);
  - S10 (o filtro nunca suprime);
  - D3 (filtro de formato aberto com modalidade desconhecida);
  - L4 (erro de tempo vira 0 em silêncio).
- **Descrição enganosa ou heurística:** S4 ("probabilidades" fixas), S5 (ramos nunca usados), D6 (referências sem calibração).

**Proposta:** depois do aceite, criar issues agrupadas por área: rastreamento, golpes, Sonkyō, multimodal, treino e diagnóstico. Cada correção precisa de proposta e aprovação próprias, porque parte delas muda regra.

## 10. Decisão solicitada ao responsável

1. **Aceite da F03:** condicional, com as transferências do ADR 0004. As alternativas são aceite pleno ou recusa com ajustes.
2. **Tolerâncias aprovadas:** confirmar a tabela do ADR 0004.
3. **Depois do aceite, autorizar estas ações no GitHub:**
   - fechar a #25 com resumo;
   - fechar a #12 com a evidência;
   - criar as issues das 10 pendências futuras e dos achados só documentados, agrupados por área.

## 11. Próxima fase proposta

Recomendação: **concluir a F02 (#6) antes da F04.** O CI e o ambiente Docker/Kubernetes dão a revisão automatizada que o AC-10 exige e servem de base para a POC de GPU e para o WebGPU.

Em paralelo, os vídeos autorizados (#24) destravam a baseline da F01 e a equivalência em Kendo real, que é a principal pendência desta fase.

## 12. Decisão registrada (2026-12-10)

O responsável registrou o **aceite condicional** da F03 e autorizou as ações no GitHub.

- **#25:** fechada com resumo.
- **#12:** fechada com a evidência.
- **#42 a #51:** pendências futuras PF-01 a PF-10.
- **#52 a #56:** os 19 achados só documentados, agrupados por área:

| Issue | Área | Achados |
| --- | --- | --- |
| #52 | Rastreamento e ReID | R3, R5, T7, T9, L3 |
| #53 | Detecção de golpes | S4, S5, S6, S9, S10 |
| #54 | Sonkyō e leitura de tempos | K5, K10, L4 |
| #55 | Multimodal e câmera | M6, L1, L2 |
| #56 | Diagnóstico pedagógico | D3, D6, D7 |
