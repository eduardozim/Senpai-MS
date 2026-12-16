# Relatório de aceite da Fase 04: POC de pose no navegador

- **Data:** 2026-12-14
- **Issues:** #68 (F04), com as etapas #71 (F04-03), #73 (F04-04), #76 (F04-05) e #78 (F04-06)
- **Situação:** **aceita** pelo responsável em 2026-12-14, com as pendências da seção 8 transferidas (seção 12)

Este relatório segue o "Modelo de aceite da fase" do [ROADMAP](ROADMAP.md). Neste documento:
- **Observado** é o que foi executado e medido.
- **Inferido** é o que vem da leitura do código ou da configuração.
- **Pendente** é o que não foi feito.

Os detalhes de cada etapa e os achados P1 a P7, Q1 a Q7 e B1 a B8 estão em [F04-poc-navegador.md](F04-poc-navegador.md). As decisões de roteamento, fallback e tolerâncias estão no [ADR 0008](adr/0008-roteamento-fallback-e-tolerancias-da-pose.md).

## 1. Fase e escopo aprovado

O prompt da fase (`prompts/04_FASE_POC_HIBRIDO.md`) pede:
- exportar o modelo para ONNX e validar operadores, pré e pós-processamento e precisão;
- comparar os modos com os mesmos quadros e parâmetros;
- avaliar o custo de envio dos pontos, os limites do navegador e o worker;
- propor a seleção automática do modo e sinalizar fallback e falha sem mascarar;
- testar concorrência progressiva, perda de contexto e compatibilidade por navegador e sistema.

Entregáveis: POC reproduzível, matriz de compatibilidade, benchmark e ADR sobre roteamento e critérios de fallback. Gate: AC-02/06/08, com equivalência e desempenho medidos, limitações explícitas e nada afirmado sobre quatro câmeras sem teste.

Pelo [ADR 0006](adr/0006-inferencia-somente-no-navegador.md), a comparação WebGPU × CUDA passou a ser **WebGPU × CPU (WebAssembly)**, as duas no navegador.

## 2. Alterações autorizadas

