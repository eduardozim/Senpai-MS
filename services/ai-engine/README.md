# services/ai-engine

Motor de IA do SenpAI, independente do Streamlit. Separa o que o modelo viu (inferência) do que isso significa no Kendo (interpretação).

| Módulo | Papel | Dependências |
|---|---|---|
| `pose` | Inferência YOLO26 Pose → `pose.v1` | torch, ultralytics (extra `cuda`) |
| `legacy_adapter` | `pose.v1` → landmarks no formato do legado, com as mesmas sínteses do legado | Python puro |
| `motion` | Pilares biomecânicos: alvo, fumikomi, postura e zanshin | Python puro |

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

## Limitações do legado preservadas (precisam de decisão para mudar)

1. **Fumikomi supõe 30 fps:** converte frames em ms multiplicando por 33,3, qualquer que seja o fps real. Num vídeo de 60 fps, o atraso calculado sai com o dobro do valor real.
2. **Não há pé de verdade:** o YOLO não detecta pés, então o "pé" é uma cópia do tornozelo. Se os dois tornozelos faltam, o tornozelo é **inventado** (quadril + 35% da altura) e o fumikomi é medido sobre esse ponto inventado.
3. **Pulso espelhado:** quando falta um pulso, o outro é copiado com deslocamento de 0,02.
4. **Zanshin aproximado:** é a média geométrica da postura depois do impacto (PR-07).

O adaptador mantém o dicionário idêntico ao do legado e devolve à parte a lista `synthesized`, com os pontos que não foram observados.

## Ainda não portado (restante da Fase 03)

- Rastreamento Aka/Shiro e ReID (`combatant_tracker`, `kenshi_reid`)
- Detecção de eventos de golpe e Action Spotting
- Avaliação multimodal (colisão shinai-bogu, Hasuji, Seme, contra-ataque) e invariância de câmera (ângulo, Maai 3D)
- Leitura de vídeo, cancelamento e persistência

## Testes

```
cd services/ai-engine
../../.venv-baseline/Scripts/python.exe -m pytest --cov                        # tudo (GPU + legado)
../../.venv-baseline/Scripts/python.exe -m pytest -m "not gpu and not legacy"  # sem GPU e sem legado
```

- **Resultado:** 43 testes, com 100% de cobertura em linhas e ramos.
- **Imagens de exemplo:** os testes de GPU usam `bus.jpg` e `zidane.jpg`, que vêm com o Ultralytics. Não são dados de Kendo.
- **Teste de mutação (2026-12-08):** as 4 mutações introduzidas foram detectadas:
  - 33,3 → 33,0 ms por frame;
  - limiar de postura 10° → 11°;
  - confiança mínima do keypoint 0,20 → 0,21;
  - tornozelo sintético +0,35 → +0,30.
