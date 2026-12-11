# Fase 04: POC de pose no navegador (andamento)

- **Issue:** #68
- **Requisitos:** PR-02, PR-07 e PR-09, ajustados pelo [ADR 0006](adr/0006-inferencia-somente-no-navegador.md)
- **Gate:** AC-02/06/08, que exige três coisas:
  - equivalência e desempenho medidos;
  - limitações explícitas;
  - não afirmar quatro câmeras sem teste.

O prompt da fase (`prompts/04_FASE_POC_HIBRIDO.md`) compara WebGPU e CUDA. Pelo ADR 0006, a comparação passa a ser **WebGPU × CPU (WebAssembly)**, as duas no navegador, sem inferência no servidor.

## Etapas

| Etapa | Conteúdo | Situação |
|---|---|---|
| F04-01 | Plano, protocolos, decisões D1 a D3 e instalação do Node.js | concluída (PR #69); Node.js pendente |
| F04-02 | Exportar o YOLO26 para ONNX (`tools/model/export_onnx.py`), fora do Git e com SHA-256 no manifesto. Validar operadores e precisão: ONNX em Python × PyTorch em CPU, nos mesmos quadros | em revisão |
| F04-03 | `packages/browser-engine` em TypeScript, num Web Worker: pré-processamento igual ao do Python; ONNX Runtime Web com WebGPU e, sem ele, WebAssembly; pós-processamento no contrato `pose.v1`; modo e motivo do fallback; perda do dispositivo WebGPU tratada sem esconder a falha. Testes no Vitest, com 80% ou mais de cobertura | proposta pendente |
| F04-04 | Página da POC, só para desenvolvimento: imagem, vídeo e webcam; modo, FPS e latência na tela; resultados brutos em JSON; tamanho dos pontos por quadro | proposta pendente |
| F04-05 | Benchmark, equivalência (PyTorch × ONNX × WebGPU × CPU), concorrência de 1 a 4 fontes, perda de contexto e matriz de compatibilidade | proposta pendente |
| F04-06 | ADR 0008 (roteamento e critérios de fallback, tolerâncias da pose), job de Node no CI, relatório e aceite | proposta pendente |

Cada etapa tem proposta e aprovação próprias.

## Decisões do responsável (2026-12-11)

| # | Decisão | Motivo |
|---|---|---|
| D1 | **Referência de precisão:** o YOLO26 no **PyTorch em CPU**, só como ferramenta de desenvolvimento, para validar a exportação para ONNX. Não roda no servidor nem usa CUDA. | O legado roda o "YOLO26" falso (YOLOv8n, achado A1) e não serve de oráculo para a pose. Sem o PyTorch, não há como provar que a exportação preserva o modelo. Esclarece o ADR 0006 sem contrariá-lo. |
| D2 | **Dados de teste:** imagens de exemplo e quadros sintéticos desde já. Depois, um **clipe curto gravado pelo responsável**, com adultos que consentiram, só na máquina local: fora do Git e descartado conforme o [ADR 0003](adr/0003-dados-externos-treino-e-retencao-de-videos.md). | Não há vídeo de Kendo autorizado (#24, F01-03). Sem o clipe, o benchmark mede velocidade, mas não a qualidade da pose em Kendo. |
| D3 | **Licença:** a POC usa o YOLO26 só localmente: nem a página nem o modelo são publicados. **O lançamento fica bloqueado** até a decisão da #5 (licença comercial da Ultralytics ou outro modelo com licença permissiva). | O YOLO26 é AGPL-3.0, e o produto é proprietário. Pelo ADR 0006, os pesos vão para o navegador de cada usuário, o que é distribuição. |

Trocar de modelo continua exigindo aprovação própria.

## Ambiente

- **Node.js:** ainda não instalado. O responsável instala a versão LTS pelo instalador oficial (nodejs.org). A versão fica registrada aqui quando instalada.
- **Dependências npm:** entram só a partir da F04-03, cada uma com licença registrada e versão fixada no lockfile (`package-lock.json`).
- **Dependências Python** da exportação: `onnx` 1.22.0, `onnxruntime` 1.32.0 (CPU) e `onnxslim` 0.1.99, no lockfile do `.venv-baseline` desde a F04-02 (114 pacotes).
- **Arquivos do modelo:** o `.onnx` e qualquer derivado dos pesos ficam fora do Git, como o `.pt`.

## Exportação para ONNX (F04-02, observado em 2026-12-11)

As ferramentas ficam em `tools/model/`; os comandos estão na seção 11 do SETUP.

| Item | Resultado |
|---|---|
| Arquivo | `models/pose/yolo26/yolo26n-pose.onnx`, fora do Git; 12.411.211 bytes; SHA-256 `548425b9…dea8` (bloco `exports.onnx` do `manifest.json`) |
| Exportação | Ultralytics 8.4.230, torch 2.14.1, onnx 1.22.0, onnxslim 0.1.99; CPU, FP32, opset 17, grafo simplificado, **entrada dinâmica** `images` [batch, 3, height, width] (decisão de 2026-12-11, achado P3) |
| Cabeça | tradicional, a mesma da predição no `ai-engine`: saída `output0` [batch, 56, âncoras] (8400 em 640x640, 5040 em 384x640), com o NMS feito fora do grafo (decisão de 2026-12-11, achado P1) |
| Operadores | Add, Cast, Concat, ConstantOfShape, Conv, Div, Expand, Gather, MatMul, MaxPool, Mul, Range, Reshape, Resize, Shape, Sigmoid, Slice, Softmax, Split, Sub, Transpose e Unsqueeze |
| Pré e pós-processamento de referência (`onnx_pose.py`) | 51 testes, 100% de linhas e ramos. Letterbox idêntico ao `LetterBox` do Ultralytics em 9 formatos, nos modos retângulo mínimo e quadrado; NMS idêntico ao `torchvision.ops.nms` em 5 conjuntos de 300 caixas aleatórias |
| Tensor de entrada | idêntico, bit a bit, ao que o Ultralytics entrega ao modelo |

### Comparação com a referência PyTorch em CPU (decisão D1)

Oito quadros: `bus.jpg` e `zidane.jpg`, também em 640x480, 1280x720 e 1920x1080, e um quadro sintético sem pessoas.

| Comparação | Entradas | Pessoas | Pontos (máximo) | Confiança dos pontos (máximo) | Caixas (máximo) |
|---|---|---|---|---|---|
| **rect**: PyTorch como o `ai-engine` roda (`rect=True`) × ONNX com o mesmo letterbox | 640x480, 480x640 e 384x640 | iguais nos 8 quadros (0 a 5 pessoas) | 0,0003 px | 0,000003 | 0,0003 px |
| **square**: os dois com entrada 640x640 (`rect=False`) | 640x640 | iguais nos 8 quadros | 0,00055 px | 0,000003 | 0,0003 px |

As duas passam no critério de parada (mesmo número de pessoas e até 1 px). A comparação **rect** é a que vale para o produto: o ONNX reproduz a pose do `ai-engine`.

Antes da entrada dinâmica, o ONNX com entrada fixa 640x640 comparado ao `ai-engine` divergia até 48 px nos pontos e 0,25 na confiança, e um quadro tinha outra contagem de pessoas (3 × 2 em `zidane.jpg` 640x480). Esse foi o achado P3.

## Achados da exportação

| # | Achado | Situação |
|---|---|---|
| P1 | O YOLO26 tem duas cabeças. A predição do Ultralytics 8.4.230 usa a tradicional, com NMS (`nms=None`, padrão); a exportação com `nms=False` usa a cabeça sem NMS, que muda a pose (até 33 px nos pontos e outra contagem de pessoas). | Decidido em 2026-12-11: o navegador usa a cabeça tradicional e faz o NMS, mantendo a pose do `ai-engine` |
| P2 | O IoU padrão do NMS na predição é 0,5 (`PREDICT_IOU`), não 0,7. | Registro: a referência usa 0,5 |
| P3 | A predição do Ultralytics usa `rect=True` por padrão: o letterbox é o retângulo mínimo, com padding múltiplo de 32. Com entrada fixa de 640x640, o ONNX divergia até 48 px nos pontos e mudava a contagem de pessoas num quadro. | Decidido em 2026-12-11: ONNX com entrada dinâmica e o mesmo letterbox do `ai-engine` (diferença de 0,0003 px) |
| P4 | Sem um pacote, o Ultralytics tenta instalá-lo sozinho na exportação (AutoUpdate). | Bloqueado com `YOLO_AUTOINSTALL=False` e `YOLO_OFFLINE=1` |
| P5 | Os testes de `tools/model/` não rodam no CI: dependem do `.venv-baseline`. | Avaliar na F04-06, junto com o job de Node |
| P6 | A entrada dinâmica acrescenta operadores de formato ao grafo (Shape, Gather, Range, ConstantOfShape, Expand, Cast, Unsqueeze), e o WebGPU pode ser mais lento com formato variável. Na prática, cada câmera tem resolução fixa. | Verificar suporte na F04-03 e medir na F04-05 |

## Protocolo de equivalência (a executar na F04-05)

Mesmos quadros e mesmos parâmetros em todos os modos: `imgsz` 640, letterbox e limiar de confiança iguais.

| Comparação | O que mede |
|---|---|
| PyTorch em CPU × ONNX em Python | se a exportação preserva o modelo |
| ONNX em Python × WebGPU no navegador | pré e pós-processamento do navegador e precisão do WebGPU |
| WebGPU × CPU (WebAssembly) | diferença entre os dois modos do produto |

- **Métricas:**
  - número de pessoas detectadas;
  - diferença absoluta das coordenadas dos 17 pontos, em pixels e normalizada;
  - diferença de confiança dos pontos;
  - pessoas pareadas pela caixa.
- **Tolerâncias:** não existem para a camada de pose ([ADR 0004](adr/0004-aceite-condicional-f03-e-tolerancias.md) cobre só as camadas sobre os pontos). Elas serão **propostas depois de medidas**, no ADR 0008, e só valem depois de aprovadas.

## Protocolo de benchmark (a executar na F04-05)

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

## Matriz de compatibilidade (a preencher na F04-05)

| Sistema | Navegador | WebGPU | CPU (WebAssembly) |
|---|---|---|---|
| Windows 11 | Chrome | a medir | a medir |
| Windows 11 | Edge | a medir | a medir |
| Windows 11 | Firefox | a medir | a medir |
| Linux | — | não testado: sem máquina disponível | não testado |
| macOS | — | não testado: sem máquina disponível | não testado |

## Riscos

- **Operadores:** o ONNX Runtime Web com WebGPU pode não suportar todos os operadores do YOLO26. A limitação fica registrada, e as alternativas vêm em proposta, sem contorno por conta própria.
- **Velocidade em CPU:** o WebAssembly pode não chegar a tempo real. Será medido e informado.
- **Hardware:** só há uma máquina (Windows, RTX 4050). A matriz fica limitada a ela.
- **Licença:** ver D3.
