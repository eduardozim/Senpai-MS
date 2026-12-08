# Fase 02 — Fundação arquitetural

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 02 — Fundação arquitetural”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-02, PR-09, PR-10.

## Trabalho solicitado

Proponha ADRs, monorepo, interfaces de domínio, contratos de API e eventos, Docker Compose e perfis Core/AI/Full. Valide Windows/WSL2, nvidia-smi, CUDA em container e Kubernetes local desde o início. Separe dev/test/homologação/prod; configure CI inicial, secrets, healthchecks e volumes. Não instale ferramentas nem altere Git sem autorização. Não introduza todos os serviços sem necessidade comprovada.

## Entregáveis

ADRs, estrutura, imagens, manifests locais, smoke tests, relatório de GPU, pipeline inicial e plano de capacidade.

## Gate de aceite

AC-08/10: execução local Compose e Kubernetes comprovada; GPU validada ou bloqueio explícito; build/test reproduzível.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
