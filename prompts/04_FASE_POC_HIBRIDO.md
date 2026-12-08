# Fase 04 — POC de processamento híbrido

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 04 — POC de processamento híbrido”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-02, PR-07, PR-09.

## Trabalho solicitado

Exporte modelo autorizado para ONNX e valide operadores, pré/pós-processamento e precisão. Compare WebGPU e CUDA com mesmos frames e parâmetros; avalie custos de transferência de keypoints, limites do navegador e worker. Proponha seleção automática baseada em capacidade, carga, latência e consentimento; sinalize fallback e falha sem mascarar. Teste concorrência progressiva, perda de contexto e compatibilidade por navegador/SO.

## Entregáveis

POC reproduzível, matriz de compatibilidade, benchmark, ADR sobre roteamento e critérios de fallback.

## Gate de aceite

AC-02/06/08: equivalência e desempenho medidos; limitações explícitas; não afirmar quatro câmeras sem teste.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
