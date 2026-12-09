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
| Detecção de golpes e Action Spotting | ✅ portado (2026-12-09) | `services/ai-engine/strikes`: diferencial com tolerância 0, modo explícito (S1, S2, S7) e testes nos limiares |
| Detecção do Sonkyō (limites da luta) | ✅ portado (2026-12-09) | `services/ai-engine/sonkyo`: diferencial com tolerância 0, modo explícito (K1–K4, K6–K8) e testes nos limiares |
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

## Achados da detecção de golpes (2026-12-09)

| # | Achado |
|---|---|
| S1 | Limiares e janelas em frames de 30 fps: a 60 fps o deslocamento por frame cai pela metade e golpes deixam de ser detectados. |
| S2 | Sem pulso, ombro ou quadril no impacto, o tipo vira "MEN"; sem cotovelo, o legado não chega a "DO". |
| S3 | A velocidade usa o pulso direito, que pode ter sido copiado do frame anterior ou interpolado. |
| S4 | O "Action Spotting" ("TCN/1D-CNN") é uma regra; as "probabilidades" são valores fixos. |
| S5 | O pipeline chama o filtro sem Maai e sem contra-ataque: os ramos de Tsubazeriai e contra-ataque nunca são usados. |
| S6 | A supressão de duplicatas do detector nunca age; `hand_y_positions` é calculada e não usada. |
| S7 | Golpes de Aka e Shiro a menos de 16 frames: o de Shiro é descartado sempre. |
| S8 | O filtro compara o pulso direito de um frame com o esquerdo do anterior quando um deles falta. |
| S9 | Com espera de 0 frames entre golpes, o laço do detector não avança (o pipeline usa 35). |
| S10 | Com o limiar padrão, o filtro de falsos disparos **nunca suprime**: a janela contém o pico (>= 0,025) e ele só suprime abaixo de 0,010. |

S1, S2 e S7 foram decididos pelo responsável (adendo de 2026-12-09 ao ADR 0001). S3 segue a decisão anterior: só pontos observados. Os demais estão documentados e preservados no modo idêntico ao legado.

O achado S10 importa para as próximas fases: hoje nenhum filtro descarta falsos disparos, e todo pico de velocidade acima do piso vira golpe candidato.

## Achados da detecção do Sonkyō (2026-12-09)

| # | Achado |
|---|---|
| K1 | Sem Sonkyō detectado, o legado inventa um no início e outro no fim do vídeo e informa os dois como presentes. O relatório diz "Detectado" e o classificador de modalidade recebe "tem Sonkyō" sempre. |
| K2 | Nesse caso, ~1,5 s do começo e do fim do vídeo ficam fora da luta: golpes nesses trechos somem. |
| K3 | Em vídeo curto sem Sonkyō, o fim da luta cai depois do último frame (10 frames: fim no frame 11). |
| K4 | A correção manual "ensina" o detector: altera limiares de todos os vídeos seguintes e grava `config/sonkyo_learned_profile.json` durante a análise, sem versão nem aprovador. |
| K5 | Os limiares aprendidos de quadril e de joelho não são usados na avaliação (só a altura relativa e a descida do quadril agem). |
| K6 | Valores estimados: sem pernas, o ângulo do joelho sai do quadril; sem nariz, a cabeça fica 0,14 acima do ombro; sem pés, o ponto mais baixo do corpo substitui o pé (e a altura de referência encolhe). |
| K7 | Janelas em frames de 30 fps: a 60 fps um Sonkyō de 100 ms já forma intervalo. |
| K8 | O fim de um intervalo ora é o primeiro frame depois do Sonkyō, ora o último dele; a suavização completa as pontas do vídeo com zero, justo onde o Sonkyō costuma estar. |
| K9 | O aprendizado acrescenta exemplares à lista do perfil padrão do módulo: todo detector criado depois já começa com eles. |
| K10 | A exigência de o Sonkyō final começar 15 frames depois do inicial nunca age entre intervalos detectados (a junção de 15 frames já os une); só age com inicial manual ou padrão. |

As recomendações para K1–K4 e K6–K8 foram aprovadas pelo responsável (adendo de 2026-12-09 ao ADR 0001). K5, K9 e K10 estão documentados; K9 foi corrigido também na cópia, porque não altera a detecção.

**Pendência registrada:** o classificador de modalidade de treino recebe hoje sempre "tem Sonkyō" (K1). No modo explícito ele passará a receber o valor real; isso será tratado quando a análise de treino for portada.
