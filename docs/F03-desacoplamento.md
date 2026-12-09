# Fase 03: desacoplamento do motor de IA (andamento)

O critério de aceite da fase (AC-01/06/10) exige duas coisas: equivalência com o legado dentro da tolerância aprovada e nenhuma regra crítica perdida.

## Tolerâncias usadas (sujeitas a aprovação)

| Camada | Tolerância | Motivo |
|---|---|---|
| Regras de decisão (`kendo-rules`) | **0** (resultado idêntico) | mesma aritmética e mesma ordem de operações |
| Biomecânica (`motion`) | 1e-9 absoluto | o legado usa numpy; aqui é `math` |
| Coordenadas normalizadas (`legacy_adapter`) | 1e-6 absoluto | o legado divide em float32; px e py são exatos |

## Situação por componente

| Componente | Situação | Evidência |
|---|---|---|
| Regras de Kendo (decisão, pesos, Platt, perfis, pós-regras) | ✅ portado | `packages/kendo-rules`: 99 testes; diferencial com mais de 150 mil casos |
| Contratos `pose.v1` e `strike-evaluation.v1` | ✅ definidos | `packages/schemas`: 20 testes |
| Pose YOLO26 (CUDA, sem fallback) | ✅ portado | `services/ai-engine`: rejeita o falso YOLO26 do legado |
| Conversão de pose para o formato do legado | ✅ portado | diferencial em saídas reais do YOLO26 |
| Biomecânica (alvo, fumikomi, postura, zanshin) | ✅ portado | diferencial com 4 mil históricos |
| Rastreamento Aka/Shiro e shinai | ✅ portado (2026-12-09) | `services/ai-engine/tracking`: diferencial com tolerância 0 e testes nos limiares |
| ReID por aparência (treinos) | ⏳ pendente | — |
| Detecção de golpes e Action Spotting | ⏳ pendente | — |
| Multimodal (colisão, Hasuji, Seme) e invariância de câmera | ⏳ pendente | — |
| Leitura de vídeo, cancelamento e persistência | ⏳ pendente | — |
| Equivalência ponta a ponta em vídeo de Kendo | ⏳ bloqueado | falta conjunto de vídeos autorizados (F01-03) |

## Divergências em relação ao legado

| # | Divergência | Situação |
|---|---|---|
| D1 | Sem fallback de modelo nem de CPU/MediaPipe (A1/A2) | aplicada, aprovada na F01 |
| D2 | `pose.v1` traz os 17 pontos brutos; filtros e sínteses ficam no adaptador | só muda a forma; o resultado é o mesmo |
| D3 | Pontos sintetizados e pilares com valor padrão são sinalizados (`synthesized`, `defaulted`) | acréscimo; a regra não muda |

## Achados novos

| # | Achado | Local |
|---|---|---|
| A10 | O fumikomi supõe 30 fps fixos | `biomechanics.py:179` |
| A11 | O tornozelo é inventado a partir do quadril quando os dois faltam, e o fumikomi é medido nele | `pose_detector.py:280-292` |
| A12 | `evaluate_hasuji` está definido duas vezes; a segunda definição sobrescreve a primeira e devolve outro tipo | `biomechanics.py:96, 249` |
| A13 | Um comentário diz que o Maai acima de 0,52 é Ku-totsu, mas o código usa 0,55 | `pipeline.py:616-618` |

## Regras aprovadas em 2026-12-08

Ver `docs/adr/0001-regras-kendo-medicao-explicita.md`:
- **Veredito em três estados:** VALIDO, INVALIDO ou INCONCLUSIVO.
- **Medição explícita:** sem nota padrão e sem pontos sintetizados.
- **Fumikomi:** usa o fps real.
- **Zanshin:** marcado como aproximação.
- **Perfis:** só mudam com aprovação.
- **Áudio simulado:** não é portado.

As funções que reproduzem o legado continuam disponíveis e passam nos testes de comparação. A #13 foi decidida depois: o limiar continua 0,55, configurável e monitorado (adendo no ADR 0001).

## Achados do rastreamento (2026-12-09)

| # | Achado | Local |
|---|---|---|
| R1 | Pulso ou pé ausente é copiado do frame anterior | `combatant_tracker.py:47-74` |
| R2 | Lutador ausente é projetado por até 60 frames e depois interpolado (até 10) | `combatant_tracker.py:97-130`, `pipeline.py:487` |
| R3 | `px`/`py` projetados assumem 640x480 | `combatant_tracker.py:58, 72, 117` |
| R4 | Vídeo "demo" sem detecção recebe uma pessoa fabricada (não portado) | `pipeline.py:322-345` |
| R5 | Lutador sem os dois pulsos e com orelhas visíveis vira árbitro | `combatant_tracker.py:459, 468` |

R1 e R2 foram resolvidos para a medição explícita pelo adendo de 2026-12-09 ao ADR 0001. R3 e R5 ficam preservados no modo idêntico ao legado.
