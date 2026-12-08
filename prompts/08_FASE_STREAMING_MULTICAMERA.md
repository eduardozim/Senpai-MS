# Fase 08 — Streaming e multicâmera

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 08 — Streaming e multicâmera”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-02, PR-07.

## Trabalho solicitado

Implemente fontes arquivo/USB/RTSP/OBS/WebRTC/smartphone conforme POC. Defina clock, timestamp, sincronização, ajuste de drift e calibração quando necessário. Faça tracking por câmera e associação entre câmeras com correção humana, sem presumir reconhecimento facial. Consolide evidências, evite duplicar golpes, trate oclusão e perda de fonte. Use backpressure, buffers limitados, reconexão e cancelamento.

## Entregáveis

Adaptadores, pipeline de sessão, sincronização e fusão, métricas de qualidade/latência, testes de 1 a 4 fontes.

## Gate de aceite

AC-02/06: fontes e cenários testados, erros de associação e sincronismo medidos, fusão sem duplicação no conjunto de referência.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
