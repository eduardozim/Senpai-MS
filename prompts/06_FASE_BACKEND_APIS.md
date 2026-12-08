# Fase 06 — Backend e APIs

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 06 — Backend e APIs”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-01, PR-04, PR-05, PR-06, PR-07.

## Trabalho solicitado

Implemente FastAPI por domínios, contratos OpenAPI, autenticação/MFA, autorização no servidor, vínculo obrigatório a dojo, convite, papéis e privacidade. APIs para sessões, análises, eventos, revisão, metas, atividades e histórico. Use filas para trabalhos finitos, WebSocket para progresso, idempotência, cancelamento, retentativas e auditoria. Use URLs temporárias e segregação de objetos. Valide isolamento antes de expor endpoints.

## Entregáveis

APIs reais, migrations, documentação OpenAPI, testes unitários/integração, matriz de permissões e logs sanitizados.

## Gate de aceite

AC-04/05/10: fluxos válidos e negados testados; nenhuma fuga entre dojos; contratos e erros documentados.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
