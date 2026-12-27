# 6. Governança e decisões

## 6.1 Regras do projeto

As regras completas estão em [AGENTS.md](../../AGENTS.md) e no [Prompt Mestre](../../prompts/00_MASTER_PROMPT.md). As principais:

- **Aprovação explícita antes de cada alteração.** Inclui código, documentação, Git, GitHub, dependências, comandos com efeito persistente e infraestrutura. Leitura e diagnóstico não precisam de aprovação.
- **Fases com gate.** Cada fase termina com evidências e aceite formal; a seguinte não começa sozinha.
- **Nada inventado.** Testes, métricas e funcionalidades são reportados como observados, inferidos, propostos ou pendentes. Teste não executado é pendência, nunca aprovação.
- **Nada apagado sem autorização.** Isso vale para dados, modelos, legado e funcionalidades. Também não há force-push, merge, publicação ou deploy sem autorização.
- **Regras de Kendo e modelo YOLO26** só mudam com autorização registrada.
- **Comunicação e documentação em português.**

Os agentes de IA seguem os mesmos limites:
- **Claude Code:** [CLAUDE.md](../../CLAUDE.md).
- **Google Antigravity:** [ANTIGRAVITY_RULES.md](../../ANTIGRAVITY_RULES.md).

## 6.2 Decisões registradas (ADRs)

| ADR | Assunto | Issues |
| --- | --- | --- |
| [0001](../adr/0001-regras-kendo-medicao-explicita.md) | Medição explícita e governança das regras de Kendo:<br>• veredito em 3 estados;<br>• sem notas padrão;<br>• fps real;<br>• perfis aprovados;<br>• Ku-totsu em 0,55 monitorado;<br>• áudio simulado não portado. | #4, #10, #11, #13–#17 |
| [0002](../adr/0002-capacidade-de-hardware.md) | Capacidade de hardware: 6 GB de VRAM e 32 GB de RAM | #3 |
| [0003](../adr/0003-dados-externos-treino-e-retencao-de-videos.md) | Dados da internet bloqueados para treino; processo de treino com peso por Dan; vídeos privados descartados após extração | #7, #8, #24 |
| [0004](../adr/0004-aceite-condicional-f03-e-tolerancias.md) | Aceite condicional da F03 com pendências transferidas (#24, F04, F02, F05); tolerâncias de equivalência aprovadas por camada | #25, #24, #6, #12 |
| [0005](../adr/0005-ambiente-local-de-conteineres.md) | Ambiente local: Docker Desktop (uso gratuito), WSL2 Ubuntu 24.04 e Kubernetes kubeadm; `docker` e `kubectl` pelo Ubuntu por causa do Norton; só os serviços que já existem | #6 |
| [0006](../adr/0006-inferencia-somente-no-navegador.md) | Inferência só no navegador: WebGPU com fallback para CPU; sem CUDA no servidor; regras de Kendo no backend, recebendo só os pontos | #63 |
| [0007](../adr/0007-ambientes-e-segredos.md) | Ambientes dev e test em uso, homologação e prod não provisionados; nenhum segredo no Git; `.env.example` só com variáveis reais | #59 |

Um ADR novo é criado para toda decisão que mude regra, arquitetura, dados ou processo. Ele é numerado em sequência e **nunca reescrito**: mudanças posteriores entram como adendo ou como novo ADR que o substitui.

## 6.3 Issues e backlog

- As issues ficam no **GitHub Issues** do repositório.
- A fonte versionada é `docs/backlog/issues.json`. A partir dela, `tools/backlog/publish_issues.py` cria as issues e gera o `BACKLOG.md`.
- Cada issue tem estas seções: ID, problema, evidência e proposta.

| Rótulo | Significado |
| --- | --- |
| `tipo:bug`, `tipo:melhoria`, `tipo:decisao` | Natureza da issue |
| `regra-kendo` | Mexe em regra de Kendo ou YOLO26: exige aprovação explícita |
| `fase:Fxx` | Fase em que deve ser resolvida |
| `resolvido-no-novo` | Problema do legado já resolvido no código novo (o legado continua congelado) |
| `infra`, `dados`, `seguranca` | Área |

## 6.4 Dados, privacidade e treinamento (ADR 0003)

- **Vídeos são privados.**
  - Nunca vão para o Git nem para locais públicos.
  - Os vídeos de treino são descartados depois da revisão dos golpes, com a confirmação do responsável.
  - Um conjunto de referência fica guardado, criptografado, até a homologação (F11).
- **Material da internet** serve só para pesquisa e para gerar dúvidas de curadoria. **Não treina modelos** sem licença compatível com uso comercial.
- **Curadoria por kendocas:** a revisão pesa mais quanto maior o Dan do revisor. O peso é o número do Dan, a partir do 2º; abaixo disso, a revisão não alimenta o treino (adendo do ADR 0003).
- **Dados do legado:** os 774 vídeos sem licença e os dados de treino ficam como histórico, bloqueados para treino.

## 6.5 Licença

**Decisão de 2026-12-08 (#5): opção A.**
- Licença **proprietária**.
- **Repositório privado.**
- **Acordo de contribuição (CLA)** para colaboradores.

Isso permite colaboração e protege o produto contra cópia e modificação não autorizadas.

Pendências:
- **Licença do YOLO26/Ultralytics.** Ela é AGPL-3.0, incompatível com um SaaS fechado. É preciso decidir entre a licença comercial da Ultralytics e outro modelo de pose com licença permissiva.
- **Tornar o repositório privado.** É uma ação do responsável no GitHub. As versões já publicadas sob GPLv3 continuam sob GPLv3 para quem as obteve.
- **Redigir a nova licença e o CLA.** Requer revisão jurídica. O `LICENSE.txt` continua GPLv3 até lá.

## 6.6 Pendências do responsável (nesta versão)

| Issue | O que falta |
| --- | --- |
| #5 | Caminho de licença do YOLO; tornar o repositório privado; LICENSE e CLA |
| #6 | Instalar Docker Desktop, WSL2 Ubuntu e Kubernetes local |
| #24 | Fornecer clipes autorizados de luta e treino |
