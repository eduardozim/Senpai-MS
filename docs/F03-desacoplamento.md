# Fase 03: desacoplamento do motor de IA (andamento)

> O [relatório de aceite](F03-relatorio-aceite.md) consolida as evidências e o estado de todos os achados abaixo.

O critério de aceite da fase (AC-01/06/10) exige duas coisas: equivalência com o legado dentro da tolerância aprovada e nenhuma regra crítica perdida.

## Tolerâncias usadas (aprovadas em 2026-12-10, [ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md))

A tabela completa, com todas as camadas, está no ADR 0004.

| Camada | Tolerância | Motivo |
| --- | --- | --- |
| Regras de decisão (`kendo-rules`) | **0** (resultado idêntico) | mesma aritmética e mesma ordem de operações |
| Biomecânica (`motion`) | 1e-9 absoluto | o legado usa numpy; aqui é `math` |
| Coordenadas normalizadas (`legacy_adapter`) | 1e-6 absoluto | o legado divide em float32; px e py são exatos |

## Situação por componente

| Componente | Situação | Evidência |
| --- | --- | --- |
| Regras de Kendo (decisão, pesos, Platt, perfis, pós-regras) | ✅ portado | `packages/kendo-rules`: 138 testes; diferencial com mais de 150 mil casos |
| Contratos `pose.v1`, `strike-evaluation.v1/v2`, `match-analysis.v1` e `training-analysis.v1` | ✅ definidos | `packages/schemas`: 89 testes |
| Pose YOLO26 (CUDA, sem fallback) | ✅ portado | `services/ai-engine`: rejeita o falso YOLO26 do legado |
| Conversão de pose para o formato do legado | ✅ portado | diferencial em saídas reais do YOLO26 |
| Biomecânica (alvo, fumikomi, postura, zanshin) | ✅ portado | diferencial com 4 mil históricos |
| Rastreamento Aka/Shiro e shinai | ✅ portado (2026-12-09) | `services/ai-engine/tracking`: diferencial com tolerância 0 e testes nos limiares |
| ReID por aparência (treinos) | ✅ portado (2026-12-09) | `services/ai-engine/reid`: diferencial (float com tolerância de 1e-6), modo explícito (T1–T6, T10) e testes nos limiares |
| Detecção de golpes e Action Spotting | ✅ portado (2026-12-09) | `services/ai-engine/strikes`: diferencial com tolerância 0, modo explícito (S1, S2, S7) e testes nos limiares |
| Detecção do Sonkyō (limites da luta) | ✅ portado (2026-12-09) | `services/ai-engine/sonkyo`: diferencial com tolerância 0, modo explícito (K1–K4, K6–K8) e testes nos limiares |
| Multimodal (colisão, Hasuji, Seme, contra-ataque) e invariância de câmera | ✅ portado (2026-12-09) | `services/ai-engine/multimodal`: diferencial com tolerância 0 (sem o áudio simulado), modo explícito (M1–M5, M7–M9, C1–C4) e testes nos limiares |
| Leitura de vídeo e cancelamento | ✅ portado (2026-12-09) | `services/video-engine`: frames idênticos aos do legado, modo explícito (V1–V9) e testes nos limiares |
| Persistência das features | 🟡 envelope pronto, gravação na F05 | `video-engine/features`: JSON versionado, sem pickle; retenção e armazenamento pendentes |
| Avaliação de ponta a ponta (pipeline) | ✅ portado (2026-12-09) | `services/ai-engine/pipeline`: composição idêntica ao legado (tolerância 0 contra a transcrição de `process_video`), modo explícito (P1, P2, P5) e contrato `match-analysis.v1` |
| Análise do modo treino (14 modalidades) | ✅ portado (2026-12-09) | `services/ai-engine/training`: composição idêntica ao legado (tolerância 0 contra o `TrainingAnalyzer`), modo explícito (G1–G6, G8, G9, K1) e contrato `training-analysis.v1` |
| Diagnóstico pedagógico e catálogo de exercícios do treino | ✅ portado (2026-12-10) | `services/ai-engine/training.diagnosis`: `build_diagnosis` e composição completa idênticos ao legado (tolerância 0), modo explícito (D1, D4, D5) e campo `diagnosis` no `training-analysis.v1` |
| Fusão entre câmeras (quórum e consenso) | ✅ portado (2026-12-23, F08-02, #209) | `services/ai-engine/fusion`: diferencial com tolerância 0 (golpe, modo ao vivo e texto do diagnóstico), modo explícito (FU1–FU6) e testes nos limiares |
| Equivalência ponta a ponta em vídeo de Kendo | ⏳ bloqueado | falta conjunto de vídeos autorizados (F01-03) |

## Divergências em relação ao legado

| # | Divergência | Situação |
| --- | --- | --- |
| D1 | Sem fallback de modelo nem de CPU/MediaPipe (A1/A2) | aplicada, aprovada na F01 |
| D2 | `pose.v1` traz os 17 pontos brutos; filtros e sínteses ficam no adaptador | só muda a forma; o resultado é o mesmo |
| D3 | Pontos sintetizados e pilares com valor padrão são sinalizados (`synthesized`, `defaulted`) | acréscimo; a regra não muda |

## Achados novos

| # | Achado | Local |
| --- | --- | --- |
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
| --- | --- | --- |
| R1 | Pulso ou pé ausente é copiado do frame anterior | `combatant_tracker.py:47-74` |
| R2 | Lutador ausente é projetado por até 60 frames e depois interpolado (até 10) | `combatant_tracker.py:97-130`, `pipeline.py:487` |
| R3 | `px`/`py` projetados assumem 640x480 | `combatant_tracker.py:58, 72, 117` |
| R4 | Vídeo "demo" sem detecção recebe uma pessoa fabricada (não portado) | `pipeline.py:322-345` |
| R5 | Lutador sem os dois pulsos e com orelhas visíveis vira árbitro | `combatant_tracker.py:459, 468` |

R1 e R2 foram resolvidos para a medição explícita pelo adendo de 2026-12-09 ao ADR 0001. R3 e R5 ficam preservados no modo idêntico ao legado.

## Achados da detecção de golpes (2026-12-09)

| # | Achado |
| --- | --- |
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
| --- | --- |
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

## Achados do rastreamento do modo treino e do ReID (2026-12-09)

| # | Achado | Situação |
| --- | --- | --- |
| T1 | O histórico de quem entra no meio do vídeo começa na confirmação do ID: a posição *i* deixa de ser o frame *i*. Os intervalos de presença começam em 1 e incluem frames que não estão no histórico. | Confirmado: entrou no frame 50, 48 entradas em vez de 50 |
| T2 | O Re-ID aceita qualquer um: a escala de similaridade leva correlação e cosseno de [-1, 1] para [0, 1], e aparências sem relação já dão ~0,5; o limiar é 0,46. A segunda melhor nota é calculada e não é usada. Um histograma constante (recorte liso) dá correlação 1,0 com qualquer outro. | Confirmado em cena sintética: pessoas diferentes com o mesmo bogu tiveram 0,81–0,97 (100% aceitas); a mesma pessoa, 0,96–0,99 |
| T3 | Até 3 s depois de alguém sumir, qualquer pessoa a até 0,42 da última posição herda o ID, sem checar aparência. | Confirmado |
| T4 | Janelas em frames processados (90 de perda, amostra a cada 6, 12 iniciais, 3 de tentativa); com `frame_step`, o contador não é o frame do vídeo. Depois de uma oclusão, a "velocidade" é o deslocamento total do período. | Leitura do código |
| T5 | Valores estimados: sem tornozelos, altura = tronco × 2,2; sem nariz, cabeça chutada; sem orelhas, nuca chutada; sem quadril nem nariz, a pessoa vai para o centro da imagem. A "altura" do vetor biométrico é o tamanho na imagem (muda com a distância da câmera). | Leitura do código |
| T6 | A miniatura é um recorte do zekken (nome e dojo, possivelmente de menor) e vai para o resumo, o cache em disco e o PDF. | Leitura do código |
| T7 | Código morto: `dormant_gallery` nunca é lida; `second_score`, `finalize(total_frames)` e `mark_dormant(frame_idx)` ignorados. | Leitura do código |
| T8 | Raio de associação de 0,44 da imagem: com vários praticantes cruzando, a troca de ID é provável. | Não verificado: depende de vídeo real |
| T9 | A tolerância de 3 frames das tentativas nunca age: tentativa não vista num frame é descartada na hora. A confirmação rápida de tentativas nos 12 primeiros frames também não age (só há tentativas depois deles). | Confirmado por teste de mutação |
| T10 | Duas pessoas próximas atualizam a mesma tentativa no mesmo frame: ela é confirmada por contagem dupla, continua na lista de tentativas e é confirmada de novo com outro ID. | Confirmado: cena com 4 pessoas, um praticante sob dois IDs e uma pessoa sem ID |

As recomendações para T1–T6 foram aprovadas pelo responsável (adendo de 2026-12-09 ao ADR 0001). T10 foi corrigido no modo explícito pelo mesmo critério (um praticante, um ID). T7, T8 e T9 estão documentados. T8 (raio de associação) depende de vídeo real para ser avaliado.

**Re-ID calibrado:** depende de vídeos de treino autorizados e rotulados (#24) e da Fase 09. Até lá, a junção de praticantes que saem e voltam é manual, a partir das sugestões.

## Achados da avaliação multimodal e da câmera (2026-12-09)

| # | Achado | Situação |
| --- | --- | --- |
| M1 | O pipeline não passa os dados do shinai: todo golpe recebe Hasuji 0,75, "válido" e "ângulo medido" igual ao ideal, e esse valor entra com 15% na nota total. A tabela de ângulos descreve o plano do corte; o rastreador mede a inclinação do shinai na imagem. | Confirmado |
| M2 | Atacante sem pose no impacto vira Ku-totsu. | Confirmado |
| M3 | Ku-totsu fixo com distância horizontal entre quadris acima de 0,52, antes do limiar do perfil (0,55); o monitoramento da #13 não vê esse limite. | Confirmado |
| M4 | Sem oponente, a nota do alvo sai da altura absoluta do pulso na imagem. | Confirmado |
| M5 | Ponta do shinai projetada 0,28 à frente do pulso; sem cotovelo, usa o ombro esquerdo; quadris ausentes viram 0,35/0,65. | Leitura do código |
| M6 | Verificações de zona, `target_hit` e `multimodal_valid` sem efeito; áudio simulado chama `ffprobe`. | Leitura do código |
| M7 | Seme alterna quadris (Seme falso), supõe oponente à direita, coluna de 8° e "Seme presente" com histórico curto. | Confirmado |
| M8 | Contra-ataque mistura pulsos, conta mãos descendo como "subindo" e afirma "ataque direto" sem oponente. | Confirmado |
| M9 | A supressão por Tsubazeriai age na avaliação (o motor passa o Maai ao Action Spotting). | Leitura do código |
| C1 | Sem profundidade no YOLO26: o "Maai 3D" é 2D, em fração da imagem, e depende do zoom. | Confirmado |
| C2 | 65° sem pose, Maai 0,40 sem oponente (mostrado como distância), quadris e ombros padrão. | Confirmado |
| C3 | Ângulo por heurística não calibrada, um frame por golpe. | Não verificado: depende de vídeo real |
| C4 | "Confiabilidades" por critério são fórmulas do ângulo; `weight_modifiers` não usados. | Leitura do código |

As recomendações para M1–M5, M7–M9 e C1–C4 foram aprovadas pelo responsável (adendo de 2026-12-09 ao ADR 0001). A mais relevante é o M1: o Hasuji deixou de ser pilar exigido no veredito explícito, porque nunca foi medido. Uma medida real do fio depende de vídeo autorizado (#24).

**Pendências registradas:**
- O limite fixo de 0,52 (M3) continua como no legado; torná-lo parte do perfil ou removê-lo depende de decisão.
- O Maai está em fração da imagem; normalizar pelo tamanho do corpo é mudança de regra e depende de vídeo real.

## Achados da leitura de vídeo, do cancelamento e da persistência (2026-12-09)

| # | Achado | Situação |
| --- | --- | --- |
| V1 | Sem fps no arquivo, o legado assume 30; sem tamanho, 640x480. | Confirmado com leitor simulado |
| V2 | Número de frames e duração vêm do cabeçalho, que é estimativa. | Leitura do código |
| V3 | Vídeo truncado é analisado como completo; o erro da thread de leitura nunca é consultado. | Confirmado: cabeçalho de 40 frames, 15 lidos, sem erro |
| V4 | O instante real dos frames é ignorado (fps variável de celular). | Leitura do código |
| V5 | Cancelamento entre lotes de até 64 frames; thread não aguardada; resultado `None`; vídeo parcial fica no disco se cancelar na renderização. | Leitura do código |
| V6 | Aceita URLs (`http`, `rtsp`, `rtmp`): o servidor buscaria qualquer endereço. | Leitura do código |
| V7 | Cache de poses em pickle (arquivo adulterado executa código), identificação do vídeo pelo primeiro e último MB, chave pelo nome do modelo, poses guardadas sem retenção e ligadas por padrão. | Leitura do código |
| V8 | O modo treino grava `annotated_tracks_cache.pkl` na pasta corrente, com o caminho do vídeo. | Leitura do código |
| V9 | Logs com caminho e nome do vídeo. | Leitura do código |
| V10 | O placar dá a vitória a quem tem mais golpes válidos, não a quem chega primeiro a 2 pontos (sanbon-shobu). | Registrado para a F07 |

As recomendações para V1–V9 foram aprovadas pelo responsável (adendo de 2026-12-09 ao ADR 0001). A leitura ficou em `services/video-engine`, como prevê o `TECH_STACK.md`.

**Pendências registradas:**
- A gravação das features em disco depende da política de retenção e do armazenamento (F05).
- Vídeo real de celular (fps variável, rotação) depende dos vídeos autorizados (#24).

## Achados da análise de ponta a ponta (2026-12-09)

| # | Achado | Situação |
| --- | --- | --- |
| P1 | Sem pose do atacante no impacto, o legado usa a pose do lutador que mais aparece no vídeo (que pode ser o oponente) para a postura e o ângulo. | Confirmado com a transcrição do legado; inalcançável no fluxo atual, porque o impacto exige o pulso do atacante |
| P2 | O lutador principal do Sonkyō é escolhido contando poses projetadas e interpoladas. | Leitura do código |
| P3 | O estilo individual grava a inclinação da coluna do oponente como se fosse do atacante. | Leitura do código; não portado (F09) |
| P4 | Sem golpes, o resumo de câmera diz "65°, LATERAL". | Leitura do código; não portado |
| P5 | O `strike-evaluation.v2` não comporta golpe de tipo indeterminado nem o contexto do golpe. | Resolvido com o contrato `match-analysis.v1` |
| P6 | Nos três perfis versionados do legado, o sub-limiar do Hasuji (0,76) fica acima do Hasuji fixo (0,75) e o Hasuji é eliminatório por padrão: no fluxo de luta do legado, nenhum golpe pode ser válido. | Confirmado nas cenas de teste, nos três perfis |

As recomendações (pipeline no modo explícito, P1, contrato `match-analysis.v1`, composição idêntica ao legado para a equivalência e modo treino numa etapa separada) foram aprovadas pelo responsável (adendo de 2026-12-09 ao ADR 0001).

**Evidência:** a composição idêntica é igual à transcrição de `process_video` (passos 1 a 5) com tolerância 0 em 16 lutas sintéticas. Com pose completa, o modo explícito coincide com ela em limites, golpes e pilares, salvo as diferenças aprovadas (S7, M1 e pés parados sem medida). O caminho real (vídeo → YOLO26 → documento) foi verificado com GPU.

**Pendências registradas:**
- **P6:** com o Hasuji sem medida no modo explícito, o sub-limiar de 0,76 não age. A aprovação da versão 1 dos perfis (#17, F05) deve decidir se ele continua.
- **Validação:** o pipeline completo em Kendo real depende dos vídeos autorizados (#24).
- **Modo treino:** portado na etapa seguinte (ver abaixo).

## Achados da análise do modo treino (2026-12-09)

| # | Achado | Situação |
| --- | --- | --- |
| G1 | Todo golpe do treino recebe "válido, nota 85", escrito no código, sem avaliação. | Leitura do código (`pipeline.py`, `_finish_training_analysis`) |
| G2 | Notas padrão nos pilares: 50/50/50 sem pose; 75, 80, 78 e 72 quando falta um ponto; 0,78 e 0,75 sem golpes; ritmo 80 com menos de 3 golpes; fadiga 85 em vídeo curto. | Confirmado por teste diferencial |
| G3 | A regra fixa de modalidade devolve confianças escritas à mão (0,92, 0,88…); sem golpes, "ashi-sabaki 70%". | Confirmado por teste diferencial, em todos os ramos |
| G4 | Os 5 modelos do classificador de modalidade foram treinados com vídeos `internet_*.mp4` sem licença (#7). | Metadados em `data/models/modality_classifier/` |
| G5 | A amplitude do furikaburi não tem teto: com o pulso acima do nariz, passa de 100. | Confirmado (120 num caso de teste) |
| G6 | fps padrão de 30; no modo treino o Sonkyō vai sempre como ausente (e no modo luta, sempre presente, K1). | Leitura do código |
| G6b | A fadiga corta as notas de postura pelo número de poses válidas: sem ombro ou quadril esquerdo em parte das poses, uma metade fica vazia e a nota vira NaN. | Confirmado por teste |
| G7 | O diagnóstico pedagógico, quando falha, cai em regras simples sem aviso ao usuário (só no log). | Leitura do código; fica para a etapa do diagnóstico |
| G8 | Praticante ausente num trecho é avaliado nele com as poses do vídeo inteiro. | Confirmado por teste |
| G9 | Blocos com mais de um trecho concatenam as poses e as leem pelo frame do vídeo inteiro: as notas de cada repetição vêm do frame errado ou caem no valor padrão. | Confirmado por teste |

As recomendações foram aprovadas pelo responsável (adendo de 2026-12-09 ao ADR 0001): modalidade informada pelo usuário e regra fixa só como sugestão, com o Sonkyō real (resolve a pendência K1); classificador treinado fora até a F09; repetições sem veredito; pilares sem notas padrão; G5, G6, G6b, G8 e G9 corrigidos no modo explícito.

**Evidência:** a composição idêntica (`training.legacy`) é igual ao `TrainingAnalyzer` do legado com tolerância 0 (NaN igual a NaN) em 30 cenas sintéticas (1 a 3 praticantes, quem entra depois com histórico mais curto, como no legado), num vídeo de mais de 6 minutos, com modalidade e trechos manuais em vários formatos, e nas funções isoladas (regra fixa em todos os ramos, Ki-Ken-Tai-Ichi, pilares, tempo). Com pose completa e modalidade informada, o modo explícito coincide com ela em repetições e submétricas, salvo G5. Teste de mutação (2026-12-10): 36 mutações no `training`, todas detectadas (13 depois de casos dirigidos; detalhes no README do `ai-engine`).

**Pendências registradas:**
- **Calibração:** fórmulas, pesos e faixas de cadência são heurística do legado; dependem de vídeos de treino autorizados (#24).
- **Diagnóstico pedagógico e catálogo de exercícios:** portados em 2026-12-10 (seção seguinte).
- **Classificador de modalidade:** F09, com dados licenciados (ADR 0003).

## Achados do diagnóstico pedagógico do modo treino (2026-12-10)

| # | Achado | Situação |
| --- | --- | --- |
| D1 | As notas padrão dos pilares (G2) entram no diagnóstico: um histórico sem ombros vira "ponto forte" em ritmo e linha central. | Confirmado por teste |
| D2 | O nível do exercício (iniciante a avançado) nunca entra na escolha; exercícios com bogu ou avançados (por exemplo, kakari-geiko curto) podem ser indicados a qualquer praticante. | Leitura do código |
| D3 | Sem metadado da modalidade, o formato vira `solo_or_pair` e o filtro de formato deixa passar tudo. Só acontece com modalidade desconhecida. | Leitura do código |
| D4 (= G7) | Se o diagnóstico falha, o legado cai em silêncio nas regras antigas, com notas padrão 0 ou 100. | Leitura do código |
| D5 | O catálogo é editável, mas a `versao` fica sempre 1: o resultado não diz com qual catálogo foi calculado. | Leitura do código |
| D6 | Referências (75 a 80), gravidades (7 e 15 pontos), plano e metas são heurística sem calibração. | Leitura do código |
| D7 | O limite de 4 exercícios no laço de reforço nunca age: antes dele há no máximo 3 corretivos. | Confirmado pela cobertura (linha inalcançável) |

As recomendações foram aprovadas pelo responsável (adendo de 2026-12-10 ao ADR 0001): só o que foi medido entra no diagnóstico (D1); diagnóstico no vídeo inteiro e nos blocos; sem modalidade, sem exercícios; catálogo do legado versionado pelo SHA-256 e marcado como não revisado (D5); exercícios referidos pelo `id`; D2 mantido como pendência; sem recurso silencioso às regras antigas (D4).

**Evidência:** `build_diagnosis` é igual ao do legado com tolerância 0 em 600 combinações aleatórias de pilares, repetições, modalidades e catálogos (o real e catálogos montados à mão, com os quatro tipos de exercício). A composição completa do treino, agora com o diagnóstico verdadeiro do legado, continua igual ao `TrainingAnalyzer` com tolerância 0 (230 diagnósticos nas 30 cenas). No modo explícito, quando as medidas são as mesmas dos dois modos (9 praticantes em 80 cenas), o diagnóstico é o mesmo. Teste de mutação (2026-12-10): 30 mutações, todas detectadas (2 depois de casos dirigidos).

**Pendências futuras** (fora desta etapa):
- **F07:** texto em Markdown do diagnóstico e narrativa por IA (`training_narrative`).
- **F05:** evolução entre sessões (`training_progress`), que depende do histórico armazenado.
- **F09, com autorização:** perfil cinestésico por praticante (`KinestheticProfileManager`), que grava dados de cada pessoa.
- **F09, ADR 0003:** princípios aprendidos e fontes da web (`_get_modality_knowledge`).
- **F05/F07:** edição e gravação do catálogo pelo sensei, com versão e aprovador.
- **Revisão do catálogo** por um sensei, antes do uso com alunos.
- **D2:** filtro por nível e equipamento, quando houver o cadastro do praticante (F04/F06).

## Achados do lint e da checagem de tipos (2026-12-10)

O ruff e o mypy acharam código do legado que calcula valores e não os usa. Ficou como está, com `noqa` e motivo: removê-lo seria mudança de comportamento em potencial (algumas dessas linhas podem lançar exceção) e precisa de decisão.

| # | Achado | Onde | Situação |
| --- | --- | --- | --- |
| L1 | A avaliação do alvo calcula se a ponta do shinai está dentro da faixa da zona (`x_in_range`, `y_in_range`), mas a nota não usa esse resultado: só a distância conta. | `multimodal/yuko.py`, `TargetImpactEvaluator.evaluate_target_collision` | Leitura do código e ruff (F841) |
| L2 | A estimativa do ângulo da câmera calcula a diferença de altura (`dy`) e não a usa. A reconstrução 3D lê o quadril esquerdo e calcula `base_z` e `sin_a` sem usá-los. | `multimodal/camera.py`, `estimate_camera_angle` e `reconstruct_3d_landmarks` | Leitura do código e ruff (F841) |
| L3 | A extração do snapshot de aparência lê o nariz e não o usa. | `reid/signature.py`, `extract_snapshot` | Leitura do código e ruff (F841) |
| L4 | A leitura de tempos (`timestamp_to_frame` no Sonkyō e `parse_mmss` no treino) engole qualquer exceção e devolve 0 ou o padrão, sem avisar. | `sonkyo/detector.py`, `training/legacy.py` | Leitura do código e ruff (BLE001) |

**Evidência de que nada mudou:** depois das correções, as quatro suítes passaram com 100% de cobertura (kendo-rules 138, schemas 89, video-engine 53, ai-engine 1.361 com GPU) e o legado passou 581/581 pelo executor seguro, em 2026-12-10.

## Achados da fusão entre câmeras (2026-12-23, F08-02, #209)

Porte de `legacy/streamlit/src/analytics/multi_camera_fusion.py` e do `DiagnosticReporter` para `services/ai-engine/fusion`. Os nomes MC1 a MC7 evitam confusão com os achados P1 a P6 do pipeline.

| # | Achado | Situação |
| --- | --- | --- |
| MC1 | A técnica da avaliação conjunta é sempre "MEN": o legado lê `evidences[0].technique`, atributo que não existe (o certo seria `technique_detected`). | Confirmado por teste |
| MC2 | Uma câmera em oclusão entra com nota 0 nas médias dos pilares e puxa o resultado conjunto para baixo. | Confirmado por teste |
| MC3 | As câmeras são alinhadas pelo índice do frame, o que supõe o mesmo fps e o mesmo início em todas. | Leitura do código |
| MC4 | `is_ippon` guarda só "pilares válidos", e o texto do diagnóstico chama isso de "GOLPE VÁLIDO (IPPON)". | Leitura do código |
| MC5 | O legado só usa a fusão ao vivo; vídeos gravados nunca passam por ela. | Leitura do código (`app.py`, `webrtc_manager.py`) |
| MC6 | O offset do fumikomi, que a biomecânica já devolve em ms, é multiplicado de novo pela duração do frame: com 30 fps, 66,6 ms viram cerca de 2.220. | Confirmado por teste |
| MC7 | Ao vivo, com menos de 30 frames no histórico, o frame do impacto é calculado como se a fatia recente tivesse 30 frames (um golpe no frame 12 de 25 vira o frame 7). | Confirmado por teste |

As decisões FU1 a FU6 foram aprovadas pelo responsável em 2026-12-23. O porte fiel (`fusion.legacy`) preserva MC1 a MC7. O modo explícito (`fusion.measured`) usa tempo em ms com o fps de cada câmera e o deslocamento manual da II4 (FU1, que também resolve MC3, MC6 e MC7). Também usa só pontos observados (FU2) e dá veredito VALIDO, INVALIDO ou INCONCLUSIVO por câmera (FU3) e no conjunto, pelo quórum (FU4). A técnica sai pela maioria das câmeras que confirmam, e as médias usam só pilares medidos (FU5, que resolve MC1 e MC2). O campo `pillars_valid` substitui `is_ippon` (FU6, MC4). Quórum, janela, intervalo e limiares não mudam.

**Evidência:** o porte fiel é igual ao legado, com tolerância 0, em:
- 150 cenas sintéticas de 1 a 4 câmeras, nos três perfis, com oclusão, câmeras vazias e deslocadas, 25 a 60 fps e as duas cores;
- 12 sequências ao vivo de até 3 câmeras, comparadas a cada um dos 110 frames, incluindo o intervalo;
- 40 combinações do texto do diagnóstico;
- o quórum de 0 a 7 câmeras.

Os limites da janela (±10 frames), da oclusão (7 e 6 poses em 21 frames), do quórum e do intervalo (19 e 20 frames) têm testes próprios.

**Pendências:**
- **F08-05:** a análise fundida usa o modo explícito e define o contrato. Na F08-05a (#219), `fusion.match` orquestra os vídeos gravados (decisões F1 a F7) e gera o `fused-match-analysis.v1`.
- **II1:** a validação em Kendo real depende do conjunto de referência.
