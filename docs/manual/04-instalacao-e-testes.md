# 4. Instalação, execução e testes

O procedimento detalhado e os cuidados desta máquina (certificados, espaço em disco) estão em [docs/SETUP.md](../SETUP.md). Este capítulo resume o que é preciso saber.

## 4.1 Requisitos

| Item | Valor de referência |
| --- | --- |
| Sistema operacional | Windows 11. Docker e Linux estão previstos para a F02. |
| Python | 3.11 (testado com 3.11.9) |
| GPU | Não é exigida pelo motor: a pose roda no navegador, com WebGPU quando houver e CPU como reserva (ADR 0006). O `.venv-baseline` ainda usa o PyTorch com CUDA 12.6 por causa do legado. Referência: RTX 4050 Laptop, **6 GB de VRAM** (ADR 0002). |
| RAM | 32 GB na máquina de referência |
| Git e GitHub CLI | Para branches, PRs e issues |

## 4.2 Ambiente Python

```
py -3.11 -m venv .venv-baseline
.venv-baseline\Scripts\python.exe -m pip install --upgrade pip
.venv-baseline\Scripts\python.exe -m pip install --require-hashes ^
    --extra-index-url https://download.pytorch.org/whl/cu126 ^
    -r requirements\baseline-py311-win-cu126.txt
.venv-baseline\Scripts\python.exe -m pip install -e packages\kendo-rules -e packages\schemas -e services\ai-engine -e services\video-engine
```

- Esse é o **único ambiente suportado**.
- Dependência nova ou atualizada exige aprovação. Depois da aprovação, o lockfile é regenerado com hashes (procedimento em SETUP.md).

## 4.3 Modelo de pose

- Os pesos não ficam no Git.
- Baixe `yolo26n-pose.pt` conforme `models/pose/yolo26/MODEL.md`. Os dados de referência estão em `models/pose/yolo26/manifest.json`: SHA-256 `eb3bb826…`, cabeça `Pose26` e licença AGPL-3.0.
- O motor recusa um arquivo com hash ou arquitetura diferente.

## 4.4 Executar

- **Sistema novo:** nesta versão ele é composto por bibliotecas, sem interface própria. O uso é programático; os exemplos estão nos READMEs de cada pacote e nos testes.
- **Legado:**
  ```
  cd legacy\streamlit
  ..\..\.venv-baseline\Scripts\python.exe -m streamlit run app.py
  ```

## 4.5 Testes

| Alvo | Comando (a partir da pasta do componente) | Resultado |
| --- | --- | --- |
| `packages/kendo-rules` | `..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` | 138 aprovados, 100% de linhas e ramos (2026-12-10) |
| `packages/schemas` | idem | 89 aprovados, 100% (2026-12-10) |
| `services/ai-engine` | idem | 1.346 aprovados, 100% (2026-12-14, depois de #83) |
| `services/video-engine` | idem | 53 aprovados, 100% (2026-12-10) |
| Legado (na raiz) | `.venv-baseline\Scripts\python.exe tools\legacy\run_legacy_tests.py` | 581/581 aprovados (2026-12-10) |
| Lint e tipos (em cada componente) | `..\..\.venv-baseline\Scripts\ruff.exe check .` e `..\..\.venv-baseline\Scripts\mypy.exe` | sem achados nos quatro componentes (2026-12-10) |

- **Testes do legado:** nunca rode o `run_tests.py` do legado diretamente, porque ele grava em `data/` (#9).
- **Lint e tipos:** configuração e regras em SETUP.md, seção 3a.
- **Cobertura mínima:** cada pacote novo exige **100%** (`fail_under = 100`). O kit exige no mínimo 80% geral e 100% das regras críticas.
- **Marcadores de teste:**
  - `legacy`: teste diferencial que importa o código legado.

  Para rodar sem esse grupo: `pytest -m "not legacy"`. A marca `gpu` saiu em #83: os testes com o modelo real rodam em CPU, em `tools/model/tests`.

### Tipos de teste usados

| Tipo | Exemplo | Para quê |
| --- | --- | --- |
| Caracterização / diferencial | Mais de 150 mil casos comparando `decide_strike` com o `calibrator.py` legado | Garantir paridade com o legado |
| Unidade | Limites, valores nulos, validação de perfil | Comportamento de cada regra |
| Contrato | Documentos válidos e inválidos contra os JSON Schemas | Evitar quebra entre componentes |
| Modelo real (CPU) | Inferência YOLO26 em imagens de exemplo do Ultralytics, em `tools/model/tests/test_torch_pose.py` | Carregamento estrito e formato `pose.v1` |
| Mutação (manual) | Alterar constantes, como 33,3 ms → 33,0 ms, e verificar que os testes falham | Mostrar que os testes detectam mudança de regra |

### Tolerâncias aprovadas para equivalência

Aprovadas em 2026-12-10 ([ADR 0004](../adr/0004-aceite-condicional-f03-e-tolerancias.md)).

| Camada | Tolerância |
| --- | --- |
| Regras de decisão, rastreamento, golpes, Sonkyō, multimodal, leitura de vídeo, luta de ponta a ponta, treino e diagnóstico | 0 (idêntico; no treino, NaN igual a NaN) |
| Biomecânica | 1e-9 absoluto |
| Coordenadas normalizadas | 1e-6 absoluto |
| ReID | 1e-6 absoluto nos valores float; 0 no resto |

## 4.6 Limitações conhecidas desta versão

- Não há equivalência ponta a ponta em vídeo de Kendo. Faltam vídeos autorizados (#24).
- Docker, Kubernetes e CI não existem ainda (#6).
- Os testes rodam apenas localmente: ainda não há pipeline no GitHub Actions.