| Etapa | Conteúdo | PR e merge |
| --- | --- | --- |
| F04-01 | Plano, protocolos e decisões D1 a D3 | #69, `ae4ce86` |
| F04-02 | YOLO26 em ONNX, validado contra o PyTorch em CPU | #70, `7020ee5` |
| F04-03 | Motor de pose no navegador (`packages/browser-engine`), com WebGPU e fallback para CPU | #72, `c7af77d` (issue #71) |
| F04-04 | Página da POC, escolha da GPU e perda do dispositivo durante a inferência | #75, `9ef81ab` (issue #73) |
| F04-05 | Página de benchmark, `compare_browser.py`, rodadas em três navegadores e matriz de compatibilidade | #77, `5f3100d` (issue #76) |
| F04-06 | ADR 0008, jobs de Node e de `tools/model` no CI e este relatório | PR desta etapa (issue #78) |

## 3. Evidências (observado)

### 3.1 Ambiente

- **Máquina:** notebook com Windows 11, 16 threads lógicas, RTX 4050 Laptop e AMD integrada (`amd/rdna-3`).
- **Navegadores:** Chrome 159, Edge 159 e Firefox 162.
- **Node.js:** 26.15.0; ONNX Runtime Web 1.31.1; ONNX Runtime em Python 1.32.0.
- **Modelo:** `yolo26n-pose.onnx`, SHA-256 `548425b9…dea8`, fora do Git (decisão D3).

### 3.2 Equivalência

| Comparação | Etapa | Pessoas | Pontos, máx. | Confiança, máx. |
| --- | --- | --- | --- | --- |
| PyTorch em CPU (como o `ai-engine` roda) × ONNX em Python | F04-02 | iguais em 8 quadros | 0,0003 px | 0,000003 |
| ONNX em Python × motor em CPU no Node | F04-03 | iguais em 4 quadros | 0,0003 px | 0,0000016 |
| ONNX em Python × WebGPU, nos três navegadores e nas duas GPUs | F04-05 | iguais em 4 quadros | 0,0002 px | 0,000003 |
| ONNX em Python × CPU no navegador | F04-05 | iguais | 0,0002 px | 0,000002 |
| WebGPU × CPU no navegador | F04-05 | iguais | 0,0003 px | 0,000003 |

Todas dentro das tolerâncias aprovadas no ADR 0008 (0,01 px e 0,0001).

### 3.3 Desempenho (uma fonte, vídeo 1080p, 5 repetições de 30 s)

| Navegador e GPU | WebGPU, fps | CPU, fps | Inferência WebGPU, p50 |
| --- | --- | --- | --- |
| Chrome, RTX | 5,24 ± 0,22 | 4,26 ± 0,08 | 37,7 ms |
| Chrome, AMD | 4,76 ± 0,06 | 4,38 ± 0,28 | 46,9 ms |
| Edge, RTX | 4,64 ± 0,24 | 4,05 ± 0,30 | 41,5 ms |
| Firefox | 4,98 ± 0,03 | 8,19 ± 0,04 | 118,4 ms |

- **Tamanho do `pose.v1`:** cerca de 12,6 mil bytes por quadro no Chrome e no Edge e 10,9 mil no Firefox (p50). É o custo de envio dos pontos ao backend.
- **Captura reduzida (só medida, D8):** de 10,4 a 15,3 fps no WebGPU do Chrome e do Edge.

### 3.4 Concorrência (1 a 4 fontes)

- **Chrome e Edge:** de 7 a 8,5 fps no total, com um worker por fonte ou com o worker compartilhado; com 4 fontes, de 1,6 a 2,2 fps por fonte.
- **Firefox:** com um worker por fonte, até 21,8 fps no total com 4 fontes no WebGPU.
- **Escolha:** um worker por fonte nunca foi pior (B5); adotado no ADR 0008 (E3).

### 3.5 Perda do dispositivo e fallback

- **12 cenários:** 1 fonte, 4 no worker compartilhado e 4 com um worker por fonte, em 4 rodadas.
- **Resultado:** todas as fontes passaram para a CPU e continuaram; o primeiro quadro na CPU veio de 0,21 a 1,96 s depois da perda.
- **Erros:** de 0 a 2 por fonte, entregues como erro, sem troca silenciosa.

### 3.6 Testes e CI

| Onde | Resultado |
| --- | --- |
| `packages/browser-engine` (Vitest), local, 2026-12-14 | 185 aprovados e 1 pulado (o do modelo real, sem a referência local); `tsc`, ESLint e Prettier sem erros; build das páginas sem erros |
| `tools/model` (pytest), local, no `.venv-baseline` | 67 aprovados |
| CI no GitHub, a partir da F04-06 | três jobs: o Python da F02, o do motor do navegador e o de `tools/model` (resultado no PR desta etapa) |
| `npm audit`, local (F04-03 e F04-04) | 0 vulnerabilidades |

## 4. Cobertura

| Onde | Linhas | Ramos |
| --- | --- | --- |
| `packages/browser-engine` (mínimo de 80%) | 100% | 97,97% |
| `tools/model/compare_browser.py` | 99% (só falta o `__main__`) | — |
| `tools/model/onnx_pose.py` | 100% | 100% |

A F04 não mudou o código Python dos pacotes e serviços (`kendo-rules`, `schemas`, `video-engine` e `ai-engine`); a cobertura deles continua a da F02 e da F03.

## 5. Testes não realizados e motivo

- **Linux e macOS:** sem máquina disponível.
- **Outros equipamentos:** só uma máquina; o teste no equipamento do cliente é a #74.
- **Qualidade da pose em Kendo:** não há vídeo de Kendo autorizado (#24, decisão D2).
- **Equivalência com o legado na pose:** o legado roda outro modelo (achado A1), então não serve de oráculo (D1). A cadeia de equivalência é PyTorch × ONNX × navegador (ADR 0008, E5).
- **Fontes do AC-02:** RTSP, OBS, WebRTC, smartphone, reconexão e backpressure dependem do streaming (F08). Na POC foram testados arquivo de vídeo, imagem e webcam.
- **Custo de formato variável:** não isolado (B7).
- **VRAM no navegador:** não é medida com precisão e não foi presumida.

## 6. Plano de capacidade (valores medidos)

| Recurso | Valor | Fonte |
| --- | --- | --- |
| Uma fonte 1080p, quadro inteiro | de 4,0 a 8,2 fps, conforme o navegador e o modo | F04-05 |
| Uma fonte 1080p, captura reduzida (não adotada) | até 15,3 fps | F04-05, D8 |
| Quatro fontes, Chrome e Edge | de 1,6 a 2,2 fps por fonte | F04-05 |
| Quatro fontes, Firefox, WebGPU, um worker por fonte | de 4,9 a 6,2 fps por fonte | F04-05 |
| Pontos por quadro | de 10,9 a 12,6 mil bytes | F04-05 |
| Troca para a CPU depois da perda | de 0,21 a 1,96 s | F04-05 |

Nenhuma capacidade é prometida para outro equipamento (ADR 0002). O desempenho mínimo aceito é decisão do responsável (#74).

## 7. Riscos

- **Uma máquina só:** os números podem mudar muito em outro equipamento, driver ou versão do navegador.
- **Cópia do quadro no Chrome e no Edge (B3):** limita o fps; a correção (captura reduzida) exige proposta própria (E4).
- **Firefox:** o WebGPU foi mais lento que a CPU, e o navegador não informa a GPU; a calibração (E1) é a resposta proposta.
- **Licença:** o YOLO26 é AGPL-3.0; o lançamento fica bloqueado até a decisão da #5 (D3).
- **Diferença no `pose.v1` entre navegadores:** o tamanho por quadro difere entre o Firefox e o Chromium; não investigado.

## 8. Critérios aceitos e pendentes

| Critério | Situação |
| --- | --- |
| Exportação para ONNX com operadores, pré e pós-processamento e precisão validados | cumprido (F04-02, F04-03) |
| Equivalência medida, com tolerâncias aprovadas (AC-06, parte da pose) | cumprido: dentro do ADR 0008 (E5) |
| Desempenho medido, com repetições | cumprido, numa máquina (F04-05) |
| Concorrência progressiva de 1 a 4 fontes | cumprido, numa máquina; nada afirmado sobre outros equipamentos |
| Perda de contexto sem troca silenciosa | cumprido (F04-04, F04-05) |
| Matriz de compatibilidade | cumprido para Windows 11 (Chrome, Edge e Firefox); Linux e macOS **pendentes**, sem máquina |
| ADR de roteamento e critérios de fallback | cumprido (ADR 0008) |
| Seleção automática do modo (E1) | **pendente:** decidida, implementação no frontend |
| POC reproduzível | cumprido: comandos na seção 12 do SETUP; modelo fora do Git com SHA-256 conferido |
| Qualidade da pose em Kendo e equivalência em vídeo real | **pendente:** #24 |
| Desempenho mínimo aceito | **pendente:** #74 |
| Fontes RTSP, OBS, WebRTC e smartphone (AC-02) | **pendente:** F08 |

## 9. Rollback

- **Cada etapa:** reverter o merge correspondente (seção 2).
- **CI da F04-06:** reverter o commit; os jobs novos não tocam no job Python.
- **Arquivos locais:** o `.onnx`, a referência local e os JSONs das rodadas ficam fora do Git e podem ser apagados sem efeito no repositório.

## 10. Decisão solicitada ao responsável

Aceite da F04, com as pendências da seção 8 transferidas para as issues e fases indicadas.

## 11. Próxima fase proposta

Depois do aceite, propostas próprias, cada uma com aprovação:
- **Pendências do ADR 0006:** remover o código CUDA do `ai-engine`, a imagem CUDA e a GPU do Compose.
- **Fase seguinte do roadmap:** F05, banco de dados e migração do JSON.

## 12. Decisão registrada (2026-12-14)

O responsável deu o **aceite da F04** em 2026-12-14, depois do merge do PR #79 (`55f30ae`).

- **Pendências transferidas:**
  - **Linux e macOS:** não testados, sem máquina disponível.
  - **#24:** qualidade da pose em Kendo e equivalência em vídeo real.
  - **#74:** desempenho mínimo aceito, decisão do responsável.
  - **Frontend:** implementação da calibração do modo (ADR 0008, E1).
  - **F08:** fontes RTSP, OBS, WebRTC e smartphone, reconexão e backpressure (AC-02).
  - **#5:** licença do modelo; o lançamento continua bloqueado (D3).
- **Ações no GitHub:** #78 (F04-06) e #68 (F04) fechadas em 2026-12-14. #71, #73 e #76 já estavam fechadas.
- **Propostas próprias, ainda não aprovadas:** tornar obrigatórios no `main` os jobs `browser-engine` e `ferramentas-modelo`; remover o código CUDA, a imagem CUDA e a GPU do Compose (ADR 0006); seguir para a F05.
