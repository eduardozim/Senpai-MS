# services/ai-engine

Motor de IA do SenpAI, independente do Streamlit. Separa o que o modelo viu (inferência) do que isso significa no Kendo (interpretação).

| Módulo | Papel | Dependências |
|---|---|---|
| `pose` | Inferência YOLO26 Pose → `pose.v1` | torch, ultralytics (extra `cuda`) |
| `legacy_adapter` | `pose.v1` → landmarks no formato do legado, com as mesmas sínteses do legado | Python puro |
| `motion` | Pilares biomecânicos: alvo, fumikomi, postura e zanshin | Python puro |
| `measured` | Os mesmos pilares com medição explícita (ADR 0001) | Python puro |
| `origin` | Origem de cada ponto de pose: observado, sintetizado, carregado, projetado, interpolado | Python puro |
| `tracking` | Rastreamento Aka/Shiro, filtragem de planos (árbitros, fundo, primeiro plano) e shinai | numpy, opencv (extra `vision`) |

## Carregamento do modelo: sem fallback

`Yolo26PoseEstimator(manifest)` lê `models/pose/yolo26/manifest.json` e faz quatro verificações:

1. confere a existência e o **SHA-256** dos pesos;
2. carrega o modelo e confere a **arquitetura** (`Pose26` / `yolo26n-pose.yaml`);
3. exige **CUDA**: se não houver, lança `ModelLoadError`;
4. usa os parâmetros do legado: `conf=0.25`, `imgsz=640`, FP16 e aquecimento.

Se qualquer verificação falhar, sai `ModelLoadError`. O estimador nunca troca de modelo nem cai para CPU ou MediaPipe. Isso resolve os achados A1 e A2. Um teste comprova que o falso `yolov26n-pose.pt` do legado é recusado pela verificação de arquitetura.

## Mapeamento legado → novo

| Legado | Novo | Equivalência verificada |
|---|---|---|
| `src/vision/pose_detector.py:80-125, 378-404` (carga e inferência YOLO) | `pose.Yolo26PoseEstimator` | parâmetros iguais; fallback removido (aprovado) |
| `pose_detector.py:235-315` (`_single_yolo_result_to_landmarks`) | `legacy_adapter.person_to_legacy` | diferencial: 3.000 frames aleatórios, casos montados à mão e **saídas reais do YOLO26**; px/py exatos; x/y com tolerância de 1e-6 (o legado divide em float32) |
| `src/analytics/biomechanics.py:16-27, 54-94` (ângulo e alvo sem oponente) | `motion.calculate_angle_3d`, `motion.evaluate_target_impact` | diferencial: 4.000 casos, tolerância de 1e-9 |
| `biomechanics.py:137-183` (fumikomi) | `motion.evaluate_fumikomi_sync` | idem |
| `biomechanics.py:185-227` (postura com ângulo de câmera) | `motion.evaluate_posture` | idem |
| `biomechanics.py:229-247` (zanshin) | `motion.evaluate_zanshin` | idem |
| `src/vision/combatant_tracker.py` (rastreamento Aka/Shiro) | `tracking.CombatantTracker` | diferencial com tolerância 0: 50 cenas aleatórias de 120 frames (cruzamentos, oclusões, árbitros, fundo, 1º plano, polígono da quadra), mais casos dirigidos a cada limiar |
| `src/vision/shinai_tracker.py` | `tracking.ShinaiTracker` | diferencial com tolerância 0, inclusive imagens com linhas cor de bambu e respostas raras do HoughLinesP |

## Limitações do legado preservadas (precisam de decisão para mudar)

1. **Fumikomi supõe 30 fps:** converte frames em ms multiplicando por 33,3, qualquer que seja o fps real. Num vídeo de 60 fps, o atraso calculado sai com o dobro do valor real.
2. **Não há pé de verdade:** o YOLO não detecta pés, então o "pé" é uma cópia do tornozelo. Se os dois tornozelos faltam, o tornozelo é **inventado** (quadril + 35% da altura) e o fumikomi é medido sobre esse ponto inventado.
3. **Pulso espelhado:** quando falta um pulso, o outro é copiado com deslocamento de 0,02.
4. **Zanshin aproximado:** é a média geométrica da postura depois do impacto (PR-07).

O adaptador mantém o dicionário idêntico ao do legado e devolve à parte a lista `synthesized`, com os pontos que não foram observados.

## Ainda não portado (restante da Fase 03)

- ReID por aparência (`kenshi_reid`), usado no rastreamento de treinos com várias pessoas (`training_multi_tracker`)
- Detecção de eventos de golpe e Action Spotting
- Avaliação multimodal (colisão shinai-bogu, Hasuji, Seme, contra-ataque) e invariância de câmera (ângulo, Maai 3D)
- Leitura de vídeo, cancelamento e persistência

## Testes

```
cd services/ai-engine
../../.venv-baseline/Scripts/python.exe -m pytest --cov                        # tudo (GPU + legado)
../../.venv-baseline/Scripts/python.exe -m pytest -m "not gpu and not legacy"  # sem GPU e sem legado
```

- **Resultado (2026-12-09):** 450 testes, com 100% de cobertura em linhas e ramos. Sem GPU e sem legado: 52 testes.
- **Imagens de exemplo:** os testes de GPU usam `bus.jpg` e `zidane.jpg`, que vêm com o Ultralytics. Não são dados de Kendo.
- **Teste de mutação (2026-12-08):** as 4 mutações introduzidas foram detectadas:
  - 33,3 → 33,0 ms por frame;
  - limiar de postura 10° → 11°;
  - confiança mínima do keypoint 0,20 → 0,21;
  - tornozelo sintético +0,35 → +0,30.

## Medição explícita (regras aprovadas em 2026-12-08)

O módulo `measured` aplica as regras novas. O `motion` continua igual ao legado e serve de referência para comparação. Detalhes em `docs/adr/0001-regras-kendo-medicao-explicita.md`.

| Função | Mudança | Issue |
|---|---|---|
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
|---|---|---|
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
