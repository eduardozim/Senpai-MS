# Fase 12 — DevOps e portabilidade AWS

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Fase 12 — DevOps e portabilidade AWS”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Mandato

Atue como especialista responsável por esta fase. Leia o Prompt Mestre, AGENTS.md e os documentos normativos. Trabalhe apenas após aceite da fase anterior (exceto F00). Requisitos: PR-09, PR-10.

## Trabalho solicitado

Finalize Terraform, manifests Kubernetes, imagens OCI e pipeline GitHub Actions com aprovação de deployment. Defina AWS EKS/EC2 GPU, S3, RDS, cache e registry como referência; compare custo e alternativas. Valide plano Terraform sem provisionar recursos pagos. Teste backup de banco/objetos/modelos/config, recuperação, rollback, alertas, tracing e quotas; documente estratégia futura de HA e Azure por adaptadores. Proponha migração de dados e cutover com retorno.

## Entregáveis

Terraform, manifests, CI/CD, runbooks, troubleshooting, plano de custos, backup/DR, roteiro AWS e plano de portabilidade.

## Gate de aceite

AC-08/09/10: validações locais e IaC verificadas; cloud real apenas com aprovação, custos e testes próprios; aceite final.

## Protocolo obrigatório

Antes de cada alteração, apresente issue, escopo, arquivos/comandos, diff proposto, impacto, testes e rollback; aguarde autorização explícita. Execute somente o autorizado. Ao concluir, apresente evidências reais, pendências e solicite aceite da fase. Não avance automaticamente.
