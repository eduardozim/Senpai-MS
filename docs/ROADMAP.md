# Roadmap e governança

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Roadmap e governança; Checklist de acompanhamento”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

Fases incrementais: 00 Engenharia reversa; 01 baseline; 02 arquitetura; 03 motor IA; 04 POC WebGPU/CUDA; 05 dados; 06 backend; 07 frontend; 08 multicâmera; 09 laboratório; 10 SaaS; 11 homologação; 12 AWS/DevOps. A POC de GPU no Kubernetes começa na fase 02, não apenas no final. CI/CD e controles mínimos de segurança também começam na fundação. Cada fase depende do aceite anterior, salvo replanejamento aprovado.

Criar milestones e issues somente após autorização. Cada issue inclui requisito, objetivo, dependências, arquivos afetados, critérios de aceite, testes, risco, rollback e status. Priorizar equivalência funcional; funcionalidades novas ficam em backlog separado até aprovação.

## Modelo de registro de alteração

ID / fase / issue / requisito / objetivo / arquivos e comandos / diff proposto / impactos / testes / rollback / autorização explícita (data e escopo) / resultado / commit / pendências.

## Modelo de aceite da fase

Fase / escopo aprovado / alterações autorizadas / evidências / cobertura / testes não realizados e motivo / riscos / critérios aceitos e pendentes / rollback / decisão do responsável / próxima fase proposta.

# Checklist de acompanhamento

- [x] F00 Inventário somente leitura e proposta de preservação do legado.
- [ ] F01 Dataset de referência, baseline e tolerâncias aprovadas.
- [x] F02 Fundação, Docker, Kubernetes local, GPU POC e CI inicial.
- [x] F03 Motor de IA desacoplado e regras preservadas.
- [x] F04 WebGPU/CUDA e equivalência testados.
- [x] F05 Migração JSON idempotente e rollback demonstrado.
- [x] F06 Backend e autorização testados.
- [ ] F07 Frontend e fluxos completos de Lutas/Treinos.
- [x] F08 Fontes de vídeo, tracking e fusão multicâmera.
- [ ] F09 Laboratório, datasets e publicação controlada.
- [ ] F10 SaaS, quotas, privacidade e auditoria.
- [ ] F11 Homologação, carga, regressão e restauração.
- [ ] F12 AWS/Terraform, portabilidade e runbooks.

Para cada item, registrar evidências, issue, commit, aprovação de cada alteração e aceite de fase. Todos começam pendentes; não representam trabalho já executado.

---

## Notas do projeto

_Esta seção não faz parte do kit._

O texto do checklist reproduz o kit. As marcações são do responsável, em 2026-12-14 (decisão M3, #100):
- **F00:** concluída (inventário, achados e issues #1 a #23).
- **F01:** **não marcada:** a baseline dos testes do legado está feita, mas falta medir com o YOLO26 em vídeo de Kendo autorizado (#24).
- **F02, F04, F05 e F06:** aceitas (relatórios de aceite).
- **F03:** aceite **condicional** ([ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md)).
- **F08:** aceite **condicional** em 2026-12-26 ([relatório](F08-relatorio-aceite.md)).
- **F07 em diante:** cada fase só é marcada depois do aceite do responsável.

### Fase acrescentada pelo responsável

- [ ] **F13 Processo de release e privacidade.** Última fase do projeto, depois da F12. Não faz parte do kit; pedida pelo responsável em 2026-12-28.

**Por que existe:** em 2026-12-28, o responsável tornou públicos os repositórios do sistema e do app. Nos privados, o plano tem um máximo de 2.000 minutos do GitHub Actions por mês, e o CI tinha parado de iniciar. A decisão é mantê-los públicos até a v1.0 final e, depois dela, avaliar como manter o repositório seguro.

**Escopo inicial, a detalhar na proposta da fase:**
- **Visibilidade:** decidir se cada repositório continua público ou volta a ser privado. Se voltar, definir como o CI cabe nos minutos do plano.
- **O que já foi público:** rever o histórico do Git, e não só a versão atual. Tornar privado depois não desfaz cópias já feitas.
- **Licença:** confirmar se a GPL-3.0 do sistema continua adequada ao SaaS, definir a do app, que não tem, e rever a do YOLO e a dos pesos.
- **Dados do legado:** decidir o destino de `legacy/streamlit/data/`, que tem títulos, canais e endereços de vídeos públicos.
- **Processo de release:** versão, etiqueta, notas, artefatos, quem aprova e como voltar atrás.
- **Acesso:** proteção da `main`, varredura de segredos, dependências e permissões de quem colabora.

**Enquanto os repositórios forem públicos:** segredos, vídeos, dados de pessoas, endereços da rede local e contratos de licença nunca entram em commits, issues, PRs ou logs do CI.

A situação de cada item fica nos documentos abaixo:
- registro de progresso: [PROGRESSO.md](PROGRESSO.md);
- backlog: [backlog/BACKLOG.md](backlog/BACKLOG.md);
- baseline do legado: [baseline/F01-baseline-legado.md](baseline/F01-baseline-legado.md);
- desacoplamento do motor: [F03-desacoplamento.md](F03-desacoplamento.md);
- decisões aprovadas: [adr/](adr/).
