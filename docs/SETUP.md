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

## 5. Contêineres e Kubernetes

Decisões e versões validadas: [ADR 0005](adr/0005-ambiente-local-de-conteineres.md). Evidências: [F02-fundacao.md](F02-fundacao.md).

### Instalação (feita pelo responsável)

1. **Ubuntu 24.04 no D:** (PowerShell como Administrador)
   ```
   wsl --update
   New-Item -ItemType Directory -Force D:\WSL\Ubuntu-24.04
   wsl --install Ubuntu-24.04 --location D:\WSL\Ubuntu-24.04
   ```
   Dentro do Ubuntu: `sudo apt update && sudo apt upgrade -y`.
2. **Limites do WSL:** crie `%USERPROFILE%\.wslconfig` com o conteúdo abaixo e rode `wsl --shutdown`.
   ```
   [wsl2]
   memory=16GB
   processors=8
   swap=8GB
   ```
3. **Docker Desktop** (backend WSL 2), com estes ajustes em *Settings*:
   - *Resources → Advanced → Disk image location*: `D:\Docker`;
   - *Resources → WSL integration*: ligar o `Ubuntu-24.04`.
4. **Kubernetes:** *Settings → Kubernetes → Enable Kubernetes*, tipo kubeadm, 1 nó.

### Verificação (no Ubuntu)

```
nvidia-smi
docker version
docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi
kubectl --kubeconfig /mnt/c/Users/<usuário>/.kube/config get nodes -o wide
```

O terceiro comando deve mostrar a GPU **de dentro do contêiner**. O último deve mostrar o nó `docker-desktop` com estado `Ready`.

### Cuidados

- **Use `docker` e `kubectl` pelo Ubuntu.** No Windows, o Norton troca o certificado do cluster local, e o `kubectl` falha com `x509: certificate signed by unknown authority`. Não desative a verificação de certificados.
- **Não instale:**
  - driver NVIDIA dentro do Ubuntu, porque o WSL usa o driver do Windows;
  - CUDA Toolkit no Windows, porque cada imagem traz o seu;
  - Docker Engine dentro do Ubuntu, porque ele conflita com o Docker Desktop.
- **Espaço:** os discos virtuais ficam no D:. Para ver o uso, rode `docker system df` no Ubuntu.

## 6. Imagem do motor de IA

Arquivos em `infrastructure/docker/ai-engine/`. Contexto de build: a raiz do repositório. O `.dockerignore` deixa entrar só o que o Dockerfile copia.

### Lockfile de Linux

`requirements/engine-py311-linux-cu126.txt` tem as dependências do motor, com hashes, para Linux.
- **Restrição:** usa o lockfile do Windows como restrição, então as versões são as mesmas do ambiente de referência.
- **Para gerar de novo** (na raiz, depois de uma mudança aprovada):
  ```
  uv pip compile requirements\engine.in -c requirements\baseline-py311-win-cu126.txt ^
      --python-version 3.11 --python-platform x86_64-manylinux_2_28 --native-tls ^
      --index-url https://pypi.org/simple --extra-index-url https://download.pytorch.org/whl/cu126 ^
      --index-strategy unsafe-best-match --generate-hashes --no-header -o requirements\engine-py311-linux-cu126.txt
  ```

### Build e execução (no Ubuntu, em `/mnt/d/Projetos/Senpai-MS/Dev`)

```
docker build --target runtime -t senpai/ai-engine:dev      -f infrastructure/docker/ai-engine/Dockerfile .
docker build --target test    -t senpai/ai-engine:dev-test -f infrastructure/docker/ai-engine/Dockerfile .

# teste rápido: YOLO26 em modo estrito, em CUDA, numa imagem de exemplo do Ultralytics
docker run --rm --gpus all -v "$PWD/models/pose/yolo26:/app/models/pose/yolo26:ro" senpai/ai-engine:dev

# suíte dos quatro pacotes, sem os testes contra o legado
docker run --rm --gpus all -v "$PWD/models/pose/yolo26:/app/models/pose/yolo26:ro" senpai/ai-engine:dev-test
```

