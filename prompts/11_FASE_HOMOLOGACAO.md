# Fase 11 — Homologação e critérios de aceite

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 11 — Homologação e critérios de aceite”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-01 a PR-10.

## Trabalho solicitado

Execute matriz AC-01 a AC-10 com testes unitários, integração, E2E, regressão, segurança, carga e benchmarks. Compare legado, WebGPU e CUDA; teste quatro câmeras e múltiplas análises progressivamente. Verifique cobertura mínima geral de 80% e todas as regras críticas, lint/tipagem, restauração e rollback. Registre falhas e não executados; não ajuste testes para esconder regressão.

## Entregáveis

Relatório de homologação, cobertura, resultados brutos, matriz de rastreabilidade, manual usuário/admin, documentação técnica/API.

## Gate de aceite

Todos os AC aplicáveis aceitos pelo responsável; bloqueios explicitados; nenhuma conclusão sem evidência.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
