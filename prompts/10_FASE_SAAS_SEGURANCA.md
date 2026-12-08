# Fase 10 — SaaS, segurança e governança

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 10 — SaaS, segurança e governança”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-04, PR-05, PR-09.

## Trabalho solicitado

Complete RBAC e isolamento por dojo em DB, APIs, storage, filas e caches. MFA, convites, vínculo obrigatório, gestão de alunos/metas e compartilhamento revogável. Implemente quotas por plano, medição por usuário/dojo, retenção, alertas e estimativas de custo. Teste consentimento de menores, direitos de dados, acesso administrativo excepcional e auditoria. Não habilite pagamentos reais. Documente revisão jurídica pendente.

## Entregáveis

Matriz RBAC, políticas de privacidade/retenção, gestão de planos, métricas de consumo e testes de isolamento.

## Gate de aceite

AC-04/09: quotas no backend, privacidade por padrão e acessos negados comprovados; conformidade não declarada sem revisão.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
