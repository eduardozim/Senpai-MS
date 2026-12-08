# Arquitetura e stack de referência

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Arquitetura e stack de referência”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

As tecnologias abaixo foram propostas no levantamento, não são dependências já verificadas. Fixar versões compatíveis e licenças somente após engenharia reversa e aprovação.

- Frontend: React, TypeScript, Vite, Tailwind CSS, shadcn/ui, i18n. WebGPU/ONNX Runtime Web em worker quando viável; preservar UI responsiva ao processamento. WebRTC para mídia, WebSocket para eventos e progresso, REST/OpenAPI para controle.
- Backend: Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL. Domínio independente do framework. Redis/Celery para tarefas de arquivo e treinamento; streaming contínuo em workers de sessão com backpressure, cancelamento e reconexão, não uma tarefa por frame.
- IA: YOLO26 Pose, OpenCV, FFmpeg, PyTorch/CUDA; ONNX e TensorRT mediante POC. Contratos de pose e eventos versionados. MLflow como candidato para experimentos e registro de modelos.
- Armazenamento: adaptador de objetos para MinIO local, AWS S3 e futuro Azure Blob; URLs temporárias e políticas de acesso, checksums e lifecycle. PostgreSQL guarda metadados, permissões, resultados e referências. Redis não é fonte definitiva de dados.
- Infra: containers Linux, Docker Compose, Kubernetes local, manifests versionados (Helm opcional, requer aprovação), Terraform para AWS. Perfis Core/AI/Full para evitar saturação. Imagens OCI, configuração externa, segredos protegidos, health/readiness checks, volumes persistentes, backup e restauração.
- AWS de referência: ECR, EKS/EC2 GPU, RDS PostgreSQL, S3, ElastiCache, Secrets Manager, CloudWatch e CloudFront conforme necessidade; avaliar custos e alternativas antes de provisionar. Azure futuro por adaptadores, sem dependência de SDK cloud no domínio.
- Observabilidade: OpenTelemetry, Prometheus/Grafana, logs estruturados, métricas de GPU onde disponíveis, alertas; no navegador não presumir disponibilidade de métricas precisas de VRAM. Testes: Pytest, Vitest, Playwright, ferramentas de carga a aprovar. GitHub Actions com ambientes protegidos e aprovação humana.

## Organização de referência

apps/frontend, apps/backend, services/ai-engine, services/video-engine, services/training-engine, packages/kendo-rules, packages/schemas, packages/browser-engine, infrastructure/docker, infrastructure/kubernetes, infrastructure/terraform, tests, docs/adr. Manter legado em branch específica; não duplicar modelos e vídeos grandes no Git. Dados, pesos e datasets ficam em storage controlado, com manifestos no Git.

## Decisões a validar antes de implementar

GPU real via nvidia-smi; acesso CUDA em Docker e Kubernetes local; compatibilidade ONNX/WebGPU e operadores do pipeline; equivalência com Python; acesso e sincronização de fontes de vídeo; licença de YOLO/pesos para SaaS; provedor de identidade MFA; estratégia de armazenamento e retenção; requisitos legais; limites de carga, latência e custo. Browser sem WebGPU pode usar servidor CUDA autorizado; se indisponível, informar falha ou fila, sem inventar suporte CPU não aprovado. Não exigir WebGPU em todos os navegadores.

---

## Notas do projeto

_Esta seção não faz parte do kit. São fatos medidos e decisões tomadas depois dele._

- **Hardware medido (`nvidia-smi`, 2026-12-08):** NVIDIA RTX 4050 Laptop com **6 GB de VRAM** (6141 MiB) e 32 GB de RAM.
  - Os "32 GB" do PR-09 são de RAM, não de VRAM.
  - O planejamento usa 6 GB de VRAM ([ADR 0002](adr/0002-capacidade-de-hardware.md)).
- **Organização do repositório:** segue a referência acima, com estas diferenças:
  - legado em `legacy/streamlit/`;
  - manifestos de modelos em `models/`;
  - ferramentas em `tools/`;
  - dependências travadas em `requirements/`.
  
  `services/video-engine`, `services/training-engine` e `packages/browser-engine` ainda não existem.
- **Versões fixadas:** até aqui, apenas o ambiente da baseline (Python 3.11, CUDA 12.6), descrito em [SETUP.md](SETUP.md). As demais tecnologias acima continuam propostas, não verificadas.
