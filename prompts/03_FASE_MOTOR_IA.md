# Fase 03 — Desacoplamento do motor de IA

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 03 — Desacoplamento do motor de IA”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-01, PR-07, PR-10.

## Trabalho solicitado

Extraia lógica do Streamlit sem alterar comportamento: adapters de entrada, pose YOLO26, tracking, movimento, Kendo Rules, avaliação e persistência. Defina contratos versionados com timestamps, IDs, confiança, coordenadas e evidências. Preserve parâmetros e versões; separe inferência de interpretação técnica. Execute testes do legado e do motor.

## Entregáveis

Motor independente, contratos, mapeamento legado→novo, testes de regressão, documentação de regras e divergências.

## Gate de aceite

AC-01/06/10: equivalência dentro da tolerância aprovada e nenhuma regra crítica perdida.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
