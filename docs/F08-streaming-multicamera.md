# Fase 08: streaming e multicâmera

- **Issue:** #206, com as etapas em issues próprias (F08-01: #207)
- **Requisitos:** PR-02 e PR-07
- **Gate:** AC-02 e AC-06:
  - fontes e cenários testados, de 1 a 4 câmeras, com reconexão, cancelamento, perda de quadros e backpressure;
  - erros de associação entre câmeras e de sincronismo medidos;
  - fusão sem golpes duplicados no conjunto de referência;
  - revisão humana e reprocessamento sem sobrescrever a análise anterior.
- **Entregáveis do kit:** adaptadores de fonte, pipeline de sessão, sincronização e fusão, métricas de qualidade e de latência e testes de 1 a 4 fontes.

## Ponto de partida (observado em 2026-12-23)

- **Inferência:** só no navegador, com WebGPU e fallback para CPU ([ADR 0006](adr/0006-inferencia-somente-no-navegador.md) e [ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md)).
  - O navegador não lê RTSP nem OBS por conta própria. Para essas fontes, um gateway no servidor só repassa o vídeo por WebRTC, sem processar pose (decisão 4).
  - As regras de Kendo e os módulos sobre os pontos rodam no backend (decisão 5).
- **Fontes já testadas (F04):** arquivo de vídeo, imagem e webcam.
  - **Uma fonte 1080p:** de 4,0 a 8,2 fps.
  - **Quatro fontes, Chrome e Edge:** de 1,6 a 2,2 fps por fonte.
  - **Quatro fontes, Firefox com WebGPU e um worker por fonte:** de 4,9 a 6,2 fps por fonte.
  - Tudo numa máquina só ([F04-relatorio-aceite.md](F04-relatorio-aceite.md), seção 3).
