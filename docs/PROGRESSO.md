# Registro de progresso

**Atualizado em:** 2026-12-27.

Este registro resume onde o projeto está e o que vem a seguir. Ele não substitui o aceite formal de fase ([ROADMAP.md](ROADMAP.md)) nem as evidências detalhadas de cada fase. Deve ser atualizado em todo PR que mude a situação de uma fase.

## Situação por fase

| Fase | Situação | Detalhes |
| --- | --- | --- |
| F00 Engenharia reversa | Concluída: inventário, achados e issues #1–#23 | [backlog/BACKLOG.md](backlog/BACKLOG.md) |
| F01 Baseline | Baseline dos testes do legado concluída (581/581 pelo executor seguro). **Falta** medir a baseline com YOLO26 em vídeo de Kendo autorizado (#24): os vídeos ainda não foram fornecidos. | [baseline/F01-baseline-legado.md](baseline/F01-baseline-legado.md) |
| F02 Fundação | **Aceita em 2026-12-11.** Monorepo, lockfile com hashes e kit de governança prontos. Ambiente de contêineres validado em 2026-12-10: Docker, GPU no contêiner e Kubernetes (ADR 0005). Imagem do motor (PR #60) e Compose (PR #61) incorporados. Kubernetes incorporado (PR #62), sem GPU no cluster (E12; inferência só no navegador, ADR 0006). CI incorporado (PR #65) e exigido no merge do `main`. Ambientes e segredos no ADR 0007 (PR #66). Pendências transferidas para F06, F11 e F12. | [F02-relatorio-aceite.md](F02-relatorio-aceite.md), [F02-fundacao.md](F02-fundacao.md), [manual/01-visao-geral.md](manual/01-visao-geral.md) |
| F03 Motor de IA | **Aceita de forma condicional em 2026-12-10** (ADR 0004): pendências transferidas para #24, F04, F02 (#6) e F05 | [F03-relatorio-aceite.md](F03-relatorio-aceite.md), [F03-desacoplamento.md](F03-desacoplamento.md) |
| F04 POC no navegador | **Aceita em 2026-12-14.** WebGPU com fallback para CPU, sem servidor (ADR 0006). ONNX exportado e validado (PR #70); motor do navegador (PR #72); página da POC (PR #75); benchmark em Chrome, Edge e Firefox, com a pose dentro das tolerâncias (PR #77); ADR 0008 e CI do motor do navegador (PR #79). Pendências transferidas para #24, #74, #5, o frontend e a F08 | [F04-relatorio-aceite.md](F04-relatorio-aceite.md), [F04-poc-navegador.md](F04-poc-navegador.md), [ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md) |
| F05 Banco e migração | **Aceita em 2026-12-14** (#85). Etapas F05-01 a F05-05 incorporadas (PRs #87, #89, #91, #95 e #97), com o banco e o contêiner `senpai_db` (PRs #93 e #99). Legado importado (6.255 registros, sem duplicatas), rollback, restauração e exportações demonstrados. Pendências transferidas para F06 (object storage, RLS e L8), F10/F12 (criptografia do backup) e o ADR de retenção | [F05-relatorio-aceite.md](F05-relatorio-aceite.md), [ADR 0009](adr/0009-banco-e-migracao-do-legado.md), [F05-banco-migracao.md](F05-banco-migracao.md), [F05-erd.md](F05-erd.md) |
| F06 Backend e APIs | **Aceita** em 2026-12-16 (#103), com pendências transferidas ([relatório de aceite](F06-relatorio-aceite.md), seção 12). F06-01 incorporada (PR #105): decisões N1 a N10, mapa de endpoints e matriz de permissões. F06-02 incorporada (PR #107): esqueleto da API e serviço `senpai_api`. F06-03 incorporada (PR #109): identidade. F06-04 incorporada (PR #111): dojos, convites, vínculos e RLS. F06-05 incorporada (PR #113): armazenamento de objetos cifrado, vídeos e keypoints. F06-06 incorporada (PR #115): fila, tarefas, WebSocket e análises. F06-07 aprovada em 3 partes; F06-07a incorporada (PR #119): compartilhamento, revisão de eventos e auditoria do dojo. F06-07b incorporada (PR #120): atividades, metas e pareceres. F06-07c1 incorporada (PR #121): consentimentos, declaração sobre terceiros e responsável pelo menor. F06-07c2 incorporada (PR #122): exportação e exclusão da conta. F06-08 aprovada em 3 partes; F06-08a incorporada (PR #125): segurança. F06-08b incorporada (PR #127): administração e autorização em massa. F06-08c incorporada (PR #129): carga básica e relatório de aceite | [F06-backend-apis.md](F06-backend-apis.md) |
| F07 Frontend e experiência | **Aceita** em 2026-12-23 (#133), com pendências transferidas ([relatório de aceite](F07-relatorio-aceite.md), seção 10). Recomendações Y1 a Y12 aprovadas em 2026-12-16: site institucional com homepage e subpágina de ambientes, sistema com tela de acesso e configuração por ambiente, design system compartilhado. F07-01 incorporada (#134, PR #135): plano. F07-02 incorporada (#136, PR #137): design system, site institucional e CI do frontend. F07-03 incorporada (#138, PRs #139 e #140): base do sistema, acesso, cadastro, recuperação e links dos e-mails, recomendações AA1 a AA12. F07-04 incorporada (#141, PRs #142, #143 e #146): conta, dojo e ensino, recomendações BB1 a BB12. F07-05 incorporada (#147, PRs #148 e #149): motor no sistema, nova luta e novo treino, recomendações DD1 a DD12. F07-06 incorporada (#150, PRs #151, #152 e #153): resultado da análise, player, revisões, correção de Aka e Shiro e grade, recomendações EE1 a EE12. F07-07 (#154): recomendações FF1 a FF12 aprovadas em 2026-12-20; F07-07a e F07-07b incorporadas (PRs #155 e #156): filtros do histórico, notas do treino, histórico com filtros e exportação; F07-07c incorporada (PR #157): painel de desempenho; F07-07d incorporada (PR #161): administração; F07-07 completa. F07-08 (#162): recomendações HH1 a HH10 aprovadas em 2026-12-21; F07-08a incorporada (PR #163): site e sistema no Compose. MFA-1 incorporado (PR #166): `SENPAI_MFA_OBRIGATORIO=0` só em teste local, para os testes gerais (adendo do ADR 0010; a administração do MFA por usuário fica na #164). F07-08b incorporada (PR #167): E2E completos e no CI. F07-08c incorporada (PR #169): manual de uso, guia administrativo e relatório de aceite | [F07-frontend.md](F07-frontend.md) |
| F08 Streaming e multicâmera | **Aceita de forma condicional em 2026-12-26** (#206), com pendências transferidas ([relatório de aceite](F08-relatorio-aceite.md), seção 10). Recomendações II1 a II9 aprovadas em 2026-12-23: sessões gravadas com vários vídeos antes das fontes ao vivo, porte da fusão do legado, deslocamento e lado por vídeo com correção humana, webcam, USB e OBS no navegador, smartphone como fonte, RTSP só com aprovação própria e desempenho medido sem promessa. F08-01 (#207): plano. F08-02 (#209): porte da fusão, com diferencial de tolerância 0 e modo explícito (FU1 a FU6, aprovadas em 2026-12-23). F08-03 (#211, PR #212; correção #213): sessão com até 4 vídeos, deslocamento por vídeo e painel sem duplicação (D1 a D3, aprovadas em 2026-12-23; D1 e D3 revistas no mesmo dia). F08-04a (#215): sincronia dos vídeos na grade e ajuste do deslocamento (S1 a S3, aprovadas em 2026-12-23). F08-04b (#217): análise e correção de Aka e Shiro por ângulo da luta (A1 a A4, aprovadas em 2026-12-23). F08-05a (#219, PR #220): análise fundida no backend (F1 a F7, aprovadas em 2026-12-24). F08-05b (#221, PR #222): tela do resultado fundido, histórico, painel e E2E (R1 a R5 e E1, aprovadas em 2026-12-24). F08-06a (#223, PR #224): transmissão ao vivo dos pontos no backend (L1 a L8, aprovadas em 2026-12-24). F08-06b (#225): tela da luta ao vivo, com até 4 câmeras, um motor por câmera, gravação e métricas (V1 a V10, aprovadas em 2026-12-24; V3 revista). F08-08a (#231): II8 aprovada e II7 revista; o smartphone entra pelo app SenpAI Mobile por RTSP, com um gateway local (MediaMTX) que só repassa o vídeo por WebRTC (G1 a G10, aprovadas em 2026-12-24; [ADR 0016](adr/0016-gateway-rtsp-webrtc.md)). F08-08b (#233, PR #234): gateway MediaMTX no Compose e backend da fonte RTSP, com token assinado e gancho de autorização (B1 a B12, aprovadas em 2026-12-24). F08-08c (#237): vídeo do celular na tela da luta ao vivo por WHEP, com o celular falso no E2E local (W1 a W10, aprovadas em 2026-12-24). Correção #239 (PR #240): o commit da transação passa a rodar antes da resposta, causa das falhas intermitentes do E2E (#235). F08-08d (#241): medição com um celular real (N1 a N7, aprovadas em 2026-12-24), feita em 2026-12-25: atraso de cerca de 150 ms até o navegador e 29 quadros por segundo, estáveis por 20 min. F08-08e (#244): conexão direta com câmera RTSP de outra pessoa ou câmera IP, com ou sem usuário e senha (P1 a P9 da [proposta](F08-proposta-celular-na-conta.md), aprovadas em 2026-12-25). Conjunto de referência pendente (II1) | [F08-streaming-multicamera.md](F08-streaming-multicamera.md) |
| F09 Laboratório de IA | **Em andamento** (#275). Decisões LB1 a LB8 aprovadas em 2026-12-26: vídeos licenciados lidos de uma pasta, poses no navegador, revisão por kendocas com peso por Dan, teste separado, troca de modelo só com melhora medida e aprovação, e piloto de cerca de 30 vídeos. F09-01 (#276): plano. F09-02 (#278), decisões LC1 a LC7 aprovadas em 2026-12-27: registro de fontes, licenças e vídeos; F09-02a (backend) incorporada (PR #279); F09-02b (tela), decisões LD1 a LD7, incorporada. F09-03 (#299), decisões LE1 a LE10 aprovadas em 2026-12-28: importação da pasta e extração das poses; F09-03a (servidor) incorporada (PR #300); F09-03b (tela), decisões LF1 a LF10, com a parte 1 incorporada (PR #301). Corrigir e apagar uma fonte (#299), decisões CA1 a CA5, incorporada (PR #302). Plano refeito em 2026-12-28 a pedido do responsável, com busca, download e treino quase autônomos (decisões LG e LH). Entrega 1 (F09-03b-2), pasta e extração das poses, incorporada (PR #303). Entrega 2: 2a (PR #304), 2b-1 (PR #305) e 2c (PR #306) incorporadas; a 2b-2 espera o teste com cookies válidos. Tela em passos (LN1 a LN9), incorporada (PR #307). Entrega 3 (#310): 3a a 3a-5 incorporadas (PR #311, #313, #315, #319 e #321); 3b em quatro partes (LS1 a LS14 e LT1 a LT11, aprovadas em 2026-12-31), com a 3b-1 (#322) incorporada (PR #323) e a 3b-1b (#324) implementada, sem merge | [F09-laboratorio-ia.md](F09-laboratorio-ia.md) |
| F10–F12 | Não iniciadas | [ROADMAP.md](ROADMAP.md) |
| F13 Processo de release e privacidade | Não iniciada. Última fase, pedida pelo responsável em 2026-12-28: os repositórios ficam públicos até a v1.0 final | [ROADMAP.md](ROADMAP.md) |

## Checklist das etapas

Uma caixa marcada quer dizer que o PR da parte foi incorporado na `main`; o aceite da fase é um item à parte. As fases
F10 a F13 só ganham partes quando a proposta de cada uma for aprovada.

### Menu do sistema por grupos (#281)

Pedido do responsável em 2026-12-27, antes da F09-03. Decisões ME1 a ME8 em [F07-frontend.md](F07-frontend.md).

- [x] Etapa 1: menu por grupos e papéis (PR #282)
- [x] Etapa 2a: lista de contas, backend (decisões CT1 a CT8 no [ADR 0010](adr/0010-backend-e-apis.md); PR #285)
- [x] Etapa 2b: lista de contas, telas (decisões CV1 a CV8 em [F07-frontend.md](F07-frontend.md); PR #286)
- [x] Etapa 3a: auditoria da plataforma, backend e migração (decisões AU1 a AU9 no [ADR 0010](adr/0010-backend-e-apis.md); PR #288)
- [x] Etapa 3b: auditoria da plataforma, telas, e retirada do acesso do gestor (decisões AV1 a AV7 em [F07-frontend.md](F07-frontend.md); PR #290)
- [x] Etapa 4a: perfis de usuários, consulta (decisões PU1 a PU6 em [F07-frontend.md](F07-frontend.md); PR #291)
- [x] Etapa 4b-1: permissões do Sensei e do Gestor, servidor e migração (decisões PC1 a PC12 no [ADR 0010](adr/0010-backend-e-apis.md); PR #292)
- [x] Etapa 4b-2: permissões do Sensei e do Gestor, telas (decisões PT1 a PT9 em [F07-frontend.md](F07-frontend.md); PR #293)
- [x] Etapa 4c-1: criar, alterar, excluir e atribuir perfis, servidor e migração (decisões PD1 a PD10 no [ADR 0010](adr/0010-backend-e-apis.md); PR #294)
- [x] Etapa 4c-2: criar, alterar, excluir e atribuir perfis, telas (decisões PN1 a PN10 em [F07-frontend.md](F07-frontend.md); PR #295)

### Celular confiável (#287)

Proposta A6 da trilha SenpAI Mobile, aprovada em 2026-12-27. Decisões no adendo do [ADR 0011](adr/0011-autenticacao-cliente-movel.md).

- [x] Parte 1: servidor e migração (PR #289)
- [x] App: conferido num celular real pela trilha SenpAI Mobile
- [x] Parte 2: lista de celulares e encerramento de sessões em "Conta" (decisões CL1 a CL7 em [F07-frontend.md](F07-frontend.md); PR #297)
- [x] Teste com o celular real em 2026-12-28, conferido no registro do servidor: remover pelo site encerrou a sessão ligada ao celular; a digital do registro removido foi recusada; o código foi pedido; o celular foi registrado de novo; e a entrada com senha e digital foi aceita. O e-mail de aviso cita o site.

Sem teste no sistema real: o botão "Encerrar" das sessões, coberto só pelos testes automáticos.

### Validade do MFA por navegador (#316)

Decisões MV1 a MV7 no adendo MFA-3 do [ADR 0010](adr/0010-backend-e-apis.md), aprovadas em 2026-12-31.

- [x] Servidor, migração e telas (PR #317)

### F09 Laboratório de IA (#275)

- [x] F09-01 Plano, decisões LB1 a LB8 (#276)
- [x] F09-02a Fontes, licenças e vídeos: backend (#278)
- [x] F09-02b Fontes, licenças e vídeos: tela (#278)
- [x] F09-03a Importação da pasta e extração das poses: servidor (#299, PR #300)
- [x] F09-03b-1 Tela: pasta, hash, registro em lote e "não serve" (#299, PR #301)
- [x] Corrigir e apagar uma fonte do laboratório (#299, PR #302)
- [x] Entrega 1 (F09-03b-2) Pasta e extração das poses (#299, PR #303)
- [ ] Entrega 2 Busca, aviso de canal novo e download (#299)
  - [x] 2a Servidor (PR #304)
  - [x] 2b-1 Coletor: busca (PR #305)
  - [ ] 2b-2 Coletor: download (depende do teste com cookies válidos)
  - [x] 2c Tela da busca (PR #306)
  - [x] Tela em passos, com os dois caminhos separados (LN1 a LN9, PR #307)
  - [x] Como escolher a placa de vídeo: FAQ, guia e manual (#308, PR #309)
- [ ] Entrega 3 Golpes sugeridos e Fila de Curadoria (#310)
  - [x] 3a Marcar os lutadores, acompanhar e sugerir os golpes (PR #311)
  - [x] 3a-2 Lutador encoberto e lados Aka e Shiro (#312, PR #313)
  - [x] 3a-3 Nomes atrasados e trechos pulados (#314, PR #315)
  - [x] 3a-4 Nome que alternava na mesma pessoa e "Refazer com as minhas marcas" (#318, PR #319)
  - [x] 3a-5 Aviso de lados trocados pela cor da fita (LR3 a LR8, #320, PR #321)
  - [ ] 3b Fila de Curadoria, também com as dúvidas dos vídeos de usuários (LS1 a LS14 e LT1 a LT11)
    - [x] 3b-1 Fila e respostas, com os vídeos da pasta (#322, PR #323)
    - [ ] 3b-1b Golpe marcado no vídeo da revisão (LU1 a LU7, #324; implementada, sem merge)
    - [ ] 3b-2 Termo de treino novo, declaração e escolha por vídeo
    - [ ] 3b-3 Dúvidas dos vídeos de usuários autorizados
    - [ ] 3b-4 "Faltou um golpe aqui" e resumo
- [ ] Entrega 4 Piloto: 3 a 5 vídeos e, depois, cerca de 30
- [ ] Entrega 5 Treino, comparação e histórico
- [ ] Entrega 6 Aprovação do modelo e volta à versão anterior
- [ ] Entrega 7 Acesso dos colegas e análise agendada
- [ ] Entrega 8 Medições e relatório de aceite
- [ ] Aceite da F09 pelo responsável

### F08 Streaming e multicâmera (#206): aceita, com a F08-08i pendente (#262)

- [x] F08-01 Plano, decisões II1 a II9 (#207, PR #208)
- [x] F08-02 Fusão: porte do `MultiCameraFusionEngine` (#209, PR #210)
- [x] F08-03 Sessão com vários vídeos (backend) (#211, PR #212; correção #213)
- [x] F08-04 Sincronia e associação na tela: 04a sincronia na grade (#215, PR #216); 04b análise por ângulo (#217)
- [x] F08-05 Análise fundida: 05a backend (#219, PR #220); 05b tela, histórico, painel e E2E (#221, PR #222)
- [x] F08-06 Fontes ao vivo no navegador: 06a transmissão no backend (#223, PR #224); 06b tela da luta ao vivo (#225, PR #226; correções #227 e #228, PR #229)
- [ ] F08-07 Smartphone como fonte: incorporada à F08-08, pelo app SenpAI Mobile (II7 revista, #231)
- [ ] F08-08 RTSP pelo gateway: 08a decisões G1 a G10 e ADR 0016 (#231); 08b gateway e backend (#233); 08c tela e E2E local (#237); 08d medição com celular real; 08e conexão direta, com ou sem senha (#244); 08f backend do celular na conta (#256); 08g lista "Seus celulares" (#258); 08h teste com o celular real. Falta a 08i, pelo Wi-Fi (#262). Ajustes M1 a M5 no app pela trilha Mobile
- [x] F08-09 Medições e [relatório de aceite](F08-relatorio-aceite.md)
- [x] Aceite condicional da F08 pelo responsável (2026-12-26)

### F07 Frontend e experiência (#133): 22 de 22 itens

- [x] F07-01 Plano, decisões Y1 a Y12 (PR #135)
- [x] F07-02 Design system, site institucional e CI do frontend (PR #137)
- F07-03 Base do sistema e acesso
  - [x] F07-03a Base, `/entrar` com MFA e Playwright (PR #139)
  - [x] F07-03b Cadastro, recuperação e links dos e-mails (PR #140)
- F07-04 Conta, dojo e ensino
  - [x] F07-04a Conta (PR #142)
  - [x] F07-04b Dojo e `/convite` (PR #143)
  - [x] F07-04c Ensino (PR #146)
- F07-05 Análise com pose no navegador
  - [x] F07-05a Motor no sistema (PR #148)
  - [x] F07-05b Nova luta e novo treino (PR #149)
- F07-06 Resultado da análise
  - [x] F07-06a Backend: keypoints por URL e correção (PR #151)
  - [x] F07-06b Tela de resultado e player (PR #152)
  - [x] F07-06c Revisões, correção na tela e grade (PR #153)
- F07-07 Histórico, painel, exportação e administração (#154)
  - [x] F07-07a Backend: filtros do histórico e notas do treino (PR #155)
  - [x] F07-07b Histórico com filtros e exportação (PR #156)
  - [x] F07-07c Painel de desempenho (PR #157)
  - [x] F07-07d Administração: `/admin/dojos`, criar dojo, suspender e reativar conta (PR #161)
- F07-08 Fechamento da fase
  - [x] E2E completos e no CI (PR #167)
  - [x] `senpai_site` e `senpai_web` no Compose (PR #163)
  - [x] MFA opcional só em ambiente local, para os testes gerais (MFA-1, PR #166)
  - [x] Manual de uso inicial (F07-08c, PR #169)
  - [x] Guia administrativo (F07-08c, PR #169)
  - [x] Relatório de aceite (F07-08c, PR #169)
  - [x] Aceite da F07 pelo responsável (2026-12-23)

### Outras fases

- [ ] F01 Baseline com YOLO26 em vídeo de Kendo autorizado (#24, aguarda os vídeos)
- [ ] F10 SaaS, quotas, privacidade e auditoria
- [ ] F11 Homologação, carga, regressão e restauração
- [ ] F12 AWS/Terraform, portabilidade e runbooks

**Aceite de fase:**

- **F03:** aceite condicional registrado em 2026-12-10, no [relatório](F03-relatorio-aceite.md) e no [ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md).
- **F02:** aceite registrado em 2026-12-11, no [relatório](F02-relatorio-aceite.md).
- **F04:** aceite registrado em 2026-12-14, no [relatório](F04-relatorio-aceite.md).
- **F05:** aceite registrado em 2026-12-14, no [relatório](F05-relatorio-aceite.md).
- **Demais fases:** nenhuma tem aceite.
- **Checklist do ROADMAP:** marcado pelo responsável em 2026-12-14 (M3): F00, F02, F03 (condicional) e F04; a F01 fica sem marca até a #24. Notas no fim do [ROADMAP](ROADMAP.md).

## F03: o que já foi entregue

| Entrega | Conteúdo | Situação |
| --- | --- | --- |
| Commits iniciais em `main` | Regras de Kendo (`kendo-rules`), contratos `pose.v1` e `strike-evaluation.v1/v2`, inferência YOLO26 estrita, biomecânica com medição explícita, ADR 0001, executor seguro do legado e lockfile | incorporados |
| PR #26 | Versão `1.0.0-alpha.1`: manual, versionamento, kit de governança, ADRs 0002 e 0003 | incorporado |
| PR #27 | Rastreamento Aka/Shiro e shinai | incorporado |
| PR #28 | Detecção de golpes e Action Spotting | incorporado |
| PR #29 | Detecção do Sonkyō (limites da luta) | incorporado |
| PR #30 | Rastreamento do modo treino e ReID | incorporado |
| PR #31 | Avaliação multimodal e câmera | incorporado |
| PR #32 | `video-engine`: leitura de vídeo, cancelamento e envelope de features | incorporado |
| PR #33 | Análise de luta de ponta a ponta (`pipeline`) e contrato `match-analysis.v1` | incorporado (merge `9e780ad`) |
| PR #35 | Análise do modo treino (`training`) e contrato `training-analysis.v1` (schemas 0.4.0) | incorporado (merge `9c1d47c`) |
| PR #37 | Diagnóstico pedagógico do treino e catálogo de exercícios; campo `diagnosis` no `training-analysis.v1` (schemas 0.5.0) | incorporado (merge `a4a11e4`) |
| PR #39 | Lint (ruff) e tipos (mypy), sem mudança de comportamento | incorporado (merge `b0a933a`) |
| PR #40 | Relatório de aceite da F03 e ADR 0004 | incorporado (merge `86fd6a1`) |

Cada entrega tem teste diferencial contra o legado (tolerância 0, ou 1e-6 nos valores float do ReID) e o modo explícito aprovado no ADR 0001 e seus adendos.

## F03: pendências transferidas no aceite condicional

- **Equivalência em vídeo de Kendo real:** depende dos vídeos autorizados (#24, F01). Se mostrar divergência acima das tolerâncias, a F03 volta a ficar pendente nesse ponto.
- **Equivalência legado × WebGPU × CPU:** feita na F04 para a pose, pela cadeia PyTorch × ONNX × navegador, porque o legado roda outro modelo (D1; ADR 0008, E5). Em vídeo de Kendo real, segue no #24.
- **Revisão automatizada em CI:** F02 (#59): incorporada no PR #65 e exigida no merge do `main` desde 2026-12-11.
- **Gravação das features:** o envelope está pronto; armazenamento e retenção ficam para a F05.
- **Itens do treino fora da F03:** ver [Pendências futuras](#pendências-futuras).

## Testes (última execução: 2026-12-10, todos os alvos, depois do lint e dos tipos)

| Alvo | Resultado |
| --- | --- |
| `packages/kendo-rules` | 138 aprovados, 100% de linhas e ramos |
| `packages/schemas` | 89 aprovados, 100% |
| `services/ai-engine` | 1.361 aprovados, 100% (inclui testes com GPU); mutação do `training`: 36 de 36 detectadas; do diagnóstico: 30 de 30 |
| `services/video-engine` | 53 aprovados, 100% |
| Legado (`tools/legacy/run_legacy_tests.py`) | 581/581 aprovados |
| Lint e tipos (ruff e mypy, nos quatro componentes) | sem achados |

As cenas dos testes do motor são sintéticas. Nenhum resultado em vídeo de Kendo real foi medido ainda.

## Decisões que esperam o responsável

| Item | Decisão | Onde |
| --- | --- | --- |
| P6 | Manter ou não o sub-limiar de 0,76 do Hasuji na versão 1 dos perfis | [F03-desacoplamento.md](F03-desacoplamento.md), #17 |
| M3 | Limite fixo de Ku-totsu de 0,52 (distância entre quadris), fora do monitoramento da #13 | [F03-desacoplamento.md](F03-desacoplamento.md) |
| Maai | Normalizar pelo tamanho do corpo em vez da fração da imagem (mudança de regra; depende de vídeo real) | [F03-desacoplamento.md](F03-desacoplamento.md) |
| S8, T8, C3 | Verificação em vídeo real | #24 |
| V10 | Placar sanbon-shobu | F07 |
| Achados preservados sem decisão | 19 achados só documentados (R3, R5, S4, S5, S6, S9, S10, K5, K10, T7, T9, M6, D3, D6, D7 e L1 a L4); agrupados por área nas issues #52 (rastreamento e ReID), #53 (golpes), #54 (Sonkyō e tempos), #55 (multimodal e câmera) e #56 (diagnóstico) | [F03-relatorio-aceite.md](F03-relatorio-aceite.md), seção 9 |
| #5 | Caminho de licença do YOLO; tornar o repositório privado; LICENSE e CLA | [manual/06-governanca.md](manual/06-governanca.md) |
| #24 | Fornecer clipes autorizados de luta e treino | idem |

Outras issues abertas: #7 (vídeos do YouTube sem licença), #18 (drift com baseline sintética), #21 (CORS/XSRF no Streamlit), #42 a #51 (pendências futuras) e #52 a #56 (achados preservados). A #12 e a #25 foram fechadas no aceite da F03. A #63 registra o ADR 0006 (inferência só no navegador, decidida em 2026-12-11).

## Pendências futuras

Itens fora do escopo da F03, registrados para desenvolvimento futuro. Cada um precisa de proposta e aprovação próprias.

| Pendência | Origem no legado | Quando | Observação |
| --- | --- | --- | --- |
| Texto em Markdown do diagnóstico do treino (#42) | `training_feedback.diagnosis_markdown` | F07 | apresentação |
| Narrativa do Sensei por IA (#43) | `training_narrative` | F07 | |
| Evolução entre sessões de treino (#44) | `training_progress` | F05 | depende do histórico armazenado |
| Perfil cinestésico por praticante (#45) | `kenshi_style_model.KinestheticProfileManager` | F09 | grava dados de cada pessoa: exige autorização específica |
| Princípios aprendidos e fontes da web por modalidade (#46) | `TrainingAnalyzer._get_modality_knowledge` | F09 | fontes sem licença (ADR 0003) |
| Edição e gravação do catálogo de exercícios pelo sensei, com versão e aprovador (#47) | `save_exercise_catalog` | F05/F07 | D5 |
| Revisão do catálogo de exercícios por um sensei (#48) | `config/exercise_catalog.json` | antes do uso com alunos | hoje `reviewed: false` |
| Filtro de exercícios por nível e equipamento do praticante (#49) | `build_diagnosis` | F04/F06 | D2: depende do cadastro do praticante |
| Classificador treinado de modalidade (#50) | `modality_classifier` | F09 | dados licenciados (ADR 0003) |
| Vídeo anotado, cache, PDF, modo ao vivo e edição de nomes do treino (#51) | `pipeline`, telas do Streamlit | F05/F07 | |

## Passagem de contexto

- **Branch de trabalho:** `feat/f07-06a-backend` (#150); `main` está em `9e556ca` (merge do PR #149).
- **Último commit de código do backend:** `41ef3c4` (F06-08b).
- **Aprovações:** regras do modo treino aprovadas em 2026-12-09 (G1 a G9 e K1); regras do diagnóstico aprovadas em 2026-12-10 (D1 a D7 e as cinco recomendações; adendos ao ADR 0001).
- **Aceite condicional da F03 em 2026-12-10:** registrado pelo responsável. Ações no GitHub feitas no mesmo dia: #25 e #12 fechadas, issues #42 a #56 criadas e espelhadas em [backlog/BACKLOG.md](backlog/BACKLOG.md).
- **Issues ativas:** #133 (F07), #154 (F07-07), #144 (teste da homepage no E2E, em observação) e #74 (benchmark no equipamento do cliente). #104 (F06-01), #106 (F06-02), #108 (F06-03), #110 (F06-04), #112 (F06-05), #114 (F06-06), #116 (F06-07a), #117 (F06-07b), #118 (F06-07c), #124 (F06-08a), #126 (F06-08b) e #128 (F06-08c) fechadas pelos PRs #105, #107, #109, #111, #113, #115, #119, #120, #122, #125, #127 e #129. #131 (achado C1) fechada pelo PR #132. #134 (F07-01) fechada pelo PR #135. #136 (F07-02) fechada pelo PR #137. #138 (F07-03) fechada pelo PR #140. #141 (F07-04) fechada pelo PR #146. #147 (F07-05) fechada pelo PR #149. #150 (F07-06) fechada pelo PR #153. #103 (F06) fechada com o registro do aceite. #85 (F05) fechada com o registro do aceite; #92, #94, #96, #98 e #100 fechadas pelos PRs #93, #95, #97, #99 e #101. #68 e #78 fechadas em 2026-12-14, com o aceite da F04; #81 fechada pelo PR #82; #83 fechada pelo PR #84; #86 fechada pelo PR #87; #88 fechada pelo PR #89; #90 fechada pelo PR #91.
- **F02 aceita em 2026-12-11:** #59 fechada. Ambiente instalado pelo responsável e validado em 2026-12-10 (etapa F02-01, ADR 0005).
- **F02-02 (imagem do motor):** incorporada (PR #60, merge `3f3ce6a`).
- **F02-03 (Compose):** incorporada (PR #61, merge `b61efd1`).
- **F02-04 (Kubernetes):** incorporada (PR #62, merge `031a321`). GPU no Kubernetes fora do escopo (E12, ADR 0006, merge `5e5c689`).
- **F02-05 (CI):** incorporada (PR #65, merge `f84330b`). Desde 2026-12-11 o `main` exige o check do CI; desde 2026-12-14 exige também os jobs do motor do navegador e de `tools/model` (#81).
- **F02-06:** incorporada (PR #66, merge `05daff2`): ADR 0007, `.env.example` e [relatório de aceite da F02](F02-relatorio-aceite.md).
- **F04-01:** incorporada (PR #69, merge `ae4ce86`). Decisões D1 a D3 aprovadas em 2026-12-11 ([F04-poc-navegador.md](F04-poc-navegador.md)).
- **F04-02:** incorporada (PR #70, merge `7020ee5`). ONNX validado contra o PyTorch em CPU, no mesmo modo do `ai-engine` (até 0,0003 px).
- **F04-03:** incorporada (PR #72, merge `c7af77d`); #71 fechada. Motor do navegador com redimensionamento igual ao do OpenCV (D4, aprovada em 2026-12-11); em CPU, igual ao ONNX em Python (até 0,0003 px).
- **F04-04:** incorporada (PR #75, merge `9ef81ab`); #73 fechada. Achados Q1 a Q7 em [F04-poc-navegador.md](F04-poc-navegador.md).
- **F04-05:** incorporada (PR #77, merge `5f3100d`); #76 fechada. Decisões D5 a D8 aprovadas em 2026-12-11. Parte A (página de benchmark e `compare_browser.py`). Parte B (rodadas do responsável em Chrome 159, Edge 159 e Firefox 162, em 2026-12-14) e Parte C (análise, achados B1 a B8 e matriz de compatibilidade em [F04-poc-navegador.md](F04-poc-navegador.md)). Os JSONs das rodadas ficam fora do Git.
- **Correção na F04-05:** o teste `test_versioned_reference_is_up_to_date` de `tools/model` falhava desde a F04-03: o `reference.json` versionado tinha o mesmo conteúdo do gerador, mas outra formatação. O arquivo foi gerado de novo, sem mudar nenhum caso (aprovado em 2026-12-11). Desde a F04-06, o CI roda `tools/model` (P5).
- **F04-06:** incorporada (PR #79, merge `55f30ae`); #78 fechada. Decisões E1 a E6 aprovadas em 2026-12-14 ([ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md)); jobs `browser-engine` e `ferramentas-modelo` no CI; [relatório de aceite da F04](F04-relatorio-aceite.md).
- **F04 aceita em 2026-12-14:** #68 fechada; pendências transferidas na seção 12 do [relatório](F04-relatorio-aceite.md).
- **Remoção do código CUDA:** incorporada (PR #84, merge `1af8605`); #83 fechada. Decisões R1 a R4 aprovadas em 2026-12-14. O carregador saiu do `ai-engine` e virou a referência PyTorch em CPU de `tools/model/torch_pose.py`; os testes com o modelo real foram junto. A imagem usa o lockfile do CI, sem torch; o Compose não reserva GPU nem monta os pesos; o Kubernetes não tem mais o volume do modelo. Pendência do ADR 0006 concluída.
- **F05-01:** incorporada (PR #87, merge `a88ec9f`); #86 fechada. Decisões G1 a G7 aprovadas em 2026-12-14 ([F05-banco-migracao.md](F05-banco-migracao.md)). Dicionário gerado por `tools/legacy/inventory_json.py`, sem valores; achados L1 a L7. Decisão pendente para a F05-03: o fuso das datas do legado sem fuso (L4).
- **F05-02:** incorporada (PR #89, merge `eb4b430`); #88 fechada. Decisões H1 a H4 aprovadas em 2026-12-14 ([F05-banco-migracao.md](F05-banco-migracao.md)). PostgreSQL 17 fixado por digest no perfil `core`; `apps/backend` com conexão, `verificar` e Alembic sem revisões; job Python do CI com banco próprio. O `.env` local e o volume `senpai-pgdata` existem nesta máquina, fora do Git.
- **F05-03:** incorporada (PR #91, merge `39d7a28`); #90 fechada. decisões I1 a I6 e L4 (America/Sao_Paulo) aprovadas em 2026-12-14. Revisão `d47c711ce662`: 14 tabelas em `app`, 8 em `legado`, a view `configuracao_vigente`, triggers de imutabilidade e o dojo técnico. Aplicada no banco local, ainda sem dados.
- **Nome do banco:** incorporado (PR #93, merge `adfb003`); #92 fechada. `senpai_db`, a pedido do responsável em 2026-12-14 (maiúsculas descartadas: o PostgreSQL as converte sem aspas). O usuário continua `senpai`. No banco local, o `senpai_db` foi criado com o esquema e o `senpai` (sem dados) foi apagado.
- **F05-04:** incorporada (PR #95, merge `fbeb671`); #94 fechada. Decisões J1 a J7 aprovadas em 2026-12-14. Importador `python -m senpai_backend importar-legado`. No `senpai_db`: dry-run e duas execuções reais em 2026-12-14, com 6.255 registros de 39 arquivos, 0 rejeições, a segunda execução com 0 importados e 6.255 repetidos, e todos os arquivos reconciliados e remontados. Relatórios fora do Git, em `D:\Projetos\Senpai-MS\test-runs\f05-04\`.
- **F05-05:** incorporada (PR #97, merge `592eac6`); #96 fechada. decisões K1 a K6 aprovadas em 2026-12-14; achado L8 (o `id_legado` de `revisao_golpe` e `rotulo` tem nomes de vídeo) decidido no mesmo dia: hash no CSV. Revisão `a467db8067c2` aplicada no `senpai_db`. Demonstração num banco restaurado do backup: rollback do lote "real 1" (6.255 registros), conferência, reimportação e conferência de novo; exportação do `senpai_db` igual à origem nos 39 documentos. O banco restaurado foi apagado; o backup fica em `D:\Projetos\Senpai-MS\backups\db\`, fora do Git.
- **Nome do contêiner:** incorporado (PR #99, merge `b297d35`); #98 fechada. O contêiner do banco se chama `senpai_db`; convenção `senpai_<função>` para os serviços contínuos.
- **F05-06 (#100):** decisões M1 a M3 aprovadas em 2026-12-14. [Relatório de aceite da F05](F05-relatorio-aceite.md) e [ADR 0009](adr/0009-banco-e-migracao-do-legado.md). A interface de armazenamento de objetos (G5) foi transferida para a F06 (M1).
- **F05-06:** incorporada (PR #101, merge `ade83db`); #100 fechada.
- **F05 aceita em 2026-12-14:** pendências transferidas na seção 12 do [relatório](F05-relatorio-aceite.md); #85 fechada.
- **F06-01:** incorporada (PR #105, merge `f52cbd2`); #104 fechada. Decisões N1 a N10 aprovadas em 2026-12-14 ([F06-backend-apis.md](F06-backend-apis.md)): identidade própria com MFA obrigatório, RLS por dojo, fila no PostgreSQL, armazenamento local com URLs temporárias, FastAPI com RFC 9457, regras no servidor, menores sem afirmação de conformidade, `id_legado` mantido e serviço `senpai_api`.
- **F06-02:** incorporada (PR #107, merge `47ba79b`); #106 fechada. Decisões O1 a O4 aprovadas em 2026-12-14 ([F06-backend-apis.md](F06-backend-apis.md)): FastAPI 0.163.2 (compatível com o Starlette do legado), `/api/v1/health` e `/api/v1/ready`, imagem própria e banco só no `/ready` até a F06-04. Em 2026-12-15, o responsável decidiu passar a CA do Norton ao build como segredo opcional do BuildKit (API e motor), porque o antivírus intercepta o HTTPS da VM do Docker Desktop. O `senpai_api` subiu saudável no Docker local, com `/ready` pronto contra o `senpai_db`. A porta 8000 desta máquina está ocupada por outro programa; a validação usou `SENPAI_API_PORT=8080`.
- **F06-03:** incorporada (PR #109, merge `6d915ea`); #108 fechada. Decisões P1 a P8 aprovadas em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `087507b56aad` aplicada no `senpai_db`, sem mexer no legado. O `.env` local ganhou `SENPAI_CHAVE_SEGREDOS` (gerada, nunca mostrada) e `SENPAI_EMAIL_DIR` (`D:\Projetos\Senpai-MS\emails`). Demonstração de ponta a ponta no `senpai_api` (porta 8080) com uma conta de teste `demo-f0603-*@example.invalid`, que ficou no banco; nenhum segredo apareceu no log.
- **F06-04:** incorporada (PR #111, merge `c4691d4`); #110 fechada. Decisões Q1 a Q8 aprovadas em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `57a81cceaa61` aplicada no `senpai_db`, sem mexer no legado (6.255 registros). O `.env` local ganhou `SENPAI_APP_DB_PASSWORD` (gerada, nunca mostrada), e o login do `senpai_app` foi ligado com `banco senha-app`. O `senpai_api` (porta 8080) agora conecta como `senpai_app`, com `/ready` pronto. Demonstração com contas `demo-f0604-*@example.invalid` (uma delas administradora) e dois dojos de demonstração, que ficaram no banco; nenhum segredo nem e-mail apareceu no log.
- **F06-05:** incorporada (PR #113, merge `05313c7`); #112 fechada. decisões R1 a R9 aprovadas em 2026-12-15, com vídeos e keypoints cifrados na aplicação ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `6a273a868f7c` aplicada no `senpai_db`, sem mexer no legado (6.255 registros). O `.env` local ganhou `SENPAI_OBJETOS_DIR` e `SENPAI_POSE_PESOS_SHA256` (o SHA-256 do ONNX aprovado), e a pasta `D:\Projetos\Senpai-MS\objetos` guarda os objetos cifrados. O `senpai_api` (porta 8080) foi reconstruído, com `/ready` pronto. Demonstração só com arquivos sintéticos, sem vídeo real nem pessoa: envio, conclusão, leitura com Range, keypoints com gzip, recusas por papel, por dojo, por URL e por conteúdo, e descarte. As contas `demo-f0605-*@example.invalid` (uma delas administradora), dois dojos de demonstração e os registros desses envios ficaram no banco. O vídeo descartado não deixou arquivo; ficaram na pasta só os keypoints sintéticos cifrados, e o segundo vídeo declarado continua pendente, até a limpeza (`objetos limpar`) expirá-lo. Nenhum segredo nem e-mail apareceu no log.
- **F06-06:** incorporada (PR #115, merge `93eccd2`); #114 fechada. Decisões S1 a S10 e pontos 1 a 3 aprovados em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)); a dependência `websockets` foi aprovada à parte no mesmo dia, depois que a demonstração mostrou o WebSocket recusado (404) no contêiner. Revisão `1dbbb6926ea1` aplicada no `senpai_db`, sem mexer no legado (6.255 registros); os 3 perfis do legado registrados como versão 1, aprovados pelo "responsável pelo produto". `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar. O Docker Desktop estava fechado depois de a máquina reiniciar: foi aberto, e só o `senpai_db` foi reiniciado. Demonstração só com poses sintéticas (cenas do `ai-engine`, sem vídeo nem pessoa): idempotência (428, 202, 200, 409), progresso pelo WebSocket até `concluida`, análise com o aviso `sem_imagem`, eventos e avaliações, reprocessamento com o perfil `rigido`, golpe indeterminado sem avaliação, treino, `fila-cheia` (429), cancelamento e recusas por papel, por dojo e no WebSocket (handshake recusado com 403). Ficaram no banco 17 contas `demo-f0606-*@example.invalid` de três execuções (duas delas administradoras), 4 dojos de demonstração, 4 keypoints sintéticos cifrados e 7 análises. Nenhum segredo nem e-mail apareceu nos logs. O limite de 10 cadastros por IP em 15 minutos (P4) barrou a segunda tentativa; a demonstração esperou a janela.
- **F06-07:** decisões T0 a T11 aprovadas em 2026-12-15 ([F06-backend-apis.md](F06-backend-apis.md)), em três partes, cada uma com issue, PR e merge próprios: F06-07a (#116), F06-07b (#117) e F06-07c (#118).
- **F06-07a:** incorporada (PR #119, merge `2271c7e`); #116 fechada. Decisões T1 a T4. Revisão `3c5e8f0a7b21` aplicada no `senpai_db` (a tabela `revisao` estava vazia), sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Demonstração só com dados sintéticos (cena 1 do `ai-engine` e um vídeo que é só cabeçalho MP4 e zeros, sem pessoa): leitura negada sem compartilhamento (403), recusas ao conceder (outro kendoca e gestor de outro dojo, 422; professor concedendo, 403), leitura de sessão, análise, eventos, sessões e histórico com o compartilhamento, URL do vídeo negada sem o escopo e liberada com ele (bytes iguais ao enviado), professor sem pedir análise nem descartar (403), revisões `confirma` e `discorda` com as avaliações originais intactas, gestor sem revisar (403), auditoria do dojo para gestor e administrador (40 itens, só metadados) e negada ao professor (403) e ao gestor de outro dojo (404), revogação com efeito na requisição seguinte e segunda revogação recusada (409). Ficaram no banco 7 contas `demo-f0607-*@example.invalid` (uma administradora), 2 dojos de demonstração, 2 compartilhamentos (um revogado na troca de escopo, outro na revogação), 2 revisões, 1 vídeo sintético e 1 análise; na pasta de objetos, o vídeo e os keypoints sintéticos, cifrados. Nenhum segredo, e-mail ou texto de nota apareceu nos logs.
- **F06-07b:** incorporada (PR #120, merge `35737ad`); #117 fechada. Decisão T5. Revisão `8b2d4f6e1a93` aplicada no `senpai_db` em 2026-12-16, sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Demonstração só com dados sintéticos (keypoints da cena 1 do `ai-engine`, textos de demonstração): atividades criadas por professor e gestor e negadas ao kendoca (403) e a outro dojo (404), cancelamento pelo gestor e o repetido recusado (409); metas negadas sem compartilhamento e ao gestor (403), lidas pelo aluno e negadas a outro aluno (403), concluídas só pelo professor que criou e recusadas depois de encerradas (409); pareceres ligados à análise e à sessão, com as recusas de ligação dupla (422) e de tipo fora da lista (422); depois da revogação, o professor não escreve nem altera (403) e o aluno continua vendo tudo; o administrador da plataforma não vê (404). Ficaram no banco 7 contas `demo-f0607b-*@example.invalid` (uma administradora), 2 dojos de demonstração, 2 atividades, 2 metas, 2 pareceres e 1 análise sintética. Nenhum segredo, e-mail ou texto de demonstração apareceu nos logs.
- **F06-07c:** respostas do responsável em 2026-12-16 ([F06-backend-apis.md](F06-backend-apis.md)): o responsável vê o perfil, os vínculos, os consentimentos e a exportação do menor; só ele concede os consentimentos do menor; dois PRs na #118, F06-07c1 (T6, T7 e T9) e F06-07c2 (T8 e T10), cada um com migração e merge próprios.
- **F06-07c1:** incorporada (PR #121, merge `7420d47`); a #118 continua aberta para a F06-07c2. decisões T6, T7 e T9. Revisão `5e7a9c1d3f40` aplicada no `senpai_db` em 2026-12-16 (sem consentimentos antes), sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Demonstração só com contas e arquivos sintéticos (um vídeo que é só cabeçalho MP4 e zeros): termos públicos (6, todos rascunho); vídeo recusado sem consentimento (403) e com declaração antiga (409); consentimento com versão antiga recusado (409), concedido (201) e repetido sem mudança (200); gestor (403) e pessoa sem vínculo (404) recusados; vídeo aceito, com o consentimento e a declaração guardados; revogação, segunda revogação recusada (409) e vídeo recusado depois dela (403). Menor: cadastro sem o e-mail do responsável recusado (403), login esperando o responsável (403), confirmação por outra conta recusada (403) e pelo responsável aceita, link reusado recusado (400); o menor não consente (403) nem envia vídeo sem o consentimento (403); o responsável vê o menor, concede, e o vídeo do menor é aceito; a revogação encerra a sessão do menor (401) e suspende a conta (403 no login); conceder de novo reativa; outra conta não vê o menor (404). A correção da data de nascimento pela linha de comando encerrou a tutela: o responsável perdeu o acesso (404) e o ex-menor consentiu por conta própria. Ficaram no banco 6 contas `demo-f0607c1-*@example.invalid` (uma administradora), 1 dojo de demonstração, 5 consentimentos (2 revogados), 1 pedido de responsável encerrado e 2 vídeos sintéticos cifrados. O consentimento de serviço que o responsável concedeu continua vigente depois da maioridade, até o titular revogar ou conceder outro. Nenhum segredo, e-mail ou traceback apareceu nos logs.
- **F06-07c2:** incorporada (PR #122, merge `77c913c`); #118 fechada. O PR #123 (merge `d8b2c27`) só ajustou o estilo das tabelas para o markdownlint. decisões T8 e T10, com as recomendações P1 a P5 aprovadas em 2026-12-16 ([F06-backend-apis.md](F06-backend-apis.md)). Revisão `7c2e4a9b1d60` aplicada no `senpai_db` em 2026-12-16 (sem exportações antes; 10 tarefas, todas de análise), sem mexer no legado (6.255 registros). `senpai_api` (porta 8080) e `senpai_worker` reconstruídos e no ar, com `/ready` pronto. Testes do backend: 413 aprovados, cobertura 100%; legado 581/581 pelo executor seguro, dados idênticos à foto. Demonstração só com contas e arquivos sintéticos: keypoints recusados sem consentimento de serviço (403, P4); exportação com mídia pedida (202), segunda recusada enquanto a primeira estava aberta (409) e link recusado antes de ficar pronta (409); o ZIP baixado pelo link de 5 minutos veio como anexo `application/zip`, com 15 arquivos JSON, o vídeo igual ao enviado, manifesto com SHA-256 conferido e sem caminho interno do armazenamento; outra conta não abre o link (404). Exclusão: único gestor recusado (409, P2); senha errada recusada (403); pedido com senha e MFA aceito (202), com a sessão encerrada (401) e o login recusado durante o prazo (403); cancelamento pelo link do e-mail (200) e link reusado recusado (400); novo pedido e, com o prazo de 7 dias antecipado pela linha de comando só para essa tarefa, a conta foi excluída: login (401), link de cancelamento (400) e o professor sem os compartilhamentos dela (0). Responsável: exporta o menor (o ZIP traz o perfil do menor, sem o e-mail do responsável), pede a exclusão do menor (a sessão do menor cai, a do responsável continua), pedido repetido recusado (409), cancela e o menor entra de novo; outra conta recusada (404) nas duas ações. Ficaram no banco 6 contas `demo-f0607c2-*@example.invalid` ativas (uma administradora), 1 conta excluída e 1 exportação do menor, que a limpeza apaga quando expirar. Nenhum segredo, e-mail ou traceback apareceu nos logs.
- **F06-08:** decisões U1 a U10 aprovadas em 2026-12-16 ([F06-backend-apis.md](F06-backend-apis.md)), em três partes, cada uma com issue, PR e merge próprios: F06-08a (segurança), F06-08b (administração e autorização em massa) e F06-08c (carga e relatório de aceite).
- **F06-08a (#124, incorporada pelo PR #125):** revisão em [F06-seguranca.md](F06-seguranca.md). O `pip-audit` achou vulnerabilidades no `starlette` 0.52.1 e no `setuptools` 78.1.0, corrigidas com 1.10.0 e 84.1.0 (D1 e D2); o `pillow`, o `filelock` e o `protobuf`, só no ambiente de referência, ficaram como risco aceito (D3). O `bandit` não achou nada de severidade alta, e os médios são falsos positivos. O `npm audit` não achou nada. Entraram o job de segurança do CI (D4), a lista de senhas vazadas (U3), o limite de convites (U4) e o Swagger só em desenvolvimento (U5). O teste do "Try it out" com o cookie `Secure` (U6) ficou pendente (S5). Evidências dos testes no PR.
- **F06-08b (#126, incorporada pelo PR #127):** recomendações V1 a V9 aprovadas em 2026-12-16. Entraram a lista de dojos e a suspensão de contas pelo administrador, pela API e pela linha de comando (revisão `9d4b2f7a6c18`), e o menor cujo responsável exclui a conta passa a ficar suspenso (U8). O teste de autorização em massa chama as 78 operações do OpenAPI com nove personas e não achou acesso indevido; a matriz conferida está em [F06-matriz-autorizacao.md](F06-matriz-autorizacao.md), com as divergências conhecidas da proposta. Evidências dos testes no PR.
- **F06-08c (#128, incorporada pelo PR #129):** recomendações W1 a W8 aprovadas em 2026-12-16. Entraram a ferramenta de carga `tools/carga`, a linha de base medida no Compose local, sem metas (U9), o [relatório de aceite da F06](F06-relatorio-aceite.md) e o [ADR 0010](adr/0010-backend-e-apis.md). Achado C1: com 50 conexões, o pool de conexões esgota e a API responde 500 depois de 30 s; a correção pede proposta própria. Evidências no relatório e no PR.
- **Aceite da F06 em 2026-12-16:** registrado pelo responsável, com as pendências transferidas (seção 12 do [relatório](F06-relatorio-aceite.md)).
- **Correção do achado C1 (#131, incorporada pelo PR #132):** recomendações X1 a X6 aprovadas em 2026-12-16. A sessão completa deixou de travar a linha da sessão, e um limite de admissão impede que o pool de conexões e o threadpool se bloqueiem. Na nova execução da carga, nenhuma falha com 1, 10, 50 e 100 conexões; com 50, cerca de 78 req/s e p95 de cerca de 780 ms (antes: 118 respostas 500). Detalhes em [F06-backend-apis.md](F06-backend-apis.md).
- **F07:** recomendações Y1 a Y12 aprovadas em 2026-12-16 ([F07-frontend.md](F07-frontend.md)). Respostas do responsável: o ambiente de treinamento é o `test`; EN e JA ficam só com os dicionários preparados, e a tradução vem depois dos testes finais; o placar (V10) continua sem decisão.
- **F07-01 (#134, incorporada pelo PR #135):** plano em [F07-frontend.md](F07-frontend.md).
- **F07-02 (#136, incorporada pelo PR #137):** recomendações Z1 a Z8 aprovadas em 2026-12-16. Entraram os npm workspaces na raiz, o `packages/ui` (tema, paleta, fontes, componentes e i18n), o `apps/site` (homepage e `/ambientes/`) e o job de CI do frontend.
- **F07-03a (#138, incorporada pelo PR #139):** recomendações AA1 a AA12 aprovadas em 2026-12-17, com o pacote `qrcode`. Entraram o `apps/frontend` (configuração por ambiente, faixa, estrutura, Início e `/entrar` com MFA), o cliente tipado com o gerador em `tools/openapi-ts/` e o E2E local, que conferiu o S5. Evidências na seção da F07-03 do plano e no PR.
- **F07-03b (#138, incorporada pelo PR #140):** cadastro, recuperação e as telas dos links `/confirmar-email`, `/recuperar-senha` e `/cancelar-exclusao`, dentro das recomendações AA1 e AA9.
- **F07-04 (#141):** recomendações BB1 a BB12 aprovadas em 2026-12-18, em três partes.
- **F07-04a (#141, incorporada pelo PR #142):** telas da conta, do responsável e `/responsavel/confirmar`.
- **F07-04b (#141, incorporada pelo PR #143):** telas do dojo e `/convite`.
- **F07-04c (#141, incorporada pelo PR #146):** telas de ensino (atividades, metas e pareceres). A F07-04 ficou completa, e a #141 foi fechada.
- **F07-05 (#147):** recomendações DD1 a DD12 aprovadas em 2026-12-19, com as respostas recomendadas: análise só no ambiente local de desenvolvimento até a #5; treino sem modalidade, com a lista de modalidades em proposta própria do backend.
- **F07-05a (#147, incorporada pelo PR #148):** motor no sistema, com o modelo servido só em desenvolvimento, isolamento entre origens e a tela `/motor`.
- **F07-05b (#147, incorporada pelo PR #149):** nova luta e novo treino, do vídeo local ao resumo da análise. Com ela, a F07-05 está completa.
- **F07-06 (#150):** recomendações EE1 a EE12 aprovadas em 2026-12-19, com as respostas recomendadas: nenhum placar (V10); keypoints para o professor só com o escopo `videos`.
- **F07-06a (#150):** keypoints por URL e correção de Aka e Shiro, sem migração; incorporada pelo PR #151 (merge `d3ac1a1`), CI da main verde.
- **F07-06b (#150):** tela de resultado com o player, lista das análises e `media-src blob:` na CSP; incorporada pelo PR #152 (merge `4b29197`), CI da main verde.
- **F07-06c (#150):** revisões dos golpes, correção de Aka e Shiro na tela e grade com outro ângulo; incorporada pelo PR #153 (merge `b2c5ced`), CI da main verde. Com ela, a F07-06 está completa.
- **F07-07 (#154):** recomendações FF1 a FF12 aprovadas em 2026-12-20: quatro partes; exportação do resultado no navegador (altera a Y9); gráficos em SVG próprio, sem a `recharts`.
- **F07-07a (#154):** filtros `esquema`, `desde`, `ate` e o cursor `antes_id` no histórico, que corrige o salto de análises do mesmo instante, e as notas do treino no item; sem migração; incorporada pelo PR #155 (merge `4296609`), CI da main verde.
- **F07-07b (#154):** histórico com filtros de tipo e período, escolha do aluno para professor e gestor e exportação do resultado em JSON e Markdown no navegador; incorporada pelo PR #156 (merge `a8f4c73`).
- **F07-07c (#154, em revisão):** painel `/dojo/:dojoId/desempenho` com indicadores, golpes por luta e notas dos treinos em SVG próprio, na branch `f07-07c-painel`.
- **Teste da homepage no E2E (#144, reforço incorporado pelo PR #145, em observação):** falha intermitente, sem reprodução sob controle. O reforço CC1 foi aplicado (opção recomendada e aprovada em 2026-12-18), e a issue fica aberta até haver execuções completas sem a falha. Diagnóstico no plano.
- **Aceite da F07 em 2026-12-23:** registrado pelo responsável, com as pendências da seção 10 do [relatório](F07-relatorio-aceite.md) transferidas; #133 e #162 fechadas.
- **Graduação em lista fechada (#173, ADR 0014):**
  - aprovada em 2026-12-22 e incorporada pelo PR #174 (merge `baeffb9`);
  - o gestor atribui a graduação de todos os membros do dojo, inclusive a própria, e o administrador a de qualquer membro;
  - os valores são sem graduação, do 6º ao 1º Kyu e do 1º ao 10º Dan; "não informada" fica separada;
  - migração `a24af0487aef`.
- **Identidade visual v2.0 (#175, ADR 0015):**
  - recomendações aprovadas em 2026-12-22, sem a linha pontilhada de baixa confiança por enquanto;
  - três partes: a) paleta, estados e fontes; b) marca, que espera os SVGs originais; c) overlay e site;
  - parte a incorporada pelo PR #176 (merge `7f995d4`);
  - parte b (símbolo da marca e favicon, a partir dos ícones em SVG sem o selo hanko) incorporada pelo PR #181 (merge `2fcb450`); a #175 foi fechada, e as pendências de revisão estão na #182;
  - parte c (overlay do esqueleto e abertura do site, com título e assinatura em inglês e japonês) incorporada pelo PR #179 (merge `b19354e`);
  - **pendente:** a revisão das traduções em inglês e japonês da abertura do site, que o responsável vai providenciar;
  - diretrizes do manual v2.0 em [identidade-visual.md](identidade-visual.md); o PDF não é versionado (decisão do responsável em 2026-12-23).
- **Site v2.1 (#184, ADR 0015, decisão 9):**
  - handoff de design v2.1 entregue em 2026-12-23; propostas A, B, C e D aprovadas no mesmo dia;
  - primeira entrega (tokens, escala tipográfica, cabeçalho fixo, abertura com a ilustração do dojo e o cartão de exemplo, e diretrizes v2.1) incorporada pelo PR #185 (merge `2287972`);
  - segunda entrega (as páginas Tecnologia, Metodologia e Dojo, com navegação no cabeçalho) incorporada pelo PR #186 (merge `1d90cfd`); #184 fechada;
  - **observado:** um build local do site, logo depois de entrarem as páginas novas, gerou páginas em branco (`Cannot read properties of null (reading 'useState')`), com o pedaço do React 65 KB maior que o normal. Cinco builds seguidos, com o mesmo código, saíram corretos e iguais entre si. A causa não foi encontrada. Para pegar a falha no CI, o E2E do nginx passou a abrir cada página do site no navegador e exigir o título e nenhum erro de JavaScript (#192);
  - métricas de exemplo no site permitidas pelo responsável, com o rótulo "Exemplo ilustrativo" e só com critérios medidos;
  - proposta C (linha tracejada de baixa confiança no player) aprovada em 2026-12-23 com limiar provisório de 0,50 (#187); calibração pendente de vídeos reais (#24);
  - proposta C incorporada pelo PR #188 (merge `86c39aa`); #187 fechada;
  - proposta D (#189) incorporada pelos PRs #190 (D1, aviso de privacidade no cadastro e no login; merge `d577b64`) e #191 (D2, separador decimal pelo idioma; merge `d7a0e42`).
- **Lado do kendoca na luta (#194):** proposta aprovada em 2026-12-23, com o painel deixando de fora as análises substituídas por uma correção. Pendência do aceite da F07 (FF9). Entra em dois PRs: o backend (coluna, API, histórico e migração `5d8e2b7c4a19`) e o frontend (escolha na nova luta, troca no resultado e painel por lado). A migração no banco local espera aprovação própria, depois do merge.
- **Reinício do MFA por usuário (MFA-2, #164, fechada):** proposta e decisões D1 (sem dispensa por usuário) e D2 (só o administrador da plataforma reinicia o MFA de outra conta) aprovadas em 2026-12-23; adendo no ADR 0010. Entra em dois PRs: o backend (rotas da própria conta e da administração, linha de comando, sem migração; incorporado pelo PR #202, merge `a6b128c`) e o frontend (formulário em Conta e ação na página de membros, com E2E; incorporado pelo PR #203, merge `381f4a8`). A #204 (segundo fator só com o MFA ativado) foi corrigida pelo PR #205 (merge `7caec89`).
- **Fase F08 (#206):** proposta aprovada em 2026-12-23, com as recomendações II1 a II9 ([F08-streaming-multicamera.md](F08-streaming-multicamera.md)). O conjunto de referência depende de gravações do responsável (II1); até lá, os testes usam poses sintéticas e o aceite fica condicional.
- **Ligar e desligar o sistema (#177):** scripts `tools/dev/ligar.sh` e `desligar.sh` e o passo a passo no manual, seção 4.4; incorporado pelo PR #178 (merge `66b1c30`).
- **Logs locais sem dados (#266):** LG1 a LG4, aprovadas em 2026-12-26 ([F06-seguranca.md](F06-seguranca.md)). No teste, o motor de análise ficou mais de 90 s parado em "abrindo o motor" uma vez; não se repetiu em duas tentativas, e a causa não foi investigada.
- **Próxima alteração proposta:** depois do backend do celular na conta (F08-08f, #256; CC1 a CC4, aprovadas em 2026-12-26) e da lista "Seus celulares" (F08-08g, #258; GG1 a GG4, aprovadas em 2026-12-26), testadas com o celular real em 2026-12-26 (08h, com o app nos itens M7 a M9), o acesso pelo Wi-Fi com HTTPS (08i, #262; WF1 a WF5, aprovadas em 2026-12-26): a porta segura está feita, e faltam a parte do app e o teste sem o cabo. Do teste saiu a correção do player, que parava no fim do vídeo (#260). Na trilha Mobile, a pausa e a volta da câmera (M6) está finalizada e testada, segundo o responsável (2026-12-25). A M1 foi revista: o app deixa de ter usuário e senha. O aviso de câmera perdida (#247; Q1 a Q4, aprovadas em 2026-12-25) sai em cerca de 5 a 6 s, conferido com o celular real. Dele saíram dois pontos: a reconexão automática, porque até uma queda curta do Wi-Fi do celular perde a câmera, e a investigação do 1 quadro por segundo em dois dos testes (#249), ainda sem causa. Ela achou outro defeito, corrigido na #250 (J1 a J5): a captura parava com a janela escondida. A reconexão automática (RC1 a RC8, aprovadas em 2026-12-25) entra em duas partes: a análise com uma interrupção no meio da luta (#252), com o aviso no resultado, incorporada pelo PR #254 (merge `062484c`); e a reconexão na tela (#253, com a RC9), implementada e testada com o gateway, o celular falso e um celular real em 2026-12-26 (faltam a gravação e a janela minimizada com o celular real). A trilha Mobile recebe o aviso com as rotas da F08-08b para atualizar a cópia dela. O `SENPAI_GATEWAY_IP` no WSL em modo NAT e a CSP do build com o gateway (#5) pedem propostas próprias. A medição local de 1 contra 2 câmeras falsas (II9) foi feita em 2026-12-24 e está na F08-06b; a medição com câmeras reais fica para a F08-09. O `LiveFusion` pede proposta própria (L2). A exportação da fundida, a revisão dos golpes fundidos e os marcadores dos golpes na grade pedem propostas próprias (R5). A busca de contas pela administração pede proposta própria. A lista de modalidades do treino pede proposta própria do backend. A liberação do WebAssembly na CSP do build pede proposta própria, junto da #5. A #144 segue em observação. O fluxo de novo responsável para o menor suspenso pede proposta própria. Os achados S1 a S7 da revisão e o check obrigatório do job de segurança pedem propostas próprias. Mudar o contrato `pose.v1` para tirar `cuda` dos valores de `runtime` também exige proposta própria.
