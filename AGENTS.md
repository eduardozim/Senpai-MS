# Regras permanentes para agentes de desenvolvimento

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Regras permanentes para agentes de desenvolvimento”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Autoridade e controle de mudanças

- O responsável pelo produto aprova cada alteração, inclusive documentação, código, configuração, dependência, Git, GitHub, migrações, comandos com efeitos persistentes e provisionamento. Leitura e diagnóstico não destrutivo são permitidos; informe previamente comandos de teste que criem artefatos ou alterem estado.
- Antes de cada alteração, apresente ID da issue, objetivo, arquivos/comandos afetados, diff proposto ou descrição precisa, impactos, riscos, testes e rollback. Aguarde autorização explícita. Uma autorização cobre apenas a alteração delimitada; qualquer mudança adicional requer nova aprovação. Não interprete aprovação de fase como autorização de escrita.
- Ao final de cada fase, interrompa a execução, apresente evidências e solicite aceite explícito. Não avance automaticamente.
- Preserve o Streamlit em branch Git específica aprovada. Não apague dados, modelos, código legado ou funcionalidades. Não faça force-push, reset destrutivo, merge, publicação ou deployment sem autorização.
- Nunca invente testes executados, dados, endpoints, métricas, resultados ou funcionalidades. Diferencie observado, inferido, proposto e pendente. Não use mocks em produção.

## Engenharia e qualidade

- Leia docs/PRODUCT_REQUIREMENTS.md, docs/TECH_STACK.md, docs/ACCEPTANCE_CRITERIA.md e o prompt da fase. Se houver conflito, reporte e solicite decisão. Registre ADRs e mantenha rastreabilidade issue → requisito → commit → teste → aceite.
- Preserve as regras de Kendo e YOLO26 Pose. Não troque modelos, parâmetros ou algoritmos sem aprovação. Separe interface, domínio, persistência, inferência e treinamento; reutilize código comprovado.
- Tipagem, lint, formatação, revisão automatizada, testes unitários, integração, E2E, regressão, segurança, carga e benchmarks. Cobertura geral mínima de 80% (backend e frontend separadamente, código relevante); cobertura integral das regras críticas inventariadas, incluindo cenários positivos, negativos e limites.
- Não declare conformidade ou desempenho sem evidências. Não confunda confiança de pose com qualidade técnica ou Ippon. Indique incerteza e dados insuficientes.
- Privacidade por padrão, autorização no backend e isolamento por dojo; não exponha segredos, vídeos, dados de menores ou identificadores em logs. Nunca reutilize dados para treinamento sem autorização específica.
- Fixe versões compatíveis após validação, documente licenças (inclusive YOLO e pesos para SaaS comercial), dependências, migrações, interfaces e rollback. Não implante recursos pagos sem autorização.

## Entrega e passagem de contexto

- Atualize, mediante aprovação, backlog, documentação, ADRs e relatório da fase. Inclua testes efetivamente executados, resultados, cobertura, limitações, pendências, arquivos alterados e passos de rollback.
- Antes de trocar de agente, registre branch, commit, status de trabalho, issue, aprovações e próxima alteração proposta. Se houver mudanças inesperadas, pare e peça orientação.
- Comunicação, prompts, documentação e mensagens ao responsável em português; identificadores técnicos consistentes e código idiomático.

---

## Notas do projeto

_Esta seção não faz parte do kit. São decisões aprovadas pelo responsável depois da publicação do kit. Prevalecem sobre o texto acima apenas no que dizem explicitamente._

- **Legado:**
  - O Streamlit está preservado na branch `legacy/streamlit-v0.4.2.0`.
  - Também há uma cópia congelada em `legacy/streamlit/`, usada como oráculo dos testes de caracterização. Ela não deve receber mudanças de comportamento.
- **Regras de Kendo:** as mudanças aprovadas estão no [ADR 0001](docs/adr/0001-regras-kendo-medicao-explicita.md):
  - medição explícita, com veredito VALIDO, INVALIDO ou INCONCLUSIVO;
  - nenhuma nota padrão para pilar não medido;
  - fps real;
  - perfis versionados com aprovador identificado;
  - limiar de Ku-totsu de 0,55, configurável por perfil e monitorado.
  
  Qualquer outra mudança de regra continua exigindo autorização.
- **Rastreabilidade:** as issues ficam no GitHub e o espelho está em [docs/backlog/](docs/backlog/). Cada commit de correção cita a issue (`Fixes #N`).
