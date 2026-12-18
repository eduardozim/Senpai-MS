# SenpAI — monorepo

**Versão:** `1.0.0-alpha.1` (desenvolvimento). Manual completo: [docs/manual/](docs/manual/README.md). Histórico: [CHANGELOG.md](CHANGELOG.md). Progresso: [docs/PROGRESSO.md](docs/PROGRESSO.md).

Sistema de análise de Kendo. Está em migração incremental de um app Streamlit para uma arquitetura SaaS:

- **Frontend:** React/TS com WebGPU.
- **Backend:** FastAPI + PostgreSQL.
- **Armazenamento e visão:** storage S3/MinIO e um worker YOLO26 em CUDA.

O plano está em 13 fases, cada uma com aprovação explícita.

| Pasta | Papel | Fase |
| --- | --- | --- |
| `legacy/streamlit/` | App Streamlit v0.4.2.0 congelado. É a referência de comportamento para os testes de caracterização. | — |
| `packages/kendo-rules/` | Regras de Kendo portadas do legado, mais as regras aprovadas no ADR 0001 | 03 |
| `packages/schemas/` | Contratos versionados (JSON Schema) | 03 |
| `apps/backend/` | FastAPI + PostgreSQL | 06 |
| `services/ai-engine/` | YOLO26 Pose (CUDA), biomecânica, rastreamento, golpes, Sonkyō, multimodal e análise de luta | 03–04 |
| `services/video-engine/` | Leitura de vídeo local, cancelamento e envelope de features | 03 |
| `apps/frontend/` | Sistema: React + TypeScript, um build para todos os ambientes | 07 |
| `apps/site/` | Site institucional: homepage e subpágina de ambientes | 07 |
| `packages/ui/` | Design system: tema, paleta, fontes, componentes e i18n | 07 |
| `infrastructure/` | Docker Compose, Kubernetes, Terraform | 02+ |
| `models/` | Manifestos de modelos. Os pesos ficam fora do Git. | 01 |
| `docs/` | Baseline, decisões e documentação | — |

## Rodar o legado

```bash
cd legacy/streamlit
../../.venv-baseline/Scripts/python.exe -m streamlit run app.py
# testes: use tools/legacy/run_legacy_tests.py (ver docs/SETUP.md)
```

- **Snapshot imutável:** a tag `v0.4.2.0-legacy` e a branch `legacy/streamlit-v0.4.2.0`.
- **Baseline:** `docs/baseline/F01-baseline-legado.md`.
- **Ambiente e testes:** `docs/SETUP.md` (a suíte do legado deve rodar por `tools/legacy/run_legacy_tests.py`).

## Licença

Decisão de 2026-12-08: licença proprietária, repositório privado e acordo de contribuição (#5).

- A redação da licença está pendente.
- O caminho para o Ultralytics (AGPL-3.0) está pendente.
- Até a nova licença, vale o `LICENSE.txt` atual (GPLv3).

Detalhes em [docs/manual/06-governanca.md](docs/manual/06-governanca.md).
