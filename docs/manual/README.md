# Manual da solução SenpAI

**Versão do sistema:** `1.0.0-alpha.1` (arquivo [`VERSION`](../../VERSION))
**Data:** 2026-12-08
**Público:** responsável pelo produto, desenvolvedores, colaboradores e agentes de IA que trabalham no repositório.

Este manual descreve a solução como ela está **nesta versão**. Ele separa três situações:
- o que existe e foi testado;
- o que existe só no legado;
- o que ainda está planejado.

Funcionalidade planejada nunca aparece como pronta.

| # | Capítulo | Conteúdo |
| --- | --- | --- |
| 1 | [Visão geral](01-visao-geral.md) | O que é o SenpAI, objetivo da modernização, situação atual |
| 2 | [Arquitetura e estrutura](02-arquitetura-e-estrutura.md) | Organização do repositório, componentes, fluxo de dados, contratos |
| 3 | [Funcionalidades](03-funcionalidades.md) | O que o sistema novo faz, o que o legado faz e o estado da migração |
| 4 | [Instalação, execução e testes](04-instalacao-e-testes.md) | Ambiente, modelo de pose, testes e qualidade |
| 5 | [Versionamento e mudanças](05-versionamento.md) | Versão do sistema, versões dos componentes, branches, commits, tags, releases e aprovação |
| 6 | [Governança e decisões](06-governanca.md) | Regras do kit, ADRs, issues, dados e privacidade, licença |
| 7 | [Uso do sistema](07-uso-do-sistema.md) | Manual de uso inicial, por papel: acesso, conta, dojo, ensino, análise, resultado, histórico e desempenho |
| 8 | [Guia administrativo](08-guia-administrativo.md) | Administrador da plataforma e ambiente local: subir, conferir, banco, e-mails, backup e problemas conhecidos |

## Documentos relacionados

- **Normativos (kit):**
  - [AGENTS.md](../../AGENTS.md);
  - [PRODUCT_REQUIREMENTS.md](../PRODUCT_REQUIREMENTS.md);
  - [TECH_STACK.md](../TECH_STACK.md);
  - [ACCEPTANCE_CRITERIA.md](../ACCEPTANCE_CRITERIA.md);
  - [ROADMAP.md](../ROADMAP.md);
  - os prompts de fase em [prompts/](../../prompts/).
- **Decisões:** [docs/adr/](../adr/).
- **Progresso:** [docs/PROGRESSO.md](../PROGRESSO.md), situação por fase e próximos passos.
- **Backlog:** [docs/backlog/BACKLOG.md](../backlog/BACKLOG.md), espelho das GitHub Issues.
- **Histórico de versões:** [CHANGELOG.md](../../CHANGELOG.md).
- **Ambiente:** [docs/SETUP.md](../SETUP.md).

## Manutenção deste manual

O manual é versionado com o código.

- Toda mudança que altere estrutura, funcionalidade ou processo atualiza o capítulo correspondente no mesmo PR.
- Ao publicar uma versão, o cabeçalho acima recebe o novo número.
- Mudar o manual segue a mesma regra de qualquer alteração: precisa de aprovação explícita do responsável.
