# Senpai AI 1.0 — Manual de utilização do kit

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Senpai AI 1.0 — Manual de utilização do kit”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

_Versão 1.0 | 07/12/2026 | Português_

Este kit transforma as decisões das sete etapas de levantamento em instruções executáveis para Claude Code e Google Antigravity. Não contém código implementado nem pressupõe acesso ao repositório privado.

## Como iniciar

1. Abra uma cópia de trabalho do repositório existente no agente escolhido. Não compartilhe credenciais, vídeos privados nem arquivos de configuração com segredos.
2. Leia 00_MASTER_PROMPT.md, AGENTS.md e docs/PRODUCT_REQUIREMENTS.md. Copie o conteúdo do Prompt Mestre para a conversa do agente e instrua-o a executar apenas a fase 00.
3. Antes de inserir os arquivos no repositório, solicite autorização para a alteração; não sobrescreva instruções existentes. Após aprovação, coloque AGENTS.md e CLAUDE.md na raiz, e as pastas docs/ e prompts/ em locais acordados. O arquivo ANTIGRAVITY_RULES.md é uma referência portátil: valide o mecanismo de regras da versão instalada antes de ativá-lo.
4. Na fase 00, somente leitura. O agente deve apresentar inventário, riscos, plano de preservação do legado, perguntas e proposta de backlog. Nenhum arquivo, branch, issue, dependência ou configuração será alterado sem aprovação explícita.
5. Após a aprovação de cada alteração, execute somente o escopo autorizado. Ao fim de cada fase, exija evidências, revisão e aprovação formal antes de iniciar a próxima.
6. Ao alternar entre ferramentas, entregue a branch, commit, issue, fase, aprovações e resultados dos testes. Não execute agentes concorrentes na mesma árvore de trabalho.

## Ordem de uso

Use os prompts numerados em prompts/, do 00 ao 12. Os documentos em docs/ são referências normativas; a engenharia reversa deve refiná-los por meio de decisões aprovadas (ADRs). A ordem pode mudar apenas mediante autorização, respeitando dependências e gates.

## Mensagem inicial sugerida

Leia o Prompt Mestre e todas as regras do kit. Execute exclusivamente a fase 00, em modo de leitura. Não altere arquivos, Git, GitHub ou ambientes. Apresente evidências com caminhos e linhas, dúvidas e proposta de próximas alterações. Aguarde minha autorização explícita antes de qualquer escrita.
