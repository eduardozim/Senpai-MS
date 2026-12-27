# Relatório de aceite da Fase 08: streaming e multicâmera

- **Data:** 2026-12-26
- **Issue:** #206 (F08), com as etapas da seção 2
- **Situação:** **aceita de forma condicional** pelo responsável em 2026-12-26, com as pendências da seção 10 transferidas

Este relatório segue o "Modelo de aceite da fase" do [ROADMAP](ROADMAP.md) e o formato do [relatório da F07](F07-relatorio-aceite.md). Neste documento:
- **Observado** é o que foi executado e medido.
- **Inferido** é o que vem da leitura do código ou da configuração.
- **Pendente** é o que não foi feito.

As decisões, as condições de cada medição e os limites conhecidos estão em [F08-streaming-multicamera.md](F08-streaming-multicamera.md).

**Em resumo:** o caminho completo funciona no ambiente local, do vídeo ou da câmera até o resultado, inclusive com um celular real que cai e volta. O que impede o aceite sem condições é a falta de vídeo de Kendo autorizado: o gate pede erros de associação e de sincronismo medidos e fusão sem duplicação num **conjunto de referência** que ainda não existe (II1, #24).

## 1. Fase e escopo aprovado

O prompt da fase (`prompts/08_FASE_STREAMING_MULTICAMERA.md`) pede:
- fontes de arquivo, USB, RTSP, OBS, WebRTC e smartphone, conforme a POC;
- clock, timestamp, sincronização, ajuste de drift e calibração quando necessário;
- tracking por câmera e associação entre câmeras com correção humana, sem presumir reconhecimento facial;
- evidências consolidadas, sem golpes duplicados, com tratamento de oclusão e de perda de fonte;
- backpressure, buffers limitados, reconexão e cancelamento.

Entregáveis: adaptadores, pipeline de sessão, sincronização e fusão, métricas de qualidade e de latência e testes de 1 a 4 fontes. Gate: AC-02 e AC-06. Requisitos: PR-02 e PR-07.

Duas decisões mudaram o plano durante a fase: a II8 (RTSP por gateway) foi aprovada, e a II7 (smartphone) passou da página no navegador do celular para o app SenpAI Mobile, por RTSP ([ADR 0016](adr/0016-gateway-rtsp-webrtc.md)).

## 2. Alterações autorizadas

| Etapa | Conteúdo | Decisões | PR e merge |
| --- | --- | --- | --- |
| F08-01 (#207) | Plano, etapas, métricas e testes | II1 a II9 | #208, `3f6b554` |
| F08-02 (#209) | Porte da fusão e modo explícito | FU1 a FU6 | #210, `8614b6e` |
| F08-03 (#211, #213) | Sessão com até 4 vídeos e deslocamento por vídeo | D1 a D3 | #212, `781060d`; #214, `fab3cb8` |
| F08-04a (#215) | Sincronia dos vídeos na grade | S1 a S3 | #216, `fe7f51c` |
| F08-04b (#217) | Análise e correção de Aka e Shiro por ângulo | A1 a A4 | #218, `7f11cf4` |
| F08-05a (#219) | Análise fundida, backend | F1 a F7 | #220, `34705e7` |
| F08-05b (#221) | Análise fundida, tela, histórico e painel | R1 a R5, E1 | #222, `82e0579` |
| F08-06a (#223) | Transmissão ao vivo dos pontos, backend | L1 a L8 | #224, `7c47216` |
| F08-06b (#225, #227, #228) | Tela da luta ao vivo, até 4 câmeras | V1 a V10 | #226, `77846da`; #229, `34899d2`; #230, `d2ab5d3` |
| F08-08a (#231) | Decisão do gateway RTSP e do smartphone pelo app | G1 a G10 | #232, `7a21b50` |
| F08-08b (#233) | Gateway MediaMTX e backend da fonte RTSP | B1 a B12 | #234, `4b25cec` |
| F08-08c (#237) | Vídeo do celular na tela, por WHEP | W1 a W10 | #238, `6fcd410` |
| F08-08d (#241) | Medição com um celular real | N1 a N7 | #242, `36d0bc9`; #246, `6842d32` |
| F08-08e (#244) | Conexão direta com outra câmera | P5 a P8 | #245, `2c23cde` |
| F08-08f (#256) | Celular na conta, backend | CC1 a CC4 | #257, `c563586` |
| F08-08g (#258) | Lista "Seus celulares" | GG1 a GG4 | #259, `753fe5f` |
| F08-08i (#262, aberta) | Porta HTTPS do app no Wi-Fi, etapas 1 e 2 de 4 | WF1 a WF5 | #263, `60e8c0c` |

Correções saídas dos testes da fase:

| Issue | Correção | PR e merge |
| --- | --- | --- |
| #247 | Aviso de câmera perdida em 5 a 6 s | #248, `02d9984` |
| #250 | A captura ao vivo continua com a janela escondida | #251, `5e3a760` |
| #252 | Análise da luta com uma interrupção no meio | #254, `062484c` |
| #253 | Reconexão automática da câmera RTSP | #255, `faf598c` |
| #260 | O player segue até o fim da luta | #261, `fdd1822` |
| #264 (aberta) | Aviso quando a imagem muda de tamanho (parte A) | #265, `7692af0` |
| #268 | Limite de tempo ao preparar o motor | #269, `da9d9e5` |
| #270 | O vídeo enviado pausa com a janela escondida | #271, `468ba09` |
| #272 | Treino com uma falta de imagem no meio | #273, `ce3306b` |

No mesmo período entraram também a correção do commit antes da resposta (#239, PR #240), a do E2E do responsável (#235, PR #236), os logs sem IP e tokens (#266, PR #267) e a evolução visual (PR #243). Elas não fazem parte do gate.

## 3. Evidências (observado)

### 3.1 CI da `main`

Execução `52043492330`, no commit `ce3306b`: **6 de 6 jobs aprovados**.

| Pacote | Testes no CI | Cobertura |
| --- | --- | --- |
| `apps/backend` | 675 aprovados | 100% |
| `apps/frontend` | 418 aprovados | 97,05% das linhas, 92,43% dos ramos |
| `packages/browser-engine` | 185 aprovados, 2 pulados | 100% das linhas, 97,98% dos ramos |
| `services/ai-engine` | 427 aprovados | 88,52% (sem os testes contra o legado) |
| E2E (Compose e Playwright) | 28 aprovados, **10 pulados** | — |

- **Os 10 E2E pulados** são todos os do `motor.spec.ts`: o CI não tem o modelo de pose. Entre eles estão os três da fase (análise fundida, luta ao vivo com a câmera falsa e celular falso pelo gateway). A última execução local completa desse arquivo registrada foi na #250 (PR #251), no Edge: 10 de 10, com a webcam falsa e a câmera simulada pelo gateway. Ela é anterior aos PRs #254 em diante.
- **O CI também não roda os testes contra o legado** (`-m "not legacy"`): 1.185 testes do `ai-engine` ficam de fora.

### 3.2 Fusão

Rodado localmente em 2026-12-26, no mesmo commit: `test_fusion.py` e `test_fusion_match.py`, **263 aprovados**, dos quais 58 comparam o porte com o legado, com tolerância 0. Tudo com poses sintéticas. Cobrem:
- quórum de 1 a 4 câmeras, janela, intervalo de 666 ms, oclusão e empates, nos limites;
- a mesma luta em três câmeras sem golpe duplicado, com fps e deslocamentos diferentes;
- a troca de lados corrigida por uma pessoa.

No backend, a fusão é testada com 2 e com 4 ângulos.

### 3.3 Fontes (matriz do AC-02)

| Fonte | Situação | Com o quê |
| --- | --- | --- |
| Arquivo de vídeo | testada | vídeo sintético, no E2E local; 1 a 4 vídeos por sessão no backend |
| Webcam | testada com câmera falsa | uma webcam foi usada na POC (F04); a tela da luta ao vivo não foi medida com uma real |
| Câmera USB | **não testada** | entra pelo mesmo caminho da webcam (inferido) |
| OBS (câmera virtual) | **não testada** | entra pelo mesmo caminho da webcam (inferido) |
| RTSP | testada | gateway de verdade, com câmera simulada e celular real; **nenhuma câmera IP real** |
| WebRTC | testada | é o trecho do gateway ao navegador |
| Smartphone | testado com um aparelho | Motorola Edge 50 Pro, com o app SenpAI Camera |

### 3.4 Celular real

| Medida | Resultado |
| --- | --- |
| Atraso até o navegador, mediana e 95% (rodada de 20 min 48 s, 492 trocas) | 149 ms e 186 ms |
| Quadros por segundo recebidos | 29,2 |
| Quadros descartados pelo navegador | 13 de 37.333 |
| Pacotes perdidos do gateway ao navegador | 0 |
| Quedas que voltaram sozinhas, em 3 lutas | 9 de 9 (3 em cada) |
| Aviso de câmera perdida, antes da reconexão automática | 5,4 a 5,9 s |

Os números valem para um aparelho, uma câmera por luta e um Wi-Fi forte de 5 GHz.

### 3.5 Perda, interrupção e cancelamento

- **Perda da fonte:** aviso, reconexão por até 2 minutos e, sem volta, a câmera sai e as outras continuam. Medido com o celular falso (uma execução por situação) e com o real.
- **Interrupção na análise,** em 30 lutas sintéticas: com 3 s de falta, os golpes achados fora dela passaram de 40 para 61, de 63. O resultado mostra o trecho não medido.
- **Janela escondida,** no Chrome comum: a captura ao vivo mantém 30 quadros por segundo; o vídeo enviado pausa e retoma.
- **Backpressure:** o limite de 300 quadros sem confirmação, o descarte e a reconexão do WebSocket têm testes automáticos. Na medição com 1 e 2 câmeras falsas, nenhum quadro chegou a ser descartado.
- **"Parar" e "Cancelar"** funcionam com a câmera no ar e durante a reconexão.

### 3.6 Desempenho por número de câmeras

| Câmeras | Medido na F08 | Resultado |
| --- | --- | --- |
| 1 | sim, câmera falsa, motor em CPU | 9,9 fps no servidor; atraso mediano de 470 ms |
| 2 | sim, câmeras falsas, motor em CPU | 9,4 fps por câmera; atraso mediano de 610 a 620 ms |
| 3 e 4 | **não** | na POC (F04), 4 fontes 1080p deram de 1,6 a 2,2 fps por fonte no Chrome e no Edge |

Foi uma rodada por configuração. O atraso vai da captura do quadro à chegada dos pontos ao servidor.

## 4. Cobertura

- **Mínimo de 80%** atingido em todos os pacotes (seção 3.1).
- **Fora da medida do frontend:** `analise/camera.ts` e `analise/fonte-video.ts`, que leem quadros de verdade, e o worker do motor. O jsdom não tem câmera nem vídeo. Eles são exercitados pelo E2E local e pelas conferências no Chrome, e **não pelo CI**.
- **Regras críticas com casos positivos, negativos e limites:** quórum, janela e intervalo da fusão, vereditos por câmera e conjunto, limites de vídeos e de transmissões, validação do endereço RTSP, token e gancho do gateway, permissões (matriz de autorização) e interrupções.

## 5. Testes não realizados e motivo

- **Métricas do conjunto de referência:** erro de sincronia, erro de associação, trocas de identidade, duplicação, golpes perdidos e golpes a mais em lutas reais. Não há vídeo autorizado (II1, #24).
- **Luta real ao vivo com pessoas:** nos testes com o celular real, o que se avaliou foi a conexão, e não a análise.
- **3 e 4 câmeras ao vivo**, e qualquer combinação com mais de um celular real.
- **USB, OBS e câmera IP reais:** sem equipamento nos testes.
- **Drift entre aparelhos em lutas longas:** o relógio é sincronizado com o servidor e o deslocamento é ajustável, mas o erro que sobra não foi medido.
- **macOS e Linux como computador do usuário, Firefox e Safari na luta ao vivo.** O Linux só foi usado no CI, com o Chromium e sem o motor.
- **Celular pelo Wi-Fi com HTTPS, do login à luta:** depende da etapa 3 da F08-08i, na trilha Mobile (#262).
- **Celular real:** queda com o navegador minimizado, a frase "Em uso na luta" no app e o aviso de imagem girada.
- **E2E local completo no commit `ce3306b`:** não foi refeito para este relatório. Depois da última execução completa (seção 3.1), as mudanças tiveram testes automáticos e conferências próprias no Chrome, descritas no documento da fase.
- **Suíte do legado:** não foi rodada de novo; a cópia congelada não mudou na fase.

## 6. Riscos

- **Qualidade em lutas reais desconhecida.** Os resultados sintéticos não garantem o mesmo comportamento com bogu, oclusão e público ao fundo.
- **Desempenho com 4 câmeras:** cerca de 2 fps por fonte, como na F04, pode não bastar para detectar golpes. Uma ou duas câmeras é o uso com medição nesta fase.
- **Golpes a mais junto de uma interrupção:** 13 no teste sintético com 3 s de falta, 3 deles VALIDO. Levam uma nota na tela; o veredito não muda, porque isso seria mudança de regra.
- **Golpes quase simultâneos de Aka e Shiro** (menos de 666 ms) viram um golpe fundido só, como no modo ao vivo do legado (F4).
- **Vídeo em pé:** as regras dependem da proporção da imagem. Em 9:16, nenhum dos 75 golpes sintéticos foi achado. Na luta, o celular precisa ficar deitado.
- **Motor que trava no meio da luta** não tem tratamento. Ao preparar, tem (#268).
- **1 quadro por segundo** em duas medições, sem causa conhecida (#249).
- **Gravação depois de uma queda:** o vídeo daquela câmera termina na primeira. Os pontos continuam.
- **Vídeo sem criptografia no Wi-Fi,** do celular ao gateway, com aviso na tela. Usar só redes de confiança.
- **Uma instância da API:** a lista de celulares fica na memória, e a transmissão supõe um processo só. Mais de um pede armazenamento compartilhado (F10 a F12).
- **Licença do modelo (#5):** sem decisão, a análise não vai para um ambiente publicado.

## 7. Dependências, banco e contratos

- **Serviço novo:** MediaMTX 1.23.0 (MIT), fixado por digest, só na rede local e desligado por padrão. A variante `-ffmpeg` só faz o papel do celular falso no desenvolvimento.
- **Pacotes npm e Python:** nenhum novo.
- **Migrações:** `7f3a9c2e5b18` (vídeos por sessão), `9b4d2f6e8a31` (análise fundida) e `4c7a2e9d1b58` (transmissão).
- **Contratos:** `fused-match-analysis.v1`, novo; campo opcional `interruptions` nas análises de luta, fundida e de treino (`senpai-schemas` 0.8.0). As análises já gravadas continuam legíveis.

## 8. Critérios aceitos e pendentes

| Critério (AC-02, AC-06 e prompt da fase) | Situação |
| --- | --- |
| Arquivo, RTSP, WebRTC e smartphone | cumprido no ambiente local, com um celular; câmera IP real **pendente** |
| Webcam | cumprido com câmera falsa; câmera real na luta ao vivo **pendente** |
| USB e OBS | implementados pelo caminho da webcam; teste **pendente** |
| 1 a 4 câmeras | cumprido em sessões gravadas, com dados sintéticos; ao vivo, 1 e 2; 3 e 4 **pendentes** |
| Reconexão, cancelamento, perda de quadros e backpressure | cumprido |
| Escolha automática de WebGPU e aviso de fallback | cumprido (F04 e F07); sem CUDA, por decisão (ADR 0006) |
| Windows, Linux e macOS | Windows cumprido; os outros **pendentes** |
| Relógio, timestamp e sincronização | cumprido, com ajuste humano; erro em vídeo real **pendente** |
| Associação com correção humana, sem reconhecimento facial | cumprido; erro em vídeo real **pendente** |
| Fusão sem golpes duplicados | cumprido com poses sintéticas; no conjunto de referência, **pendente** |
| Oclusão e perda de fonte | cumprido com dados sintéticos; a perda, também com o celular real |
| Revisão humana | cumprida nas análises de cada ângulo; nos golpes fundidos, **pendente** (R5) |
| Reprocessamento sem sobrescrever | cumprido |
| Métricas de qualidade e de latência | latência e fps medidos; qualidade em Kendo real **pendente** |

## 9. Rollback

- **Cada etapa:** reverter o merge correspondente (seção 2), da mais nova para a mais antiga.
- **Banco:** as três migrações têm downgrade. O da análise fundida e o da transmissão recusam enquanto houver dados delas; apagar esses dados exige aprovação.
- **Resultados com `interruptions`:** precisam ser refeitos se o esquema voltar à versão anterior.
- **Gateway e porta do app:** ligar o sistema sem `--gateway` e sem `--celular` desliga os dois, sem afetar o resto.

## 10. Decisão solicitada ao responsável

Aceite **condicional** da F08, como na F03 ([ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md)) e como a II1 já previa. As pendências vão para:

| Pendência | Vai para |
| --- | --- |
| Conjunto de referência e métricas de sincronia, associação e fusão em Kendo real | #24, com os vídeos autorizados |
| Celular na conta pelo Wi-Fi | #262, com a trilha Mobile |
| Medida do treino em pé | #264, parte B |
| 1 quadro por segundo | #249 |
| 3 e 4 câmeras, webcam, USB, OBS e câmera IP reais; macOS, Linux e outros navegadores | F11 e #74 |
| Mais de um processo da API | F10 a F12 |
| Gravar os trechos depois de uma queda; motor que trava no meio da luta; revisão e exportação dos golpes fundidos | propostas próprias |
| Licença do modelo | #5 |

**Condição:** se os vídeos de referência mostrarem golpes duplicados ou erros acima das tolerâncias que forem aprovadas, a F08 volta a ficar pendente nesse ponto.

**Decisão (2026-12-26):** o responsável aceitou a F08 de forma condicional, nesses termos.

Com o aceite, a #206 é fechada, e a #249, a #262 e a #264 continuam abertas.

## 11. Próxima fase proposta

F09, laboratório de IA, datasets e publicação controlada, com proposta própria. Os vídeos autorizados que ela pede também servem ao conjunto de referência desta fase e à #24, desde que os de teste fiquem separados dos de treino.