- **Pesos do modelo:** não entram na imagem. Entram pelo volume somente leitura, e o manifesto e o SHA-256 são conferidos na carga.
- **Sem GPU:** sem `--gpus all`, o teste rápido falha com "CUDA solicitada, mas indisponível. Não há fallback para CPU", que é o comportamento esperado.
- **Espaço em disco:**
  - cada imagem tem cerca de 12 GB, e as duas compartilham as camadas;
  - o cache de build guarda os downloads;
  - o disco virtual do Docker (`D:\Docker`) cresce e não encolhe sozinho;
  - para ver o uso, rode `docker system df`. Limpar o cache (`docker builder prune`) só com autorização.
- **Publicação:** a imagem não é publicada em nenhum registro. As bibliotecas CUDA da NVIDIA têm licença própria, e publicar depende de decisão (#5).

## 7. Docker Compose

O arquivo é `infrastructure/docker/compose.yaml`, com o projeto `senpai`. Os comandos são rodados no Ubuntu, na raiz do repositório.

| Perfil | Serviços | Observação |
|---|---|---|
| `core` | nenhum | backend, banco e armazenamento entram na F05/F06 (ADR 0005) |
| `ai` | `ai-engine-smoke` | YOLO26 em modo estrito, com GPU; termina sozinho |
| `full` | `ai-engine-smoke` | `core` + `ai`; hoje igual ao `ai` |
| `test` | `ai-engine-tests` | suíte dos quatro pacotes, sem os testes contra o legado |

```
F=infrastructure/docker/compose.yaml
docker compose -f $F config --quiet                          # valida o arquivo
docker compose -f $F --profile ai   run --rm ai-engine-smoke
docker compose -f $F --profile test run --rm ai-engine-tests
docker compose -f $F --profile ai --profile test down        # remove a rede criada pelo run
```

- **GPU:** reservada pelo Compose (`deploy.resources.reservations.devices`, driver nvidia, 1 GPU). Rode **um serviço de GPU por vez** (ADR 0002).
- **Modelo:** `models/pose/yolo26` é montado como volume somente leitura. Nenhuma variável secreta é usada.
- **Healthcheck:** ainda não há serviço contínuo. O teste rápido faz esse papel até a API da F06.
- **Build:** `docker compose ... build` gera as mesmas imagens da seção 6.

## 8. Kubernetes local

Os manifests ficam em `infrastructure/kubernetes/`. Os comandos são rodados no Ubuntu, na raiz do repositório, com `KUBECONFIG=/mnt/c/Users/<usuário>/.kube/config`. As imagens da seção 6 precisam estar construídas: o cluster usa o mesmo Docker e não baixa imagens (`imagePullPolicy: Never`).

```
K=infrastructure/kubernetes
M=models/pose/yolo26
kubectl apply -f $K/namespace.yaml -f $K/model-pvc.yaml
kubectl -n senpai-dev wait --for=condition=Ready pod/model-loader --timeout=120s
kubectl -n senpai-dev cp $M/manifest.json   model-loader:/model/manifest.json
kubectl -n senpai-dev cp $M/yolo26n-pose.pt model-loader:/model/yolo26n-pose.pt
kubectl -n senpai-dev delete pod model-loader
kubectl apply -f $K/job-tests-cpu.yaml                       # suíte sem GPU e sem legado
kubectl -n senpai-dev logs -f job/ai-engine-tests-cpu
kubectl delete namespace senpai-dev                          # remove tudo, inclusive os pesos copiados
```

- **GPU:** o Kubernetes não usa GPU: a inferência roda só no navegador (ADR 0006). No Docker Desktop com WSL, a GPU nem chega aos pods (achado E12 em `docs/F02-fundacao.md`).
- **Pesos:** o D: não é visível ao cluster. A cópia vai para um volume local do Docker Desktop. O SHA-256 é conferido na carga do modelo.

## 9. CI (GitHub Actions)

O workflow é `.github/workflows/ci.yml`. Roda em cada PR e em cada push no `main`, sem custo, porque o repositório é público.

- **Ambiente:** `ubuntu-24.04` e Python 3.11.9; ações fixadas por SHA; permissão só de leitura.
- **Dependências:** `requirements/ci-py311-linux.txt`, com hashes. Não inclui torch nem ultralytics (ADR 0006).
- **Passos:** `ruff check .` e `mypy` em cada pacote; depois o pytest um pacote por vez, sem a marca `legacy`. No ai-engine também sem a marca `gpu`.
- **Cobertura:** mínimo de 80% no CI. Os 100% do `pyproject` continuam valendo para a suíte completa no Windows (seção 3).
- **Motor do navegador (F04-06):** job `browser-engine`, com Node.js 26.15.0: `npm ci --ignore-scripts`, `npm run check` (tsc, ESLint, Prettier e Vitest com mínimo de 80%) e `npm run poc:build`. O teste com o modelo real se pula, porque a referência local fica fora do Git.
- **Ferramentas do modelo (F04-06):** job `ferramentas-modelo`, com o mesmo lockfile: pytest de `tools/model/tests`. Os testes que precisam do PyTorch ou do Ultralytics se pulam; sem limite de cobertura, porque `export_onnx.py` e `compare_onnx.py` precisam do modelo.
- **Checks obrigatórios no `main`** (desde 2026-12-14, #81): os três jobs acima, pelo nome e pelo app do GitHub Actions (`app_id` 15368). Ao renomear um job no `ci.yml`, ajuste a regra no mesmo PR, ou os PRs ficam esperando um check que não existe mais. Rollback: `PATCH .../protection/required_status_checks` só com os checks desejados; nunca `DELETE` na proteção, que apagaria também o PR obrigatório.
- **O que o CI não roda:** os testes contra o legado, os testes com GPU, os que precisam do modelo e o `npm audit`, que depende da rede. Eles continuam rodando no Windows.
- **Para gerar o lockfile de novo** (na raiz, depois de uma mudança aprovada):
  ```
  uv pip compile requirements\ci.in -c requirements\baseline-py311-win-cu126.txt ^
      --python-version 3.11 --python-platform x86_64-manylinux_2_28 --native-tls ^
      --index-url https://pypi.org/simple --generate-hashes --no-header -o requirements\ci-py311-linux.txt
  ```

## 10. Variáveis de ambiente

O modelo é o `.env.example`, na raiz, e as regras estão no ADR 0007.

- **Segredos:** o arquivo não tem segredos. Um `.env` local é ignorado pelo Git.
- **Variáveis em uso:** `SENPAI_MODEL_MANIFEST`, `YOLO_CONFIG_DIR` e `YOLO_OFFLINE`. A imagem do motor já as define.
- **Variáveis das próximas fases:** banco e armazenamento aparecem só como comentário, sem valor. Cada uma entra de fato junto com o código que a lê.

## 11. Modelo em ONNX (F04)

Os comandos são rodados na raiz, no `.venv-baseline`. Não baixam nada e não instalam nada.

```
.venv-baseline\Scripts\python.exe tools\model\export_onnx.py
.venv-baseline\Scripts\python.exe tools\model\compare_onnx.py --out <pasta fora do repositório>
.venv-baseline\Scripts\python.exe -m pytest tools\model\tests -p no:cacheprovider -q --rootdir tools\model
```

- **Exportação:** confere os pesos (SHA-256 e arquitetura) e grava `models/pose/yolo26/yolo26n-pose.onnx`, fora do Git. O bloco `exports.onnx` do `manifest.json` guarda o SHA-256, os parâmetros, as versões e os operadores.
- **Comparação:** roda o PyTorch em CPU e o ONNX nos mesmos quadros e para (código 1) se a fidelidade da exportação falhar.
- **Cabeça e entrada:** a exportação usa a cabeça tradicional, com NMS fora do grafo, e entrada dinâmica, com o mesmo letterbox de retângulo mínimo do `ai-engine`. Não use `nms=False` nem entrada fixa: os dois mudam a pose (achados P1 e P3 em `docs/F04-poc-navegador.md`).
- **Nova exportação:** o `.onnx` pode não sair igual bit a bit. Depois de exportar de novo, rode a comparação antes de usar o arquivo.

## 12. Motor de pose no navegador (F04)

Requer o Node.js 26.15.0 LTS. Os comandos são rodados em `packages/browser-engine`.

```
npm ci --ignore-scripts
npm run check
```

- **`npm run check`:** roda a checagem de tipos (`tsc`), o ESLint, o Prettier e o Vitest. A cobertura mínima é de 80%.
- **Casos de referência:** depois de mudar `tools/model/onnx_pose.py`, gere de novo, na raiz e no `.venv-baseline`:
  ```
  .venv-baseline\Scripts\python.exe tools\model\make_ts_fixtures.py
  ```
- **Teste com o modelo real:** só roda se a referência local existir. Para gerá-la, use `make_ts_fixtures.py --with-model`. Ela fica em `packages/browser-engine/tests/fixtures/local/`, fora do Git. O teste roda o `.onnx` em CPU (WebAssembly) no Node e compara com o ONNX em Python.
- **Scripts de instalação:** use sempre `--ignore-scripts`. Os testes passam sem eles; os dois pacotes que têm script estão em `docs/F04-poc-navegador.md`.

### Página da POC (F04-04)

Só para desenvolvimento e só na máquina local: nem a página nem o modelo são publicados (decisão D3).

```
npm run poc
```

1. Abra `http://127.0.0.1:5173` no Chrome. O painel deve mostrar isolamento entre origens `true`.
2. Escolha `models/pose/yolo26/yolo26n-pose.onnx`. A página confere o SHA-256 contra o manifesto antes de abrir o modelo.
3. Escolha o modo, a GPU preferida e as fontes (imagem, vídeo ou webcam). O botão de exportar gera o JSON das medições.
4. Guarde os JSONs fora do repositório: eles têm os pontos do corpo de quem aparece na webcam.

- **Build:** `npm run poc:build` gera `dist/poc/`, que fica fora do Git.
- **Notebook com duas GPUs:** o Chrome pode usar a GPU integrada mesmo com a opção "alto desempenho". Para usar a dedicada:
  1. Abra Configurações → Sistema → Tela → **Elementos gráficos** (em algumas versões, "Gráficos").
  2. Em "Opções personalizadas para aplicativos", adicione `C:\Program Files\Google\Chrome\Application\chrome.exe`.
  3. Em Opções, escolha **Alto desempenho** e salve.
  4. Feche o Chrome por completo e abra de novo. Em `chrome://gpu`, a placa em uso aparece como ACTIVE, e na página a linha "GPU usada" deve mostrar `nvidia`.

  Outra forma: Painel de Controle da NVIDIA → Gerenciar as configurações 3D → Configurações de programa → `chrome.exe` → Processador NVIDIA de alto desempenho. Deixe o notebook na tomada.

### Benchmark (F04-05)

Na mesma página local (`npm run poc`), abra `http://127.0.0.1:5173/bench.html`.

1. Gere a referência local, se ainda não existir (na raiz, no `.venv-baseline`):
   ```
   .venv-baseline\Scripts\python.exe tools\model\make_ts_fixtures.py --with-model
   ```
2. Escolha o `.onnx`, os arquivos de `packages/browser-engine/tests/fixtures/local/` (o `model-reference.json` e os `frame*.rgba`) e um vídeo local.
3. Marque os passos e inicie. Deixe a aba em primeiro plano até o fim e exporte o JSON. Guarde-o fora do repositório.
4. Compare com o ONNX em Python:
   ```
   .venv-baseline\Scripts\python.exe tools\model\compare_browser.py <senpai-bench-*.json> --out <arquivo.md fora do repositório>
   ```