- **Sistema (F07):** cada sessão analisa um vídeo. A grade mostra até 4 vídeos da sessão, sem sincronizar. Os outros ângulos são enviados com a declaração sobre terceiros e não são analisados (EE11). Desde a F08-03, a sessão aceita até 4 vídeos, cada um com o seu deslocamento.
- **Lado do kendoca (#194):** a sessão de luta guarda o lado (`AKA`, `SHIRO` ou nulo). O valor vale para a sessão, não para cada vídeo.
- **Fusão do legado:** `MultiCameraFusionEngine`, em [multi_camera_fusion.py](../legacy/streamlit/src/analytics/multi_camera_fusion.py), é usada pelo `pipeline.py` do legado.
  - **Quórum por perfil:** permissivo 0,50, normal 0,60 e rígido 0,80. Com 1 câmera, o quórum é 1; com 2, são 2.
  - **Janela de sincronia:** 10 quadros.
  - **Intervalo mínimo entre golpes:** 20 quadros.
  - **Velocidade mínima do pulso por perfil:** 0,018, 0,025 e 0,032.
  - **Não foi portada na F03:** a tabela de [F03-desacoplamento.md](F03-desacoplamento.md) não tem linha para ela.
- **Conjunto de referência:** não há nenhum vídeo de Kendo autorizado, nem de uma câmera (#24). A equivalência ponta a ponta da F03 continua bloqueada por isso.

## Decisões do responsável (2026-12-23)

| # | Decisão |
| --- | --- |
| II1 | **Conjunto de referência:** o responsável grava de 2 a 4 celulares filmando um keiko ou um shiai, com o consentimento de todos os que aparecem, e anota os golpes numa planilha simples, com tempo, técnica e lado. Até lá, os testes usam poses sintéticas. Sem esse conjunto, o aceite da fase fica condicional, como na F03 (ADR 0004) |
| II2 | **Ordem:** primeiro as sessões gravadas com 2 a 4 vídeos (sincronia, associação e fusão), depois as fontes ao vivo. O gravado reaproveita o envio e a grade que já existem e é onde os erros podem ser medidos |
| II3 | **Fusão:** porte do `MultiCameraFusionEngine` sem mudança de comportamento, com teste diferencial contra o legado e modo explícito ([ADR 0001](adr/0001-regras-kendo-medicao-explicita.md)), como os outros portes da F03. Mudar o quórum, a janela ou o intervalo pede aprovação própria |
| II4 | **Sincronia do gravado:** um deslocamento por vídeo, em milissegundos, ajustado pela pessoa na grade, com reprodução sincronizada. O ponto de partida é o horário de gravação, quando o arquivo o tiver. O alinhamento automático por áudio ou por movimento é um algoritmo novo e fica para proposta própria |
| II5 | **Associação entre câmeras:** Aka e Shiro em cada vídeo, vindos do tracking que já existe, com correção humana por vídeo, estendendo o lado da #194. Sem reconhecimento facial |
| II6 | **Fontes ao vivo no navegador:** webcam e câmera USB pela API de mídia do navegador. O OBS entra pela câmera virtual dele, que o navegador já enxerga, sem gateway. Os pontos da pose vão ao backend por WebSocket, com buffer limitado, descarte dos quadros mais velhos quando o buffer enche, reconexão e cancelamento |
| II7 | **Smartphone:** o celular abre o sistema no próprio navegador e roda a pose nele, como mais uma fonte da sessão, com o relógio sincronizado pelo servidor. Não há servidor de mídia. O desempenho no celular não foi medido; a fase mede e informa. **Revista em 2026-12-24 ([ADR 0016](adr/0016-gateway-rtsp-webrtc.md), #231):** o smartphone entra pelo app SenpAI Mobile, que transmite RTSP. O gateway da II8 repassa o vídeo ao navegador do computador, que roda a pose. A página da fonte no navegador do celular sai do plano e pode voltar numa proposta própria |
| II8 | **RTSP:** fica por último e só entra com aprovação própria. Pede um gateway (por exemplo, o MediaMTX), que é uma dependência e um serviço novos, com licença a conferir. Sem uso de câmeras IP, pode ficar fora da F08. **Aprovada em 2026-12-24** com as decisões G1 a G10 (abaixo e no [ADR 0016](adr/0016-gateway-rtsp-webrtc.md), #231): MediaMTX 1.23.0, licença MIT, só na rede local |
| II9 | **Desempenho:** nada de prometer tempo real com 4 câmeras. A fase mede latência e fps por fonte e declara o resultado, como a F04 |

## Decisões da fusão (F08-02, #209, aprovadas em 2026-12-23)

O porte fiel (`services/ai-engine/fusion/legacy.py`) reproduz o legado, inclusive os achados MC1 a MC7 descritos em [F03-desacoplamento.md](F03-desacoplamento.md#achados-da-fusão-entre-câmeras-2026-12-23-f08-02-209). O modo explícito (`fusion/measured.py`) segue estas decisões:

| # | Decisão |
| --- | --- |
| FU1 | **Tempo em vez de frame:** cada câmera tem o seu fps e um deslocamento em ms (II4). A janela (333 ms), o intervalo ao vivo (666 ms) e as outras janelas do legado são convertidos para o fps de cada câmera, e o limiar de velocidade do perfil é convertido pela duração do frame. Com cerca de 30 fps, os frames são os mesmos do legado |
| FU2 | **Só pontos observados:** os pilares são medidos como na F03 (`measured.py`), e a oclusão conta só frames com pose observada, com o mesmo limite do legado, `max(2, tamanho // 3)` |
| FU3 | **Veredito por câmera:** VALIDO se a câmera confirma o golpe; INVALIDO por falha medida (sem movimento acima do limiar, pilares reprovados ou técnica divergente com alvo medido); INCONCLUSIVO por oclusão, falta de pulso observado, tipo indeterminado ou pilar exigido não medido |
| FU4 | **Veredito conjunto:** VALIDO se as câmeras com VALIDO atingem o quórum (fórmula do legado); INVALIDO se nem com todas as inconclusivas o quórum seria atingido; INCONCLUSIVO nos demais casos |
| FU5 | **Técnica e médias:** a técnica é a da maioria das câmeras com VALIDO (empate: sem tipo, com motivo); as médias dos pilares usam só as câmeras que os mediram |
| FU6 | **Sem Ippon:** `pillars_valid` em vez de `is_ippon`. Pilares válidos e quórum não substituem o julgamento dos árbitros |

Quórum, janela, intervalo e limiares não mudam (II3). O modo explícito não gera texto de diagnóstico nem "confiança".

## Decisões da sessão com vários vídeos (F08-03, #211, aprovadas em 2026-12-23)

| ID | Decisão |
| --- | --- |
| D1 | **Limite:** até 4 vídeos por sessão, na luta e no treino. Revista em 2026-12-23 (#213): a primeira versão dava 1 vídeo ao treino e quebrava o "adicionar outro ângulo" da EE11. Só a luta terá fusão; no treino, os outros ângulos são só para ver. O vídeo expirado não conta; o descartado conta, porque pode já ter análise. Um vídeo a mais responde 409 `limite-videos` |
| D2 | **Lado por vídeo:** sem coluna própria. Cada vídeo tem a sua análise, e a correção de Aka e Shiro já vale por análise, ou seja, por vídeo. A análise fundida (F08-05) usa a análise mais recente de cada vídeo |
| D3 | **Painel:** com `sem_substituidas`, o histórico deixa de fora as análises de sessões com análises de 2 ou mais vídeos diferentes, para a mesma luta não contar uma vez por câmera. A luta volta ao painel pela análise fundida (F08-05). Revista em 2026-12-23 (#213): a primeira versão contava os vídeos enviados e tirava do painel a luta com um ângulo sem análise (EE11). A correção de Aka e Shiro repete o vídeo da original e não conta |

Cada vídeo guarda o seu deslocamento em ms (`deslocamento_ms`, entre −600.000 e 600.000; o instante t do vídeo vale t + deslocamento no relógio comum da sessão) e a data da gravação, se o navegador a leu do arquivo (`gravado_em`, não conferida). Só o titular muda o deslocamento (`PATCH /api/v1/dojos/{id}/videos/{video_id}`), com a auditoria `video.deslocamento_alterado`.

## Decisões da sincronia na tela (F08-04a, #215, aprovadas em 2026-12-23)

| ID | Decisão |
| --- | --- |
| S1 | **Divisão:** a F08-04 tem duas partes. A F08-04a é a sincronia na grade, só no frontend. A F08-04b analisa cada ângulo no navegador e corrige Aka e Shiro por vídeo; tem proposta própria, porque pede uma mudança no backend |
| S2 | **Deriva:** a grade toca numa linha do tempo comum, e cada vídeo vai a `t − deslocamento`. O vídeo que se afasta mais de 100 ms da posição esperada é reposicionado. É um parâmetro da tela, não uma regra de Kendo |
| S3 | **Data da gravação:** não é lida do arquivo nesta etapa. O deslocamento começa em 0 e a pessoa o ajusta. A leitura do cabeçalho do MP4 fica para uma proposta própria |

Na grade, os controles do navegador dão lugar a controles comuns: tocar e pausar, uma linha do tempo e avançar ou voltar 1 quadro (pelo fps medido). O vídeo fora do seu trecho fica parado, com um aviso. O titular ajusta o deslocamento de cada vídeo com botões de −1 s a +1 s ou com um campo em ms, e a grade já toca com o valor novo. "Salvar" envia `PATCH /videos/{id}`, e "Desfazer" volta ao valor salvo. Quem tem o compartilhamento vê os vídeos sincronizados, sem o ajuste. "Adicionar outro ângulo" some quando a sessão chega a 4 vídeos. Não há E2E nesta etapa: a sincronia com vídeos reais é conferida à mão e medida na F08-09.

## Decisões da associação por vídeo (F08-04b, #217, aprovadas em 2026-12-23)

| ID | Decisão |
| --- | --- |
| A1 | **Arquivo:** a análise de um ângulo usa o arquivo local que a pessoa escolhe de novo, conferido pelo SHA-256 com o vídeo enviado. O vídeo guardado não é baixado: pode ter até 1 GiB, e a URL de leitura vence em 5 minutos |
| A2 | **Só na luta:** só a luta tem análise por ângulo. No treino, os outros ângulos continuam só para assistir |
| A3 | **Análise vigente:** a análise de um vídeo é a mais recente que nenhuma correção substituiu |
| A4 | **Depois do envio:** ao adicionar um ângulo numa luta, a tela oferece analisá-lo com o mesmo arquivo, sem escolher nem conferir de novo |

O detalhe da sessão (`GET /api/v1/dojos/{id}/sessoes/{sessao_id}`) passa a listar as análises da sessão (`analises`: id, vídeo, pose, esquema, `substitui_id`, `lados_invertidos` e data), na ordem em que foram criadas; a autorização é a mesma do detalhe. Na grade da luta, cada vídeo mostra a sua análise vigente e se Aka e Shiro estão como o rastreamento decidiu ou trocados pela correção, com o link para a análise e, para o titular, a correção de Aka e Shiro daquele vídeo. O ângulo sem análise mostra "Analisar este ângulo" ao titular: a pose roda neste navegador com o mesmo processamento da nova análise, os pontos vão para a API ligados ao vídeo (`video_id`), e a análise é pedida e acompanhada como as outras. Um ângulo por vez. Com análises de 2 ou mais ângulos, a tela avisa que a luta sai do painel até a análise fundida (D3). Nada muda no modelo, nos parâmetros nem nas regras de Kendo. Sem E2E nesta etapa: o fluxo com vídeos reais fica para a F08-05.

## Decisões da análise fundida (F08-05, #219, aprovadas em 2026-12-24)

O legado só funde ao vivo (`evaluate_live_step`). A orquestração dos vídeos gravados é nova, e por isso foi decidida aqui.

| ID | Decisão |
| --- | --- |
| F1 | **Divisão:** a F08-05a é o backend (contrato, tarefa, rota, migração e testes). A F08-05b é a tela do resultado fundido, a volta da luta ao histórico e ao painel e o E2E com vários vídeos |
| F2 | **Disparo:** o titular pede a fusão de propósito. Exige 2 ou mais vídeos com análise vigente (A3). Pedir de novo cria uma análise nova que aponta a fundida anterior (`substitui_id`); nada é sobrescrito. A correção de Aka e Shiro continua por vídeo (D2), e depois dela a pessoa pede a fusão outra vez |
| F3 | **Retrato:** a tarefa guarda, no pedido, a análise vigente, a pose, o deslocamento e a troca de lados de cada vídeo. Mudar o deslocamento depois não muda a fusão pedida; o documento registra os valores usados |
| F4 | **Candidatos e duplicação:** cada ângulo é analisado de novo pelo caminho da luta, com a troca de lados aplicada. Os golpes detectados em cada ângulo, inclusive os indeterminados, viram candidatos no tempo comum (posição do quadro, fps medido e deslocamento). Em ordem de tempo, o primeiro dispara `fuse` com as trilhas do mesmo lado em todos os ângulos; um candidato a menos de 666 ms da última fusão é absorvido por ela, de qualquer lado. É o intervalo do modo ao vivo do legado: dois golpes de Aka e Shiro nesse intervalo (aiuchi) viram um golpe fundido só. Um intervalo por lado seria mudança de regra |
| F5 | **Contrato:** esquema novo `fused-match-analysis.v1`. O `match-analysis.v1` não muda, e as análises gravadas continuam legíveis. O documento traz as câmeras (vídeo, análise, fps, deslocamento, troca de lados e SHA-256), o perfil, os parâmetros da fusão e, por golpe, o veredito com o motivo, o instante no tempo comum, a técnica, o atacante, o gatilho e os candidatos absorvidos, o quórum, as médias dos pilares, `pillars_valid` e o veredito de cada câmera. Sem Ippon e sem "confiança" (FU6) |
| F6 | **Eventos e revisão:** a análise fundida não grava `evento` nem `avaliacao` nesta etapa. A revisão humana continua nas análises de cada ângulo; revisar os golpes fundidos pede proposta própria |
| F7 | **Perfil:** o perfil pedido (padrão `normal`), na versão aprovada; o nome dele escolhe o quórum e o limiar da fusão. Quórum, janela, intervalo e limiares não mudam (II3) |

`POST /api/v1/dojos/{id}/sessoes/{sessao_id}/analise-fundida` responde 202 com a tarefa (só o titular, com `Idempotency-Key`). Recusas: 409 `sessao-nao-e-luta` e `angulos-insuficientes`, 422 `perfil-nao-encontrado`. A tarefa da fusão é uma tarefa `analise` com `parametros.fundida`, sem `pose_id` e com o total de quadros de todos os ângulos. A análise fundida não tem vídeo nem pose próprios. Ela aparece no detalhe da sessão e em `GET /analises/{id}`; o histórico a lista desde a F08-05b (R4). Migração `9b4d2f6e8a31`: `ck_analise_esquema` aceita o esquema novo; o downgrade recusa enquanto houver análise fundida ou tarefa de fusão. O tempo máximo da tarefa (30 min) vale para a fusão inteira, com até 4 ângulos.

## Decisões da tela fundida (F08-05b, #221, aprovadas em 2026-12-24)

| ID | Decisão |
| --- | --- |
| R1 | **Pedido na grade:** na grade da luta, com 2 ou mais ângulos com análise vigente, o titular pede "Analisar a luta com todos os ângulos" e acompanha a tarefa como as outras. Com fundida, a grade mostra o link para a vigente |
| R2 | **Tela do resultado fundido:** golpes por lado e veredito (sem placar, com o aviso de que não é arbitragem), os ângulos usados com o link de cada análise, e cada golpe com o veredito, o motivo, o quórum, as médias dos pilares e o veredito de cada ângulo. "Ver nos vídeos" leva a linha do tempo da grade ao instante comum do golpe. Sem player de esqueleto: a fundida não tem pose própria (F6) |
| R3 | **Fundida desatualizada:** quando os ângulos com análise, a análise vigente de algum deles ou o deslocamento salvo mudam depois do pedido, a grade avisa que a fundida não reflete a grade atual, e o titular pode pedir de novo. A comparação usa o retrato guardado no documento (F3) |
| R4 | **Histórico e painel:** o histórico lista a fundida. No painel (`sem_substituidas`), a luta de vários ângulos conta uma vez, pela fundida vigente, e as análises de cada ângulo ficam fora; sem fundida, a luta continua fora (D3). A contagem por lado da fundida vem do `attacker_id` e do `status` de cada golpe fundido. Parâmetro novo `tipo=luta\|treino` |
| R5 | **Fora desta etapa:** a exportação da fundida, a revisão humana dos golpes fundidos e marcadores dos golpes na grade pedem propostas próprias |
| E1 | **E2E:** os pontos dos ângulos vão pela API, gerados da luta sintética do ai-engine (`apps/frontend/e2e/luta_sintetica.py`, com os pesos aprovados e as dimensões do vídeo); a fusão é pedida e lida pela tela. Sem `SENPAI_E2E_PYTHON`, essa parte é pulada |

`GET /api/v1/dojos/{id}/historico` aceita `tipo=luta|treino` (luta junta `match-analysis.v1` e `fused-match-analysis.v1`) e devolve `angulos` no item da fundida. A fundida não tem `INDETERMINADO` à parte: o candidato sem tipo entra no golpe como ângulo inconclusivo, e a coluna fica 0 no histórico e fora da tabela da tela.

## Decisões das fontes ao vivo (F08-06, #223, aprovadas em 2026-12-24)

| ID | Decisão |
| --- | --- |
| L1 | **Duas entregas:** F08-06a é o backend da transmissão; F08-06b é a tela da luta ao vivo, com até 4 câmeras, gravação, métricas e E2E com a câmera falsa do Chromium |
| L2 | **Sem veredito em tempo real:** ao parar, cada fonte vira uma pose guardada, e a análise dela é pedida sozinha. A fusão continua pelo botão da grade. O `LiveFusion` pede proposta própria |
| L3 | **Transporte:** a transmissão é aberta por HTTP e alimentada pelo WebSocket `/api/v1/ws/transmissoes/{id}`, em lotes numerados de quadros `pose.v1`, com a confirmação do último quadro aceito. O navegador guarda até 300 quadros sem confirmação e descarta os mais antigos, contando-os. Na reconexão, o servidor diz o último quadro aceito, e o navegador reenvia o resto. "Cancelar" apaga tudo; "fim" fecha e cria a pose |
| L4 | **Validação e limites:** o mesmo validador e os mesmos limites do envio do arquivo. Quadro inválido encerra a transmissão com o código. Vale o limite de admissão; até 4 transmissões abertas por sessão |
| L5 | **Relógio:** troca de relógio como no NTP; o início de cada câmera é guardado no relógio do servidor; o deslocamento de cada fonte é a diferença para a primeira fonte da sessão, ajustável na grade |
| L6 | **Gravação opcional,** com a declaração sobre terceiros. Com gravação, a pose aponta o vídeo. Sem ela, a fonte tem análise própria, mas fica fora da fusão |
| L7 | **Métricas por fonte:** quadros recebidos, descartados pelo buffer, pulados pelo motor, reconexões, latência da captura à chegada (p50 e p95, no relógio do servidor) e fps. Nenhuma imagem |
| L8 | **Persistência:** tabela `transmissao`; os quadros recebidos ficam em pedaços temporários na pasta dos objetos; no fim, a pose segue o mesmo caminho do envio do arquivo (NDJSON com gzip e SHA-256). A transmissão continua depois de a API reiniciar; uma instância da API (limitação declarada). Parada por 10 minutos, é abandonada, e os pedaços são apagados. O downgrade recusa enquanto houver transmissões |

**Backend (F08-06a):**

- **HTTP** (só o titular da sessão, como no envio dos pontos):
  - `POST /api/v1/dojos/{id}/sessoes/{sessao_id}/transmissoes` abre a transmissão. Exige os pesos configurados e o consentimento de serviço vigente. Recusa: 409 `limite-transmissoes`;
  - `GET /api/v1/dojos/{id}/transmissoes/{id}` mostra a situação e as métricas (L7);
  - `POST .../cancelar` cancela; numa transmissão já encerrada, responde 409 `transmissao-encerrada`.
- **WebSocket:** entra como o `/api/v1/ws`: o `Origin` precisa ser permitido, e a sessão, completa. A conexão recusada fecha com 4403, 4401 ou 4503. Cada mensagem autentica de novo e ocupa uma vaga do limite de admissão. Formato das mensagens:
  - `relogio`: a troca de relógio;
  - `estado` e `retomar`: o último quadro aceito;
  - `lote` → `confirmado`: os quadros com o instante da captura de cada um, já no relógio do servidor. Os contadores de descartados e pulados vêm do navegador;
  - `fim` → `concluida`: com o vídeo gravado junto, se houver. O vídeo pode estar pendente;
  - `cancelar` → `cancelada`.
- **Como a transmissão termina:**
  - quadro inválido, ou o NDJSON acima de 1 GiB: fecha com 4409 e a situação `falhou`;
  - dez minutos sem mensagem: fecha com 4408;
  - um vídeo que não serve no fim responde o erro e a transmissão continua.
- **Deslocamento do vídeo:** no fim, passa a ser a diferença de início para a primeira câmera aberta da sessão, se couber nos 10 minutos.
- **Limpeza:** abandona as transmissões paradas.
- **Exclusão da conta:** apaga as transmissões e os pedaços.
- **Exportação:** traz `transmissoes.json`.
- **Migração `4c7a2e9d1b58`.**
- **Auditoria:** `transmissao.iniciada`, `transmissao.concluida` (com `pose.enviada`) e `transmissao.cancelada`.

## Decisões da tela da luta ao vivo (F08-06b, #225, aprovadas em 2026-12-24)

| ID | Decisão |
| --- | --- |
| V1 | **Onde:** a tela `dojo/:dojoId/lutas/ao-vivo`, com o link "Luta ao vivo" ao lado de "Nova luta". Só para o kendoca, com o modelo configurado e o consentimento de serviço vigente, como na nova luta. Só luta |
| V2 | **Câmeras:** até 4, da lista do navegador (webcam, USB, câmera virtual do OBS), em 1280×720 ideal, com prévia. O lado é escolhido antes de começar |
| V3 | **Motores (revista):** um motor por câmera, cada um no seu worker. O modelo é baixado e conferido uma vez; cada worker recebe uma cópia dos bytes. Na CPU, no máximo `max(1, floor(núcleos / 2))` motores. A câmera sem motor próprio (pelo limite ou porque a abertura falhou) divide um motor aberto, em rodízio, com um aviso. O quadro que chega com o motor ocupado é pulado e contado. A tela mostra o fps e o modo de cada câmera. O tempo vem da captura: a sincronia não depende do motor |
| V4 | **Tempo:** o `timestamp_ms` de cada câmera conta de um início comum, no relógio da página. O instante da captura vai no relógio do servidor, pela troca de relógio: 5 amostras, vale a de menor ida e volta, repetida a cada reconexão |
| V5 | **Transporte:** um WebSocket por câmera. Um lote a cada 500 ms ou 30 quadros. Até 300 quadros sem confirmação; passou disso, sai o mais antigo, contado como descartado. Reconexão com espera de 1 s a 10 s, reenviando a partir do último quadro aceito. Sem conexão por 2 minutos, aquela câmera para com um aviso, e as outras continuam |
| V6 | **Gravação opcional,** com a declaração sobre terceiros, em WebM, por câmera. Ao parar: o vídeo é declarado (pendente), o `fim` vai com o `video_id`, depois o arquivo é enviado pela URL temporária e concluído. Sem gravação, a pose fica sem vídeo e fora da fusão; a tela avisa antes de começar |
| V7 | **Parar e cancelar:** "Parar" encerra todas as câmeras, cria as poses, pede a análise de cada uma e abre o resultado da primeira concluída, com a grade da luta. "Cancelar" apaga tudo, depois de confirmar. Com a luta em andamento, fechar ou recarregar a aba pede confirmação |
| V8 | **Métricas por câmera,** de `GET /transmissoes/{id}`, a cada 2 s e no fim |
| V9 | **Câmera no nginx:** `Permissions-Policy` por servidor, como a CSP: no sistema, `camera=(self), microphone=(), geolocation=(), payment=()`; no site, sem mudança (`camera=()`). O E2E do nginx confere os dois |
| V10 | **Testes:** Vitest do transporte (WebSocket falso: buffer, descarte, reconexão, relógio, confirmação), dos motores (limite, divisão, falha na abertura) e da tela (motor e câmera falsos). E2E com a câmera falsa do Chromium, pulado sem o modelo local |

**Frontend (F08-06b):**

- **Peças:**
  - `src/analise/transmissao.ts`: o cliente do WebSocket da transmissão (V4, V5 e V8);
  - `src/analise/ao-vivo.ts`: os motores e o processamento de cada câmera (V3);
  - `src/analise/camera.ts`: a lista, a abertura, a captura quadro a quadro (`requestVideoFrameCallback`, com o `captureTime` da câmera quando o navegador o informa; revista na #250) e a gravação. Fica fora da cobertura, como a fonte do vídeo, porque o jsdom não tem câmera;
  - `src/paginas/analise/ao-vivo.tsx`: a tela.
- **Envio do vídeo:** `envio.ts` separa a declaração do vídeo (`declararVideo`) do envio do arquivo (`subirVideo`); `enviarVideo` continua igual para a nova luta.
- **Ao parar, por câmera:**
  - câmera parada por falta de conexão: a transmissão é cancelada por HTTP, e a câmera fica fora;
  - câmera sem nenhum quadro: a transmissão é cancelada, e a câmera fica fora;
  - o vídeo é declarado com a largura e a altura do primeiro quadro calculado (o backend exige as mesmas medidas da pose) e com o fps da câmera;
  - um vídeo recusado no fim não encerra a transmissão: ela é concluída sem ele, com um aviso;
  - se a conexão cai depois do `fim`, a tela consulta a transmissão e usa a pose, se ela foi criada.
- **Limitações declaradas:**
  - o início comum é marcado logo depois de as gravações começarem; a diferença entre o início da gravação e o do `timestamp_ms` não é medida e pode ser ajustada na grade;
  - a sessão cancelada fica vazia, porque a API não apaga sessões;
  - o E2E fica no `motor.spec.ts`, com a mesma conta da análise, por causa do limite de cadastros por IP. Por isso, as opções da câmera falsa valem para o arquivo inteiro. Ele pede duas câmeras falsas (`device-count=2`); se o Chromium der uma só, o teste segue com ela e registra quantas vieram.
- **Medição local de 1 contra 2 câmeras falsas, com motor próprio e dividido (II9), em 2026-12-24.** Uma rodada por configuração: os números mostram a tendência e não são meta nem promessa.
  - **Condições:**
    - Chromium sem janela, com a câmera falsa (`device-count=2`; vieram as 2 câmeras), numa máquina de 16 núcleos;
    - o motor rodou em **CPU** em todas as configurações, porque o Chromium sem janela não ofereceu WebGPU;
    - a imagem falsa não tem pessoa;
    - cada configuração transmitiu cerca de 20 s depois de a primeira câmera chegar ao servidor e foi cancelada no fim, sem análise;
    - o motor dividido foi forçado declarando 2 núcleos à página (`navigator.hardwareConcurrency`), o que dá 1 motor na CPU.
  - **Resultados:** os quadros contam desde o início da transmissão; o aproveitamento é a fração dos quadros da câmera que o motor calculou.

    | Configuração | Câmera | Aceitos | Pulados | Aproveitamento | fps no navegador | fps no servidor | Atraso até o servidor (mediana; 95%) |
    | --- | --- | --- | --- | --- | --- | --- | --- |
    | 1 câmera, motor próprio | 1 | 203 | 206 | 50% | 10,0 | 9,9 | 470 ms; até 1.010 ms |
    | 2 câmeras, um motor cada | 1 | 191 | 217 | 47% | 9,0 | 9,4 | 610 ms; até 1.170 ms |
    | 2 câmeras, um motor cada | 2 | 192 | 216 | 47% | 9,5 | 9,4 | 620 ms; até 1.160 ms |
    | 2 câmeras, motor dividido | 1 | 99 | 298 | 25% | 6,3 | 5,0 | 470 ms; até 1.050 ms |
    | 2 câmeras, motor dividido | 2 | 119 | 278 | 30% | 7,7 | 6,0 | 370 ms; até 980 ms |

    Nenhum quadro foi descartado pelo limite de 300 sem confirmação, e não houve reconexão.
  - **Leitura:**
    - com um motor por câmera, a segunda câmera quase não muda o fps (cerca de 9,4 por câmera, contra 9,9 com uma só), e a mediana do atraso sobe de cerca de 470 para 615 ms;
    - com o motor dividido, a soma das duas câmeras (11 fps) fica perto do que um motor sozinho calcula, como a V3 previa;
    - na CPU, o motor calcula cerca de 10 quadros por segundo, e a câmera falsa entrega uns 20: metade dos quadros é pulada mesmo com motor próprio;
    - o atraso tem o piso do envio em lotes a cada 500 ms (V5); a latência é medida em faixas de 10 ms.
  - **Limites:** câmera real e WebGPU dão outros números, e a amostra é pequena. A medição com câmeras reais e de 1 a 4 fontes fica para a F08-09.

## Decisões do gateway RTSP (F08-08, #231, aprovadas em 2026-12-24)

O smartphone e as câmeras IP entram pelo mesmo caminho:
- o app SenpAI Mobile (ou a câmera IP) serve RTSP na rede local;
- um gateway, o MediaMTX, puxa esse vídeo e o repassa por WebRTC;
- o navegador do computador roda a pose com o motor que já existe.

O servidor não roda o modelo (decisão 4 do [ADR 0006](adr/0006-inferencia-somente-no-navegador.md)). Os detalhes, as alternativas descartadas e as consequências estão no [ADR 0016](adr/0016-gateway-rtsp-webrtc.md).

| # | Decisão |
| --- | --- |
| G1 | **Escopo:** gateway só na rede local, na máquina de desenvolvimento ou num computador do dojo. Ele **puxa** o vídeo do celular. Gateway na nuvem e celular **enviando** o vídeo pedem proposta própria |
| G2 | **Componente:** MediaMTX 1.23.0 (MIT), imagem fixada por digest, sem a variante `-ffmpeg`. Serviço `gateway` no Compose, no perfil `stream`, ligado só por `ligar.sh --gateway` |
| G3 | **Função única:** repassar RTSP para WebRTC. Sem gravação, HLS, RTMP, SRT nem publicação no gateway; sem conversão de formato e sem pose. A gravação continua no navegador, pelo `MediaRecorder`, seguindo a escolha e a declaração sobre terceiros da luta ao vivo |
| G4 | **Cadastro da fonte:** o titular informa `rtsp://usuario:senha@IP:porta/caminho` na luta ao vivo. O backend só aceita o esquema `rtsp`, IPv4 privado fora de loopback e da rede do Compose, sem nome de host, e com usuário e senha preenchidos. Conta no limite de 4 por sessão. O endereço e a senha não vão para o banco nem para os logs: só existem no caminho do gateway, chamado pelo ID da transmissão e apagado no fim, no cancelamento, na expiração (2 h) e na partida do sistema |
| G5 | **Quem assiste:** um token de leitura por transmissão, de vida curta, guardado só como hash. O MediaMTX consulta o backend a cada pedido. Só passa `action=read` com `protocol=webrtc` no caminho daquela transmissão, com a transmissão ativa e a pessoa ainda com permissão no dojo. O gancho é uma rota interna, só na rede do Compose, com o segredo `SENPAI_GATEWAY_SEGREDO` vindo do ambiente. O nginx não a encaminha |
| G6 | **API de controle do gateway:** só na rede do Compose, autenticada pelo mesmo gancho com o segredo |
| G7 | **Rede:** WHEP (8889/TCP) e mídia (8189/UDP) abertos na máquina; `webrtcAdditionalHosts` com o IP da rede local vindo do ambiente do processo (`SENPAI_GATEWAY_IP`); RTSP puxado por TCP; WHEP aceito só das origens do SenpAI |
| G8 | **No navegador:** WHEP por `RTCPeerConnection`, sem dependência nova. O vídeo entra no mesmo `capturar`, no motor e na gravação das câmeras locais; o áudio é ignorado. O instante de cada quadro é o da chegada ao navegador. A fusão usa o deslocamento por vídeo com correção humana (F08-04a), e o atraso é medido na F08-08d |
| G9 | **Coordenação com o SenpAI Mobile,** feita pela trilha Mobile no repositório dela: <ul><li>M1: autenticação no RTSP, com usuário e senha gerados a cada transmissão;</li><li>M2: modo só vídeo, sem pedir o microfone;</li><li>M3: correção do `a=rtrmap` do SDP, se o teste confirmar o problema;</li><li>M4: H.264 sem quadros B;</li><li>M5: endereço completo para copiar.</li></ul> Sem a M1, o vídeo do celular fica aberto a qualquer aparelho do Wi-Fi, e a tela avisa disso |
| G10 | **Testes:** <ul><li>pytest da validação, do gancho, do token, da limpeza e do cliente da API de controle contra um servidor falso;</li><li>Vitest do WHEP com um `RTCPeerConnection` falso;</li><li>E2E local com o MediaMTX e uma fonte de teste do `ffmpeg`, pulado no CI sem o gateway;</li><li>medição com um celular real (F08-08d): atraso, fps, quadros perdidos e reconexão, sem meta</li></ul> |

- **Observado no app, em 2026-12-24, só leitura:** a SenpAI Camera serve H.264 de 1280×720 a 30 fps em `rtsp://<IP>:8554/live`, sem autenticação, com áudio AAC.
- **Conferido na F08-08b:** as rotas da API de controle do MediaMTX (seção seguinte). **Ainda pendente, para a F08-08c:** a rede do Docker Desktop no Windows para o UDP do WebRTC.

## Decisões do gateway no backend (F08-08b, #233, aprovadas em 2026-12-24)

Detalham a G1 a G7 para o Compose e o backend. A tela que usa a fonte RTSP vem na F08-08c.

| # | Decisão |
| --- | --- |
| B1 | **Serviço `gateway`** no perfil `stream`, com o MediaMTX 1.23.0 fixado por digest e `infrastructure/docker/gateway/mediamtx.yml` montado só para leitura. Ficam ligados só o WebRTC e a API de controle, esta sem porta publicada; o resto (RTSP, RTMP, HLS, SRT, MoQ, gravação, reprodução, métricas, pprof e a interface web) fica desligado. **Refinamento da G7, mais restrito:** o WHEP (8889/TCP) e a mídia (8189/UDP) ficam em `127.0.0.1`. Só com `SENPAI_GATEWAY_IP` no ambiente eles se abrem na rede local |
| B2 | **Um caminho por fonte,** `t-<transmissão>-<expiração>`, com o endereço como `source`, `sourceOnDemand` (puxa o vídeo só enquanto alguém assiste), `rtspTransport: tcp` e `maxReaders: 2` |
| B3 | **Rotas**, com as regras da transmissão (só o titular, kendoca, com a transmissão aberta): <ul><li>`PUT .../transmissoes/{id}/fonte-rtsp`: cria ou troca o endereço; devolve o endereço WHEP, o token e as expirações;</li><li>`POST .../fonte-rtsp/token`: renova o token;</li><li>`DELETE .../fonte-rtsp`: tira a fonte.</li></ul> O fim, o cancelamento e a falha da transmissão também apagam o caminho. Se o gateway falhar nessa hora, a transmissão encerra assim mesmo, e a limpeza (B8) apaga o caminho depois |
| B4 | **Validação do endereço:** <ul><li>IPv4 numa das redes de `SENPAI_GATEWAY_REDES` (sem a variável, o recurso fica desligado);</li><li>na partida, cada rede tem de ser privada e ficar fora de loopback e de link-local;</li><li>porta 554 ou de 1024 a 65535;</li><li>parâmetros depois de `?` aceitos, só com letras, números e `. _ ~ - = &`, e sem fragmento (revista na F08-08e; antes, sem query);</li><li>usuário e senha de 1 a 128 caracteres visíveis, os dois ou nenhum (revista na F08-08e; antes, obrigatórios);</li><li>caminho de até 200 caracteres, com os parâmetros.</li></ul> A recusa é `422 endereco-recusado` e não repete o endereço na resposta |
| B5 | **Token de leitura assinado**, refinamento da G5, mais restrito: HMAC-SHA256 com uma chave derivada de `SENPAI_CHAVE_SEGREDOS`. Vale 15 min e leva a transmissão, o dojo, o usuário e o caminho. Nada fica guardado. A revogação vem do gancho, que confere o estado a cada pedido |
| B6 | **Gancho do MediaMTX:** `POST /api/v1/interno/gateway/autorizar`, fora do OpenAPI, com o segredo comparado em tempo constante. Responde 200 só a: <ul><li>`read` por WebRTC com um token válido para o caminho, a transmissão aberta e ativa, a conta ativa e o titular ainda kendoca no dojo;</li><li>`api` com o usuário de serviço e o segredo.</li></ul> O resto recebe 401. O nginx responde 404 a `/api/v1/interno/` |
| B7 | **Cliente da API de controle** com `urllib`, Basic e 3 s de tempo limite. Se falhar, a resposta é `503 gateway-indisponivel`. Sem dependência nova |
| B8 | **Limpeza:** na partida da API e a cada 60 s, apaga os caminhos `t-*` vencidos (2 h) |
| B9 | **`ligar.sh --gateway`:** gera um segredo novo a cada partida, só no ambiente do processo. A rede vem de `SENPAI_GATEWAY_REDES`, no `.env`. O endereço WHEP padrão é `http://127.0.0.1:8889` |
| B10 | **Auditoria e autorização:** o evento `transmissao.fonte_rtsp` (cadastro e troca) não guarda o endereço. A matriz de autorização ganha as 3 rotas. Sem migração |
| B11 | **Testes pytest** com um servidor HTTP falso no lugar da API de controle; cobertura de 100% nos módulos novos e alterados |
| B12 | **Verificação local** com o MediaMTX real e uma fonte de teste que exige Digest |

- **Código a mais, fora da proposta:** `409 fonte-ausente`, para a renovação do token sem um caminho vigente.
- **Mensagem da trilha Mobile (2026-12-24):**
  - **A senha muda a cada transmissão.** O `PUT` serve também para trocar o endereço na mesma transmissão (B3).
  - **O Digest protege a senha, mas o vídeo segue sem criptografia no Wi-Fi.** Risco aceito na rede local, com aviso na tela (F08-08c). O RTSPS fica para uma proposta futura das duas trilhas.
  - **A cópia das rotas no app fica para depois do aviso de merge.**
- **Observado na verificação local (B12, 2026-12-24),** com a imagem da API reconstruída e uma fonte de teste: um segundo MediaMTX exigindo Digest, alimentado pelo `ffmpeg` com H.264 de 1280×720 a 30 fps, sem quadros B.
  - O gateway subiu só com o WebRTC e a API de controle.
  - A API de controle passa pelo gancho; um segredo errado é recusado.
  - Criar e trocar o caminho funcionou.
  - O gateway puxou a fonte com Digest e viu as faixas H.264. Com a senha errada, a fonte fica indisponível (401 da fonte).
  - Ler por WHEP sem token ou com token inválido: 401. Publicar por WHIP: 401.
  - A limpeza manteve o caminho vigente e apagou o vencido.
  - Os logs do gateway e da API não mostram a senha da fonte nem o segredo. O nível do log ficou em `info`.
- **Observado no app depois da M1, M2 e M4 (commit `f49884f` da trilha Mobile, 2026-12-24, só leitura):** usuário de 8 e senha de 20 caracteres alfanuméricos por transmissão, porta 8554 e caminho `/live`, com Digest MD5 sem qop. Um endereço nesse formato passa na validação do backend (conferido com `validar_endereco`).
- **Não verificado localmente:**
  - o 404 do nginx, porque a imagem `web` não foi reconstruída; o E2E do nginx no CI cobre esse caso;
  - o `ligar.sh --gateway` de ponta a ponta, que precisa de `SENPAI_GATEWAY_REDES` no `.env`;
  - a leitura WebRTC no navegador, que fica para a F08-08c.

## Decisões do vídeo do celular na tela (F08-08c, #237, aprovadas em 2026-12-24)

| # | Decisão |
| --- | --- |
| W1 | **Cadastro na preparação:** "Adicionar celular ou câmera IP", com o endereço `rtsp://…` num campo de texto visível, sem preenchimento automático (era campo de senha; mudou em 2026-12-25, a pedido do responsável, para conferir o que se digita). O endereço fica só na memória da tela até o começo e é apagado no fim ou no cancelamento. A fonte entra no limite de 4 câmeras, como "Celular ou câmera IP N". **Revista na F08-08e:** campos separados no lugar do endereço único |
| W2 | **Conexão ao começar, sem prévia:** a fonte só pode ser cadastrada numa transmissão que já existe. No "Começar", a tela cria a transmissão, cadastra a fonte, conecta o WHEP e espera a mídia por até 20 s; só então vem o início comum (gravação e instante zero). Uma falha desfaz o começo de todas as câmeras, com o motivo e o nome da fonte |
| W3 | **Cliente WHEP** (`analise/whep.ts`): `RTCPeerConnection` só para receber vídeo, oferta completa depois da coleta ICE (até 2 s, sem trickle), `Authorization: Bearer` com o token, `DELETE` da sessão no fim. Sem dependência nova |
| W4 | **Instante do quadro:** na fonte RTSP, a chegada ao navegador (`receiveTime`), como na G8; nas câmeras do navegador, nada muda. **Revista pela J5 (#250):** o instante da leitura do quadro, nas duas |
| W5 | **Gravação:** o mesmo `MediaRecorder`, com a escolha e a declaração atuais |
| W6 | **Perda da conexão:** sem reconexão automática. ICE caído por mais de 5 s, ou fim da trilha (completada pela Q1 a Q3, #247: também 5 s sem vídeo): o cartão avisa, a captura dessa câmera para, as outras continuam e "Parar" guarda os pontos recebidos. A reconexão, com a renovação do token, fica para depois da medição da 08d |
| W7 | **Aviso:** "O vídeo passa sem criptografia pelo Wi-Fi. Use só uma rede de confiança.", no cadastro e no cartão. O aviso de app sem a M1 (G9) saiu: o backend já recusa endereço sem usuário e senha (B4) |
| W8 | **Rede:** o gateway aceita o ICE também por TCP (`webrtcLocalTCPAddress: :8189` e a porta `127.0.0.1:8189/tcp`), além do UDP |
| W9 | **Celular falso:** `tools/dev/celular-falso.sh` sobe a variante `bluenviron/mediamtx:1.23.0-ffmpeg` (MIT, por digest, só para desenvolvimento, fora do Compose) com uma imagem de teste H.264 sem quadros B e Digest com usuário e senha novos a cada partida. O endereço vai para um arquivo fora do repositório. O `ligar.sh --gateway` aceita `SENPAI_GATEWAY_REDES` do ambiente do processo |
| W10 | **Testes:** Vitest do `whep.ts` e da tela; E2E local com o celular falso, pulado sem `SENPAI_E2E_RTSP_ARQUIVO` (também no CI) |

- **Observado na conferência da rede (W8, 2026-12-24),** com um MediaMTX descartável e o Chrome instalado: o vídeo tocou tanto só com o UDP quanto só com o TCP publicados. O Docker desta máquina roda no WSL em modo NAT, e o `localhost` repassou os dois. O ICE por TCP ficou como alternativa.
- **Observado no E2E local (2026-12-24):**
  - o celular falso, como a única câmera, transmitiu pela tela até o servidor e parou;
  - o gateway puxou o RTSP só quando o navegador pediu, conectou por UDP e fechou o caminho no fim;
  - um endereço fora das redes foi recusado com o nome da fonte, sem o endereço na página;
  - a senha do celular falso e o segredo do gancho não aparecem nos logs do gateway nem da API.
- **Ajuste no E2E:** o teste ficou em `e2e/motor.spec.ts`, e não num arquivo próprio, para usar a mesma conta e o mesmo dojo da luta ao vivo (limite de cadastros por IP). Ele usa só o celular falso, porque no Chrome instalado nesta máquina a câmera falsa do navegador entrega a trilha já encerrada (observado fora do sistema, num script à parte). Os testes do vídeo sintético e da luta ao vivo com a câmera falsa (F08-06b) também falharam com esse Chrome. O Chromium do Playwright não está instalado nesta máquina agora, e esses testes não foram rodados com ele nesta etapa.
- **Limitações:**
  - `SENPAI_GATEWAY_IP` (navegador em outro computador) não funciona com o Docker no WSL em modo NAT. O modo espelhado do WSL ou um portproxy pedem proposta própria;
  - quando a análise chegar ao build (#5), a CSP do sistema vai precisar liberar o endereço do gateway em `connect-src`.

## Medição com um celular real (F08-08d, #241, aprovada em 2026-12-24)

Mede a fonte RTSP com um celular de verdade, sem meta de desempenho e sem mudança no produto. O resultado orienta a proposta de reconexão (W6).

| # | Decisão |
| --- | --- |
| N1 | **Ferramenta** `tools/dev/medir-celular.mjs`, com o Playwright já instalado e o Chrome da máquina, num perfil temporário. A pessoa entra na conta e opera a tela; o script só lê as estatísticas do WebRTC |
| N2 | **Atraso de ponta a ponta:** uma tela de teste alterna entre claro e escuro a cada 2 a 3 s, e o celular a filma. O atraso vai da troca na tela até a troca no vídeo recebido, e inclui câmera, app, Wi-Fi, gateway e navegador |
| N3 | **Quadros e perdas:** recebidos, decodificados e descartados, pacotes perdidos, travamentos e intervalos entre quadros, mais os números que a tela da luta ao vivo mostra |
| N4 | **Rodadas:** 3 de 2 min para o atraso e 1 de 20 min para a estabilidade, além dos 15 min do token de leitura |
| N5 | **Quedas:** Wi-Fi do celular desligado por 3 s e por 30 s, e "Parar" no app |
| N6 | **Privacidade:** só a tela de teste é filmada, sem pessoas; gravação desligada e luta cancelada no fim. O resultado não guarda imagem, endereço, senha nem token |
| N7 | **Registro:** com o modelo do celular, a versão do app e as condições da rede, sem IPs. Os números valem só para esse conjunto |

- **Conferência da ferramenta (2026-12-24),** com o Chrome instalado:
  - `--autoteste`, com 300 ms de atraso acrescentado a um vídeo local: a diferença medida ficou entre 287 e 307 ms em 4 execuções;
  - com o celular falso pelo gateway, uma execução: a rodada foi registrada, e a senha da fonte não apareceu nos dados colhidos;
  - na mesma execução, com o celular falso desligado de uma vez, o aviso de fonte perdida apareceu 10,2 s depois do último quadro. É mais que os 5 s da W6 porque a conexão entre o navegador e o gateway só caiu cerca de 5 s depois do último quadro.
- **Medição com o celular real (2026-12-25):** Motorola Edge 50 Pro, Android 16, app SenpAI Camera sem usuário e senha, em modo release; 1280×720 a 30 fps. Celular e computador no mesmo Wi-Fi de 5 GHz (802.11ac), com sinal forte, e a depuração por Wi-Fi ligada. Uma câmera por luta, sem gravação, no servidor de desenvolvimento.

  | | Rodada 1 | Rodada 2 | Rodada 3 | Rodada longa |
  | --- | --- | --- | --- | --- |
  | Duração do vídeo | 4 min 33 s | cerca de 4 min | cerca de 2 min 25 s | 20 min 48 s |
  | Trocas medidas | 54 | 60 | 55 | 492 |
  | Atraso até a chegada ao navegador, mediana / 95% (ms) | 155 / 188 | 149 / 184 | 154 / 197 | 149 / 186 |
  | Atraso até a exibição, mediana / 95% (ms) | 202 / 230 | 181 / 209 | 188 / 244 | 181 / 216 |
  | Quadros por segundo | 29,1 | cerca de 29,1 | cerca de 29,0 | 29,2 |
  | Quadros descartados pelo navegador | 14 de 8.163 | 13 de 7.227 | 2 de 4.339 | 13 de 37.333 |
  | Pacotes perdidos, do gateway ao navegador | 0 | 0 | 0 | 0 |

  - **Rodada longa:** o vídeo continuou depois dos 15 min do token de leitura. Os quadros por minuto ficaram estáveis, e a mediana acumulada do atraso não subiu. O responsável relatou que o celular, na tomada, não esquentou.
  - **Pausas:** na rodada longa, 48 intervalos entre quadros passaram de 100 ms, e só o do início passou de 500 ms. Eles se concentraram perto dos 15 e dos 20 min, sem causa conhecida.
  - **Fim da fonte:** o aviso de fonte perdida apareceu 10,7 s depois do último quadro na rodada 1, em que o responsável parou o app, e 11,9 s na rodada longa. A W6 previa 5 s. O gateway encerra a sessão assim que a fonte cai, mas o navegador só vê a conexão cair cerca de 5 s depois, e a tela espera mais 5 s. A correção pede proposta própria.
- **Correção da ferramenta (2026-12-25):** ao fechar a conexão, o Chrome entrega um último quadro vazio, sem `receiveTime`, que alongava a duração e distorcia o fps e o tempo do aviso no arquivo final. Agora ele é ignorado, e o `--autoteste` confere isso. Com a câmera simulada, a ferramenta corrigida registrou a rodada, e o aviso de fonte perdida levou 12,6 s. Nos números acima, o efeito já foi descontado: nas rodadas 1 e longa, pelas leituras de antes do fechamento; nas rodadas 2 e 3, por cálculo ("cerca de"). O atraso não era afetado.
- **Não medido:** as quedas de Wi-Fi de 3 s e de 30 s (N5), que ficam para a correção do aviso; mais de uma câmera, outro celular, Wi-Fi fraco e câmera IP real. Os números que a tela mostra (N3), como os quadros com pose, não foram anotados.

## Aviso de câmera perdida (#247, aprovado em 2026-12-25)

Na F08-08d, o aviso levou de 10,7 a 11,9 s com um celular real, porque a espera da tela se somava aos cerca de 5 s que o navegador leva para notar a queda da conexão. Estas decisões completam a W6.

| # | Decisão |
| --- | --- |
| Q1 | **Vigiar a chegada do vídeo**, e não só a conexão: uma vez por segundo, a tela confere no `getStats` se chegaram quadros novos (`analise/whep.ts`) |
| Q2 | **Com 2 s sem quadros,** o cartão mostra, sobre a imagem, "Sem sinal da câmera", um aviso provisório que some se o vídeo voltar |
| Q3 | **Com 5 s sem quadros,** a câmera é dada como perdida, como na W6: a captura dela para, e as outras continuam |
| Q4 | **Sem reconexão automática** por enquanto; ela pede proposta própria |

- **Precisão:** a conferência é de 1 em 1 segundo, e por isso cada aviso pode sair até cerca de 1 s depois do limite. São contadas as conferências, e não o relógio: uma máquina que volta da suspensão não perde a câmera por isso.
- **Conferido com a câmera simulada (2026-12-25), uma execução de cada queda e duas da pausa:**
  - câmera parada por 3 s: "Sem sinal" em 2,4 s, o aviso sumiu em até 1,4 s depois da volta, e a luta seguiu;
  - câmera travada, com a conexão aberta: aviso de perda em 5,9 s;
  - câmera desligada: aviso de perda em 5,4 s (antes, de 10,2 a 12,6 s).
- **Conferido com o celular real (2026-12-25),** o mesmo aparelho e a mesma rede da F08-08d, uma execução de cada (N5):

  | Queda | Aviso de perda, do último quadro | O que o gateway registrou |
  | --- | --- | --- |
  | Wi-Fi do celular desligado por cerca de 3 s | 5,8 s | sem dados do celular por 10 s, e a fonte caiu |
  | Wi-Fi do celular desligado por cerca de 30 s | 5,9 s | sem dados do celular por 10 s, e a fonte caiu |
  | Parar no app | 5,4 s | o celular fechou a conexão |

  - **A queda curta também perdeu a câmera.** O vídeo não voltou nem em 10 s, o limite do gateway. Esperar mais que 5 s na tela não a teria salvado; só a reconexão automática (Q4) resolveria.
  - **Avisos sobre a imagem:** nesse teste, o responsável não viu o "Sem sinal da câmera", que ficava embaixo do vídeo e dos números, por cerca de 3 s. Os dois avisos passaram para cima da imagem. Conferido depois só com a câmera simulada.
  - **Sem explicação:** nas duas quedas de Wi-Fi, a página mostrou cerca de 1 quadro por segundo durante uns 40 s antes da queda, embora o navegador recebesse cerca de 30. O responsável informou que a janela não estava minimizada. Cobrir ou minimizar a janela, ou abrir outra aba, não reproduziu o caso pelo Playwright, que mantém a página como visível; num Chrome comum, a janela escondida zera os quadros (#250), o que também não é o caso visto. Por isso, esses dois tempos têm até 1 s de imprecisão. A luta ao vivo também foi afetada: recebeu 188 e 128 quadros nas duas rodadas. A causa segue em aberto (#249).

## Captura com a janela escondida (#250, aprovada em 2026-12-25)

A investigação da #249 mostrou que a captura parava por completo com a janela coberta, minimizada ou atrás de outra aba: o Chrome deixa de chamar o `requestVideoFrameCallback` de uma página escondida, embora o vídeo continue chegando. Nada avisava. O caso de 1 quadro por segundo não se repetiu, e a causa dele segue na #249.

| # | Decisão |
| --- | --- |
| J1 | **Ler os quadros direto da câmera** (`MediaStreamTrackProcessor`), para RTSP, webcam e USB (`analise/camera.ts`) |
| J2 | **Num navegador sem esse recurso,** a captura de antes continua, e para com a janela escondida |
| J3 | **Na volta,** a tela diz por quantos segundos a janela ficou escondida nesta luta e que a análise pode ter menos quadros. No caso da J2, diz que a captura parou. O aviso fica preso embaixo da tela |
| J4 | **Antes de começar,** uma linha recomenda deixar a janela visível |
| J5 | **Instante do quadro:** o da leitura pela página, nas câmeras RTSP e nas do navegador. O quadro lido direto não traz o instante da captura nem o da chegada |

- **Medido em 2026-12-25,** uma execução, no Chrome 159 comum (sem o Playwright), com o código do produto, uma fonte WebRTC local, uma webcam falsa e dois motores em WebGPU. Quadros por segundo:

  | Janela | Captura de antes | Captura nova | Calculados por motor |
  | --- | --- | --- | --- |
  | Visível | 30 | 30 | 13 a 17 |
  | Coberta | 0 | 30 | 14 a 15 |
  | Minimizada | 0 | 30 | 11 a 14 |
  | Atrás de outra aba | 0 | 30 | 14 a 16 |

  Em execuções anteriores, com um motor, a janela escondida ficou entre 7 e 12. A memória da página não cresceu nos 35 s da medição.
- **Instante da leitura (J5):** com a janela visível, diferiu de 0 a 3 ms da chegada, no RTSP (até 53 ms logo depois de restaurar a janela), e de 0,4 a 0,5 ms da captura, na mediana, em webcams falsas (até 19 ms).
- **Não medido:** o atraso interno de uma webcam real, que passa a entrar no instante do quadro e pode diferir entre modelos; fica para a F08-09, com câmeras reais. Também não foram medidos o celular real com a captura nova, 3 ou 4 câmeras e a janela escondida por mais de alguns segundos.

## Interrupção no meio da luta: a análise (#252, aprovada em 2026-12-25)

Parte A da reconexão automática. Se a câmera cai e volta na mesma transmissão, falta um trecho no meio dos pontos. O motor mede o tempo pela posição do quadro e por um fps só: com a falta, o fps médio cai, os instantes dos golpes erram, e a fusão desalinha.

| # | Decisão |
| --- | --- |
| RC1 | **Interrupção:** mais de 1 s entre dois quadros. É tempo não medido, e o fps sai só dos trechos com imagem |
| RC2 | **Os pontos guardados não mudam, e o resultado mostra a interrupção:** quando e por quanto tempo. O formato ganha o campo opcional `interruptions` (`senpai-schemas` 0.7.0), aprovado em 2026-12-25 |
| RC3 | **Regras de Kendo, limiares e modelo não mudam.** Sem interrupção, o resultado é o mesmo |

- **Como funciona** (`analises/interrupcoes.py`): o rastreamento usa só os quadros recebidos, como antes. Depois dele, cada interrupção vira um trecho sem pose, no ritmo dos trechos com imagem. As contagens de quadros e o progresso continuam só com os recebidos. Vale para a análise da luta e para a fundida, também em vídeos enviados com uma falta assim.
- **No resultado:** `interruptions` traz o início e o fim de cada falta, na análise da luta e, por câmera, na fundida (no tempo do vídeo daquela câmera). O campo só existe quando houve falta; os resultados guardados continuam válidos, sem migração.
- **Na tela e no Markdown exportado:** um aviso como "A câmera ficou sem imagem de 70,0 s a 85,0 s. Golpes nesse trecho não foram medidos.", em segundos, como no player. O golpe com impacto até 0,5 s depois da volta leva a nota "Logo após uma interrupção da câmera"; o veredito não muda. O aviso também sai no resumo, ao fim da análise.
- **Reversão:** reverter o commit; os resultados já gravados com `interruptions` precisam ser refeitos, porque o esquema antigo recusa o campo.
- **Dois limites técnicos, além da RC1:**
  - a falta também precisa passar de três vezes o intervalo mediano; sem isso, uma gravação com menos de 1 quadro por segundo seria toda interrupção;
  - acima de 108 mil posições vazias numa análise (1 h a 30 quadros por segundo), a falta não é tratada, e o cálculo segue como antes. Protege a memória do servidor de um instante absurdo enviado pelo cliente.
- **Medido em 2026-12-25** em 30 lutas sintéticas a 30 quadros por segundo, retirando um trecho do meio. "Fora da falta" são os golpes da luta inteira que não caem no trecho retirado; achado é o golpe a até 60 ms do instante certo:

  | Falta | Golpes fora da falta | Achados antes | Achados agora | A mais antes | A mais agora |
  | --- | --- | --- | --- | --- | --- |
  | 1,5 s | 90 | 70 | 85 | 14 | 6 |
  | 3 s | 63 | 40 | 61 | 17 | 13 |

- **Limite conhecido: golpes a mais junto da falta.** Dos 19 golpes a mais, 16 saíram até 0,35 s depois da volta: em geral, o golpe aconteceu durante a falta, e só o fim do movimento foi visto. Saíram VALIDO 1 (falta de 1,5 s) e 3 (falta de 3 s), os mesmos números de antes. Eles levam a nota na tela. Descartá-los ou mudar o veredito seria mudança de regra e pede decisão própria.
- **Treino:** ficou de fora desta parte, porque a transmissão ao vivo é só de luta; foi tratado depois, na #272. Se os lutadores trocarem de lado durante a falta, Aka e Shiro podem sair trocados, porque o rastreamento segue pela última posição vista; a correção de lados do resultado continua valendo. Nada disso foi medido com lutas reais.
- **Parte B (#253):** a reconexão da câmera na tela, na seção seguinte.

## Reconexão automática da câmera RTSP (#253, aprovada em 2026-12-25)

Parte B. Uma queda curta do Wi-Fi, ou sair do app no celular, deixa de tirar a câmera da luta. Revê a W6 e a Q4. Conta com a M6 da trilha Mobile, finalizada e testada segundo o responsável: o app volta sozinho no mesmo endereço.

| # | Decisão |
| --- | --- |
| RC4 | **Com 5 s sem vídeo,** o cartão mostra "Reconectando à câmera…" sobre a imagem, e a tela tenta logo e de novo 2 s depois de cada falha, por até 2 minutos. Depois, a câmera é dada como perdida |
| RC5 | **Mesma transmissão e mesmo relógio.** As outras câmeras não param, e a falta aparece no resultado (#252) |
| RC6 | **Cada tentativa renova o token de leitura** pela rota existente. O endereço da câmera continua fora da memória da tela; fica só o do gateway. Se a fonte saiu do gateway (reinício ou 2 h), a câmera é dada como perdida na hora |
| RC7 | **Gateway sem resposta, câmera que recusa e tempo esgotado** querem dizer "tente de novo". "Parar" e "Cancelar" funcionam durante a reconexão, e a conexão que chegar tarde é fechada |
| RC8 | **O vídeo gravado dessa câmera termina na primeira queda,** com um aviso no cartão. Os pontos continuam |
| RC9 | **Cada tentativa espera o primeiro vídeo por até 10 s;** a primeira conexão da luta continua com 20 s |

- **Onde:** `analise/reconexao.ts` (tentativas, prazo e cancelamento) e `paginas/analise/ao-vivo.tsx`. Backend sem mudança.
- **Queda enquanto as câmeras abrem:** a reconexão começa junto com a luta.
- **Testado em 2026-12-26 no computador de desenvolvimento,** com o gateway de verdade, uma webcam falsa e o celular falso. Uma execução por situação:

  | Situação | Aviso "Reconectando…" | Resultado |
  | --- | --- | --- |
  | App congelado por 9 s | 5,6 s | voltou 0,1 s depois de religar |
  | Rede fora por 15 s | 6,2 s | voltou 3,9 s depois de religar |
  | App reiniciado | 5,8 s | voltou 4,1 s depois do reinício |
  | Sem volta | 6,6 s | câmera perdida aos 126 s |
  | Gateway reiniciado | não medido | câmera perdida aos 6 s |
  | "Parar" durante a reconexão | — | resultado em 1,9 s |

  A webcam seguiu enviando nas quedas curtas e na queda sem volta. As três quedas curtas apareceram no resultado do celular, e nenhuma no da webcam.
- **Dois defeitos achados nesse teste e corrigidos junto:**
  - o vídeo gravado da fonte RTSP não era guardado, com ou sem queda: o navegador informa os quadros por segundo com mais casas do que a API aceita. Agora vão com 3 casas;
  - o primeiro cálculo do motor na GPU leva cerca de 2 s (1,9 s medidos, contra 40 a 80 ms nos seguintes), e o começo de toda luta saía como interrupção da câmera (#252). Agora cada motor calcula uma imagem vazia em "Preparar o motor".
- **Janela escondida:** num Chrome comum, com a página escondida, a captura religou em menos de 0,2 s com uma fonte WebRTC local. A queda completa com a janela escondida não foi testada.
- **Testado em 2026-12-26 com um celular real** (app SenpAI Camera com a M6, sem usuário e senha, uma câmera, WebGPU), numa luta de 102 s conduzida pelo responsável. A câmera caiu 3 vezes e voltou sozinha nas 3, na mesma transmissão:

  | Queda | Sem imagem no resultado | O que o gateway registrou |
  | --- | --- | --- |
  | 1 | de 20,3 s a 37,2 s | conexão fechada pelo celular; 503 na primeira tentativa |
  | 2 | de 42,1 s a 70,5 s | tempo esgotado (TCP) |
  | 3 | de 78,4 s a 98,4 s | conexão fechada pelo celular; 503 na primeira tentativa |

  Os tempos incluem o período em que o celular ficou fora. Depois de um 503, o gateway conseguiu a imagem 5 a 7 s mais tarde. O resultado não teve interrupção falsa no começo. Nenhum lutador foi acompanhado na imagem: o teste vale para a conexão, e não para a análise.
- **Pendente com o celular real:** a gravação do vídeo e uma queda com a janela do navegador minimizada, que não apareceram nesse teste.
- **Fora:** celular que volta com outro IP e webcam desconectada. Se a imagem voltar com outro tamanho (o celular girado, por exemplo), os quadros dela não entram, como antes.

## Conexão direta com outra câmera (F08-08e, #244, aprovada em 2026-12-25)

Decisões P5 a P8 da [proposta de conexão das câmeras](F08-proposta-celular-na-conta.md). Mudam a decisão 4 do [ADR 0016](adr/0016-gateway-rtsp-webrtc.md), a B4 e a W1.

- **Campos separados:** nome (opcional), IP, porta, caminho, usuário e senha. O endereço inteiro, colado em qualquer campo, é separado neles (`analise/endereco-rtsp.ts`). A tela codifica os símbolos do usuário e da senha.
- **Câmera sem usuário e senha:** usuário e senha são opcionais na tela e no backend, os dois ou nenhum, com um aviso fixo (revista em 2026-12-25, a pedido do responsável: antes, só com uma caixa marcada).
- **Mensagens separadas:**

  | Situação | Motivo | Como a tela sabe |
  | --- | --- | --- |
  | Gateway fora do ar | `whep-indisponivel` | o pedido WHEP não tem resposta |
  | Câmera recusou ou não respondeu | `fonte-sem-resposta` | o gateway responde com erro |
  | Câmera conectada, sem imagem | `sem-video` | nenhuma mídia em 20 s |

- **Medido em 2026-12-25,** com o MediaMTX 1.23.0, câmeras simuladas e o Chrome instalado:
  - senha errada, acesso sem senha a uma câmera que pede, caminho errado, IP sem câmera e porta fechada dão a mesma resposta: 400, depois de cerca de 10 s. A tela não tem como dizer qual foi;
  - a fonte sem usuário e senha, com e sem `?` no caminho, entregou imagem;
  - a câmera em H.265 tocou no Chrome desta máquina. Num navegador sem H.265, o gateway aceita a leitura, mas nenhuma imagem chega. Por isso, a mensagem de "sem imagem" sugere o H.264.
- **E2E local em 2026-12-25** (`e2e/motor.spec.ts`, Chromium do Playwright): a câmera simulada sem usuário e senha, com `?` no caminho, transmitiu da tela ao servidor, e a luta foi cancelada; a com usuário e senha transmitiu e parou; o IP fora da rede foi recusado. A senha e o endereço não apareceram nos logs da API nem do gateway.
- **Câmera simulada:** o `tools/dev/celular-falso.sh` serve também `aberta` (H.264) e `h265`, sem usuário e senha.
- **Não testado:** uma câmera IP real.

## Celular na conta, backend (F08-08f, #256, aprovada em 2026-12-26)

O app SenpAI Camera anuncia o celular na conta, e a luta ao vivo o usa sem ninguém digitar IP, porta e caminho. Segue as decisões P1 a P4 da [proposta de conexão das câmeras](F08-proposta-celular-na-conta.md). Esta etapa não muda a tela: a lista "Seus celulares" é a F08-08g, e o app muda na trilha Mobile (M7 a M9).

| # | Decisão |
| --- | --- |
| CC1 | **O app envia só nome, estado, IP e porta.** O caminho é sempre `/live`, sem usuário e senha. Substitui o endereço completo da proposta original |
| CC2 | **IP novo depois de uma queda:** a renovação do token, que cada tentativa de reconexão já faz (#253), põe o endereço novo no mesmo caminho do gateway. Vale só para o celular na conta |
| CC3 | **Câmera pausada é recusada** (409 `camera-pausada`), com aviso para voltar ao app |
| CC4 | **Opção `--celular` do `ligar.sh`,** desligada por padrão. Liga também o gateway e mostra o comando do adb, sem executá-lo |

- **Rotas** (`api/rotas/cameras.py`): `PUT` e `DELETE /api/v1/me/cameras/{camera_id}`, só pelo app (403 `so-no-app`), e `GET /api/v1/me/cameras`, que nunca devolve o endereço. O `PUT .../fonte-rtsp` aceita `endereco` ou `camera_id`, um dos dois.
- **Só a própria conta:** câmera de outra conta, desligada ou vencida responde `nao-encontrado`.
- **Validade:** o app renova a cada 15 s, e o anúncio vence em 45 s. A câmera também sai da lista quando a sessão do app acaba ou é revogada. A renovação conta como uso da sessão (P3).
- **Limites:** 4 câmeras por conta (409 `limite-cameras`) e cada uma em uma transmissão por vez (409 `camera-em-uso`).
- **Aba fechada:** a transmissão que ficou aberta deixa de segurar a câmera depois de 3 minutos sem quadros. O prazo passa dos 2 minutos da reconexão.
- **Só na memória da API** (`midia/cameras.py`): o endereço não vai para o banco, os logs, a auditoria nem as respostas. Se a API reiniciar, a lista volta em até 15 s. Com mais de um processo da API, será preciso um armazenamento compartilhado.
- **Testado em 2026-12-26 no ambiente local,** além dos testes automáticos: o gateway de verdade, o celular falso sem senha e um script no papel do app (login com MFA, Bearer e anúncio a cada 15 s). Uma execução:
  - a câmera pausada foi recusada, com o aviso na tela; pronta, entrou na luta e apareceu como em uso;
  - o celular caiu e voltou com outro IP. Sem o anúncio do IP novo, a tela seguiu reconectando; depois dele, o vídeo voltou em 8 s, na mesma transmissão;
  - ao sair da conta no app, a câmera sumiu da lista, e o anúncio seguinte recebeu 401;
  - o endereço não apareceu nas respostas conferidas nem no log da API.

  Como a tela ainda não conhece o celular na conta, o teste trocou o endereço digitado pelo `camera_id` no pedido do navegador. **Pendente:** o celular real, depois da parte do app (M7 a M9).

## Seus celulares na luta ao vivo (F08-08g, #258, aprovada em 2026-12-26)

No passo 1 da luta ao vivo, a lista "Seus celulares" mostra os celulares anunciados na conta (F08-08f). A pessoa marca o dela e começa, sem digitar IP, porta e caminho. "Outra câmera (RTSP)" continua para o celular de outra pessoa e para câmeras IP.

| # | Decisão |
| --- | --- |
| GG1 | **Celular marcado que pausa, some ou entra em outra luta antes de começar** continua marcado, com aviso, e bloqueia "Começar a luta ao vivo" até voltar ou ser desmarcado |
| GG2 | **Sem o gateway, ou com o app desligado no servidor, a lista não aparece.** `GET /api/v1/me/cameras` passa a responder 503 `app-desligado` com o modo móvel desligado. Um celular já marcado continua na tela, para poder ser desmarcado |
| GG3 | **Nenhum celular vem marcado** |
| GG4 | **A lista se renova a cada 3 s só na preparação e com a página visível,** para uma aba esquecida não manter a sessão aberta |

- **Onde:** `paginas/analise/celulares.tsx` e `paginas/analise/ao-vivo.tsx`. O celular conta no limite de 4 câmeras; o cartão, a gravação e a reconexão são os mesmos das fontes RTSP.
- **Atraso conhecido:** se o app fechar de repente, o celular some da lista só depois de até 45 s. Uma luta começada nesse intervalo falha com o aviso de que a câmera não respondeu.
- **Testado em 2026-12-26 no ambiente local,** com a tela, o gateway de verdade, uma webcam falsa, o celular falso e um script no papel do app. Uma execução: o celular apareceu em 3,4 s; ao pausar, o começo foi bloqueado em 2,9 s; na luta, ele caiu, voltou com outro IP, e o vídeo retornou 10 s depois do anúncio; desligado no app, sumiu em 3,0 s.
- **Testado em 2026-12-26 com o celular real (08h),** com o app nos itens M7 a M9 (na branch `feat/m7-celular-na-conta`, ainda sem commit) e a API pelo cabo USB (`adb reverse`). Duas lutas de cerca de 98 s, conduzidas pelo responsável:

  | Luta | Quedas que voltaram sozinhas | Tempo sem imagem em cada uma |
  | --- | --- | --- |
  | 1, sem gravação | 3 de 3 | 13, 25 e 28 s |
  | 2, com gravação | 3 de 3 | 18, 31 e 24 s |

  O resultado mostrou as três interrupções de cada luta e nenhuma falsa no começo. Os 35 anúncios do app foram aceitos. O vídeo da luta 2 foi guardado até a primeira queda, e o player parava ali: corrigido na #260. **Não confirmado:** a frase "Em uso na luta" no app e uma queda com o navegador minimizado.

## Player depois do fim do vídeo (#260, aprovada em 2026-12-26)

O vídeo da câmera que caiu termina na primeira queda (RC8), e a análise vai até o fim da luta. O player seguia o vídeo e parava com ele; ir a um instante posterior voltava para o fim do vídeo.

- **Depois do fim do vídeo,** o player continua com o próprio relógio até o fim da luta, com o esqueleto sobre fundo neutro e o aviso "O vídeo gravado terminou aqui". Recuar volta ao vídeo.
- **Numa interrupção,** nada é desenhado, e aparece "Câmera sem imagem". Antes, o último esqueleto ficaria parado na tela.
- **Vídeos completos não mudam:** a troca só acontece se o vídeo acabar mais de 1 s antes da luta. O WebM gravado pelo navegador chega sem a duração, e o player a mede ao abrir, como a grade (#228).
- **Conferido no Chrome em 2026-12-26,** com o gateway de verdade e o celular falso: a luta com queda tocou até o fim, com ida e volta pela linha do tempo; a da webcam, sem queda, tocou inteira.
- **A conferir:** numa de quatro gravações do celular falso, o vídeo ficou 1 s mais curto que o trecho até a queda. Se faltar o começo da gravação, o esqueleto fica até 1 s fora do vídeo nela. A causa não foi investigada.
- **Fora:** gravar também os trechos depois de cada reconexão.

## Orientação do vídeo (#264)

O app SenpAI Camera transmite na posição do celular: 1280×720 deitado, 720×1280 em pé. A posição fica travada durante a transmissão, mas a pessoa pode tocar no botão de girar ou parar e recomeçar. O app não limita a posição: no treino individual, o mais comum será em pé; nas lutas, deitado.

- **Parte A, aviso (aprovada em 2026-12-26):** a pose de uma câmera precisa de uma só medida de imagem, a do primeiro quadro. Se a imagem mudar de tamanho durante a luta ao vivo, os quadros novos não entram, como antes, mas o cartão agora diz isso, sobre a imagem. O aviso some quando a posição do começo volta. Conferido só com testes automáticos.
- **Parte B, medida no treino em pé (pendente):** depende de 3 cenas gravadas em pé e deitado ao mesmo tempo. Só mede; mudar regra, limite ou veredito pede proposta própria e ADR.
- **Medido em 2026-12-26,** em 20 lutas sintéticas (75 golpes), com faixas vazias em cima e embaixo da imagem, e a correção x' = x × (largura/altura) ÷ (16/9), a partir do centro:

  | Formato | Golpes achados hoje | Achados com a correção |
  | --- | --- | --- |
  | 16:9 | 75 | 75, com os mesmos vereditos |
  | 4:3 | 67 | 62 |
  | Quadrado | 65 | 49 |
  | 9:16 (em pé) | 0 | 0 |

  Com a correção, o resultado fica igual ao de uma imagem 16:9 com a pessoa do mesmo tamanho. A proporção é consertada, mas as regras também dependem de quanto a pessoa ocupa da imagem.
- **Na luta, o celular fica deitado:** em pé, a análise não vale.

## Celular na conta pelo Wi-Fi (F08-08i, #262)

Etapas: viabilidade, porta segura, app e teste no Wi-Fi. As decisões WF1 a WF5 estão no adendo de 2026-12-26 do [ADR 0011](adr/0011-autenticacao-cliente-movel.md).

- **Etapa 1, viabilidade (2026-12-26):** com um servidor vazio, o celular real alcançou pelo Wi-Fi uma porta publicada pelo Docker em todas as redes. O Norton não bloqueou. O celular não encontrou o computador pelo nome, em nenhuma das 4 formas testadas.
- **Etapa 2, porta segura (2026-12-26):** `ligar.sh --celular` cria o certificado, abre a porta 8443 e mostra o endereço e o código. Conferido com a porta de verdade:
  - as rotas do app respondem; as outras testadas, o pedido sem o cabeçalho do app, o HTTP sem TLS e o TLS 1.1 são recusados, e também caminhos com `..` e com quebra de linha;
  - o celular real, pelo Wi-Fi, recebeu o certificado certo, aceitou o código certo e recusou um errado (teste com o `curl` do aparelho, sem conta);
  - o código é o mesmo na partida seguinte, e a porta fecha ao ligar sem a opção.
- **Cuidado ao testar no computador:** o Norton troca o certificado nas conexões HTTPS que saem desta máquina. O código visto daqui não serve de conferência; o do celular, sim.
- **Pendente:** a etapa 3, na trilha Mobile (conferir o código na primeira vez e recusar outro certificado), e a 4, o teste do login à luta sem o cabo.

## Vídeo enviado com a janela escondida (#270, aprovado em 2026-12-26)

O mesmo problema da #250, nos vídeos enviados (nova luta, novo treino e análise de um ângulo). Com a página escondida, o navegador deixava de entregar os quadros, mas o vídeo seguia tocando: o trecho escondido ficava fora da análise, sem aviso. Na luta, ele aparecia como câmera sem imagem; no treino, que não trata interrupções, também distorcia o fps médio e os tempos.

| # | Decisão |
| --- | --- |
| VE1 | **Com a página escondida, o processamento pausa;** na volta, retoma do último quadro lido (`analise/fonte-video.ts`) |
| VE2 | **A tela pede para deixar a janela visível** e, na volta, diz por quantos segundos ficou parado |
| VE3 | **Processar com a janela escondida** fica para um estudo próprio |

- **Medido em 2026-12-26** num Chrome comum, com o motor em WebGPU e um vídeo sintético de 24 s, gravado de novo a cada execução. O vídeo já nasce com um buraco de 1,5 s:

  | Caso | Quadros antes | Maior buraco antes | Quadros agora | Maior buraco agora |
  | --- | --- | --- | --- | --- |
  | Sempre visível | 662 e 665 | 1,6 s e 1,5 s | 667 | 1,5 s |
  | Outra aba | 436 | 7,8 s | 658 | 1,6 s |
  | Minimizada | 433 | 8,1 s | 658 | 1,6 s |

  Antes, a janela ficou escondida uma vez, por 8 s; agora, duas vezes, por 8 e 3 s.
- **Análises anteriores** podem ter sido afetadas, se a pessoa trocou de janela durante o processamento. Não há como saber pelos dados guardados; refazer a análise resolve.

## Limite de tempo ao preparar o motor (#268, aprovado em 2026-12-26)

"Preparar o motor" leva de 2 a 4 s nesta máquina, mas uma vez ficou mais de 90 s parado, sem mensagem. A causa não é conhecida; a mudança faz o sistema se recuperar.

| # | Decisão |
| --- | --- |
| MT1 | **30 s por motor,** para abrir o modelo e fazer o primeiro cálculo (`LIMITE_ABERTURA_MS`, em `motor/motor.ts`). O download não conta. Aos 10 s, a tela diz que está demorando |
| MT2 | **O motor preso é encerrado à força.** Ao fechar qualquer motor, o sistema espera 3 s pela resposta e encerra |
| MT3 | **Sem troca automática para a CPU:** ela é bem mais lenta, e a troca passaria despercebida |
| MT4 | **Se só um motor a mais travar,** a luta segue com os que abriram, e as câmeras os dividem |

- **O primeiro cálculo** (#253) passa a fazer parte da abertura em todas as telas, e não só na luta ao vivo.
- **Conferido no Chrome em 2026-12-26,** com motores de verdade presos de propósito: aviso em 10 s, desistência em 31 s com o worker encerrado, e "Tentar de novo" pronto em 2,5 s. Com o segundo motor preso, a luta ficou com um motor para duas câmeras em 32 s.
- **Fora:** um motor que trava no meio da luta.

## Etapas

Cada etapa tem proposta, issue, PR e merge próprios. A proposta de cada uma traz os detalhes (arquivos, contratos, migrações e testes) para aprovação.

| Etapa | Conteúdo | Depende de |
| --- | --- | --- |
| F08-01 | Este plano | — |
| F08-02 | **Fusão:** porte do `MultiCameraFusionEngine` para o `services/ai-engine`, com teste diferencial (tolerância 0, como na F03), modo explícito e testes nos limiares do quórum e da janela | F08-01 |
| F08-03 | **Sessão com vários vídeos (backend):** até 4 vídeos analisados por sessão, cada um com deslocamento e lado próprios; análise por vídeo; migração com downgrade | F08-01 |
| F08-04 | **Sincronia e associação na tela:** reprodução sincronizada na grade, ajuste do deslocamento e correção de Aka e Shiro por vídeo | F08-03 |
| F08-05 | **Análise fundida:** o backend junta as análises dos vídeos com a fusão da F08-02. O resultado traz as evidências de cada câmera e nenhum golpe duplicado. Nova versão do contrato de análise, sem quebrar as análises já gravadas. A correção gera uma análise nova, sem sobrescrever | F08-02, F08-03 |
| F08-06 | **Fontes ao vivo no navegador:** webcam, USB e OBS; pontos por WebSocket com backpressure, reconexão e cancelamento; relógio sincronizado com o servidor | F08-05 |
| F08-07 | **Smartphone como fonte:** incorporada à F08-08, pelo app SenpAI Mobile (II7 revista) | F08-06 |
| F08-08 | **RTSP pelo gateway** (II8, G1 a G10): <ul><li>08a: decisões e ADR 0016;</li><li>08b: gateway no Compose e backend;</li><li>08c: tela da luta ao vivo e E2E local;</li><li>08d: medição com um celular real;</li><li>08e: conexão direta, com ou sem usuário e senha;</li><li>08f a 08i: celular na conta ([proposta](F08-proposta-celular-na-conta.md)).</li></ul> Em paralelo, a trilha Mobile faz os ajustes M1 a M5 no app | F08-06 |
| F08-09 | **Medições e aceite:** testes de 1 a 4 fontes, métricas do gate, relatório de aceite | todas |

## Métricas do gate

Cada métrica é medida e declarada com o número de amostras. Nenhuma tem meta inventada: as tolerâncias são propostas depois da primeira medição, como na F04.

| Métrica | Como mede | Onde |
| --- | --- | --- |
| Erro de sincronia | diferença, em ms, entre o mesmo golpe anotado em dois vídeos depois do deslocamento | conjunto de referência (II1) |
| Erro de associação | proporção de vídeos com Aka e Shiro trocados antes da correção humana, e trocas de identidade dentro de um vídeo | conjunto de referência |
| Duplicação na fusão | golpes que aparecem mais de uma vez no resultado fundido, contra a anotação | conjunto de referência; poses sintéticas nos testes |
| Golpes perdidos e a mais | golpes anotados sem par no resultado e golpes do resultado sem par na anotação | conjunto de referência |
| fps por fonte | quadros com pose por segundo, por fonte e no total | navegadores da F04, de 1 a 4 fontes; celular |
| Latência ao vivo | da captura do quadro até os pontos chegarem ao backend | fontes ao vivo |
| Perda e descarte | quadros descartados pelo backpressure e tempo de volta depois da perda da fonte | fontes ao vivo |

## Testes

- **Unitários e diferenciais:**
  - a fusão contra o legado, com tolerância 0, mais os limiares do quórum (1 a 4 câmeras, três perfis), da janela e do intervalo;
  - o buffer limitado e o descarte.
- **Integração (pytest, PostgreSQL real):**
  - sessão com 1 a 4 vídeos;
  - deslocamento e lado por vídeo;
  - análise fundida;
  - permissões e matriz de autorização;
  - reprocessamento sem sobrescrever.
- **Frontend (Vitest):** grade sincronizada, ajuste do deslocamento, correção de lado, estados das fontes ao vivo (conectando, ao vivo, sem sinal, reconectando, cancelada).
- **E2E (Playwright, Compose):** sessão com vários vídeos sintéticos, sincronia, análise fundida; fonte ao vivo simulada pelo navegador de teste (câmera falsa do Chromium).
- **Manuais, com roteiro:** webcam, USB, câmera virtual do OBS e celular, de 1 a 4 fontes, com o registro do equipamento e do navegador.
- **Cobertura:** mínimo de 80% no backend e no frontend, e cobertura integral das regras da fusão.

## Riscos

- **Desempenho:** com 4 fontes no Chrome e no Edge, a F04 mediu cerca de 2 fps por fonte. Isso pode não bastar para detectar golpes ao vivo. O celular não foi medido.
- **Conjunto de referência:** sem os vídeos da II1, o gate fica condicional, e as métricas de sincronia, associação e duplicação não têm número real.
- **Contrato de análise:** a análise fundida pede uma nova versão. As análises gravadas continuam legíveis.
- **Privacidade:** mais câmeras filmam mais pessoas. Cada vídeo continua com a declaração sobre terceiros e o consentimento do dojo. Os pontos ao vivo seguem as mesmas regras do envio.
- **Relógio:** os relógios dos aparelhos divergem. A sincronia ao vivo usa o relógio do servidor, e o drift é medido, não presumido.

## Fora da F08

| Assunto | Onde |
| --- | --- |
| Alinhamento automático por áudio ou por movimento | proposta própria (II4) |
| Gateway na nuvem e celular enviando o vídeo (G1) | proposta própria |
| Página da fonte no navegador do celular, inclusive para o iPhone (II7 revista) | proposta própria |
| Mudança no quórum, na janela ou no intervalo da fusão | proposta própria (II3) |
| Reconhecimento facial | não entra |
| Inferência no servidor | não entra (ADR 0006) |
| Laboratório de IA, datasets e retreinamento | F09 |
