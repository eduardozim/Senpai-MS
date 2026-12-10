# Registro de progresso

**Atualizado em:** 2026-12-10.

Este registro resume onde o projeto está e o que vem a seguir. Ele não substitui o aceite formal de fase ([ROADMAP.md](ROADMAP.md)) nem as evidências detalhadas de cada fase. Deve ser atualizado em todo PR que mude a situação de uma fase.

## Situação por fase

| Fase | Situação | Detalhes |
|---|---|---|
| F00 Engenharia reversa | Concluída: inventário, achados e issues #1–#23 | [backlog/BACKLOG.md](backlog/BACKLOG.md) |
| F01 Baseline | Baseline dos testes do legado concluída (581/581 pelo executor seguro). **Falta** medir a baseline com YOLO26 em vídeo de Kendo autorizado (#24): os vídeos ainda não foram fornecidos. | [baseline/F01-baseline-legado.md](baseline/F01-baseline-legado.md) |
| F02 Fundação | **Parcial:** monorepo, lockfile com hashes e kit de governança. Docker, Kubernetes, POC de GPU e CI estão bloqueados até o ambiente ser instalado (#6). | [manual/01-visao-geral.md](manual/01-visao-geral.md) |
| F03 Motor de IA | **Em andamento, perto do fim** (ver abaixo) | [F03-desacoplamento.md](F03-desacoplamento.md) |
| F04–F12 | Não iniciadas | [ROADMAP.md](ROADMAP.md) |

**Aceite de fase:** nenhuma fase tem aceite formal registrado no repositório; o checklist do ROADMAP continua todo pendente.

## F03: o que já foi entregue

| Entrega | Conteúdo | Situação |
|---|---|---|
| Commits iniciais em `main` | Regras de Kendo (`kendo-rules`), contratos `pose.v1` e `strike-evaluation.v1/v2`, inferência YOLO26 estrita, biomecânica com medição explícita, ADR 0001, executor seguro do legado e lockfile | incorporados |
| PR #26 | Versão `1.0.0-alpha.1`: manual, versionamento, kit de governança, ADRs 0002 e 0003 | incorporado |
| PR #27 | Rastreamento Aka/Shiro e shinai | incorporado |
| PR #28 | Detecção de golpes e Action Spotting | incorporado |
| PR #29 | Detecção do Sonkyō (limites da luta) | incorporado |
| PR #30 | Rastreamento do modo treino e ReID | incorporado |
| PR #31 | Avaliação multimodal e câmera | incorporado |
| PR #32 | `video-engine`: leitura de vídeo, cancelamento e envelope de features | incorporado |
| PR #33 | Análise de luta de ponta a ponta (`pipeline`) e contrato `match-analysis.v1` | incorporado (merge `9e780ad`) |
| PR da branch `feat/f03-treino` | Análise do modo treino (`training`) e contrato `training-analysis.v1` (schemas 0.4.0) | aberto, aguardando revisão e merge |

Cada entrega tem teste diferencial contra o legado (tolerância 0, ou 1e-6 nos valores float do ReID) e o modo explícito aprovado no ADR 0001 e seus adendos.

## F03: o que falta

- **Diagnóstico pedagógico e catálogo de exercícios do modo treino** (`training_feedback`): próxima etapa da #25. A análise do treino (modalidade, trechos, blocos, pilares e repetições, com a K1 resolvida) está no PR da branch `feat/f03-treino`.
- **Classificador treinado de modalidade:** fica para a F09 (os dados de treino do legado não têm licença; ADR 0003).
- **Vídeo anotado, cache, narrativa, PDF, modo ao vivo e edição de nomes do treino:** F05/F07.
- **Gravação das features:** o envelope está pronto; armazenamento e retenção ficam para a F05.
- **Equivalência em vídeo de Kendo real:** depende dos vídeos autorizados (#24).
- **Aceite da fase** pelo responsável.

## Testes (última execução: 2026-12-10 para `schemas` e `ai-engine`; 2026-12-09 para os demais, sem mudança desde então)

| Alvo | Resultado |
|---|---|
| `packages/kendo-rules` | 138 aprovados, 100% de linhas e ramos |
| `packages/schemas` | 69 aprovados, 100% |
| `services/ai-engine` | 1.349 aprovados, 100% (inclui testes com GPU); mutação do `training`: 36 de 36 detectadas |
| `services/video-engine` | 53 aprovados, 100% |
| Legado (`tools/legacy/run_legacy_tests.py`) | 581/581 aprovados |

As cenas dos testes do motor são sintéticas. Nenhum resultado em vídeo de Kendo real foi medido ainda.

## Decisões que esperam o responsável

| Item | Decisão | Onde |
|---|---|---|
| P6 | Manter ou não o sub-limiar de 0,76 do Hasuji na versão 1 dos perfis | [F03-desacoplamento.md](F03-desacoplamento.md), #17 |
| M3 | Limite fixo de Ku-totsu de 0,52 (distância entre quadris), fora do monitoramento da #13 | [F03-desacoplamento.md](F03-desacoplamento.md) |
| Maai | Normalizar pelo tamanho do corpo em vez da fração da imagem (mudança de regra; depende de vídeo real) | [F03-desacoplamento.md](F03-desacoplamento.md) |
| S8, T8, C3 | Verificação em vídeo real | #24 |
| V10 | Placar sanbon-shobu | F07 |
| #5 | Caminho de licença do YOLO; tornar o repositório privado; LICENSE e CLA | [manual/06-governanca.md](manual/06-governanca.md) |
| #6 | Instalar Docker Desktop, WSL2 Ubuntu e Kubernetes local | idem |
| #8 | Tabela de pesos por Dan | idem |
| #24 | Fornecer clipes autorizados de luta e treino | idem |

Outras issues abertas: #7 (vídeos do YouTube sem licença), #12 (`evaluate_hasuji` duplicado), #18 (drift com baseline sintética), #21 (CORS/XSRF no Streamlit) e #25 (portabilidade da F03).

## Passagem de contexto

- **Branch de trabalho:** `feat/f03-treino`, criada a partir de `main` em `4075ffb` (merge do PR #34), com a análise do modo treino. PR aberto, sem merge.
- **Aprovações:** regras do modo treino aprovadas em 2026-12-09 (adendo ao ADR 0001: modalidade informada, G1 a G9 e K1).
- **Issue ativa:** #25.
- **Próxima alteração proposta:** diagnóstico pedagógico e catálogo de exercícios do modo treino (#25). Precisa de proposta e aprovação próprias.
