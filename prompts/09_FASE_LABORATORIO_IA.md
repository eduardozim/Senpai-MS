# Fase 09 — Laboratório de inteligência artificial

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 09 — Laboratório de inteligência artificial”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-05, PR-07, PR-08.

## Trabalho solicitado

Implemente rotulagem própria semiautomática, revisão e interoperabilidade de formatos. Versione datasets e vincule consentimento, origem, divisões de treino/validação/teste e hashes. Treine sob demanda/agendamento, recomende retreinamento por métricas sem publicação automática. Registre experimentos, checkpoints, modelos e regras. Compare versões e exija aprovação antes de publicar; rollback e reprocessamento não sobrescrevem histórico.

## Entregáveis

Annotation Studio, gerenciadores de datasets/experimentos/modelos/regras, jobs, comparações e trilha de aprovação.

## Gate de aceite

AC-07/06: import/export, treino e rollback testados; conjuntos segregados; dados sem autorização excluídos do treino.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
