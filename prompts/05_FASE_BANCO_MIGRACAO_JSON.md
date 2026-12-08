# Fase 05 — Banco e migração JSON

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 05 — Banco e migração JSON”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-04, PR-06, PR-10.

## Trabalho solicitado

Inventarie esquemas JSON, normalize relações e preserve campos, identificadores, unidades e timestamps. Modele PostgreSQL com tenant/dojo, usuários, sessões, vídeos, eventos, avaliações, versões, revisões, consentimento e auditoria. Use Alembic, staging, dry-run, chaves idempotentes, transações, checksums, relatório de rejeições e reconciliação. Keypoints completos no storage, referências e consolidados no banco. Demonstre rollback e restauração sem apagar fontes.

## Entregáveis

ERD, dicionário, migrações, importador, relatório de reconciliação, script de rollback e exportações iniciais.

## Gate de aceite

AC-05: duas execuções sem duplicatas, integridade e contagens reconciliadas, rollback comprovado.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
