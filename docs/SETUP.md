# Ambiente de desenvolvimento

Ambiente de referência: Windows 11, Python 3.11, GPU NVIDIA com CUDA 12.6.
Validado em 2026-12-08 numa RTX 4050 Laptop com 6 GB de VRAM.

## 1. Ambiente Python: `.venv-baseline`

Este é o único ambiente suportado. O `.venv` antigo está incompleto (só tem o torch; ver #22) e não deve ser usado.

```
py -3.11 -m venv .venv-baseline
.venv-baseline\Scripts\python.exe -m pip install --upgrade pip
.venv-baseline\Scripts\python.exe -m pip install --require-hashes ^
    --extra-index-url https://download.pytorch.org/whl/cu126 ^
    -r requirements\baseline-py311-win-cu126.txt
.venv-baseline\Scripts\python.exe -m pip install -e packages\kendo-rules -e packages\schemas -e services\ai-engine -e services\video-engine
```

- O arquivo `requirements/baseline-py311-win-cu126.txt` fixa versão e hash SHA-256 de todos os pacotes. São 105 pacotes, idênticos ao ambiente que passou nos testes.
- Para regenerar o lockfile depois de uma mudança aprovada de dependência:
  ```
  uv pip freeze --python .venv-baseline\Scripts\python.exe | findstr /v /b "-e pip== senpai-" > freeze.txt
  uv pip compile freeze.txt --python-version 3.11 --python-platform x86_64-pc-windows-msvc --native-tls ^
      --index-url https://pypi.org/simple --extra-index-url https://download.pytorch.org/whl/cu126 ^
      --index-strategy unsafe-best-match --generate-hashes --no-header -o requirements\baseline-py311-win-cu126.txt
  ```

**Cuidados nesta máquina**
- **Certificados:** o antivírus inspeciona o tráfego HTTPS. Por isso, use pip ≥ 26, que já usa o truststore, `uv --native-tls` ou `curl`. Nunca desative a verificação SSL.
- **Pouco espaço no C::** em instalações grandes, use `set PIP_NO_CACHE_DIR=1`.

## 2. Pesos do modelo de pose

Os pesos não ficam no Git. Para baixá-los, siga `models/pose/yolo26/MODEL.md`. O `services/ai-engine` confere o SHA-256 que está em `manifest.json`.

## 3. Testes

| Alvo | Comando (na raiz) |
|---|---|
| Regras de Kendo | `cd packages\kendo-rules && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Contratos | `cd packages\schemas && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Motor de IA | `cd services\ai-engine && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Leitura de vídeo | `cd services\video-engine && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Legado (com proteção) | `.venv-baseline\Scripts\python.exe tools\legacy\run_legacy_tests.py [--coverage]` |

**A suíte do legado só deve rodar pelo `tools/legacy/run_legacy_tests.py`.** Rodar o `run_tests.py` diretamente grava em `data/` (#9). O script faz o seguinte:
- fotografa `data/` e `config/` antes dos testes e restaura o que for alterado depois;
- gera o vídeo demo sintético que dois testes exigem (#20);
- salva o relatório em `D:\Projetos\Senpai-MS\test-runs\`.

## 3a. Lint e tipos

Rode na pasta de cada componente (`packages\kendo-rules`, `packages\schemas`, `services\ai-engine`, `services\video-engine`). A configuração fica no `pyproject.toml` de cada um.

```
..\..\.venv-baseline\Scripts\ruff.exe check .
..\..\.venv-baseline\Scripts\mypy.exe
```

- **ruff 0.17.7:** regras padrão, `target-version = "py311"`, linhas de até 120 caracteres. Só a regra `RUF046` fica desligada: o legado usa `int(round(x))` com escalares do numpy, e tirar o `int()` mudaria o tipo do resultado.
- **mypy 2.4.1:** confere `src/`. No `ai-engine`, o `mypy_path` aponta para os outros pacotes do repositório; `scipy` e `jsonschema` não têm tipos e são ignorados.
- **Rode na pasta do componente.** Rodado da raiz com `--config`, o ruff classifica os imports de outro jeito.
- **`noqa` e `type: ignore`:** cada um tem o código da regra e o motivo. No código transcrito do legado, eles marcam variáveis mortas e `except Exception` amplo, mantidos por fidelidade, e pontos em que o mypy não acompanha uma guarda feita antes.

## 4. GitHub

O backlog fica em GitHub Issues. Para publicar novos itens a partir de `docs/backlog/issues.json`:

```
gh auth login
.venv-baseline\Scripts\python.exe tools\backlog\publish_issues.py           # mostra o que faria
.venv-baseline\Scripts\python.exe tools\backlog\publish_issues.py --apply   # publica
```
