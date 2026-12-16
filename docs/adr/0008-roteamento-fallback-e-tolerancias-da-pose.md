# ADR 0008: roteamento do motor no navegador, fallback e tolerâncias da pose

- **Situação:** aceita (decisões E1 a E6 aprovadas pelo responsável em 2026-12-14)
- **Data:** 2026-12-14
- **Decisão de:** responsável pelo produto.
- **Issue:** #78 (F04-06), dentro da #68 (F04).

## Contexto

Pelo [ADR 0006](0006-inferencia-somente-no-navegador.md), a pose roda só no navegador, com WebGPU e fallback para CPU (WebAssembly). O gate da F04 (AC-02/06/08) pede um ADR sobre o roteamento e os critérios de fallback, com tolerâncias aprovadas e limitações explícitas.

A F04-05 mediu, em 2026-12-14, numa máquina só (Windows 11, RTX 4050 e AMD integrada), em Chrome 159, Edge 159 e Firefox 162. Os números e os achados B1 a B8 estão em [F04-poc-navegador.md](../F04-poc-navegador.md). Os que pesam nesta decisão:

- **Equivalência (B1, B8):** a pose do navegador, em WebGPU e em CPU, ficou igual à do ONNX em Python, com o mesmo número de pessoas em todos os quadros e até 0,0004 px nos pontos e nas caixas e 0,000003 na confiança.
- **Operadores (P7):** com o WebGPU, 57 dos 442 nós rodam na CPU, todos de cálculo de formato. A pose continua equivalente.
- **Modo mais rápido depende do navegador (B2, B4):** no Chrome e no Edge, o WebGPU foi mais rápido que a CPU; no Firefox, a CPU foi mais rápida (8,19 contra 4,98 fps).
- **Cópia do quadro (B3):** no Chrome e no Edge, a cópia do quadro 1080p na thread principal custa de 124 a 142 ms e limita o fps. Reduzir o quadro na captura multiplicou o fps no WebGPU por 2,2 a 3,3, mas muda os pixels.
- **Várias fontes (B5):** um Web Worker por fonte nunca foi pior que um worker compartilhado.
- **Perda do dispositivo:** nos 12 cenários, todas as fontes passaram para a CPU e continuaram; o primeiro quadro na CPU veio de 0,21 a 1,96 s depois da perda.

## Decisões

### E1. Escolha do modo: seleção automática por calibração

- Ao iniciar, o motor roda alguns quadros em WebGPU e em CPU e fica com o modo mais rápido.
- A tela mostra o modo em uso e o motivo da escolha.
- Uma tabela fixa por navegador não foi adotada: as medidas valem só para a máquina de desenvolvimento.
- A calibração é implementada na fase do frontend, com proposta própria. Ela pode reaproveitar o teste do equipamento do cliente (#74).

### E2. Critérios de fallback

| Situação | O que o motor faz |
| --- | --- |
| Navegador sem WebGPU | Usa a CPU e informa o motivo |
| O modelo não abre no WebGPU | Usa a CPU e informa o motivo |
| Perda do dispositivo WebGPU | Emite a perda e o fallback, passa para a CPU antes do próximo quadro e marca cada quadro seguinte com `runtime: "cpu"` |
| Falha na CPU | Fica em `failed`; cada chamada devolve o erro, visível na tela |
| Erro de inferência | Chega como erro, com o modo, sem troca silenciosa |

- Depois de uma perda do dispositivo, o motor não volta sozinho ao WebGPU na mesma sessão.
- A CPU pedida explicitamente não conta como fallback.
- Um quadro que já estava em execução no WebGPU quando a perda chegou pode sair com `runtime: "webgpu"`. É o modo real em que ele rodou.

### E3. Várias fontes: um Web Worker por fonte

Cada fonte tem um worker com sessão própria do ONNX Runtime. O worker compartilhado, com a fila do motor, não é usado no produto.

### E4. Captura reduzida

- Fica registrada como direção: reduzir o quadro antes da cópia na thread principal.
- Mudar o produto exige proposta própria, com teste de equivalência e nova referência, porque os pixels de entrada mudam.
- Até lá, o pré-processamento continua igual ao do `ai-engine`.

### E5. Tolerâncias da pose

Valem para a comparação do navegador com o ONNX em Python e do WebGPU com a CPU, nos mesmos quadros e parâmetros. Quem confere é `tools/model/compare_browser.py`.

| Medida | Tolerância | Maior diferença medida (F04-05) |
| --- | --- | --- |
| Número de pessoas | igual em cada quadro | igual em todos |
| Coordenadas dos 17 pontos | até 0,01 px, no quadro original | 0,0003 px |
| Caixa | até 0,01 px | 0,0004 px |
| Confiança dos pontos | até 0,0001 | 0,000003 |
| Score da pessoa | até 0,0001 | 0,000002 |

- **Folga:** cerca de 25 vezes a maior diferença medida, para outras GPUs, drivers e versões do ONNX Runtime.
- **Fora da tolerância:** o resultado é registrado como divergência e vai ao responsável. A tolerância não é ampliada sem aprovação.
- **Cadeia de equivalência:** PyTorch como o `ai-engine` roda × ONNX em Python (F04-02, até 0,0003 px) × navegador (F04-05). O legado não serve de oráculo para a pose, porque roda outro modelo (decisão D1, achado A1). As camadas sobre os pontos continuam com as tolerâncias do [ADR 0004](0004-aceite-condicional-f03-e-tolerancias.md).

### E6. Limitações explícitas

- **Uma máquina só:** Windows 11, RTX 4050 e AMD integrada. Linux e macOS não foram testados.
- **Quatro câmeras:** testadas só nesta máquina, com vídeo local 1080p. No Chrome e no Edge, cada fonte ficou com cerca de 1,6 a 2,2 fps. Nada é afirmado sobre quatro câmeras em outro equipamento.
- **Desempenho mínimo:** não definido. É decisão do responsável, na #74.
- **Qualidade da pose em Kendo:** não medida. Depende do clipe da D2 (#24).
- **Formato variável:** só a resolução 1080p foi medida no benchmark; o custo de trocar o formato de entrada não foi isolado (B7).
- **Licença:** o lançamento continua bloqueado pela #5 (decisão D3).

## Consequências

- O motor (`packages/browser-engine/src`) já cumpre E2 e E3; não muda nesta decisão.
- E1 e E4 entram no produto só com propostas próprias.
- O CI passa a rodar o motor do navegador e os testes de `tools/model` (F04-06).
- O `compare_browser.py` ainda não aplica E5 de forma automática: ele mostra as diferenças, e a conferência contra a tolerância é feita na leitura. Automatizar exige proposta própria.

## Rollback

Reverter este ADR volta a deixar as tolerâncias da pose sem aprovação, e o gate AC-06 da F04 fica pendente.
