# Fase 04: POC de pose no navegador

- **Issue:** #68
- **Requisitos:** PR-02, PR-07 e PR-09, ajustados pelo [ADR 0006](adr/0006-inferencia-somente-no-navegador.md)
- **Relatório de aceite:** [F04-relatorio-aceite.md](F04-relatorio-aceite.md); decisões de roteamento, fallback e tolerâncias no [ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md)
- **Gate:** AC-02/06/08, que exige três coisas:
  - equivalência e desempenho medidos;
  - limitações explícitas;
  - não afirmar quatro câmeras sem teste.

O prompt da fase (`prompts/04_FASE_POC_HIBRIDO.md`) compara WebGPU e CUDA. Pelo ADR 0006, a comparação passa a ser **WebGPU × CPU (WebAssembly)**, as duas no navegador, sem inferência no servidor.

## Etapas

| Etapa | Conteúdo | Situação |
| --- | --- | --- |
| F04-01 | Plano, protocolos, decisões D1 a D3 e instalação do Node.js | concluída (PR #69); Node.js 26.15.0 instalado em 2026-12-11 |
| F04-02 | Exportar o YOLO26 para ONNX (`tools/model/export_onnx.py`), fora do Git e com SHA-256 no manifesto. Validar operadores e precisão: ONNX em Python × PyTorch em CPU, nos mesmos quadros | concluída (PR #70) |
| F04-03 | `packages/browser-engine` em TypeScript, num Web Worker: pré-processamento igual ao do Python; ONNX Runtime Web com WebGPU e, sem ele, WebAssembly; pós-processamento no contrato `pose.v1`; modo e motivo do fallback; perda do dispositivo WebGPU tratada sem esconder a falha. Testes no Vitest, com 80% ou mais de cobertura | concluída (PR #72) |
| F04-04 | Página da POC, só para desenvolvimento: imagem, vídeo e webcam; modo, FPS e latência na tela; resultados brutos em JSON; tamanho dos pontos por quadro | concluída (PR #75) |
| F04-05 | Benchmark, equivalência (PyTorch × ONNX × WebGPU × CPU), concorrência de 1 a 4 fontes, perda de contexto e matriz de compatibilidade | concluída (#76): ferramentas (Parte A), rodadas (Parte B) e análise (Parte C) |
| F04-06 | ADR 0008 (roteamento e critérios de fallback, tolerâncias da pose), jobs de Node e de `tools/model` no CI, relatório e aceite | concluída (PR #79); decisões E1 a E6 aprovadas e F04 aceita em 2026-12-14 |

Cada etapa tem proposta e aprovação próprias.

## Decisões do responsável (2026-12-11)

| # | Decisão | Motivo |
| --- | --- | --- |
| D1 | **Referência de precisão:** o YOLO26 no **PyTorch em CPU**, só como ferramenta de desenvolvimento, para validar a exportação para ONNX. Não roda no servidor nem usa CUDA. | O legado roda o "YOLO26" falso (YOLOv8n, achado A1) e não serve de oráculo para a pose. Sem o PyTorch, não há como provar que a exportação preserva o modelo. Esclarece o ADR 0006 sem contrariá-lo. |
| D2 | **Dados de teste:** imagens de exemplo e quadros sintéticos desde já. Depois, um **clipe curto gravado pelo responsável**, com adultos que consentiram, só na máquina local: fora do Git e descartado conforme o [ADR 0003](adr/0003-dados-externos-treino-e-retencao-de-videos.md). | Não há vídeo de Kendo autorizado (#24, F01-03). Sem o clipe, o benchmark mede velocidade, mas não a qualidade da pose em Kendo. |
| D3 | **Licença:** a POC usa o YOLO26 só localmente: nem a página nem o modelo são publicados. **O lançamento fica bloqueado** até a decisão da #5 (licença comercial da Ultralytics ou outro modelo com licença permissiva). | O YOLO26 é AGPL-3.0, e o produto é proprietário. Pelo ADR 0006, os pesos vão para o navegador de cada usuário, o que é distribuição. |

Trocar de modelo continua exigindo aprovação própria.

## Ambiente

- **Node.js:** 26.15.0 LTS, com npm 11.21.3, instalado pelo responsável em 2026-12-11 pelo instalador oficial.
- **Dependências npm:** desde a F04-03, com versão fixa em `packages/browser-engine/package-lock.json`. Licenças na seção da F04-03.
- **Dependências Python** da exportação: `onnx` 1.22.0, `onnxruntime` 1.32.0 (CPU) e `onnxslim` 0.1.99, no lockfile do `.venv-baseline` desde a F04-02 (114 pacotes).
- **Arquivos do modelo:** o `.onnx` e qualquer derivado dos pesos ficam fora do Git, como o `.pt`.

## Exportação para ONNX (F04-02, observado em 2026-12-11)

As ferramentas ficam em `tools/model/`; os comandos estão na seção 11 do SETUP.

| Item | Resultado |
| --- | --- |
| Arquivo | `models/pose/yolo26/yolo26n-pose.onnx`, fora do Git; 12.411.211 bytes; SHA-256 `548425b9…dea8` (bloco `exports.onnx` do `manifest.json`) |
| Exportação | Ultralytics 8.4.230, torch 2.14.1, onnx 1.22.0, onnxslim 0.1.99; CPU, FP32, opset 17, grafo simplificado, **entrada dinâmica** `images` [batch, 3, height, width] (decisão de 2026-12-11, achado P3) |
| Cabeça | tradicional, a mesma da predição no `ai-engine`: saída `output0` [batch, 56, âncoras] (8400 em 640x640, 5040 em 384x640), com o NMS feito fora do grafo (decisão de 2026-12-11, achado P1) |
| Operadores | Add, Cast, Concat, ConstantOfShape, Conv, Div, Expand, Gather, MatMul, MaxPool, Mul, Range, Reshape, Resize, Shape, Sigmoid, Slice, Softmax, Split, Sub, Transpose e Unsqueeze |
| Pré e pós-processamento de referência (`onnx_pose.py`) | 51 testes, 100% de linhas e ramos. Letterbox idêntico ao `LetterBox` do Ultralytics em 9 formatos, nos modos retângulo mínimo e quadrado; NMS idêntico ao `torchvision.ops.nms` em 5 conjuntos de 300 caixas aleatórias |
| Tensor de entrada | idêntico, bit a bit, ao que o Ultralytics entrega ao modelo |

### Comparação com a referência PyTorch em CPU (decisão D1)

Oito quadros: `bus.jpg` e `zidane.jpg`, também em 640x480, 1280x720 e 1920x1080, e um quadro sintético sem pessoas.

| Comparação | Entradas | Pessoas | Pontos (máximo) | Confiança dos pontos (máximo) | Caixas (máximo) |
| --- | --- | --- | --- | --- | --- |
| **rect**: PyTorch como o `ai-engine` roda (`rect=True`) × ONNX com o mesmo letterbox | 640x480, 480x640 e 384x640 | iguais nos 8 quadros (0 a 5 pessoas) | 0,0003 px | 0,000003 | 0,0003 px |
| **square**: os dois com entrada 640x640 (`rect=False`) | 640x640 | iguais nos 8 quadros | 0,00055 px | 0,000003 | 0,0003 px |

As duas passam no critério de parada (mesmo número de pessoas e até 1 px). A comparação **rect** é a que vale para o produto: o ONNX reproduz a pose do `ai-engine`.

Antes da entrada dinâmica, o ONNX com entrada fixa 640x640 comparado ao `ai-engine` divergia até 48 px nos pontos e 0,25 na confiança, e um quadro tinha outra contagem de pessoas (3 × 2 em `zidane.jpg` 640x480). Esse foi o achado P3.

## Achados da exportação

| # | Achado | Situação |
| --- | --- | --- |
| P1 | O YOLO26 tem duas cabeças. A predição do Ultralytics 8.4.230 usa a tradicional, com NMS (`nms=None`, padrão); a exportação com `nms=False` usa a cabeça sem NMS, que muda a pose (até 33 px nos pontos e outra contagem de pessoas). | Decidido em 2026-12-11: o navegador usa a cabeça tradicional e faz o NMS, mantendo a pose do `ai-engine` |
| P2 | O IoU padrão do NMS na predição é 0,5 (`PREDICT_IOU`), não 0,7. | Registro: a referência usa 0,5 |
| P3 | A predição do Ultralytics usa `rect=True` por padrão: o letterbox é o retângulo mínimo, com padding múltiplo de 32. Com entrada fixa de 640x640, o ONNX divergia até 48 px nos pontos e mudava a contagem de pessoas num quadro. | Decidido em 2026-12-11: ONNX com entrada dinâmica e o mesmo letterbox do `ai-engine` (diferença de 0,0003 px) |
| P4 | Sem um pacote, o Ultralytics tenta instalá-lo sozinho na exportação (AutoUpdate). | Bloqueado com `YOLO_AUTOINSTALL=False` e `YOLO_OFFLINE=1` |
| P5 | Os testes de `tools/model/` não rodam no CI: dependem do `.venv-baseline`. | Resolvido na F04-06: job `ferramentas-modelo` no CI, com o lockfile do CI; os testes que precisam do PyTorch ou do Ultralytics se pulam sozinhos. Exigido no merge do `main` desde 2026-12-14 (#81) |
| P6 | A entrada dinâmica acrescenta operadores de formato ao grafo (Shape, Gather, Range, ConstantOfShape, Expand, Cast, Unsqueeze), e o WebGPU pode ser mais lento com formato variável. Na prática, cada câmera tem resolução fixa. | Na F04-04, o grafo abriu e rodou no WebGPU do Chrome em quatro formatos de quadro (742x611, 1280x720, 1920x1080 e 3840x2160), sem troca para a CPU. Na F04-05, o grafo rodou nos três navegadores; o custo do formato variável não foi isolado (achado B7) |
| P7 | Quando o WebGPU não suporta um operador, o ONNX Runtime Web pode rodar só esse pedaço do grafo na CPU, sem erro. O modo informado seria `webgpu`, mas parte da inferência rodaria na CPU. | Conferido na F04-05 (Parte B): 385 nós no WebGPU e 57 na CPU, todos de cálculo de formato, nos quatro navegadores e nas duas GPUs. A pose continua equivalente. Registrar no ADR 0008 |

## Motor do navegador (F04-03, observado em 2026-12-11)

O pacote fica em `packages/browser-engine`; os comandos estão na seção 12 do SETUP.

| Parte | O que faz |
| --- | --- |
| `letterbox.ts`, `resize.ts`, `tensor.ts` | Letterbox de retângulo mínimo, redimensionamento e tensor RGB NCHW /255, iguais a `onnx_pose.py` |
| `nms.ts`, `decode.ts`, `poseFrame.ts` | NMS (IoU 0,5), decode (confiança 0,25, até 1000 pessoas) e `pose.v1`, com as contas em float32 como no numpy |
| `engine.ts` | Escolhe WebGPU ou CPU, informa o modo e o motivo e trata a perda do dispositivo |
| `ortRuntime.ts` | Liga o motor ao ONNX Runtime Web, com um execution provider por sessão (`webgpu` ou `wasm`) |
| `worker.ts`, `workerHandler.ts`, `client.ts`, `protocol.ts` | Web Worker e o cliente que a página usa, com os buffers transferidos sem cópia |

- **Redimensionamento (decisão D4, 2026-12-11):** código próprio, igual ao `cv2.resize` com `INTER_LINEAR` do OpenCV 4.11.
  - Usa pesos em ponto fixo e o arredondamento do caminho vetorizado do OpenCV.
  - Na vertical, o OpenCV mantém o peso e só prende o índice da linha na borda; na horizontal, zera o peso.
  - Resultado: nenhum pixel diferente do cv2 em 53 tamanhos (protótipo em Python), com 1, 3 e 4 canais, e nos casos versionados.
- **Fallback:**
  - **Ao iniciar:** sem WebGPU, ou se o modelo não abre nele, o motor usa a CPU e emite `fallback` com o motivo. A CPU pedida explicitamente não conta como fallback.
  - **Perda do dispositivo:** emite `device-lost` e `fallback`, abre o modelo na CPU antes do próximo quadro, e todo quadro seguinte sai com `runtime: "cpu"`.
  - **Falha na CPU:** o motor fica em `failed` e cada chamada lança o erro, sem nova tentativa.
  - **Erro de inferência:** chega como erro, com o modo, sem troca silenciosa.
- **Casos de referência:**
  - `tools/model/make_ts_fixtures.py` gera `tests/fixtures/reference.json` (176 KB) a partir de `onnx_pose.py` e do cv2, só com dados sintéticos;
  - `tools/model/tests/test_make_ts_fixtures.py` confere que o arquivo versionado continua em dia.
- **Referência do modelo:** `--with-model` grava quadros RGBA e a pose do ONNX em Python em `tests/fixtures/local/`. A pasta é ignorada pelo Git (decisão D3).

**Resultados:**

| Verificação | Resultado |
| --- | --- |
| `tsc`, ESLint (`strictTypeChecked`) e Prettier | sem erros |
| Vitest | 135 testes passaram; cobertura de 100% das linhas, 99,5% das instruções e 96,3% dos ramos |
| Modelo real em CPU (WebAssembly no Node) × ONNX em Python, 4 quadros | mesmas pessoas (4, 2, 3 e 0); pontos com até 0,0003 px de diferença e confiança com até 0,0000016 |
| `tools/model` (pytest) | 56 testes passaram (51 da F04-02 e 5 novos) |
| `npm audit` | 0 vulnerabilidades |

O tempo de inferência medido nesse teste (de 213 a 321 ms por quadro, no Node e com 1 thread) não é benchmark. O benchmark é a F04-05.

**Dependências e licenças** (lockfile):

| Grupo | Pacotes | Licenças |
| --- | --- | --- |
| Vão para o navegador | `onnxruntime-web` 1.31.1 e `onnxruntime-common`, `protobufjs` 7.6.6 (e 9 `@protobufjs/*`), `long`, `flatbuffers`, `guid-typescript`, `platform`, mais os tipos `@types/node` e `undici-types` | MIT, BSD-3-Clause, Apache-2.0 e ISC |
| Só desenvolvimento | 168 pacotes: TypeScript 6.0.3, ESLint 10.16.0, typescript-eslint 8.75.0, Prettier 3.10.2, Vitest 5.1.2 e dependências | MIT (125), Apache-2.0 (15), MPL-2.0 (12, `lightningcss`, que vem com o Vite e não vai para o produto), BSD (8), ISC (6) e BlueOak-1.0.0 (2) |

- **Scripts de instalação:** o `npm install` roda com `--ignore-scripts`. Só dois pacotes têm script: `fsevents`, que é só do macOS e não se instala no Windows, e `protobufjs`, cujo script não é necessário (os testes passam sem ele).
- **TypeScript 6.0.3, não 7:** o typescript-eslint 8.75 aceita TypeScript abaixo da versão 6.1.
- **ONNX Runtime:** a versão web é a 1.31.1; a do Python é a 1.32.0. Na F04-05, a diferença na pose ficou em até 0,0004 px (achado B8).

## Página da POC (F04-04, observado em 2026-12-11)

A página fica em `packages/browser-engine/poc/` e roda só na máquina local (decisão D3); os comandos estão na seção 12 do SETUP.

| Parte | O que faz |
| --- | --- |
| `index.html`, `main.ts` | Abre o `.onnx` escolhido, confere o SHA-256 contra o manifesto e liga o motor num Web Worker. Opções: modo preferido (WebGPU ou CPU), GPU preferida (alto desempenho, baixo consumo ou padrão do navegador), threads da CPU e logs detalhados do ONNX Runtime |
| Fontes | Imagem, vídeo e webcam, com o esqueleto desenhado sobre o quadro. Quadro que chega com o motor ocupado conta como descartado |
| Painel | Fonte, modo, GPU usada, motivo do fallback, FPS, captura, tempo total, pré-processamento, inferência, pós-processamento, tamanho do `pose.v1`, descartes e pessoas |
| Diagnóstico | Botão que destrói o dispositivo WebGPU, para testar a troca para a CPU |
| Exportação | JSON `senpai.poc-report.v1`: ambiente, modelo, motor, eventos, resumo por fonte e modo e cada quadro com o `pose.v1`. Sem imagens, e com nomes genéricos de fonte (`video-1`, `webcam-1`), porque o nome do arquivo pode ter dados pessoais |
| `stats.ts`, `loop.ts`, `report.ts`, `skeleton.ts`, `modelCheck.ts` | Lógica testada no Vitest: percentis, estatísticas por fonte e modo, portão das fontes, relatório, esqueleto e conferência do modelo |

- **Servidor:** Vite em `127.0.0.1:5173`, com isolamento entre origens (COOP e COEP) para o WebAssembly com threads.
- **GPU escolhida:** o motor pede o adaptador com a preferência escolhida e passa esse adaptador ao ONNX Runtime (`env.webgpu.adapter`). A GPU usada é lida do próprio dispositivo (`GPUDevice.adapterInfo`) e vai para o painel, para o relatório e para os parâmetros de cada `pose.v1` (`gpu_preference` e `gpu`).
- **Os JSONs exportados ficam fora do Git:** têm os pontos do corpo do responsável, captados pela webcam.
- **Verificação:** `tsc`, ESLint e Prettier sem erros; Vitest com 170 testes aprovados e 1 pulado (o do modelo real, sem a referência local), com 100% das linhas e 97,25% dos ramos; `npm run poc:build` sem erros; `npm audit` sem vulnerabilidades.

### Rodadas no notebook de desenvolvimento

Windows 11, Chrome 158 e 159, AMD integrada (`amd/rdna-3`) e RTX 4050 (`nvidia/lovelace`). Tempos em ms, p50 / p95.

| Rodada | GPU | Fonte | fps | Captura | Total | Inferência |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | AMD | imagem 742x611 (primeiro quadro, com aquecimento) | — | — | 1.799 | 1.774 |
| 2 | AMD | vídeo 1920x1080 | 4,4 | não medida | 83 / 98 | 73 / 82 |
| 2 | AMD | webcam 1280x720 | 10,4 | não medida | 82 / 103 | 71 / 92 |
| 2 | CPU, depois da perda simulada | webcam e vídeo (misturados, achado Q3) | 7,2 | não medida | 76 / 113 | 66 / 96 |
| 3 | RTX | imagem 742x611 (com aquecimento) | — | — | 2.101 | 2.085 |
| 3 | RTX | vídeo 1920x1080 | 3,8 | não medida | 79 / 108 | 69 / 95 |
| 3 | RTX | webcam 1280x720 | 7,8 | não medida | 87 / 151 | 77 / 139 |
| 4 | RTX | vídeo 1920x1080 (772 quadros) | 9,7 | 14 / 18 | 70 / 84 | 60 / 74 |
| 4 | RTX | webcam 1280x720 (101 quadros) | 8,6 | 6,6 / 10 | 94 / 111 | 84 / 97 |
| 4 | RTX | vídeo 3840x2160 (236 quadros) | 4,7 | 53 / 78 | 79 / 100 | 68 / 87 |

- **Tempo total:** do envio do quadro ao worker até o resultado. A captura (cópia dos pixels na thread principal) vem antes e só é medida desde a rodada 4.
- **Não é benchmark:** uma máquina, rodadas curtas, sem repetição e sem separar o aquecimento. O benchmark é a F04-05.
- **Resumo do JSON:** as latências e o fps de cada fonte cobrem os últimos 300 quadros; os descartes cobrem a fonte inteira.
- **Pose:** todas as rodadas abriram o modelo verificado (SHA-256 `548425b9…dea8`) e produziram `pose.v1` em quatro formatos de quadro. A precisão no navegador não foi comparada nesta etapa: é a F04-05.

### Achados da página

| # | Achado | Situação |
| --- | --- | --- |
| Q1 | Num notebook com duas GPUs, o Chrome usou a AMD integrada mesmo pedindo alto desempenho. A página não consegue listar as GPUs: só pede uma preferência, e o navegador e o Windows decidem. | Contornado na máquina de teste pela configuração do Windows (seção 12 do SETUP): o Chrome passou a usar a RTX. Para o cliente: #74 (BENCH-CLIENTE) |
| Q2 | Na rodada 1, depois da perda simulada do dispositivo, a CPU não processou nenhum quadro (307 descartes): a inferência em andamento no WebGPU nunca terminava. | Corrigido: a inferência corre contra o sinal de perda e falha com o motivo; a sessão antiga é liberada sem bloquear. Na rodada 2, a CPU processou 100 quadros, e a troca veio 0,3 ms depois do evento de perda |
| Q3 | Ao trocar de fonte, o laço de quadros da fonte anterior continuava rodando e gravava quadros com o nome da fonte errada (rodada 2: quadros de `webcam-2` e de `video-2` sob `webcam-1`). Afetava só a página, não o motor nem o `pose.v1`. | Corrigido com o portão das fontes (`loop.ts`). Na rodada 4, com duas trocas de fonte, os 1.109 quadros ficaram cada um na sua fonte, com índices contínuos e tempo sempre crescente |
| Q4 | A cópia do quadro na thread principal cresce com a resolução: 6,6 ms em 720p, 14 ms em 1080p e 53 ms em 4K. Em 4K, ela pesa quase tanto quanto a inferência. | Medido na F04-05 (D8, achados B3 e B4). Mudar o produto exige proposta e teste de equivalência próprios |
| Q5 | Inferido: a RTX 4050 não foi mais rápida que a AMD integrada (inferência de 60 a 84 ms nas duas), e a CPU com WebAssembly ficou perto disso (66 ms). O limite parece ser o custo fixo de cada execução ou a cópia de dados, não o cálculo da GPU. Não medido. | Respondido na F04-05 (achado B2): a RTX é mais rápida; o que limitava era a cópia do quadro |
| Q6 | O vídeo 1080p rendeu de 3,8 a 4,4 fps nas rodadas 2 e 3 e 9,7 fps na rodada 4, com o mesmo tempo total. A causa não foi identificada. Na rodada 4 a inferência da webcam (84 ms) foi mais lenta que a do vídeo (60 ms), com a mesma forma de entrada. | Medido na F04-05 com repetições (achado B6): a variação não se repetiu; a causa continua não identificada |
| Q7 | O resumo ganhava uma linha vazia (`webcam-1 / cpu`, 0 quadros) só por atualizar o painel, e o relatório perdia a GPU usada depois da troca para a CPU. | Corrigido: ler o resumo não cria linha, e o relatório tem `engine.last_gpu` |

## Benchmark (F04-05, executado em 2026-12-14)

### Decisões do responsável (2026-12-11)

| # | Decisão |
| --- | --- |
| D5 | O roteiro roda numa página local, acionada pelo responsável, sem automação de navegador (Playwright) nem dependência nova. Mede o navegador como o cliente o usa, inclusive a GPU escolhida pelo Windows |
| D6 | Várias fontes são medidas de duas formas: um Web Worker com sessão própria por fonte, e um worker só, com a fila do motor. É a base da escolha de arquitetura no ADR 0008 |
| D7 | Desempenho com os vídeos locais já usados na POC. A qualidade da pose em Kendo espera o clipe da D2 (#24) |
| D8 | A captura reduzida (Q4) só é medida, num passo separado, sem mudar o produto. Mudar o pré-processamento exige proposta e teste de equivalência próprios |

### Parte A: ferramentas

| Parte | O que faz |
| --- | --- |
| `poc/bench.html`, `poc/bench.ts` | Página do roteiro: escolhe o modelo (SHA-256 conferido), a referência local e o vídeo; roda os passos e exporta `senpai.bench-report.v1`, sem imagens nem nomes de arquivo |
| `poc/benchProtocol.ts` | Passos, tempos, janelas de medida, repetições, perda do dispositivo, leitura dos logs do ONNX Runtime e validação da referência, testados no Vitest |
| `poc/benchWorker.ts`, `poc/consoleTap.ts` | O mesmo motor de `src/worker.ts`, com o console do worker repassado à página para o P7. O motor (`src/`) não muda |
| `tools/model/compare_browser.py` | Compara a pose do navegador com o ONNX em Python e o WebGPU com a CPU: pessoas pareadas pela caixa, diferença dos pontos e da caixa em px, da confiança e do score. Saída em Markdown |

**Passos do roteiro** (um navegador, cerca de 20 minutos com tudo marcado):

| Passo | Como mede |
| --- | --- |
| Operadores (P7) | Abre o modelo no WebGPU com o log detalhado, roda um quadro e guarda as linhas do console e onde cada parte do grafo ficou |
| Equivalência | Os quadros RGBA da referência local, sem decodificar imagem, em WebGPU e em CPU, depois de um quadro de aquecimento |
| Desempenho | Uma fonte; 5 s de aquecimento descartados e 5 repetições de 30 s; fps por repetição (média e desvio) e percentis sobre todas as amostras |
| Captura reduzida (D8) | Igual ao desempenho, com o quadro reduzido a 640 px no lado maior antes da cópia. Só tempo: os pixels mudam |
| Concorrência (D6) | 1 a 4 fontes com um worker por fonte e 2 a 4 com o worker compartilhado; 5 s de aquecimento e 20 s de medida; fps por fonte e total |
| Perda do dispositivo | 1 fonte, 4 fontes no worker compartilhado e 4 com um worker por fonte; 5 s antes e 10 s depois; quadros antes e depois, primeiro quadro na CPU e erros |

- **fps:** quadros com resultado dividido pela duração da janela, não pelo intervalo entre o primeiro e o último.
- **Quadros descartados:** os que chegam com a fonte ocupada, como na POC.
- **Verificação:** Vitest com 185 testes aprovados e 1 pulado, 100% das linhas e 97,97% dos ramos; `compare_browser.py` com 11 testes no pytest (99% das linhas; só falta o `__main__`) e mypy estrito sem erros; build das duas páginas sem erros.

### Parte B: rodadas (2026-12-14)

Notebook de desenvolvimento: Windows 11, 16 threads lógicas, RTX 4050 (`nvidia/lovelace`) e AMD integrada (`amd/rdna-3`). Modelo verificado (SHA-256 `548425b9…dea8`), ONNX Runtime Web 1.31.1, vídeo local 1920x1080 (D7). Os JSONs ficam fora do Git: têm pontos do corpo.

| Rodada | Navegador | GPU do WebGPU | Situação |
| --- | --- | --- | --- |
| Chrome RTX | Chrome 159 | `nvidia/lovelace` | válida |
| Chrome AMD | Chrome 159 | `amd/rdna-3` | válida |
| Edge RTX | Edge 159 | `nvidia/lovelace` | válida |
| Firefox, 1ª | Firefox 162 | não informada | descartada: o vídeo parou de entregar quadros (passos com 0 quadros e 0 descartes). Inferido: janela oculta ou coberta |
| Firefox, 2ª | Firefox 162 | não informada pelo navegador | válida, com a janela em primeiro plano |

**Equivalência** (observado; 4 quadros da referência: 3 com pessoas e 1 sintético sem pessoas):

| Comparação | Pessoas | Pontos, máx. | Confiança, máx. | Caixa, máx. |
| --- | --- | --- | --- | --- |
| WebGPU × ONNX em Python, nas 4 rodadas | iguais em todos os quadros | 0,0002 px | 0,000003 | 0,0002 px |
| CPU × ONNX em Python, nas 4 rodadas | iguais | 0,0002 px | 0,000002 | 0,0002 px |
| WebGPU × CPU, nas 4 rodadas | iguais | 0,0003 px | 0,000003 | 0,0004 px |

A diferença é de arredondamento em float32; a pose do navegador é a mesma do `ai-engine` nos quatro navegadores e nas duas GPUs. As tolerâncias continuam para o ADR 0008.

**Operadores (P7):** nas 4 rodadas, com o WebGPU, 385 nós ficaram no `JsExecutionProvider` (WebGPU) e 57 no `CPUExecutionProvider`. Os 57 são de cálculo de formato: Gather (18), Concat (11), Unsqueeze (10), Range (6), Cast (6), Mul (3) e ConstantOfShape (3). Inferido: o ONNX Runtime põe na CPU o cálculo de formatos, que é pequeno; as convoluções e a atenção rodam no WebGPU.

**Desempenho, uma fonte** (observado; fps: média ± desvio de 5 repetições de 30 s; tempos p50 em ms):

| Rodada | Modo | fps, quadro inteiro | Captura | Inferência | fps, captura reduzida (D8) | Inferência reduzida |
| --- | --- | --- | --- | --- | --- | --- |
| Chrome RTX | WebGPU | 5,24 ± 0,22 | 124,1 | 37,7 | 15,30 ± 0,22 | 19,5 |
| Chrome RTX | CPU | 4,26 ± 0,08 | 139,2 | 70,3 | 7,68 ± 0,16 | 70,6 |
| Chrome AMD | WebGPU | 4,76 ± 0,06 | 136,0 | 46,9 | 10,38 ± 0,21 | 47,2 |
| Chrome AMD | CPU | 4,38 ± 0,28 | 134,9 | 70,1 | 9,71 ± 0,20 | 70,5 |
| Edge RTX | WebGPU | 4,64 ± 0,24 | 141,3 | 41,5 | 14,81 ± 1,41 | 19,5 |
| Edge RTX | CPU | 4,05 ± 0,30 | 142,3 | 70,7 | 8,03 ± 0,14 | 71,0 |
| Firefox | WebGPU | 4,98 ± 0,03 | 40,6 | 118,4 | 5,54 ± 0,15 | 132,5 |
| Firefox | CPU | 8,19 ± 0,04 | 44,3 | 50,8 | 8,29 | 49,4 |

- Nenhum erro nos passos de desempenho.
- Tamanho do `pose.v1` por quadro (p50): cerca de 12,6 mil bytes no Chrome e no Edge e 10,9 mil no Firefox. A diferença não foi investigada.

**Concorrência** (observado; fps total, somando as fontes; 20 s de medida):

| Rodada | Modo | Um worker por fonte, n = 1 / 2 / 3 / 4 | Worker compartilhado, n = 2 / 3 / 4 |
| --- | --- | --- | --- |
| Chrome RTX | WebGPU | 5,20 / 8,36 / 8,46 / 8,49 | 7,67 / 7,77 / 7,81 |
| Chrome RTX | CPU | 4,10 / 6,26 / 6,41 / 6,71 | 6,38 / 6,50 / 6,19 |
| Chrome AMD | WebGPU | 4,80 / 7,49 / 7,39 / 7,43 | 7,47 / 7,47 / 7,23 |
| Chrome AMD | CPU | 4,25 / 6,89 / 6,88 / 7,03 | 6,83 / 6,83 / 6,93 |
| Edge RTX | WebGPU | 4,77 / 7,11 / 7,14 / 7,11 | 7,09 / 7,41 / 7,35 |
| Edge RTX | CPU | 4,28 / 6,66 / 6,74 / 6,87 | 6,88 / 6,87 / 7,28 |
| Firefox | WebGPU | 4,94 / 10,70 / 17,15 / 21,77 | 10,00 / 9,95 / 10,00 |
| Firefox | CPU | 8,19 / 14,88 / 18,57 / 19,19 | 13,84 / 14,69 / 13,30 |

Com 4 fontes, cada uma fica com cerca de 1,6 a 2,2 fps no Chrome e no Edge e com 4,9 a 6,2 fps no Firefox, no WebGPU com um worker por fonte (observado).

**Perda do dispositivo** (observado; 3 cenários em cada uma das 4 rodadas: 1 fonte, 4 no worker compartilhado e 4 com um worker por fonte):

- Nos 12 cenários, todas as fontes passaram para a CPU e continuaram produzindo quadros.
- Primeiro quadro na CPU depois da perda: de 0,21 a 1,96 s (pior caso: Edge, 4 workers). No Firefox, de 0,22 a 0,59 s.
- De 0 a 2 erros por fonte, entregues como erro, sem troca silenciosa.
- Algumas fontes tiveram 1 quadro com `runtime: "webgpu"` logo depois da perda (Chrome RTX, Edge e Firefox). Inferido: o quadro já estava em execução quando a perda chegou.

### Parte C: análise

| # | Achado | Base |
| --- | --- | --- |
| B1 | A pose do navegador é equivalente à do ONNX em Python, em WebGPU e em CPU, nos três navegadores e nas duas GPUs (até 0,0004 px). | Observado |
| B2 | Q5 respondido: com a cópia fora da conta, a RTX é mais rápida que a AMD integrada (inferência p50 de 37,7 contra 46,9 ms no Chrome; 19,5 contra 47,2 ms com a captura reduzida), e as duas são mais rápidas que a CPU (cerca de 70 ms). | Observado |
| B3 | No Chrome e no Edge, a cópia do quadro 1080p na thread principal (124 a 142 ms) custa mais que a inferência e limita o fps. Com a captura reduzida (D8), o fps no WebGPU sobe de 2,2 a 3,3 vezes. | Observado; o limite pela cópia é inferido |
| B4 | No Firefox, a cópia é barata (41 a 44 ms), mas a inferência no WebGPU é lenta (118 ms) e a CPU é mais rápida que o WebGPU (8,19 contra 4,98 fps). A captura reduzida quase não muda o fps. | Observado |
| B5 | Um worker por fonte nunca foi pior que o worker compartilhado. No Chrome e no Edge, os dois param em 7 a 8,5 fps no total; no Firefox, um worker por fonte chega a 21,8 fps com 4 fontes no WebGPU. | Observado; o limite comum no Chromium (a cópia na thread principal) é inferido |
| B6 | Q6 respondido em parte: com 5 repetições, o fps de uma fonte variou pouco (desvio de 0,03 a 0,30 fps no quadro inteiro). A variação de 3,8 a 9,7 fps na F04-04 não se repetiu. A causa daquela variação não foi identificada. | Observado; causa pendente |
| B7 | P6: o grafo com entrada dinâmica rodou nos três navegadores sem troca para a CPU. Só uma resolução foi medida, então o custo de formato variável não foi isolado. | Observado; custo de formato variável pendente |
| B8 | A versão do ONNX Runtime (Web 1.31.1, Python 1.32.0) não gerou diferença acima de 0,0004 px. | Observado |

**Pendente para o ADR 0008 e o responsável:**

- escolher o modo por navegador (no Firefox, a CPU foi mais rápida que o WebGPU nesta máquina);
- propor a captura reduzida no produto, com proposta e teste de equivalência próprios (D8);
- escolher entre um worker por fonte e o worker compartilhado;
- propor as tolerâncias da pose;
- definir o desempenho mínimo aceito (#74).

Nada aqui vale para outras máquinas: só há uma.

## Protocolo de equivalência (executado na F04-05)

Mesmos quadros e mesmos parâmetros em todos os modos: `imgsz` 640, letterbox e limiar de confiança iguais.

| Comparação | O que mede |
| --- | --- |
| PyTorch em CPU × ONNX em Python | se a exportação preserva o modelo |
| ONNX em Python × WebGPU no navegador | pré e pós-processamento do navegador e precisão do WebGPU |
| WebGPU × CPU (WebAssembly) | diferença entre os dois modos do produto |

- **Métricas:**
  - número de pessoas detectadas;
  - diferença absoluta das coordenadas dos 17 pontos, em pixels e normalizada;
  - diferença de confiança dos pontos;
  - pessoas pareadas pela caixa.
- **Tolerâncias:** não existem para a camada de pose ([ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md) cobre só as camadas sobre os pontos). As da pose foram aprovadas no [ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md) (E5), depois de medidas: mesmo número de pessoas, até 0,01 px nos pontos e na caixa e até 0,0001 na confiança e no score.

## Protocolo de benchmark (executado na F04-05)

Segue o protocolo de `docs/ACCEPTANCE_CRITERIA.md`.

- **O que registrar:**
  - hardware e VRAM real;
  - driver, navegador e versão;
  - ONNX Runtime Web e execution provider;
  - versão e SHA-256 do modelo;
  - resolução e FPS de entrada;
  - número de fontes e duração.
- **O que medir:**
  - FPS efetivo;
  - latência por quadro, p50 e p95;
  - tempo total;
  - quadros perdidos;
  - taxa de erros;
  - tamanho dos pontos por quadro (custo de envio ao backend).
- **Execução:**
  - aquecimento separado das medições;
  - repetições;
  - resultados brutos guardados fora do Git.
  - A VRAM no navegador não é medida com precisão e não é presumida.
- **Concorrência:** progressiva, com 1, 2, 3 e 4 fontes. Nada é afirmado sobre quatro câmeras sem esse teste.
- **Perda de contexto:** simular a perda do dispositivo WebGPU e verificar que o motor informa a falha e o modo seguinte, sem trocar de modo em silêncio.

## Matriz de compatibilidade (F04-05, observada em 2026-12-14)

Uma máquina só: notebook com RTX 4050 e AMD integrada. "Funciona" quer dizer: abriu o modelo, deu pose equivalente à do Python e trocou para a CPU na perda do dispositivo.

| Sistema | Navegador | WebGPU | CPU (WebAssembly) |
| --- | --- | --- | --- |
| Windows 11 | Chrome 159 | funciona, na RTX e na AMD | funciona |
| Windows 11 | Edge 159 | funciona, na RTX; AMD não testada no Edge | funciona |
| Windows 11 | Firefox 162 | funciona; o navegador não informa a GPU; mais lento que a CPU (achado B4) | funciona |
| Linux | — | não testado: sem máquina disponível | não testado |
| macOS | — | não testado: sem máquina disponível | não testado |

## Riscos

- **Operadores:** o ONNX Runtime Web com WebGPU pode não suportar todos os operadores do YOLO26. A limitação fica registrada, e as alternativas vêm em proposta, sem contorno por conta própria.
- **Velocidade em CPU:** o WebAssembly não chegou a tempo real nesta máquina (de 4 a 8 fps com uma fonte 1080p). O mínimo aceito é decisão do responsável (#74).
- **Hardware:** só há uma máquina (Windows, AMD integrada e RTX 4050). A matriz fica limitada a ela.
- **Licença:** ver D3.
