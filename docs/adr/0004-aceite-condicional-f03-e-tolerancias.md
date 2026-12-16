# ADR 0004: aceite condicional da F03, replanejamento e tolerâncias de equivalência

- **Situação:** aceita em 2026-12-10. O responsável registrou o aceite condicional da F03 no mesmo dia ([relatório](../F03-relatorio-aceite.md)).
- **Data:** 2026-12-10
- **Decisão de:** responsável pelo produto.
- **Issues:** #25, #24, #6 e #12.

## Contexto

- **Ordem das fases:** o kit pede o aceite da fase anterior antes de começar a próxima. A F03 avançou sem o aceite da F01 nem o da F02:
  - **F01:** a baseline dos testes do legado está concluída (581/581), mas a baseline com YOLO26 em vídeo de Kendo autorizado depende dos vídeos (#24), que ainda não foram fornecidos.
  - **F02:** o monorepo, o lockfile e o kit estão prontos. Docker, Kubernetes, POC de GPU e CI dependem do ambiente local (#6).
- **Equivalência da F03:** foi provada em cenas sintéticas e no caminho real com GPU, mas não em Kendo real.
- **Tolerâncias:** estavam no documento da F03 como "sujeitas a aprovação". O gate AC-06 exige tolerâncias previamente aprovadas.

## Decisões

### 1. Aceite condicional da F03

A F03 pode ser aceita com estas pendências transferidas:

| Pendência | Vai para |
| --- | --- |
| Equivalência e baseline em vídeo de Kendo real | #24 (F01) |
| Equivalência legado × WebGPU | F04 |
| Revisão automatizada em CI, Docker e Kubernetes | F02 (#6) |
| Gravação das features, retenção e armazenamento | F05 |

- **Regra:** o aceite condicional não marca a F01 nem a F02 como aceitas.
- **Se o #24 mostrar divergência:** se a equivalência em Kendo real mostrar diferença acima das tolerâncias abaixo, a F03 volta a ficar pendente nesse ponto.

### 2. Tolerâncias aprovadas para equivalência com o legado

| Camada | Tolerância |
| --- | --- |
| Regras de decisão (`kendo-rules`) | 0 (idêntico) |
| Rastreamento Aka/Shiro e shinai | 0 |
| Detecção de golpes e Action Spotting | 0 |
| Detecção do Sonkyō | 0 |
| Avaliação multimodal e câmera | 0 |
| Leitura de vídeo (frames) | 0 |
| Análise de luta de ponta a ponta | 0 |
| Análise do modo treino e diagnóstico pedagógico | 0 (NaN igual a NaN) |
| Biomecânica (`motion`) | 1e-9 absoluto |
| Coordenadas normalizadas (`legacy_adapter`) | 1e-6 absoluto |
| ReID | 1e-6 absoluto nos valores float; 0 no resto |

Qualquer mudança nessa tabela exige um novo ADR.

### 3. Decisões de regra adiadas

**P6, M3, Maai, S8, T8, C3 e V10** continuam com o comportamento atual. Elas estão listadas no [registro de progresso](../PROGRESSO.md).

### 4. Ações no GitHub só depois do aceite

Estas ações só acontecem depois do aceite:
- fechar a #25 com resumo;
- fechar a #12: a duplicata de `evaluate_hasuji` não foi portada, e o motor novo usa um único `HasujiEvaluator` em `multimodal/yuko.py`;
- criar as issues das pendências futuras e dos achados só documentados, agrupados por área.

**Executado em 2026-12-10:** #25 e #12 fechadas; issues #42 a #51 (pendências futuras) e #52 a #56 (achados por área) criadas.

## Consequências

- **Antes da F04:** a próxima fase recomendada é concluir a F02 (#6), para que a revisão automatizada exista antes do WebGPU.
- **Risco residual:** sem vídeo real, o comportamento em Kendo real não está medido. O relatório de aceite registra esse risco.
