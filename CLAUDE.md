# Instruções para Claude Code — Senpai AI 1.0

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Instruções para Claude Code — Senpai AI 1.0”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

Leia integralmente AGENTS.md e os documentos normativos em docs/ antes de agir. Consulte o Prompt Mestre e execute exclusivamente a fase autorizada.

Inicie em modo de planejamento/leitura, quando disponível. Não utilize modos que ignorem permissões. Não edite arquivos, execute comandos de escrita, instale dependências, crie branches/issues ou use ferramentas externas sem a aprovação explícita de cada alteração conforme AGENTS.md. O mecanismo de confirmação da ferramenta não substitui a aprovação de escopo pelo responsável.

Apresente a proposta de alteração com diff, comandos, riscos, testes e rollback; depois da aprovação, execute somente essa alteração. Ao terminar, apresente evidências e pare. Ao final da fase, solicite aceite. Não delegue a subagentes permissões superiores às suas.

Em caso de contexto resumido ou sessão reiniciada, releia AGENTS.md, os requisitos, ADRs e o registro de progresso aprovado. Não presuma que uma aprovação anterior cubra novas alterações.

---

## Notas do projeto

_Esta seção não faz parte do kit. Ela registra como o repositório aplica as instruções acima._

Regras permanentes, carregadas junto com este arquivo: @AGENTS.md

- **Estado e decisões:** o backlog está em [docs/backlog/BACKLOG.md](docs/backlog/BACKLOG.md), espelhado nas GitHub Issues. As decisões aprovadas estão em [docs/adr/](docs/adr/). O registro de progresso está em [docs/PROGRESSO.md](docs/PROGRESSO.md).
- **Ambiente:** veja [docs/SETUP.md](docs/SETUP.md).
  - O ambiente Python é `.venv-baseline`, com Python 3.11.
  - O lockfile com hashes é `requirements/baseline-py311-win-cu126.txt`.
- **Suíte do legado:** rode apenas por `tools/legacy/run_legacy_tests.py`.
  - O script tira uma foto de `data/` e `config/` antes da suíte e as restaura depois.
  - Os relatórios vão para fora do repositório.
  - Não rode `pytest` diretamente em `legacy/streamlit/`: a suíte grava em `data/` (issue #9).
- **Modelo:** no produto, a inferência roda só no navegador, com WebGPU e fallback para CPU (ADR 0006 e ADR 0008). O `services/ai-engine` não carrega o modelo: o código CUDA saiu em #83.
  - A referência PyTorch de desenvolvimento é `tools/model/torch_pose.py`, só em CPU e em modo estrito: SHA-256 e arquitetura conferidos, sem fallback. Veja `models/pose/yolo26/MODEL.md`.
  - O arquivo `.pt` não é versionado.
