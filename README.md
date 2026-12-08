# SenpAI — monorepo

Sistema de análise de Kendo. Está em migração incremental de um app Streamlit para uma arquitetura SaaS:

- **Frontend:** React/TS com WebGPU.
- **Backend:** FastAPI + PostgreSQL.
- **Armazenamento e visão:** storage S3/MinIO e um worker YOLO26 em CUDA.

O plano está em 13 fases, cada uma com aprovação explícita.

| Pasta | Papel | Fase |
|---|---|---|
| `legacy/streamlit/` | App Streamlit v0.4.2.0 congelado. É a referência de comportamento para os testes de caracterização. | — |
| `packages/kendo-rules/` | Regras de Kendo portadas do legado, sem alterações | 03 |
| `packages/schemas/` | Schemas compartilhados | 03–04 |
| `apps/backend/` | FastAPI + PostgreSQL | 04 |
| `services/ai-engine/` | YOLO26 Pose (CUDA) | 04 |
| `apps/frontend/` | React + TypeScript | 05+ |
| `infrastructure/` | Docker Compose, Kubernetes, Terraform | 02+ |
| `models/` | Manifestos de modelos. Os pesos ficam fora do Git. | 01 |
| `docs/` | Baseline, decisões e documentação | — |

## Rodar o legado

```
cd legacy/streamlit
../../.venv-baseline/Scripts/python.exe -m streamlit run app.py
# testes: use tools/legacy/run_legacy_tests.py (ver docs/SETUP.md)
```

- **Snapshot imutável:** a tag `v0.4.2.0-legacy` e a branch `legacy/streamlit-v0.4.2.0`.
- **Baseline:** `docs/baseline/F01-baseline-legado.md`.
- **Ambiente e testes:** `docs/SETUP.md` (a suíte do legado deve rodar por `tools/legacy/run_legacy_tests.py`).

## Licença

Há uma decisão pendente. O `LICENSE.txt` é GPLv3, mas o README do legado diz "todos os direitos reservados". Além disso, o Ultralytics é AGPL-3.0.
