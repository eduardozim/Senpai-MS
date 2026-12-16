# F01 — Baseline do legado Streamlit

Data: 2026-12-08. Código medido: tag `v0.4.2.0-legacy` (commit `f05c345`), sem nenhuma alteração.

## Ambiente

| Item | Valor |
| --- | --- |
| Python | 3.11.9 (`.venv-baseline/`) |
| torch | 2.14.1+cu126, CUDA disponível |
| ultralytics | 8.4.230 |
| streamlit / mediapipe / opencv | 1.60.0 / 0.10.21 / 4.11.0 |
| GPU | NVIDIA RTX 4050 Laptop, 6 GB VRAM |

## Suíte de testes (F01-02)

Os resultados foram idênticos nos dois layouts: na raiz original e em `legacy/streamlit/`.

| Métrica | Resultado |
| --- | --- |
| Testes | **579 / 581 aprovados**, 0 falhas, 2 erros |
| Duração | 131–157 s |
| Cobertura de linhas (`src/`) | **75 %** (18.563 linhas, 4.569 não cobertas) |

**Os 2 erros são de ambiente, não de lógica.** Os dois testes de `test_pose_batch_processing` precisam de `demo_kendo_match.mp4`. Esse vídeo não está no repositório, porque o `.gitignore` exclui `*.mp4`.

### Cobertura dos módulos críticos

| Módulo | Cobertura |
| --- | --- |
| `src/vision/pose_detector.py` | 53 % |
| `src/analytics/biomechanics.py` | 55 % |
| `src/pipeline.py` | 70 % |
| `src/vision/combatant_tracker.py` | 70 % |
| `src/vision/shinai_tracker.py` | 71 % |
| `src/vision/kenshi_reid.py` | 71 % |
| `src/engine/calibrator.py` | 77 % |
| `src/analytics/training_analyzer.py` | 79 % |
| `src/analytics/multimodal_yuko_datotsu.py` | 82 % |
| `src/analytics/multi_camera_fusion.py` | 83 % |
| `src/analytics/sonkyo_detector.py` | 92 % |
| `src/engine/mathematical_calibrator.py` | 94 % |

O `calibrator.py` decide os pontos e tem só 77 % de cobertura. Isso precisa chegar a 100 % antes do porte para `packages/kendo-rules`.

### Achados da execução

1. **O isolamento de testes vaza (novo achado, A9).** Mesmo com `SENPAI_TEST_MODE=1`, a suíte faz três coisas fora da sandbox:
   - regrava `data/modality_suggestions.json` de produção;
   - cria `annotated_tracks_cache.pkl` no diretório de trabalho;
   - cria `logs/` no diretório de trabalho.

   O arquivo de produção já continha dados de teste antes da execução (`modelo_x.json`, `feito.mp4`, datados de 2026-12-01). Ou seja, o vazamento é antigo.

   O que foi feito: o arquivo foi restaurado do Git nas duas execuções, e a integridade foi conferida contra o backup SHA-256. A causa não foi investigada, porque o legado está congelado. O código novo deve isolar os testes por desenho (banco e storage descartáveis por teste).
2. **SSL.** O Norton intercepta HTTPS. `requests` e pip antigo falham, e o download automático de pesos do Ultralytics também falha. O que funciona: pip ≥ 26, `curl` ou `truststore`.

## Modelo de pose

- **O que roda hoje no legado:** o arquivo "YOLO26" é o YOLOv8n-pose renomeado (achado A1).
- **Baseline-alvo:** YOLO26 real, conforme a decisão de 2026-12-08. Ver `models/pose/yolo26/MODEL.md`.

## Pendente

- **F01-03:** medir saídas de pose e pontuação com YOLO26 em vídeos **autorizados**. Os vídeos ainda precisam ser fornecidos; não se usam vídeos do YouTube sem licença (achado A7).

## Evidências (fora do repositório)

- **Pasta:** `D:\Projetos\Senpai-MS\backups\f01-02_baseline_tests_20261208\`
  - `senpai_test_report.log`;
  - `coverage_full.txt`.
- **Backup de `data/` e `config/` com manifesto SHA-256:** `D:\Projetos\Senpai-MS\backups\f05c345_data_config_20261208\`

## Atualização 2026-12-08: executor seguro (#9, #20)

Com `tools/legacy/run_legacy_tests.py` (ver `docs/SETUP.md`):
- **Resultado:** **581 / 581 aprovados**, e os dois erros de ambiente sumiram, porque o executor gera o vídeo demo sintético antes da suíte.
- **Vazamento detectado e restaurado:** `data/modality_suggestions.json`. Os dados ficam idênticos à foto tirada antes da execução.
- **Causa:** `PROTECTED_FILES` em `src/utils/test_isolation.py` é uma lista fixa de 12 arquivos, mas os testes gravam também em arquivos fora dela.
