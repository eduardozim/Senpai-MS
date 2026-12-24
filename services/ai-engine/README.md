# services/ai-engine

Motor de IA do SenpAI, independente do Streamlit. Recebe a pose pronta (`pose.v1`) e interpreta o que ela significa no Kendo.

A inferência roda só no navegador (ADR 0006). O antigo carregador em CUDA (`pose.py`) saiu em #83: a referência PyTorch de desenvolvimento, só em CPU, está em `tools/model/torch_pose.py`. Os pipelines recebem a pose por um `PoseEstimator` (`Protocol`), sem depender de PyTorch.

| Módulo | Papel | Dependências |
| --- | --- | --- |
| `legacy_adapter` | `pose.v1` → landmarks no formato do legado, com as mesmas sínteses do legado | Python puro |
| `motion` | Pilares biomecânicos: alvo, fumikomi, postura e zanshin | Python puro |
| `measured` | Os mesmos pilares com medição explícita (ADR 0001) | Python puro |
| `origin` | Origem de cada ponto de pose: observado, sintetizado, carregado, projetado, interpolado | Python puro |
| `tracking` | Rastreamento Aka/Shiro, filtragem de planos (árbitros, fundo, primeiro plano) e shinai | numpy, opencv (extra `vision`) |
| `strikes` | Detecção de golpes (velocidade do pulso), filtro de falsos disparos e combinação Aka/Shiro | numpy (extra `vision`) |
| `sonkyo` | Detecção do Sonkyō e dos limites da luta | numpy (extra `vision`) |
| `reid` | Rastreamento de vários praticantes no modo treino e assinatura de aparência | numpy, opencv, scipy (extra `vision`) |
| `multimodal` | Colisão shinai-bogu, Hasuji, Seme, contra-ataque, ângulo da câmera e Maai | numpy (extra `vision`) |
| `training` | Análise do modo treino: modalidade (informada pelo usuário ou sugerida), trechos, blocos, pilares por praticante, repetições e diagnóstico pedagógico (achados, pontos fortes, exercícios do catálogo, plano e metas); documento `training-analysis.v1` | extra `vision`; `analyze_training_video` também usa o `video-engine` (extra `video`) |
| `pipeline` | Análise de luta de ponta a ponta: pose, rastreamento, Sonkyō, golpes, multimodal, pilares e veredito; documento `match-analysis.v1` | extra `vision`; `analyze_video` também usa o `video-engine` (extra `video`) |
| `fusion` | Fusão e consenso entre câmeras: quórum por perfil, evidência por câmera e veredito conjunto (F08-02) | numpy (extra `vision`) |

## Carregamento do modelo

Saiu do motor em #83 (ADR 0006). A referência PyTorch de `tools/model/torch_pose.py` mantém o carregamento estrito, só em CPU: confere o **SHA-256** e a **arquitetura** (`Pose26` / `yolo26n-pose.yaml`) e usa os parâmetros do legado (`conf=0.25`, `imgsz=640`). Se uma verificação falha, sai `ModelLoadError`, sem trocar de modelo (achados A1 e A2). No produto, o navegador confere o SHA-256 do `.onnx` (F04).

## Mapeamento legado → novo

