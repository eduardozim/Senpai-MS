# ADR 0002: capacidade de hardware do ambiente de desenvolvimento

- **Situação:** aceita
- **Data:** 2026-12-08
- **Decisão de:** responsável pelo produto.
- **Issue:** #3.

## Contexto

O PR-09 do kit cita "32 GB de VRAM informados, não confirmados". A medição feita na Fase 00 (`nvidia-smi`) encontrou:
- GPU NVIDIA RTX 4050 Laptop;
- 6141 MiB de VRAM;
- driver 621.24.

O responsável esclareceu que os 32 GB são de **RAM** do computador, não de VRAM.

## Decisão

- O planejamento usa os valores medidos:
  - **6 GB de VRAM**;
  - **32 GB de RAM**;
  - Ryzen 7;
  - SSD NVMe de 1 TB.
- O texto do kit (PR-09) não é alterado. A correção fica registrada neste ADR e nas "Notas do projeto" de `docs/TECH_STACK.md`.
- Nenhuma capacidade é prometida antes de ser medida. Concorrência, número de câmeras simultâneas e tamanho de modelo serão definidos pela POC da Fase 04 e pelo protocolo de benchmark (`docs/ACCEPTANCE_CRITERIA.md`).

## Consequências

- **O que é viável hoje:** os modelos YOLO26 Pose pequenos (n/s), em FP16, com uma fonte. A baseline atual (YOLO26, `imgsz` 640, FP16) roda nesta GPU.
- **O que ainda precisa ser medido:**
  - modelos maiores (m/l/x);
  - até quatro câmeras simultâneas;
  - inferência concorrente com treino.

  Se não couberem, a limitação será documentada, e a alternativa (outra GPU, local ou na nuvem) dependerá de nova aprovação.
- **Fase 02:** o Kubernetes local precisa reservar VRAM com cuidado. Com 6 GB, inferência e treino não devem rodar ao mesmo tempo na mesma GPU sem uma política de admissão.