| Legado | Novo | Equivalência verificada |
| --- | --- | --- |
| `src/vision/pose_detector.py:80-125, 378-404` (carga e inferência YOLO) | `tools/model/torch_pose.Yolo26PoseEstimator` (antes `pose`, saiu do motor em #83); no produto, o motor do navegador | parâmetros iguais; fallback removido (aprovado) |
| `pose_detector.py:235-315` (`_single_yolo_result_to_landmarks`) | `legacy_adapter.person_to_legacy` | diferencial: 3.000 frames aleatórios, casos montados à mão e **saídas reais do YOLO26** (desde #83, em `tools/model/tests/test_torch_pose.py`, em CPU); px/py exatos; x/y com tolerância de 1e-6 (o legado divide em float32) |
| `src/analytics/biomechanics.py:16-27, 54-94` (ângulo e alvo sem oponente) | `motion.calculate_angle_3d`, `motion.evaluate_target_impact` | diferencial: 4.000 casos, tolerância de 1e-9 |
| `biomechanics.py:137-183` (fumikomi) | `motion.evaluate_fumikomi_sync` | idem |
| `biomechanics.py:185-227` (postura com ângulo de câmera) | `motion.evaluate_posture` | idem |
| `biomechanics.py:229-247` (zanshin) | `motion.evaluate_zanshin` | idem |
| `src/vision/combatant_tracker.py` (rastreamento Aka/Shiro) | `tracking.CombatantTracker` | diferencial com tolerância 0: 50 cenas aleatórias de 120 frames (cruzamentos, oclusões, árbitros, fundo, 1º plano, polígono da quadra), mais casos dirigidos a cada limiar |
| `src/analytics/event_spotter.py` | `strikes.EventSpotter`, `strikes.StrikeEvent` | diferencial com tolerância 0: 60 cenas, casos de borda e faixas de velocidade perto de cada limiar |
| `src/analytics/multimodal_yuko_datotsu.py:554-660` (`TemporalActionSpotter`) | `strikes.TemporalActionSpotter` | diferencial com tolerância 0 (1.000 sequências) |
| `src/pipeline.py:512-544` (golpes de Aka e Shiro) | `strikes.detect_match_strikes` | contra a transcrição literal do pipeline (o trecho não é uma função isolada no legado) |
| `src/analytics/sonkyo_detector.py` | `sonkyo.SonkyoDetector`, `sonkyo.SonkyoInterval` | diferencial com tolerância 0: 80 cenas (25, 30 e 60 fps, pernas ocultas, pontos faltando, dois lutadores), 30 cenas com correção manual e aprendizado, casos de borda e 4.000 poses aleatórias. O perfil aprendido entra como parâmetro: nada é lido nem gravado em disco |
| `src/vision/kenshi_reid.py` | `reid.KenshiReIDExtractor`, `reid.KenshiAppearanceSignature` | diferencial: funções auxiliares, 1.500 extrações (inclusive recortes fora da imagem) e 200 pares de assinaturas. IDs, inteiros e imagens com igualdade exata; valores float com tolerância de 1e-6, porque o próprio legado varia ~3e-8 entre execuções com a mesma entrada |
| `src/vision/training_multi_tracker.py` (sem `draw_overlay`, que é interface) | `reid.TrainingMultiKenshiTracker` | idem: 24 cenas (até 5 pessoas, saídas e retornos, oclusões, pontos faltando, com e sem imagem) e casos dirigidos a cada limiar |
| `src/analytics/multimodal_yuko_datotsu.py` (colisão, Hasuji, Seme, contra-ataque e motor; sem o áudio simulado) | `multimodal.yuko` | diferencial com tolerância 0: 12.000 colisões, 5.000 Hasuji, 900 históricos (Seme, contra-ataque e motor completo; o legado só difere na chave `audio`, que não é portada) |
| `src/analytics/camera_invariance.py` | `multimodal.camera` | diferencial com tolerância 0: 9.000 pares de poses (ângulo, reconstrução 3D, Maai 3D, diagnóstico) |
| `src/pipeline.py:300-360, 486-680` (`process_video`, passos 1 a 5) | `pipeline.legacy_match` (composição idêntica) e `pipeline.match` (modo explícito) | contra a transcrição dos passos 1 a 5 com as classes do legado, tolerância 0: 16 lutas sintéticas (Sonkyō, golpes dos dois lados, golpes quase simultâneos, Ku-totsu, oclusões, árbitro, pontos faltando, os três perfis reais), correção manual do Sonkyō, o caso P1, Ku-totsu pelo Maai 3D e interpolação de lacunas |
| `src/analytics/training_analyzer.py`, `training_feedback.measure_kikentai`, `src/pipeline.py:1214-1270` (`_finish_training_analysis`) | `training.legacy` (composição idêntica) e `training.measured` (modo explícito) | contra o `TrainingAnalyzer` do legado, tolerância 0: 30 cenas sintéticas de treino (1 a 3 praticantes), vídeo de mais de 6 minutos, bordas das janelas automáticas, modalidade e trechos informados, metadados, casos vazios e as funções isoladas (regra fixa em todos os ramos, Ki-Ken-Tai-Ichi, pilares) |
| `src/analytics/training_feedback.py` (`build_diagnosis`, `legacy_lists`, `validate_exercise`, `catalog_coverage`) e `config/exercise_catalog.json` | `training.diagnosis` (composição idêntica e `diagnose`, no modo explícito) e `training/data/exercise_catalog.v1.json` (cópia idêntica) | tolerância 0: 600 combinações aleatórias de pilares, repetições, modalidades e catálogos, e a composição completa do treino com o diagnóstico verdadeiro do legado |
| `src/vision/shinai_tracker.py` | `tracking.ShinaiTracker` | diferencial com tolerância 0, inclusive imagens com linhas cor de bambu e respostas raras do HoughLinesP |
| `src/analytics/multi_camera_fusion.py` e `src/engine/reporter.py` (`DiagnosticReporter`) | `fusion.legacy` e `fusion.reporter` (porte fiel); `fusion.measured` (modo explícito) | diferencial com tolerância 0: 150 cenas de 1 a 4 câmeras nos três perfis, 12 sequências ao vivo comparadas frame a frame, 40 textos de diagnóstico e o quórum de 0 a 7 câmeras |

## Limitações do legado preservadas (precisam de decisão para mudar)

1. **Fumikomi supõe 30 fps:** converte frames em ms multiplicando por 33,3, qualquer que seja o fps real. Num vídeo de 60 fps, o atraso calculado sai com o dobro do valor real.
2. **Não há pé de verdade:** o YOLO não detecta pés, então o "pé" é uma cópia do tornozelo. Se os dois tornozelos faltam, o tornozelo é **inventado** (quadril + 35% da altura) e o fumikomi é medido sobre esse ponto inventado.
3. **Pulso espelhado:** quando falta um pulso, o outro é copiado com deslocamento de 0,02.
4. **Zanshin aproximado:** é a média geométrica da postura depois do impacto (PR-07).

O adaptador mantém o dicionário idêntico ao do legado e devolve à parte a lista `synthesized`, com os pontos que não foram observados.

## Ainda não portado (restante da Fase 03)

- Itens do modo treino fora da F03 (Markdown e narrativa, evolução, perfil cinestésico, conhecimento aprendido, edição do catálogo): ver as pendências futuras em [docs/PROGRESSO.md](../../docs/PROGRESSO.md).
- Classificador treinado de modalidade e classificador luta × modalidade: F09 (os dados de treino do legado não têm licença; ADR 0003).
- Gravação das features em disco: F05 (o envelope está em `services/video-engine`).

## Testes

```
cd services/ai-engine
../../.venv-baseline/Scripts/python.exe -m pytest --cov               # tudo, com o legado
../../.venv-baseline/Scripts/python.exe -m pytest -m "not legacy"     # sem o legado
```

- **Resultado (2026-12-14, depois de #83):** 1.346 testes, com 100% de cobertura em linhas e ramos. Eram 1.361: saíram os 14 testes do antigo `pose.py` e os 2 do caminho real com GPU, e entrou 1 teste do reexport de `PipelineError`. Dos 16, 14 rodam agora em CPU em `tools/model/tests/test_torch_pose.py`; os 2 que só valiam para CUDA (falha sem CUDA e troca entre FP16 e FP32) foram removidos.
- **Lint e tipos:** `ruff check .` e `mypy` sem achados (2026-12-10). Configuração em `docs/SETUP.md`, seção 3a.
- **Modelo real:** desde #83, os testes com o YOLO26 real (antes marcados `gpu`) rodam em CPU em `tools/model/tests/test_torch_pose.py`, com `bus.jpg` e `zidane.jpg`, que vêm com o Ultralytics. Não são dados de Kendo.
- **Teste de mutação (2026-12-08):** as 4 mutações introduzidas foram detectadas:
  - 33,3 → 33,0 ms por frame;
  - limiar de postura 10° → 11°;
  - confiança mínima do keypoint 0,20 → 0,21;
  - tornozelo sintético +0,35 → +0,30.

## Medição explícita (regras aprovadas em 2026-12-08)

O módulo `measured` aplica as regras novas. O `motion` continua igual ao legado e serve de referência para comparação. Detalhes em `docs/adr/0001-regras-kendo-medicao-explicita.md`.

| Função | Mudança | Issue |
| --- | --- | --- |
| `observed` | Remove os pontos sintetizados pelo adaptador | #11, #14 |
| `measure_target` | Sem pulso observado ou sem o ponto de referência do golpe, o alvo fica não medido (antes eram notas fixas de 0,5 a 0,7) | #14, #15 |
| `measure_fumikomi` | Usa o fps real. Sem pé observado, com os pés parados ou fora da janela, fica não medido | #10, #11, #15 |
| `measure_posture` / `measure_zanshin` | Sem nota padrão; o zanshin é sempre marcado como aproximação | #15, #16 |

**Áudio (#4):** a detecção de Kiai e Datotsu-on do legado devolvia valores fixos simulados. Ela **não foi portada**, e o contrato `strike-evaluation.v2` não tem campo de áudio.

**Achado ao testar o #10:** em 60 fps, a janela fixa de ±5 frames do legado cobre só ±83 ms. Por isso, um pé que bate 100 ms depois da mão nem é detectado, e o golpe recebe a nota neutra 0,75.

Quando há medida, os valores são iguais aos do legado (tolerância de 1e-9), usando fps = 1000/33,3.

## Rastreamento Aka/Shiro (`tracking`)

`CombatantTracker.associate_and_filter` tem a mesma interface e o mesmo resultado do legado. Em cada frame, ele faz quatro coisas:

1. descarta quem está fora da quadra;
2. classifica cada pessoa como lutador, árbitro, primeiro plano ou fundo;
3. escolhe o par de lutadores;
4. atribui Aka e Shiro. No início usa a fita vermelha; depois as identidades ficam travadas, com três proteções contra troca: fita evidente, barreira espacial de 15% da largura e histerese de 0,18 quando os lutadores se cruzam.

**Diferenças em relação ao legado (o resultado não muda):**
- **Entradas intactas:** o legado altera os dicionários recebidos; aqui o rastreador trabalha sobre cópias.
- **Origem dos pontos:** `track()` devolve `TrackFrame`, em que Aka e Shiro são `TrackedPose`. Cada `TrackedPose` traz:
  - `origin`: a origem de cada ponto;
  - `source`: se a pose foi observada, projetada ou interpolada;
  - `person_index`: o índice da pessoa detectada.

  `interpolate_track` repete a interpolação de lacunas de até 10 frames que o pipeline do legado faz, marcando as poses interpoladas.

**Medição explícita (adendo ao ADR 0001, 2026-12-08):** `measured.observed_track` só aceita pose observada. Pontos copiados do frame anterior, poses projetadas e poses interpoladas não entram na medição. Se um lutador some por oclusão, o golpe daquele momento fica não medido.

**Limitações do legado preservadas:**

| # | Comportamento | Onde |
| --- | --- | --- |
| R1 | Pulso ou pé ausente é copiado do frame anterior, deslocado pelo movimento (origem `carried`) | `combatant.py`, `CombatantProfile.update` |
| R2 | Lutador ausente é projetado por até 60 frames (`track_buffer`); depois o pipeline interpola lacunas de até 10 frames | `get_persisted_landmarks`, `interpolate_track` |
| R3 | `px`/`py` de pontos copiados ou projetados assumem 640x480, qualquer que seja o vídeo | idem |
| R4 | No pipeline do legado, vídeo com "demo" no nome e sem detecção recebe uma pessoa fabricada | `pipeline.py:322-345` (**não portado**) |
| R5 | Lutador no centro sem os dois pulsos e com orelhas visíveis é classificado como árbitro: sem pulsos, as mãos contam como "afastadas" | `classify_shinpan` |

**Teste de mutação (2026-12-09):** as 6 mutações introduzidas foram detectadas:
- histerese 0,18 → 0,30;
- barreira espacial 0,15 → 0,10;
- pulsos de kenshi 0,16 → 0,17 da altura;
- fita vermelha ±0,50 → ±0,60 (dois sentidos).

As primeiras versões dos testes, só aleatórias, não detectavam nenhuma delas. Por isso foram criados testes concentrados perto de cada limiar.

**Código inalcançável:** 4 trechos defensivos do legado nunca são executados, como a verificação de "nenhum candidato" depois de outra que já a garante. Eles estão marcados com `pragma: no cover` e a justificativa ao lado.

## Detecção de golpes (`strikes`)

O detector do legado tem três etapas:

1. **Candidatos (`EventSpotter`):** usa picos de velocidade do pulso direito, com limiar adaptativo e piso físico de 0,025 por frame. A janela do golpe vai de 10 frames antes do pico a 25 depois, e há uma espera de 35 frames até o próximo golpe. O tipo sai da altura da mão em relação a ombro e quadril.
2. **Filtro de falsos disparos (`TemporalActionSpotter`):** é uma regra sobre a velocidade máxima do pulso em ±15 frames.
3. **Combinação no pipeline:** só valem golpes entre os Sonkyō. Golpes de Aka e Shiro a menos de 16 frames entre si viram um só.

O filtro aprendido e o classificador de técnica do legado **não foram portados**: nenhum modelo estava ativo (não há `active.json`). O treino será refeito na Fase 09 (ADR 0003).

**Regras aprovadas em 2026-12-09 (`strikes.measured`)**, registradas como adendo ao ADR 0001:
- **S1, fps real:** deslocamentos convertidos pela duração real do frame; janelas convertidas em ms e depois em frames. Com fps = 1000/33,3, o resultado é idêntico ao do legado.
- **S2, tipo indeterminado:** sem pulso, ombro, quadril ou cotovelo (quando o cotovelo é necessário), o tipo é `None`, com o motivo registrado.
- **S7, golpes simultâneos:** golpes de Aka e Shiro a menos de ~533 ms ficam os dois, marcados como `simultaneous`.
- **S3:** o histórico deve ter só pontos observados (`measured.observed_track`).

**Achados:**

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

**Teste de mutação (2026-12-09):** as 11 mutações introduzidas foram detectadas, no legado portado e no modo explícito:
- piso de velocidade;
- espera entre golpes;
- janela antes do impacto;
- busca do pico;
- gatilho de 85% (nos dois modos);
- teto de 65% (nos dois modos);
- limiar do DO;
- meio do tronco;
- janela de simultâneos.

Os primeiros testes, com cenas realistas, não detectavam quatro delas; por isso foram acrescentadas cenas concentradas perto de cada limiar.

**Código inalcançável:** a supressão de duplicatas (S6) e a supressão pelo filtro no modo explícito (S10) estão marcadas com `pragma: no cover` e a justificativa ao lado.

## Detecção do Sonkyō (`sonkyo`)

O detector do legado marca o início e o fim da luta; só valem golpes entre eles.
1. **Nota por frame:** mistura a postura (altura do quadril, proporção do tronco, ângulo do joelho, inclinação da coluna) com o encolhimento em relação ao lutador em pé.
2. **Dois lutadores:** vale a maior nota, com bônus quando os dois estão agachados.
3. **Intervalos:** a nota é suavizada, falhas curtas são cobertas e intervalos próximos se juntam.
4. **Limites:** o primeiro intervalo na primeira metade é o Sonkyō inicial; o último na segunda metade é o final.

**Regras aprovadas em 2026-12-09 (`sonkyo.measured`)**, registradas como adendo ao ADR 0001:
- **K1/K2:** sem Sonkyō detectado, nada é inventado. O limite fica `None`, a luta vai até a ponta do vídeo e `status` diz `DELIMITADA`, `PARCIAL` ou `NAO_DETECTADO`.
- **K3/K8:** limites dentro do vídeo; fim de intervalo sempre inclusivo; pontas suavizadas só com vizinhos existentes.
- **K4:** a correção manual vale só para o vídeo (`source="manual"`) e não altera limiares. Correção fora do vídeo é erro.
- **K6:** sem estimativas. A nota de postura exige quadril, ombro, nariz, pé e a trinca quadril-joelho-tornozelo de um lado; a comparação com o lutador em pé exige cabeça e pé.
- **K7:** janelas convertidas pelo fps real.
- **Só pontos observados** (`measured.observed_track`), como nos golpes.

**Achados:**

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

**Teste de mutação (2026-12-09):** 32 mutações nos limiares, nos dois modos. 31 foram detectadas. A restante (`len(exemplars) > 49`) é equivalente: a lista é cortada nos últimos 50 de qualquer jeito. Quatro mutações só foram detectadas depois de acrescentar casos no limite exato (início do final após o inicial padrão, piso de 0,75, joelho a 140°).

## Modo treino: rastreamento e ReID (`reid`)

O rastreador do legado acompanha vários praticantes no dojo:
1. **Quem está em cena:** associação pela posição prevista (algoritmo húngaro).
2. **Quem sumiu há até 90 frames:** religação pela última posição.
3. **Quem saiu e voltou:** Re-ID pela aparência (zekken, tenugui, lateral do tare, proporções do corpo).
4. **Pessoa nova:** precisa ser vista em 3 frames seguidos para ganhar ID.

**Regras aprovadas em 2026-12-09 (`reid.measured.TrainingTracker`)**, registradas como adendo ao ADR 0001:
- **T1:** `process_frame` recebe o índice real do frame; `history` é alinhado ao vídeo e inclui os frames da confirmação; intervalos começam em 0.
- **T2:** sem Re-ID automático por aparência até haver calibração com vídeos reais rotulados (#24, Fase 09). Quem volta ganha ID novo; `merge_suggestions` lista os pares com a nota, marcada como não calibrada, e a junção é decisão do usuário.
- **T3:** a religação por posição continua e cada uma vira um `ReassociationEvent` (tempo sumido e distância).
- **T4:** janelas pelo fps real; velocidade por tempo decorrido.
- **T5:** proporções do corpo só com pontos observados e sem a altura na imagem; nuca só com orelha observada; candidato sem quadril nem nariz é descartado e contado.
- **T6:** nenhum recorte de imagem é guardado; a assinatura é numérica.
- **T10:** cada tentativa recebe no máximo uma pessoa por frame.

**Achados:**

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

**Teste de mutação (2026-12-09):** 37 mutações nos limiares, nos dois modos. 33 foram detectadas. As 4 restantes são equivalentes:
- visibilidade do nariz acima de 0,45: entre 0,35 e 0,45 o resultado já é "frente" por padrão;
- confirmação rápida de tentativas nos 12 primeiros frames (T9);
- tolerância de 3 frames das tentativas (T9);
- `>=` trocado por `>` no limiar do Re-ID: só difere com nota exatamente igual a 0,46.

Cinco mutações só foram detectadas depois de acrescentar casos no limite exato.

**Dependência:** `scipy>=1.11` no extra `vision`. A versão do lockfile (1.17.1) já estava instalada.

## Avaliação multimodal e câmera (`multimodal`)

Para cada golpe, o pipeline do legado chama duas avaliações:
1. **Multimodal:** contato do shinai com a zona do golpe no oponente (e Ku-totsu), Hasuji, Seme antes do golpe, contra-ataque do oponente e Action Spotting com o Maai.
2. **Câmera:** ângulo do ponto de vista, "Maai 3D" e diagnóstico do enquadramento. O ângulo compensa a postura.

`multimodal.yuko` e `multimodal.camera` reproduzem o legado. O áudio simulado não foi portado (ADR 0001, #4).

**Regras aprovadas em 2026-12-09 (`multimodal.measured`)**, registradas como adendo ao ADR 0001:
- **M1, Hasuji:** não é medido (`sem_medida_do_fio`) e deixou de ser pilar exigido no veredito (`kendo-rules`, `OPTIONAL_PILLARS`). Quando houver medida, ele entra na nota e na verificação eliminatória como antes.
- **M2/M4:** sem atacante ou sem oponente, a colisão fica não medida.
- **M5:** só pontos observados, pulso e cotovelo do mesmo lado. A ponta do shinai vem do rastreador (`kensen`); sem ela, é projetada pelo antebraço e a colisão é marcada como aproximação.
- **M3:** o Maai horizontal (3 casas, como o legado repassa) e o limite fixo de 0,52 vão junto com o resultado, como evidência.
- **M7, Seme:** ponto médio dos dois quadris em toda a janela, oponente observado, fps real. É sempre aproximação e não entra no veredito.
- **M8, contra-ataque:** só o pulso direito do oponente e fps real; sem dados, "não determinado".
- **M9:** supressão por Tsubazeriai com o Maai medido. Uma janela sem nenhum par de pulsos observados não suprime.
- **C1–C4, câmera:** ângulo só com pontos observados e marcado como heurística; sem ângulo, a postura sai sem compensação (registrado no detalhe). "Maai 3D" sem os quadris não é medido. Sem reconstrução 3D e sem percentuais de confiabilidade; ficam a categoria e as dicas.

Com poses completas e fps = 1000/33,3, os valores são os do legado (teste de equivalência em 600 golpes simulados).

**Achados:**

| # | Achado | Situação |
| --- | --- | --- |
| M1 | O pipeline não passa os dados do shinai: todo golpe recebe Hasuji 0,75, "válido" e "ângulo medido" igual ao ideal, e esse valor entra com 15% na nota total. A tabela de ângulos descreve o plano do corte; o rastreador mede a inclinação do shinai na imagem. | Confirmado; com o shinai quase horizontal de um Men visto de lado, a nota seria 0,05 (eliminado) |
| M2 | Atacante sem pose no impacto vira Ku-totsu (nota 0). | Confirmado |
| M3 | Ku-totsu fixo com distância horizontal entre quadris acima de 0,52, antes do limiar do perfil (0,55): subir o limiar do perfil não muda esses casos, e o monitoramento da #13 não vê esse limite. | Confirmado: perfil com 0,60 e quadris a 0,53 continua Ku-totsu |
| M4 | Sem oponente, a nota do alvo sai da altura absoluta do pulso na imagem. | Confirmado |
| M5 | Ponta do shinai a 0,28 da imagem à frente do pulso, sem considerar o tamanho da pessoa; sem cotovelo, usa o ombro esquerdo; quadris ausentes viram 0,35 e 0,65 (Maai 0,30). | Leitura do código |
| M6 | `x_in_range`, `y_in_range`, `target_hit` e `multimodal_valid` não têm efeito; o áudio é simulado e chama `ffprobe`. | Leitura do código |
| M7 | O Seme alterna quadril direito e esquerdo na janela (a troca já passa do limiar de 0,015); sem oponente, ele é suposto à direita; sem coluna, 8°; histórico curto dá "Seme presente". | Confirmado: lutador parado com troca de lado observado deu `SEME_FORTE` |
| M8 | O contra-ataque mistura pulsos; qualquer variação vertical conta como "mãos subindo" (mantido); sem oponente afirma "ataque direto" com confiança 0,85. | Confirmado (mãos descendo contam) |
| M9 | O motor passa Maai e contra-ataque ao Action Spotting: a supressão por Tsubazeriai age aqui, na avaliação (responde em parte ao S5). | Leitura do código |
| C1 | O YOLO26 não dá profundidade: o "Maai 3D" é a distância entre quadris na imagem e depende do zoom. | Confirmado |
| C2 | Valores inventados: 65° sem pose, Maai 0,40 sem oponente (mostrado como distância no relatório), quadris e ombros padrão. | Confirmado |
| C3 | Ângulo por heurística não calibrada (fator 1,5 sobre a razão dos troncos), um frame por golpe. | Não verificado: depende de vídeo real (#24) |
| C4 | As "confiabilidades" por critério são fórmulas do ângulo; os `weight_modifiers` não são usados. | Leitura do código |

**Teste de mutação (2026-12-09):** 38 mutações no modo explícito e no veredito. 37 foram detectadas. A restante é equivalente: a segunda condição de "mãos subindo" (`elevations[0] - min > 0,05`) já implica a primeira (`max - min > 0,05`). Treze mutações só foram detectadas depois de acrescentar casos no limite exato (janelas, faixas de largura dos ombros, arredondamento do Maai).

**Código inalcançável:** no diagnóstico de câmera, acima de 80° a confiança de Tsuki é no máximo 56, então o teste `< 60` é sempre verdadeiro (`pragma: no branch`).

## Análise de luta de ponta a ponta (`pipeline`)

Encadeia as etapas na ordem do legado (`process_video`, pipeline.py:232-680):

1. **`track_video`**: pose (YOLO26), adaptador e rastreamento de Aka e Shiro, lote a lote. A imagem só serve ao rastreamento (fita vermelha) e não é guardada. Cada frame mantém o índice e o instante reais do vídeo.
2. **`analyze_tracks`**: só pontos observados. Executa:
   - limites da luta pelo Sonkyō;
   - golpes;
   - avaliação multimodal e câmera;
   - pilares com o fps real;
   - veredito do `kendo-rules` com um perfil aprovado (`ProfileVersion`, #17).
3. **`match_document`**: documento `match-analysis.v1`. Cada golpe sai como `strike-evaluation.v2` mais um bloco `context`, com:
   - golpe simultâneo;
   - Maai horizontal e limite de 0,52;
   - origem da ponta do shinai;
   - Seme e contra-ataque;
   - Action Spotting;
   - ângulo e dicas de câmera;
   - atraso do fumikomi.

   Golpes de tipo indeterminado ficam numa lista própria, com o motivo. A contagem por veredito não é placar (V10, F07).
4. **`analyze_video(caminho, estimador, perfil)`**: lê o vídeo pelo `video-engine` e devolve o documento. Detalhes:
   - O `source_id` padrão é o SHA-256 do arquivo; o nome do arquivo não entra no resultado.
   - Leitura incompleta, fps variável e limites não detectados ou parciais saem em `flags`; o vídeo é analisado mesmo assim.
   - Sem fps (um único frame num arquivo sem fps), a análise é recusada com `PipelineError("fps_indisponivel")`.
   - O cancelamento levanta `Cancelled`.

`pipeline.legacy_match` monta a mesma análise com os módulos idênticos ao legado. Ela serve para a equivalência (AC-01) e não é o resultado do produto.

**Regras deste encadeamento** (aprovadas em 2026-12-09, adendo ao ADR 0001):

- **P1:** sem pose observada do atacante no impacto, a postura fica sem medida (`sem_pose`). Nunca se usa a pose de outro lutador.
  - O ângulo da câmera é da cena: o módulo `multimodal` pode estimá-lo só pelo oponente (`method: "solo"`).
  - No fluxo atual o caso não ocorre, porque o impacto exige o pulso do atacante observado. Fica como proteção.
- **P2:** os dois lutadores entram juntos nos limites da luta; não há lutador principal.
- **P5:** golpe de tipo indeterminado não é avaliado; vai para `undetermined` com o motivo (S2).
- **Aproximações por golpe:**
  - alvo com a ponta do shinai projetada;
  - postura compensada por ângulo heurístico;
  - zanshin;
  - Seme.

**Fora desta etapa:**
- **Modelos promovidos:** filtro de golpes aprendido (I3) e classificador de técnica (I9). O legado só os usa com um modelo promovido.
- **F09:** estilo individual do praticante.
- **F07:** curadoria ativa, vídeo anotado e placar.
- **Rastreador de shinai:** o pipeline de luta do legado o cria e não o usa. Por isso a ponta do shinai continua projetada.

**Achados:**

| # | Achado | Situação |
| --- | --- | --- |
| P1 | Sem pose do atacante no impacto, o legado usa a pose do lutador que mais aparece no vídeo, que pode ser o oponente, para a postura e o ângulo. | Confirmado com a transcrição do legado; inalcançável no fluxo atual (o impacto exige pulso) |
| P2 | Para escolher o lutador principal do Sonkyō, o legado conta poses projetadas e interpoladas. | Leitura do código |
| P3 | O estilo individual grava a inclinação da coluna do **oponente** como se fosse do atacante. | Leitura do código; não portado (F09) |
| P4 | Sem golpes, o resumo de câmera diz "65°, LATERAL". | Leitura do código; não portado |
| P5 | O `strike-evaluation.v2` não comporta golpe de tipo indeterminado nem o contexto (simultâneo, Maai horizontal, contra-ataque, câmera). | Resolvido com `match-analysis.v1`, sem mudar o v2 |
| P6 | Nos três perfis versionados do legado, o sub-limiar do Hasuji é 0,76 e o Hasuji é eliminatório por padrão. Como o legado sempre dá 0,75 ao Hasuji (M1), **nenhum golpe pode ser válido** no fluxo de luta do legado com esses perfis. | Confirmado: todos os golpes das cenas de teste saem `HASUJI_INCORRETO` nos três perfis. No modo explícito o Hasuji sem medida não entra na decisão |

**Equivalência:**
- **Composição idêntica (`legacy_match`):** igual à transcrição do legado, com tolerância 0, em 16 lutas sintéticas, na correção manual do Sonkyō e no caso P1. As lutas têm:
  - Sonkyō;
  - golpes dos quatro tipos e dos dois lados;
  - golpes quase simultâneos;
  - Ku-totsu;
  - pontos faltando, oclusões e árbitro;
  - os três perfis reais.
- **Modo explícito com pose completa e fps = 1000/33,3:** em 12 lutas, os seguintes resultados são iguais aos da composição:
  - limites da luta;
  - golpes (atacante, frame e tipo);
  - nota do alvo, postura, zanshin e fumikomi;
  - Ku-totsu e falhas medidas.

  Diferenças esperadas:
  - S7: o modo explícito mantém o golpe simultâneo de Shiro;
  - M1: o Hasuji não entra na nota;
  - pés parados: no modo explícito ficam sem medida; o legado dava nota neutra.
- **Caminho real:** um teste em `tools/model/tests/test_torch_pose.py` (em CPU desde #83) passa pelo YOLO26 real um vídeo montado com `bus.jpg`. Ele verifica o caminho do vídeo até o documento, não a avaliação de golpes.

**Limitação:** as lutas são sintéticas. A validação do pipeline em Kendo real depende dos vídeos autorizados (#24).

**Teste de mutação (2026-12-09):** 32 mutações no `pipeline`; 31 foram detectadas.
- **Três detectadas só depois de acrescentar casos dirigidos:**
  - supressão por Action Spotting no modo explícito;
  - Ku-totsu pelo Maai 3D com o Maai horizontal abaixo de 0,52;
  - poses projetadas tratadas como observadas.
- **Duas detectadas só depois de acrescentar casos à composição idêntica:**
  - Maai 3D;
  - lacuna no limite da interpolação. O `max_gap=10` do legado preenche até 9 frames faltando; o rastreador projeta a pose nas oclusões, então lacunas reais são raras.
- **A restante é equivalente:** `>=` → `>` na escolha do lutador principal. Num empate, ela só afetaria o recurso do P1, que é inalcançável; os limites do Sonkyō do legado são simétricos entre os dois lutadores (máximo das notas e bônus de par), o que foi conferido em 40 cenas.

## Análise do modo treino (`training`)

Regras aprovadas em 2026-12-09 e registradas no adendo do [ADR 0001](../../docs/adr/0001-regras-kendo-medicao-explicita.md). Os achados G1 a G9 estão em [F03-desacoplamento.md](../../docs/F03-desacoplamento.md).

- **Duas composições:**
  - `training.legacy` reproduz o `TrainingAnalyzer` do legado, inclusive as notas padrão e os defeitos conhecidos (G2, G5, G6b, G8, G9). Serve de oráculo e de base de comparação.
  - `training.measured` é o modo explícito, usado pelo documento `training-analysis.v1`.
- **Modalidade:** é informada pelo usuário, para o vídeo todo ou por trecho (`segments_from_ms`). Sem ela, a análise sai com a marca `modalidade_nao_informada` e os pilares que dependem da modalidade ficam sem medida. A regra fixa do legado entra só como sugestão (`regra_fixa_legado`, `calibrated: false`), agora com o Sonkyō real (K1).
- **Repetições sem veredito (G1):** cada golpe do treino é uma repetição, com alvo, postura, furikaburi e Ki-Ken-Tai-Ichi medidos. Não há Ippon.
- **Pilares sem nota padrão (G2):** um valor não medido fica `null`, com o motivo; se falta um valor obrigatório, o pilar fica `null`. O Ki-Ken-Tai-Ichi é opcional. Fórmulas e pesos são os do legado, marcados como heurística não calibrada (`pillar_rules.calibrated: false`).
- **fps real (G6):** as janelas do legado, escritas para 30 fps, são convertidas pelo fps real. A fadiga compara as metades das repetições observadas.
- **Amplitude (G5):** no modo explícito, o furikaburi é limitado a 100.
- **Equivalência:** com poses completas, o modo explícito dá o mesmo resultado do legado em 12 cenas; as diferenças restantes vêm só das regras G2, G5 e G6b, cada uma com teste dirigido.
- **Caminho real:** um teste em `tools/model/tests/test_torch_pose.py` (em CPU desde #83) passa um vídeo montado com `bus.jpg` pelo YOLO26 real até o documento `training-analysis.v1`.

**Teste de mutação (2026-12-10):** 36 mutações no `training`; todas foram detectadas.
- **13 detectadas só depois de acrescentar casos dirigidos:**
  - regra dos 70% de presença, que vale só nos trechos e blocos, e o limite exato de 70% no legado;
  - mínimo da fadiga convertido pelo fps real;
  - fim de trecho exclusivo para as repetições;
  - faixa de cadência com os limites incluídos;
  - nota geral calculada sobre os pilares arredondados, como no legado;
  - mínimo de 10 poses válidas para detectar golpes;
  - Sonkyō em qualquer das pontas, com o segundo praticante na sugestão;
  - presença do vídeo inteiro pelos frames vistos;
  - fps do rastreador dividido pelo passo de leitura;
  - sobra da última janela automática (40%) e modalidade informada junto com trechos informados, no legado.

**Limitação:** as cenas são sintéticas, e os pesos e faixas de cadência não foram calibrados com Kendo real (#24).

## Diagnóstico pedagógico do treino (`training.diagnosis`)

Regras aprovadas em 2026-12-10 e registradas no adendo do [ADR 0001](../../docs/adr/0001-regras-kendo-medicao-explicita.md). Os achados D1 a D7 estão em [F03-desacoplamento.md](../../docs/F03-desacoplamento.md).

- **Composição idêntica:** `build_diagnosis` transcreve o legado, com o catálogo como parâmetro. Nada é lido nem gravado em `config/`. `training.legacy` passa a incluir pontos fortes, pontos de atenção, exercícios e diagnóstico em cada perfil, como o `TrainingAnalyzer`.
- **Modo explícito (`diagnose`):**
  - só o que foi medido vira achado ou ponto forte; o resto vai para `unmeasured`, com o motivo (D1);
  - sem modalidade informada, não há exercícios (`exercises_reason`);
  - cada momento aponta a repetição de origem, com o instante real do vídeo;
  - não há recurso silencioso às regras antigas (D4).
- **Catálogo:** `data/exercise_catalog.v1.json` é cópia idêntica do catálogo do legado (19 exercícios). O documento o identifica pela versão e pelo SHA-256 do JSON canônico, que não depende do fim de linha, e o marca `reviewed: false` até a revisão de um sensei.
- **Documento:** `diagnosis` em cada praticante do vídeo inteiro e de cada bloco de modalidade; `diagnosis_rules` com a origem, `calibrated: false`, o idioma e o catálogo.
- **Equivalência:** quando as medidas são as mesmas nos dois modos (9 praticantes em 80 cenas), o diagnóstico do modo explícito é o mesmo do legado.

**Teste de mutação (2026-12-10):** 30 mutações no diagnóstico, no documento e na composição; todas foram detectadas.
- **2 detectadas só depois de acrescentar casos dirigidos:**
  - arredondamento a 1 casa antes de comparar com a referência (79,96 vira 80,0, ponto forte), como no legado;
  - cada bloco diagnosticado com a sua modalidade, num vídeo com duas.
- **Linha inalcançável (D7):** o limite de 4 exercícios no laço de reforço nunca age, porque antes dele há no máximo 3 corretivos. Ela fica na transcrição, marcada para a cobertura.

**Limitação:** referências, gravidades, doses e o próprio catálogo não foram validados por um sensei nem calibrados com Kendo real (#24).

## Fusão entre câmeras (`fusion`)

Porte do `MultiCameraFusionEngine` do legado (F08-02, #209).
- `fusion.legacy` reproduz o legado, com os achados MC1 a MC7 preservados. Usa `motion`, `strikes.EventSpotter` e `kendo-rules`. O perfil de calibração entra como parâmetro, e nada é lido nem gravado em disco.
- `fusion.reporter` é o texto do diagnóstico do legado. Só o porte fiel o usa.
- `fusion.measured` aplica as decisões FU1 a FU6, aprovadas em 2026-12-23:
  - `CameraTrack`: poses observadas, fps e deslocamento em ms por câmera;
  - `evaluate_camera`: veredito de uma câmera;
  - `fuse`: veredito conjunto pelo quórum;
  - `LiveFusion`: passo ao vivo, com intervalo de 666 ms.
- `fusion.match` funde uma luta gravada por 2 a 4 câmeras (F08-05a, #219; decisões F1 a F7):
  - `FusionSource`: a análise de cada câmera, com o deslocamento e o que identifica o vídeo e a análise;
  - `fuse_match`: os golpes detectados, no tempo comum e em ordem, disparam `fuse`; os que caem a menos de 666 ms da última fusão são absorvidos por ela;
  - `fused_match_document`: o documento `fused-match-analysis.v1`.

Os achados e as decisões estão em [docs/F03-desacoplamento.md](../../docs/F03-desacoplamento.md) e [docs/F08-streaming-multicamera.md](../../docs/F08-streaming-multicamera.md). Quórum, janela, intervalo e limiares são os do legado; mudá-los pede aprovação (II3).
