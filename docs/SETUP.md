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
.venv-baseline\Scripts\python.exe -m pip install -e packages\kendo-rules -e packages\schemas -e services\ai-engine -e services\video-engine -e apps\backend
```

- O arquivo `requirements/baseline-py311-win-cu126.txt` fixa versão e hash SHA-256 de todos os pacotes. São 129 pacotes, idênticos ao ambiente que passou nos testes. Na F05-02 (#88) entraram SQLAlchemy, Alembic, Mako, psycopg e psycopg-binary; na F06-02 (#106), FastAPI, Pydantic, pydantic-core, annotated-types, typing-inspection, annotated-doc e opentelemetry-api; na F06-03 (#108), argon2-cffi, argon2-cffi-bindings e pyotp. Nenhum pacote existente mudou de versão até a F06-08a (#124). Nela entraram as ferramentas de segurança: pip-audit, bandit e mais 20 dependências delas, além do pip 26.3, que o pip-api exige. Também subiram o starlette (0.52.1 → 1.10.0, D1) e o setuptools (78.1.0 → 84.1.0, D2), por vulnerabilidades conhecidas ([F06-seguranca.md](F06-seguranca.md)). O SDK da Anthropic (A4b, Senpai_Mobile_Android#4) **não** entra neste ambiente nem no lockfile do CI: ele traz o `httpx2`, que o `TestClient` do Starlette passaria a usar no lugar do `httpx`. Ele fica no extra `[ia]` do backend e no lockfile da imagem da API (`requirements/imagem-py311-linux.txt`). Para rodar o provedor real fora do contêiner (por exemplo, na medição de custo), use um ambiente separado, `.venv-ia`, ignorado pelo Git:
  ```
  py -3.11 -m venv .venv-ia
  .venv-ia\Scripts\python.exe -m pip install --upgrade pip
  .venv-ia\Scripts\python.exe -m pip install --require-hashes --no-deps -r requirements\imagem-py311-linux.txt
  .venv-ia\Scripts\python.exe -m pip install --no-deps -e packages\kendo-rules -e packages\schemas -e services\ai-engine -e services\video-engine -e apps\backend
  ```
  O lockfile é o de Linux; no Windows, troque-o por um gerado com `--python-platform x86_64-pc-windows-msvc` a partir do mesmo `imagem.in`, fora do repositório.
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
| --- | --- |
| Regras de Kendo | `cd packages\kendo-rules && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Contratos | `cd packages\schemas && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Motor de IA | `cd services\ai-engine && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Leitura de vídeo | `cd services\video-engine && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` |
| Backend (banco) | `cd apps\backend && ..\..\.venv-baseline\Scripts\python.exe -m pytest --cov`: os testes `postgres` precisam do banco local (seção 13) e, sem ele, se pulam |
| Legado (com proteção) | `.venv-baseline\Scripts\python.exe tools\legacy\run_legacy_tests.py [--coverage]` |

**A suíte do legado só deve rodar pelo `tools/legacy/run_legacy_tests.py`.** Rodar o `run_tests.py` diretamente grava em `data/` (#9). O script faz o seguinte:
- fotografa `data/` e `config/` antes dos testes e restaura o que for alterado depois;
- gera o vídeo demo sintético que dois testes exigem (#20);
- salva o relatório em `D:\Projetos\Senpai-MS\test-runs\`.

## 3a. Lint e tipos

Rode na pasta de cada componente (`packages\kendo-rules`, `packages\schemas`, `services\ai-engine`, `services\video-engine`, `apps\backend`). A configuração fica no `pyproject.toml` de cada um.

```
..\..\.venv-baseline\Scripts\ruff.exe check .
..\..\.venv-baseline\Scripts\mypy.exe
```

- **ruff 0.17.7:** regras padrão, `target-version = "py311"`, linhas de até 120 caracteres. Só a regra `RUF046` fica desligada: o legado usa `int(round(x))` com escalares do numpy, e tirar o `int()` mudaria o tipo do resultado.
- **mypy 2.4.1:** confere `src/`; no `apps/backend`, em modo `strict`. No `ai-engine`, o `mypy_path` aponta para os outros pacotes do repositório; `scipy` e `jsonschema` não têm tipos e são ignorados.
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
4. **Kubernetes:** *Settings → Kubernetes → Enable Kubernetes*, tipo kubeadm, 1 nó. É opcional: só serve à seção 8. O sistema local não o usa, e ligado ele deixa a partida do Docker mais pesada (#342).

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

- **Sem GPU, sem PyTorch e sem modelo** desde #83: a pose roda só no navegador (ADR 0006). O motor recebe a `pose.v1` pronta.
- **Tamanho:** cerca de 1,2 GB cada imagem (medido em 2026-12-14); antes de #83, com CUDA, eram cerca de 12 GB.
- **Lockfile:** o mesmo do CI, `requirements/ci-py311-linux.txt` (seção 9), com hashes. Ele traz também as ferramentas de teste; um lockfile só de execução pode vir com a API da F06.

### Build e execução (no Ubuntu, em `/mnt/d/Projetos/Senpai-MS/Dev`)

```
docker build --target runtime -t senpai/ai-engine:dev      -f infrastructure/docker/ai-engine/Dockerfile .
docker build --target test    -t senpai/ai-engine:dev-test -f infrastructure/docker/ai-engine/Dockerfile .

# teste rápido: pacotes instalados e uma pose.v1 sintética pelo contrato e pelo adaptador do legado
docker run --rm senpai/ai-engine:dev

# suíte dos quatro pacotes, sem os testes contra o legado
docker run --rm senpai/ai-engine:dev-test
```

- **Espaço em disco:**
  - o cache de build guarda os downloads;
  - o disco virtual do Docker (`D:\Docker`) cresce e não encolhe sozinho;
  - as imagens antigas, com CUDA (cerca de 12 GB), continuam no Docker até uma limpeza autorizada;
  - para ver o uso, rode `docker system df`. Limpar imagens ou o cache (`docker builder prune`) só com autorização.
- **Publicação:** a imagem não é publicada em nenhum registro.

## 7. Docker Compose

O arquivo é `infrastructure/docker/compose.yaml`, com o projeto `senpai`. Os comandos são rodados no Ubuntu, na raiz do repositório.

| Perfil | Serviços | Observação |
| --- | --- | --- |
| `core` | `postgres`, `api` | PostgreSQL 17 local (F05-02, #88; seção 13) e API (F06-02, #106; seção 14). O armazenamento entra na etapa que o usa |
| `ai` | `ai-engine-smoke` | teste rápido do motor, sem GPU e sem modelo; termina sozinho |
| `full` | `postgres`, `api`, `ai-engine-smoke` | `core` + `ai` |
| `test` | `ai-engine-tests` | suíte dos quatro pacotes, sem os testes contra o legado |

```
F=infrastructure/docker/compose.yaml
docker compose -f $F config --quiet                          # valida o arquivo
docker compose -f $F --profile ai   run --rm ai-engine-smoke
docker compose -f $F --profile test run --rm ai-engine-tests
docker compose -f $F --profile ai --profile test down        # remove a rede criada pelo run
```

- **GPU e modelo:** nenhum serviço usa GPU nem monta os pesos (ADR 0006, #83).
- **Segredos:** o `postgres` e a `api` usam a `SENPAI_DB_PASSWORD` do `.env` local (seções 13 e 14). O Compose procura o `.env` na pasta do `compose.yaml`; por isso, na raiz, passe `--env-file .env`.
- **Healthcheck:** o `postgres` usa `pg_isready` por TCP; a `api`, o `/api/v1/health`. O motor não é serviço contínuo: o teste rápido faz esse papel.
- **Build:** `docker compose ... build` gera as mesmas imagens da seção 6, mais a `senpai/api:dev` (seção 14).
- **Antivírus no build (#106):** nesta máquina o Norton também intercepta o HTTPS da VM do Docker Desktop, e o `pip install` do build falha com `CERTIFICATE_VERIFY_FAILED`. O Ubuntu do WSL não é afetado. Nunca desative a verificação; em vez disso:
  1. Exporte só o certificado público da CA raiz do antivírus (no Norton, "Norton Web/Mail Shield Root", em `Cert:\CurrentUser\Root`) para um PEM fora do repositório, como `C:\Users\<usuário>\.senpai\ca-local.pem`.
  2. No `.env` local, defina `SENPAI_BUILD_CA_FILE=/mnt/c/Users/<usuário>/.senpai/ca-local.pem`.
  3. O Compose passa o arquivo como segredo `ca_local` do BuildKit. Os Dockerfiles o somam às CAs do pip só no `RUN` da instalação: a CA não fica em nenhuma camada. Sem a variável, o segredo fica vazio e o build é igual ao do CI.
  4. Com `docker build` direto, passe `--secret id=ca_local,src=<pem>`.

## 8. Kubernetes local

Os manifests ficam em `infrastructure/kubernetes/`. Os comandos são rodados no Ubuntu, na raiz do repositório, com `KUBECONFIG=/mnt/c/Users/<usuário>/.kube/config`. As imagens da seção 6 precisam estar construídas: o cluster usa o mesmo Docker e não baixa imagens (`imagePullPolicy: Never`).

```
K=infrastructure/kubernetes
kubectl apply -f $K/namespace.yaml
kubectl apply -f $K/job-tests-cpu.yaml                       # suíte sem legado
kubectl -n senpai-dev logs -f job/ai-engine-tests-cpu
kubectl delete namespace senpai-dev                          # remove tudo
```

- **GPU e modelo:** o Kubernetes não usa GPU nem os pesos: a inferência roda só no navegador (ADR 0006). Desde #83 não há mais o volume do modelo (`model-pvc.yaml`). No Docker Desktop com WSL, a GPU nem chegava aos pods (achado E12 em `docs/F02-fundacao.md`).
- **Volume antigo:** se o volume `yolo26-model` de antes de #83 ainda existir no cluster, ele sai com `kubectl delete namespace senpai-dev`, que só deve ser rodado com autorização.

## 9. CI (GitHub Actions)

O workflow é `.github/workflows/ci.yml`. Roda em cada PR e em cada push no `main`, sem custo, porque o repositório é público.

- **Ambiente:** `ubuntu-24.04` e Python 3.11.9; ações fixadas por SHA; permissão só de leitura.
- **Dependências:** `requirements/ci-py311-linux.txt`, com hashes. Não inclui torch nem ultralytics (ADR 0006).
- **Python em partes (#326):** os testes rodam em seis máquinas ao mesmo tempo, no job `partes-python`: `pacotes` (ruff, mypy e os três pacotes menores), `motor` (`services/ai-engine`) e `backend-1` a `backend-4`. Sempre sem a marca `legacy`.
  - `tools/ci/partes.py` divide os arquivos de teste do backend pela duração de cada um (`tools/ci/duracoes.json`). Arquivo novo entra sozinho; atualizar as durações só melhora o equilíbrio.
  - O job `qualidade` mantém o nome exigido no `main`. Ele só passa se todas as partes passarem, se a soma dos testes for igual ao total coletado e se a cobertura do backend, com as partes somadas, chegar a 80%.
- **Banco (F05-02, #88):** cada parte do backend sobe um `postgres:17` fixado pelo mesmo digest do Compose, com senha gerada na hora e mascarada no log, e sem esperar o disco (`fsync=off`), porque o banco acaba com o job. Define `SENPAI_DATABASE_URL` e `SENPAI_REQUIRE_POSTGRES=1`: no CI, os testes `postgres` do backend falham em vez de se pular.
- **Cobertura:** mínimo de 80% no CI. Os 100% do `pyproject` continuam valendo para a suíte completa no Windows (seção 3).
- **Motor do navegador (F04-06):** job `browser-engine`, com Node.js 26.15.0: `npm ci --ignore-scripts` na raiz (desde a F07-05a, o motor é um workspace), `npm run check -w packages/browser-engine` (tsc, ESLint, Prettier e Vitest com mínimo de 80%) e `npm run poc:build -w packages/browser-engine`. O teste com o modelo real se pula, porque a referência local fica fora do Git.
- **Frontend (F07-02, #136; F07-03, #138):** job `frontend`, com Node.js 26.15.0 na raiz: `npm ci --ignore-scripts`, os tipos da API gerados de novo e comparados com os do Git, `npm run check` (os três pacotes) e `npm run build`. Ainda não é check obrigatório.
- **Ferramentas do modelo (F04-06):** job `ferramentas-modelo`, com o mesmo lockfile: pytest de `tools/model/tests`. Os testes que precisam do PyTorch ou do Ultralytics se pulam; sem limite de cobertura, porque `export_onnx.py` e `compare_onnx.py` precisam do modelo.
- **Checks obrigatórios no `main`** (desde 2026-12-14, #81): os três jobs acima, pelo nome e pelo app do GitHub Actions (`app_id` 15368). Ao renomear um job no `ci.yml`, ajuste a regra no mesmo PR, ou os PRs ficam esperando um check que não existe mais. Rollback: `PATCH .../protection/required_status_checks` só com os checks desejados; nunca `DELETE` na proteção, que apagaria também o PR obrigatório.
- **Segurança (F06-08a, #124):** job `seguranca`, com o lockfile próprio `requirements/seguranca-py311-linux.txt`, que fica fora da imagem da API. Roda:
  - `pip-audit` sobre `requirements/imagem-py311-linux.txt`, o que vai para a imagem da API (o do CI mais o SDK da IA, A4b);
  - `bandit -ll` sobre os cinco pacotes, sem as migrações;
  - `npm audit` no motor do navegador, nos workspaces da raiz (F07-02) e no gerador dos tipos da API (F07-03).

  Qualquer achado faz o job falhar. Ele ainda não é check obrigatório (decisão D4). Os achados e as decisões estão em [F06-seguranca.md](F06-seguranca.md).
- **O que o CI não roda:** os testes contra o legado e os que precisam do modelo e do PyTorch (`tools/model`). Eles continuam rodando no Windows.
- **Auditoria do ambiente de referência** (à mão, a cada etapa; na raiz). Com o antivírus, o `requests` do `pip-audit` precisa da CA local:
  ```
  set REQUESTS_CA_BUNDLE=<caminho do PEM da CA do antivírus>
  .venv-baseline\Scripts\python.exe -m pip_audit -r requirements\baseline-py311-win-cu126.txt --require-hashes --disable-pip
  ```
  O `pillow`, o `filelock` e o `protobuf` aparecem como risco aceito (D3); o `torch` e o `torchvision` não são auditados, porque não estão no PyPI.
- **Para gerar o lockfile de novo** (na raiz, depois de uma mudança aprovada):
  ```
  uv pip compile requirements\ci.in -c requirements\baseline-py311-win-cu126.txt ^
      --python-version 3.11 --python-platform x86_64-manylinux_2_28 --native-tls ^
      --index-url https://pypi.org/simple --generate-hashes --no-header -o requirements\ci-py311-linux.txt
  ```
  O de segurança sai do mesmo jeito, trocando `ci.in` por `seguranca.in` e a saída por `requirements\seguranca-py311-linux.txt`; o da imagem da API, trocando por `imagem.in` (que inclui o `ci.in`) e `requirements\imagem-py311-linux.txt`. Gere o do CI e o da imagem juntos, para as versões em comum serem as mesmas.

## 10. Variáveis de ambiente

O modelo é o `.env.example`, na raiz, e as regras estão no ADR 0007.

- **Segredos:** o arquivo não tem segredos. Um `.env` local é ignorado pelo Git.
- **Variáveis em uso (F05-02, #88):**
  - `SENPAI_DB_PASSWORD` e `SENPAI_DB_PORT`: lidas pelo Compose, no `.env` local;
  - `SENPAI_DATABASE_URL`: lida pelo backend, pela API e pelo Alembic, no ambiente do processo; só `postgresql+psycopg://`. No Compose, a da API é montada a partir da senha;
  - `SENPAI_APP_DB_PASSWORD` (F06-04, #110): senha do `senpai_app`, o usuário de banco da API; lida pelo Compose e pelo comando `banco senha-app` (seção 14);
  - `SENPAI_API_PORT` (F06-02, #106): porta da API no `127.0.0.1`, lida pelo Compose; padrão 8000;
  - identidade (F06-03, #108): `SENPAI_CHAVE_SEGREDOS`, `SENPAI_EMAIL_DIR`, `SENPAI_API_ORIGENS`, `SENPAI_APP_URL`, `SENPAI_IDADE_MINIMA`, `SENPAI_SESSAO_INATIVIDADE_MIN` e `SENPAI_SESSAO_MAXIMA_H` (seção 14); desde a F06-08a (#124), `SENPAI_SENHAS_VAZADAS`, `SENPAI_CONVITES_PENDENTES_MAX`, `SENPAI_CONVITES_POR_HORA` e `SENPAI_API_DOCS`; desde a #131, `SENPAI_API_CONEXOES_DB`;
  - vídeos e keypoints (F06-05, #112): `SENPAI_OBJETOS_DIR`, `SENPAI_POSE_PESOS_SHA256`, `SENPAI_VIDEO_MAX_BYTES` e `SENPAI_POSE_MAX_BYTES` (seção 14);
  - app SenpAI Mobile: `SENPAI_API_CLIENTE_MOBILE` (ADR 0011), `SENPAI_PREPARACAO_BACKUP_MAX_MB` (ADR 0012), `SENPAI_LLM_PROVEDOR` e `SENPAI_PREPARACAO_FOTO_MAX_MB` (ADR 0013); desde a A4b, `SENPAI_LLM_MODELO`, `SENPAI_LLM_ESFORCO`, `SENPAI_LLM_LIMITE_GLOBAL_DIA` e `SENPAI_AMBIENTE`. `SENPAI_LLM_PROVEDOR` vazio deixa a IA desligada (503 `ia-indisponivel`); `falso` liga o provedor de teste, sem rede e sem custo; `anthropic` chama a API do Claude, **com custo**, e precisa do extra `[ia]` (na imagem da API ele já vem; fora do contêiner, use o `.venv-ia` da seção 1) e de credencial: no PC de desenvolvimento, `ant auth login` (conta do Claude Console, separada do claude.ai; a cobrança vai para essa organização), ou `ANTHROPIC_API_KEY` no `.env`. `SENPAI_AMBIENTE=producao` recusa o `falso`. A API e o trabalhador leem as variáveis na partida;
  - gateway RTSP (F08-08b, #233; seção 18): `SENPAI_GATEWAY_REDES` no `.env`; `SENPAI_GATEWAY_API`, `SENPAI_GATEWAY_SEGREDO`, `SENPAI_GATEWAY_WHEP_URL` e `SENPAI_GATEWAY_IP` só no ambiente do processo, postas pelo `ligar.sh --gateway`;
  - `SENPAI_BUILD_CA_FILE` (#106): opcional, só no build das imagens; caminho no Ubuntu de um PEM com a CA do antivírus (seção 7);
  - `SENPAI_REQUIRE_POSTGRES=1`: só no CI, faz os testes `postgres` falharem em vez de se pular.
- **Variáveis removidas:** as do modelo (`SENPAI_MODEL_MANIFEST`, `YOLO_CONFIG_DIR` e `YOLO_OFFLINE`) saíram da imagem com a inferência (#83).
- **Variáveis das próximas fases:** as do armazenamento compatível com S3 (F08 ou F12) aparecem só como comentário, sem valor. Cada uma entra de fato junto com o código que a lê.

## 11. Modelo em ONNX (F04)

Os comandos são rodados na raiz, no `.venv-baseline`. Não baixam nada e não instalam nada.

```
.venv-baseline\Scripts\python.exe tools\model\export_onnx.py
.venv-baseline\Scripts\python.exe tools\model\compare_onnx.py --out <pasta fora do repositório>
.venv-baseline\Scripts\python.exe -m pytest tools\model\tests -p no:cacheprovider -q --rootdir tools\model
```

- **Exportação:** confere os pesos (SHA-256 e arquitetura) e grava `models/pose/yolo26/yolo26n-pose.onnx`, fora do Git. O bloco `exports.onnx` do `manifest.json` guarda o SHA-256, os parâmetros, as versões e os operadores.
- **Comparação:** roda o PyTorch em CPU e o ONNX nos mesmos quadros e para (código 1) se a fidelidade da exportação falhar.
- **Referência PyTorch:** `tools/model/torch_pose.py`, só em CPU e FP32 (decisão D1). Confere o SHA-256 e a arquitetura antes de carregar o modelo, sem fallback. Veio do `ai-engine` em #83. Os testes com o modelo real (`test_torch_pose.py`) rodam aqui, no `.venv-baseline`, e se pulam no CI.
- **Cabeça e entrada:** a exportação usa a cabeça tradicional, com NMS fora do grafo, e entrada dinâmica, com o mesmo letterbox de retângulo mínimo do `ai-engine`. Não use `nms=False` nem entrada fixa: os dois mudam a pose (achados P1 e P3 em `docs/F04-poc-navegador.md`).
- **Nova exportação:** o `.onnx` pode não sair igual bit a bit. Depois de exportar de novo, rode a comparação antes de usar o arquivo.

## 12. Motor de pose no navegador (F04)

Requer o Node.js 26.15.0 LTS. Desde a F07-05a (#147, decisão DD3), o motor é um workspace da raiz, com o `package-lock.json` da raiz. Instale na raiz e rode o resto em `packages/browser-engine`, ou na raiz com `-w packages/browser-engine`.

```
npm ci --ignore-scripts                       # na raiz
npm run check -w packages/browser-engine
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

## 13. Banco local (F05)

PostgreSQL 17 no Compose, perfil `core` (decisão G6, F05-02, #88). Só local: a porta fica em `127.0.0.1`. O contêiner se chama `senpai_db` (#98); os comandos do Compose usam o nome do serviço, `postgres`.

1. **Senha:** copie o `.env.example` para `.env`, na raiz, e preencha `SENPAI_DB_PASSWORD` com uma senha aleatória. O `.env` fica fora do Git. Sem a senha, o PostgreSQL se recusa a iniciar.
2. **Subir** (no Ubuntu, na raiz):
   ```
   F=infrastructure/docker/compose.yaml
   docker compose -f $F --env-file .env --profile core up -d --wait postgres
   ```
3. **URL para o backend** (no Windows, no terminal em que for usar): `SENPAI_DATABASE_URL=postgresql+psycopg://senpai:<senha>@127.0.0.1:5432/senpai_db`. Não grave a URL com a senha em arquivo versionado.
4. **Conferir:** `.venv-baseline\Scripts\python.exe -m senpai_backend verificar` mostra a URL sem a senha e a versão do servidor.
5. **Migrações:** `.venv-baseline\Scripts\python.exe -m alembic -c apps\backend\alembic.ini <comando>`:
   - `upgrade head` cria ou atualiza o esquema (schemas `app` e `legado`, F05-03);
   - `current` e `history` mostram a revisão;
   - `check` confere que os modelos e as migrações descrevem o mesmo esquema;
   - `downgrade` é **destrutivo**: a revisão inicial apaga as tabelas e os dados, inclusive os importados do legado. Só com backup e aprovação do responsável.
   - Para uma revisão nova: altere os modelos em `apps/backend/src/senpai_backend/models/`, rode `revision --autogenerate -m "<descrição>"` contra um banco temporário, revise o arquivo e teste o upgrade e o downgrade.
6. **Importar o legado** (F05-04, #94; decisões J1 a J7 em [F05-banco-migracao.md](F05-banco-migracao.md)):
   ```
   .venv-baseline\Scripts\python.exe -m senpai_backend importar-legado --origem legacy\streamlit --relatorio <pasta fora do repositório> --dry-run
   ```
   - Sem `--dry-run`, grava. Rode o dry-run antes e confira o relatório.
   - A origem precisa estar no estado commitado: o comando recusa alterações e arquivos fora do Git em `data/` e `config/`.
   - A pasta do relatório precisa ficar fora do repositório (por exemplo, `D:\Projetos\Senpai-MS\test-runs\`). O relatório só tem contagens e hashes.
   - Rodar de novo não duplica: o que já existe conta como repetido.
   - Saída: `0` importou (ou simulou); `1` a importação falhou e foi desfeita; `2` a origem foi recusada.
7. **Backup e restauração** (F05-05, #96; no Ubuntu, na raiz):
   ```
   tools/db/backup.sh /mnt/d/Projetos/Senpai-MS/backups/db
   tools/db/restore.sh /mnt/d/Projetos/Senpai-MS/backups/db/<arquivo>.dump <banco novo>
   ```
   - O backup gera `senpai_db_<instante UTC>.dump` e o `.sha256` ao lado. Ele tem os dados pessoais do legado, sem criptografia: fica fora do Git.
   - A restauração confere o SHA-256 e só restaura num banco novo. Depois, aponte a URL para ele e rode `conferir-legado`.
8. **Conferir, reverter e exportar o legado** (F05-05; no Windows, com a URL do banco desejado):
   - `python -m senpai_backend conferir-legado --relatorio <pasta>`: recalcula o SHA-256 dos originais e confere as linhas de cada lote.
   - `python -m senpai_backend reverter-lote <lote> --relatorio <pasta> [--dry-run]`: apaga os registros de um lote real e concluído e o marca como revertido. O ID do lote está no relatório da importação.
   - `python -m senpai_backend exportar-legado --destino <pasta> [--origem legacy\streamlit]`: exporta os documentos em JSON e as tabelas tipadas em CSV numa pasta nova; com `--origem`, compara com o legado.
   - As pastas de relatório e de exportação precisam ficar fora de qualquer repositório Git. Saída: `0` deu certo; `1` falhou ou não confere; `2` entrada recusada.
9. **Testes:** seção 3, linha "Backend (banco)". Os testes de esquema criam e apagam bancos temporários `senpai_teste_*` no mesmo PostgreSQL; o banco `senpai_db` não é tocado.
10. **Parar:** `docker compose -f $F --profile core down` remove o contêiner e a rede, mas **mantém o volume** `senpai-pgdata`.

- **Imagem:** `postgres:17` fixada por digest (17.12 sobre Debian trixie, publicada em 2026-11-24; cerca de 665 MB em disco). Para atualizar, troque o digest no `compose.yaml` e no `ci.yml` no mesmo PR.
- **Apagar os dados** (`down -v` ou `docker volume rm senpai-pgdata`) só com aprovação do responsável. A partir da F05-04, o volume guarda os dados importados do legado. Faça um backup antes (item 7).
- **Porta ocupada:** se já houver outro PostgreSQL na máquina, mude `SENPAI_DB_PORT` no `.env` e a porta da URL.
- **Licenças:** PostgreSQL (licença PostgreSQL), SQLAlchemy, Alembic e Mako (MIT), psycopg 3 (LGPL-3.0, usado sem modificação; decisão H1). Detalhes em [F05-banco-migracao.md](F05-banco-migracao.md).

## 14. API local (F06)

FastAPI no uvicorn (F06-02, #106; decisões O1 a O4 em [F06-backend-apis.md](F06-backend-apis.md)). Rotas em `/api/v1`.

1. **No Compose** (no Ubuntu, na raiz; sobe o `postgres` antes, se preciso):
   ```
   F=infrastructure/docker/compose.yaml
   docker compose -f $F --env-file .env --profile core build api
   docker compose -f $F --env-file .env --profile core up -d --wait api
   ```
   - O contêiner se chama `senpai_api` e escuta em `127.0.0.1:${SENPAI_API_PORT:-8000}`. Se a porta estiver ocupada, mude `SENPAI_API_PORT` no `.env`.
   - A URL do banco é montada no `compose.yaml` com o usuário `senpai_app` e a `SENPAI_APP_DB_PASSWORD` (F06-04). O contêiner não recebe a senha do dono. Antes do primeiro uso, ligue o login do `senpai_app` ("Dojos e RLS", abaixo).
   - Nesta máquina o build precisa da CA do antivírus (seção 7, "Antivírus no build").
   - A imagem instala `requirements/imagem-py311-linux.txt`: o lockfile do CI mais o extra `[ia]` do backend (SDK da Anthropic, A4b; seção 9).
2. **Sem contêiner** (no Windows, com a `SENPAI_DATABASE_URL` do banco desejado; seção 13, item 3):
   ```
   .venv-baseline\Scripts\python.exe -m uvicorn senpai_backend.api.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
   ```
   Sempre com `--no-access-log`: o log de acesso do uvicorn repete o caminho com a query string.
3. **Rotas de sistema**, sem autenticação e sem dados:
   - `GET /api/v1/health`: 200 com `{"status": "ok"}` enquanto o processo está de pé; não usa o banco;
   - `GET /api/v1/ready`: 200 com `{"status": "pronto"}` se o banco responde e está na revisão mais nova do Alembic. Senão, 503 com `codigo` `banco-nao-configurado`, `banco-indisponivel` ou `esquema-desatualizado`. Desde a F06-04, também `banco-usuario-dono`, se a API estiver conectada como superusuário, com `BYPASSRLS` ou como dona das tabelas: o RLS não valeria. Desde a F06-05, também `armazenamento-indisponivel`, se a pasta dos objetos estiver configurada e não aceitar gravação.
4. **Documentação:** `/api/v1/openapi.json`. O Swagger UI em `/api/v1/docs` só liga com `SENPAI_API_DOCS=1` (F06-08a, #124; U5), porque baixa o JavaScript de um CDN: use só em desenvolvimento.
   - **Concorrência (#131):** no máximo `SENPAI_API_CONEXOES_DB` requisições (padrão 20, de 2 a 80) usam o banco ao mesmo tempo, e o pool de conexões da API tem esse tamanho. As outras esperam, sem ocupar thread; depois de 10 s, recebem 503 `servidor-ocupado` com `Retry-After: 1`. O `/api/v1/health` fica fora do limite. Some esse número às conexões do trabalhador e das ferramentas para não passar do `max_connections` do PostgreSQL (100 no Compose).
5. **Contrato versionado:** `apps/backend/openapi.json`. Depois de mudar uma rota ou um modelo:
   ```
   .venv-baseline\Scripts\python.exe -m senpai_backend openapi            # grava
   .venv-baseline\Scripts\python.exe -m senpai_backend openapi --conferir # confere; sai com 1 se divergir
   ```
   O teste `tests/test_openapi.py` falha se o arquivo divergir do código; assim o CI cobra o contrato.
6. **Erros:** sempre `application/problem+json` (RFC 9457), com `type`, `title`, `status`, `codigo` (estável, para o cliente) e `request_id`. Erros de validação trazem só o local e o tipo, nunca o valor enviado. Um 500 não descreve a falha.
7. **Logs:** uma linha JSON por requisição no stdout, com `request_id`, método, modelo da rota (nunca o caminho bruto), status, duração e, se houve exceção, só o tipo dela. Não entram query string, cabeçalhos, cookies nem corpo. O ID volta no cabeçalho `X-Request-ID`.
8. **Telemetria:** a do FastAPI (OpenTelemetry) fica desligada no código, mesmo com `FASTAPI_OTEL_AUTO_CONFIGURE=true`. O pacote `opentelemetry-api` vem como dependência do FastAPI; sem um SDK configurado, ele não exporta nada.
9. **Parar:** `docker compose -f $F --profile core stop api` (ou `rm -sf api`). O banco continua de pé.

- **Licenças:** FastAPI, Pydantic, pydantic-core, annotated-types, typing-inspection e annotated-doc (MIT); opentelemetry-api (Apache-2.0); Starlette, uvicorn e httpx (BSD-3-Clause; já estavam no ambiente).
- **Versão do FastAPI (O1):** 0.163.2, a mais nova compatível com o Starlette 0.52.1 que o Streamlit do legado fixa. Atualizar quando o ambiente do backend se separar do ambiente do legado.

### Identidade (F06-03)

Decisões P1 a P8 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/auth` e `/api/v1/me`.

1. **Configurar** (`.env` local; o Compose repassa ao `senpai_api`):
   - `SENPAI_CHAVE_SEGREDOS`: 32 bytes aleatórios em base64 (comando no `.env.example`). Sem ela, as rotas de identidade respondem 503 (`identidade-nao-configurada`).
   - `SENPAI_EMAIL_DIR`: pasta dos e-mails, fora do repositório, no caminho do Ubuntu (`/mnt/d/...`). Vazia: o Compose usa o volume `senpai-emails`.
   - `SENPAI_API_ORIGENS`: origens aceitas, como `http://127.0.0.1:8000`. Métodos que alteram estado recusam outro `Origin` (`origem-recusada`); com o cookie de sessão, o `Origin` é obrigatório.
   - `SENPAI_APP_URL`: endereço dos links dos e-mails. Opcionais: `SENPAI_IDADE_MINIMA` (18), `SENPAI_SESSAO_INATIVIDADE_MIN` (60) e `SENPAI_SESSAO_MAXIMA_H` (12).
   - Desde a F06-08a (#124), também opcionais:
     - `SENPAI_SENHAS_VAZADAS`: padrão 1; com 0, o cadastro e a recuperação deixam de recusar senhas da lista de vazadas;
     - `SENPAI_CONVITES_PENDENTES_MAX`: padrão 50 convites pendentes por dojo;
     - `SENPAI_CONVITES_POR_HORA`: padrão 20 convites por hora por pessoa, em cada dojo. Acima disso, 429 `limite-convites`.
   - MFA-1 (ADR 0010): `SENPAI_MFA_OBRIGATORIO`, padrão 1. Com 0, a conta sem MFA ativado entra direto (etapa `concluido`, auditoria `identidade.login_sem_mfa`); a conta com MFA ativo continua verificando o código. Só para testes locais: com 0, a API não sobe se `SENPAI_APP_URL` ou alguma origem de `SENPAI_API_ORIGENS` não for localhost, 127.0.0.1 ou ::1. Não grave o 0 no `.env`.
2. **Fluxo:**
   1. `POST /auth/cadastro` (e-mail, nome, senha, data de nascimento) responde 202 com ou sem conta e grava um `.eml` em `SENPAI_EMAIL_DIR`.
   2. `POST /auth/email/confirmar` com o `token` do link.
   3. `POST /auth/login` abre uma pré-sessão de 5 minutos e diz a etapa: `configurar_mfa` (primeira vez) ou `verificar_mfa`.
   4. Primeira vez: `POST /auth/mfa/configurar` devolve o URI `otpauth://` (para o QR) e o segredo; `POST /auth/mfa/ativar` com o código do app devolve 10 códigos de recuperação, mostrados uma única vez.
   5. Nas seguintes: `POST /auth/mfa/verificar` com o código do app ou um código de recuperação.
   6. `GET /me`, `PATCH /me`, `GET /auth/sessoes`, `DELETE /auth/sessoes/{id}`, `POST /auth/logout`.
   7. Senha esquecida: `POST /auth/recuperacao` (202 sempre) e `POST /auth/recuperacao/concluir` com o token e a senha nova; todas as sessões são encerradas, e o MFA continua valendo.
3. **Cookie:** `senpai_sessao`, HttpOnly, Secure, SameSite=Strict, `Path=/api`. Os navegadores aceitam Secure em `http://127.0.0.1` e `http://localhost`; fora deles, só com HTTPS. Clientes como o `httpx` não devolvem cookie Secure por http: repasse o cabeçalho `Cookie` à mão.
4. **Limites:** 5 falhas por conta (senha ou MFA) e 20 falhas de login por IP em 15 minutos; 10 cadastros ou recuperações por IP em 15 minutos; 5 códigos por pré-sessão. Ao estourar, 429 com `Retry-After`.
5. **Menores:** abaixo de `SENPAI_IDADE_MINIMA`, o cadastro é recusado (`menor-requer-responsavel`) sem gravar nada, até o fluxo do responsável (F06-07).
6. **Cuidados:**
   - **Chave:** perder a `SENPAI_CHAVE_SEGREDOS` torna ilegíveis o MFA de todas as contas e os cookies da conta de download do laboratório; guarde-a junto com o backup do banco (seção 13, item 7). Trocar a chave tem o mesmo efeito; a rotação fica para a F12.
   - **E-mails:** os `.eml` têm links válidos (confirmação por 24 h, recuperação por 30 min). A pasta fica fora do Git; apague as mensagens antigas.
   - **Respostas:** todas saem com `Cache-Control: no-store`.
- **Licenças:** argon2-cffi e argon2-cffi-bindings (MIT), pyotp (MIT), cryptography (Apache-2.0 ou BSD-3-Clause), cffi (MIT-0) e pycparser (BSD-3-Clause).

### Dojos e RLS (F06-04)

Decisões Q1 a Q8 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/dojos` e `/api/v1/convites`. Nenhuma dependência nova.

1. **Usuário de banco da API** (uma vez por servidor PostgreSQL, depois das migrações; no Windows, com a `SENPAI_DATABASE_URL` do dono, seção 13, item 3):
   - Gere a `SENPAI_APP_DB_PASSWORD` no `.env` (comando no `.env.example`; 24 a 256 caracteres entre `A-Z`, `a-z`, `0-9`, `_` e `-`).
   - Ligue o login, com a variável no ambiente do processo:
     ```
     .venv-baseline\Scripts\python.exe -m senpai_backend banco senha-app
     ```
     O comando manda ao servidor só o verificador SCRAM-SHA-256; a senha não aparece no SQL nem na saída. Trocar a senha é rodar de novo e recriar o `senpai_api`.
   - O papel `senpai_app` vale para todo o servidor PostgreSQL. A migração o cria sem login e dá as permissões em cada banco.
2. **Administrador da plataforma** (Q1): só pela linha de comando, com a URL do dono:
   ```
   .venv-baseline\Scripts\python.exe -m senpai_backend admin conceder --email <e-mail de uma conta ativa>
   .venv-baseline\Scripts\python.exe -m senpai_backend admin revogar --email <e-mail>
   ```
   **Graduação** de uma conta sem dojo (#173, ADR 0014), também com a URL do dono. O código é `sem`, `kyu6` a `kyu1`, `dan1` a `dan10` ou `nao-informada`:
   ```
   .venv-baseline\Scripts\python.exe -m senpai_backend admin graduacao --email <e-mail> --graduacao dan3
   ```
3. **Fluxo** (sessão completa, com MFA):
   1. O administrador cria o dojo com `POST /dojos` (`nome` e `gestor_email`); o gestor recebe um convite por e-mail.
   2. `POST /convites/aceitar` com o `token` do link, na conta do e-mail convidado. O vínculo nasce ativo.
   3. O gestor convida com `POST /dojos/{id}/convites` (`email` e `papel`: `gestor`, `professor` ou `kendoca`); o professor convida só kendocas. Convites valem 7 dias.
   4. `GET /dojos/{id}`, `PATCH /dojos/{id}` (nome), `GET /dojos/{id}/convites`, `DELETE /dojos/{id}/convites/{convite_id}`, `GET /dojos/{id}/membros`, `PUT /dojos/{id}/membros/{usuario_id}/graduacao` (gestor e administrador, desde a #173), `PATCH /dojos/{id}/vinculos/{vinculo_id}` (papel) e `DELETE /dojos/{id}/vinculos/{vinculo_id}`.
   5. O `GET /me` mostra `administrador` e os `vinculos` ativos.
4. **Respostas negadas:** dojo de que a pessoa não participa responde 404 (`nao-encontrado`); no próprio dojo, sem o papel, 403 (`sem-permissao`). Conflitos respondem 409: `kendoca-ja-vinculado`, `ja-vinculado`, `ultimo-gestor` e `convite-encerrado`.
5. **RLS:** a API declara, em cada transação, o usuário e o dojo da operação. Conectado como dono, o RLS não vale; por isso o `/ready` recusa o dono. Migrações e importação do legado continuam com o `senpai`.
6. **Cuidados:**
   - O dojo técnico do legado não é acessível pela API, nem pelo administrador.
   - O downgrade desta revisão (`alembic downgrade 087507b56aad`) apaga convites e administradores e tira as permissões do `senpai_app`; só com aprovação.

### Vídeos e keypoints (F06-05)

Decisões R1 a R9 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/dojos/{id}/sessoes`, `/api/v1/dojos/{id}/videos` e `/api/v1/objetos`. Dependência nova: o `senpai-schemas` do monorepo, com o `jsonschema` (MIT), que já estava no lockfile.

1. **Configurar** (`.env` local; o Compose repassa ao `senpai_api`):
   - `SENPAI_OBJETOS_DIR`: pasta dos objetos, fora do repositório, no caminho do Ubuntu (`/mnt/d/...`). Vazia: o Compose usa o volume `senpai-objetos`. Sem pasta (ou sem a `SENPAI_CHAVE_SEGREDOS`), as rotas respondem 503 (`armazenamento-nao-configurado`).
   - `SENPAI_POSE_PESOS_SHA256`: SHA-256 dos pesos aprovados do modelo de pose, separados por vírgula. Para o modelo atual, é o SHA-256 do `yolo26n-pose.onnx` registrado em `models/pose/yolo26/manifest.json` (bloco `exports.onnx`). Vazia: o envio de keypoints responde 503 (`pose-nao-configurada`).
   - Opcionais: `SENPAI_VIDEO_MAX_BYTES` (1 GiB) e `SENPAI_POSE_MAX_BYTES` (200 MiB).
2. **Fluxo** (sessão completa, com MFA; só o kendoca do dojo):
   1. `POST /dojos/{id}/sessoes` (`tipo`: `luta` ou `treino`; `inicio` opcional).
   2. `POST /dojos/{id}/sessoes/{sessao_id}/videos` com `sha256`, `tamanho_bytes`, `tipo_midia` (`video/mp4` ou `video/webm`), `largura`, `altura` e `fps`. A resposta traz o vídeo, `pendente`, e a URL de envio (`PUT`, 15 minutos).
   3. `PUT` do arquivo na URL de envio, exatamente como declarado.
   4. `POST /dojos/{id}/videos/{video_id}/concluir`: o servidor decifra, confere tamanho e SHA-256 e deixa o vídeo `disponivel`.
   5. `GET /dojos/{id}/videos/{video_id}/url`: URL de leitura (`GET`, 5 minutos), que aceita `Range` e serve na tag `<video>`.
   6. `POST /dojos/{id}/sessoes/{sessao_id}/poses[?video_id=...]`, com `Content-Type: application/x-ndjson` (e `Content-Encoding: gzip`, se comprimido): um quadro `pose.v1` por linha.
   7. `GET /dojos/{id}/sessoes/{sessao_id}` lista os vídeos e os keypoints; `DELETE /dojos/{id}/videos/{video_id}` descarta o vídeo.
3. **Respostas negadas:** como nos dojos, 404 `nao-encontrado` fora do dojo e 403 `sem-permissao` no próprio dojo (sessão de outra pessoa, ou sem o papel de kendoca). O administrador da plataforma não tem acesso. URL vencida, adulterada ou de outra operação: 403 `url-invalida`.
4. **Envios abandonados:** com a `SENPAI_DATABASE_URL` do dono e a `SENPAI_OBJETOS_DIR` do Windows (`D:\...`) no ambiente do processo:
   ```
   .venv-baseline\Scripts\python.exe -m senpai_backend objetos limpar
   ```
   Expira os vídeos pendentes há mais de 24 h e apaga os temporários com mais de 1 h que não sejam de um vídeo pendente (`--horas-pendentes` e `--horas-temporarios` mudam os prazos). Desde a ADR 0013, apaga também as fotos de ficha do app pendentes ou não lidas há mais de 24 h, e o pedido e o resultado das tarefas de IA encerradas há mais de 24 h: agende o comando pelo menos uma vez por dia.
5. **Cuidados:**
   - **Cifra:** todo arquivo da pasta é cifrado com a `SENPAI_CHAVE_SEGREDOS`. Sem a chave, os vídeos e keypoints ficam ilegíveis; trocá-la tem o mesmo efeito. Guarde a chave com o backup, separada do backup da pasta.
   - **URLs:** valem sem cookie até vencer. Não as registre em logs nem as compartilhe.
   - **Metadados:** largura, altura e fps são os declarados pelo navegador; o servidor não os confere.
   - **Retenção:** não há prazo automático para os vídeos disponíveis (depende da política por plano, F10). Apagar a pasta ou o volume `senpai-objetos` exige aprovação.
   - O downgrade desta revisão (`alembic downgrade 57a81cceaa61`) para se houver vídeos ou keypoints; apagá-los antes exige aprovação.

### Fila e análises (F06-06)

Decisões S1 a S10 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/dojos/{id}/sessoes/{sessao_id}/analises`, `/api/v1/dojos/{id}/tarefas`, `/api/v1/dojos/{id}/analises`, `/api/v1/dojos/{id}/historico` e o WebSocket `/api/v1/ws`. O backend passa a depender de `senpai-kendo-rules`, `senpai-ai-engine[vision]` e `senpai-video-engine` do monorepo; o OpenCV, o numpy e o scipy já estavam no lockfile. O `websockets` (BSD-3-Clause) entrou no lockfile do CI: é a biblioteca que o uvicorn usa para o WebSocket.

1. **Migração e perfis** (uma vez, com a `SENPAI_DATABASE_URL` do dono no ambiente do processo):
   ```
   .venv-baseline\Scripts\python.exe -m alembic -c apps\backend\alembic.ini upgrade head
   .venv-baseline\Scripts\python.exe -m senpai_backend perfis registrar --origem legacy\streamlit\config\calibration_profiles.json --aprovador "responsável pelo produto"
   ```
   O segundo comando grava os 3 perfis do legado como versão 1 (`--data AAAA-MM-DD` muda a data da aprovação; o padrão é hoje). Rodar de novo não muda nada; um perfil com parâmetros diferentes é recusado.
2. **Trabalhador** (no Ubuntu, com o mesmo `.env` da API; depois de reconstruir a imagem):
   ```
   docker compose -f $F --env-file .env --profile core up -d --wait api worker
   docker logs -f senpai_worker
   ```
   O contêiner `senpai_worker` usa a mesma imagem e as mesmas `SENPAI_CHAVE_SEGREDOS` e `SENPAI_OBJETOS_DIR` da API, sem porta. Fora do contêiner: `python -m senpai_backend trabalhador` (laço; para com Ctrl+C) ou `--uma-vez` (executa no máximo uma tarefa).
3. **Fluxo** (sessão completa, com MFA; só o kendoca dono dos keypoints):
   1. `POST /dojos/{id}/sessoes/{sessao_id}/analises` com o cabeçalho `Idempotency-Key` e `{"pose_id": ...}`. Luta: `perfil` opcional (`permissivo`, `normal` ou `rigido`; padrão `normal`). Treino: `modalidade` e `trechos_ms` opcionais. Resposta 202 com a tarefa `pendente`; o mesmo pedido de novo devolve a mesma tarefa (200).
   2. Acompanhar: `GET /dojos/{id}/tarefas/{tarefa_id}`, ou o WebSocket `/api/v1/ws` com `{"assinar": {"dojo_id": ..., "tarefa_id": ...}}`. Cancelar: `POST /dojos/{id}/tarefas/{tarefa_id}/cancelar`.
   3. Resultado: `GET /dojos/{id}/analises/{analise_id}` (documento `match-analysis.v1` ou `training-analysis.v1`), `GET /dojos/{id}/analises/{analise_id}/eventos` (golpes e avaliações) e `GET /dojos/{id}/historico`.
   4. Keypoints para os overlays (F07-06a): `GET /dojos/{id}/poses/{pose_id}/url` devolve a URL de leitura (GET, 5 minutos), que entrega o NDJSON com `Content-Encoding: gzip`, sem `Range`. Compartilhado, só com o escopo `videos`.
   5. Correção de Aka e Shiro (F07-06a): `POST /dojos/{id}/analises/{analise_id}/correcoes` com `{"tipo": "inverter_aka_shiro"}` e o cabeçalho `Idempotency-Key`; só o titular, só na luta. A análise nova aponta para a original (`substitui_id`) e sai com `lados_invertidos`; corrigir de novo desfaz a troca.
4. **Cuidados:**
   - **Sem imagem:** a análise roda só sobre os keypoints, e o documento traz o aviso `sem_imagem`. Nesse modo, Aka e Shiro podem sair trocados (medição em F06-backend-apis.md); a correção do item 3.5 refaz a análise com os lados trocados.
   - **Limites:** até 3 tarefas abertas por pessoa (429 `fila-cheia`); 30 min por tentativa; 3 tentativas só para falha de banco ou de disco.
   - O downgrade desta revisão (`alembic downgrade 6a273a868f7c`) para se houver tarefas ou análises com keypoints; apagá-las antes exige aprovação.

### Compartilhamento, revisões e auditoria (F06-07a)

Decisões T1 a T4 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/dojos/{id}/compartilhamentos`, `/api/v1/dojos/{id}/eventos/{evento_id}/revisoes`, e `/api/v1/dojos/{id}/revisoes/recebidas`. A auditoria do dojo saiu na #281: vale a da plataforma, `/api/v1/admin/auditoria`. Sem dependência nova.

1. **Migração** (uma vez, com a `SENPAI_DATABASE_URL` do dono no ambiente do processo): `.venv-baseline\Scripts\python.exe -m alembic -c apps\backend\alembic.ini upgrade head`. Depois, reconstruir a imagem e subir `api` e `worker` de novo.
2. **Fluxo** (sessão completa, com MFA):
   1. O kendoca concede: `POST /dojos/{id}/compartilhamentos` com `{"destinatario_email": ..., "videos": false}`. O e-mail tem de ser de um professor ou gestor ativo do dojo. Conceder de novo à mesma pessoa troca o escopo (revoga o anterior e cria outro). Revogar: `DELETE /dojos/{id}/compartilhamentos/{compartilhamento_id}`.
   2. Quem recebeu vê os kendocas em `GET /dojos/{id}/compartilhamentos/recebidos` e lê pelas rotas de sempre: `GET /dojos/{id}/sessoes?kendoca_id=...`, `GET /dojos/{id}/historico?kendoca_id=...`, a sessão, a análise e os eventos. A URL do vídeo só sai com `videos: true`.
   3. O professor revisa um golpe: `POST /dojos/{id}/eventos/{evento_id}/revisoes` com `{"decisao": "confirma" | "discorda" | "falso_positivo", "veredito": ..., "notas": ...}` (`veredito` só com `discorda`, e obrigatório nela). O kendoca vê as revisões em `GET /dojos/{id}/revisoes/recebidas`.
   4. O administrador consulta `GET /admin/auditoria`, com `desde`, `ate`, `grupo`, `acao`, `dojo_id`, `sem_dojo`, `pessoa_id`, `limite` (até 100) e, para a página seguinte, `antes` e `antes_id` do último item.
3. **Cuidados:**
   - A revogação e o fim de um vínculo valem na próxima requisição; uma URL de vídeo já emitida continua válida até vencer (5 minutos).
   - A revisão e a auditoria não aceitam alteração. O downgrade desta revisão (`alembic downgrade 1dbbb6926ea1`) para se houver compartilhamentos ou revisões; apagá-los antes exige aprovação.

### Ensino (F06-07b)

Decisão T5 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/dojos/{id}/atividades`, `/api/v1/dojos/{id}/kendocas/{kendoca_id}/metas`, `/api/v1/dojos/{id}/metas`, `/api/v1/dojos/{id}/kendocas/{kendoca_id}/pareceres` e `/api/v1/dojos/{id}/pareceres`. Sem dependência nova.

1. **Migração** (uma vez, com a `SENPAI_DATABASE_URL` do dono no ambiente do processo): `.venv-baseline\Scripts\python.exe -m alembic -c apps\backend\alembic.ini upgrade head`. Depois, reconstruir a imagem e subir `api` e `worker` de novo.
2. **Fluxo** (sessão completa, com MFA):
   1. Atividade: professor ou gestor faz `POST /dojos/{id}/atividades` com `{"titulo": ..., "descricao": ..., "data": "AAAA-MM-DD"}` (só o título é obrigatório). Todo membro vê em `GET /dojos/{id}/atividades`. Cancelar: `DELETE /dojos/{id}/atividades/{atividade_id}` (quem criou, ou um gestor).
   2. Meta: com o compartilhamento do aluno (F06-07a), o professor faz `POST /dojos/{id}/kendocas/{kendoca_id}/metas` com `{"titulo": ..., "descricao": ..., "prazo": ...}` e depois `PATCH /dojos/{id}/metas/{meta_id}` com `{"situacao": "concluida" | "cancelada"}`.
   3. Parecer: `POST /dojos/{id}/kendocas/{kendoca_id}/pareceres` com `{"tipo": "avaliacao" | "feedback", "texto": ..., "sessao_id" ou "analise_id": ...}`.
   4. O aluno lê em `GET /dojos/{id}/metas` e `GET /dojos/{id}/pareceres`; quem tem o compartilhamento, com `?kendoca_id=...`.
3. **Cuidados:**
   - O parecer não se altera: corrigir é escrever outro. Não há nota nem escala.
   - Revogado o compartilhamento, o professor deixa de criar e alterar metas e de escrever pareceres; o que já escreveu continua visível para o aluno.
   - O downgrade desta revisão (`alembic downgrade 3c5e8f0a7b21`) para se houver atividades, metas ou pareceres; apagá-los antes exige aprovação.

### Consentimentos e responsável pelo menor (F06-07c1)

Decisões T6, T7 e T9, com as respostas de 2026-12-16, em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/termos`, `/api/v1/dojos/{id}/consentimentos` e `/api/v1/responsaveis`. Sem dependência nova. Os termos são **rascunho**, sem validação jurídica (N8).

1. **Migração** (uma vez, com a `SENPAI_DATABASE_URL` do dono no ambiente do processo): `.venv-baseline\Scripts\python.exe -m alembic -c apps\backend\alembic.ini upgrade head`. A revisão para se já houver consentimentos. Depois, reconstruir a imagem e subir `api` e `worker` de novo.
2. **Adulto:**
   1. Leia a versão em `GET /termos` (sem sessão).
   2. Antes do primeiro vídeo, o kendoca concede: `POST /dojos/{id}/consentimentos` com `{"finalidade": "servico", "versao_termo": ...}`. O de treino (`"treino"`) é separado e só fica registrado. Lista: `GET /dojos/{id}/consentimentos`. Revogar: `DELETE /dojos/{id}/consentimentos/{consentimento_id}`.
   3. Ao declarar o vídeo, mande também `"declaracao_terceiros"` com a versão do termo `terceiros`.
3. **Menor:**
   1. O cadastro leva `"responsavel_email"`. Depois que o menor confirma o próprio e-mail, o responsável recebe o link (7 dias).
   2. O responsável entra com uma conta adulta desse e-mail, com MFA, e faz `POST /responsaveis/confirmar` com `{"token": ...}`. Até lá, o login do menor responde `aguardando-responsavel` (e reenvia o link vencido).
   3. O responsável vê `GET /responsaveis/menores` e `GET /responsaveis/menores/{menor_id}` (perfil, vínculos ativos e consentimentos), e concede ou revoga em `/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos`. Revogar o de serviço suspende a conta do menor; conceder de novo a reativa.
4. **Data de nascimento** (só a administração, com o usuário dono): `.venv-baseline\Scripts\python.exe -m senpai_backend admin data-nascimento --email <e-mail> --data AAAA-MM-DD`. A idade mínima vem de `SENPAI_IDADE_MINIMA` (padrão 18), a mesma da API.
5. **Cuidados:**
   - Os vídeos enviados antes da F06-07c1 ficam sem consentimento nem declaração (campos nulos). Desde a F06-07c2, o envio de keypoints também exige o consentimento de serviço.
   - O downgrade desta revisão (`alembic downgrade 8b2d4f6e1a93`) para se houver consentimentos, pedidos de responsável, contas nas situações novas ou vídeos com a declaração; apagá-los antes exige aprovação.

### Exportação e exclusão da conta (F06-07c2)

Decisões T8 e T10 e recomendações P1 a P5 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/me/exportacao`, `/api/v1/me/exportacoes`, `/api/v1/me/exclusao`, `/api/v1/auth/exclusao/cancelar` e, pelo menor, em `/api/v1/responsaveis/menores/{id}/...`. Sem dependência nova. O trabalhador (`senpai_worker`) executa as duas tarefas.

1. **Migração** (uma vez, com a `SENPAI_DATABASE_URL` do dono no ambiente do processo): `.venv-baseline\Scripts\python.exe -m alembic -c apps\backend\alembic.ini upgrade head`. Depois, reconstruir a imagem e subir `api` e `worker` de novo.
2. **Exportação:**
   1. `POST /me/exportacao` com `{"incluir_midia": false}` (ou `true`, para os vídeos e os keypoints) responde 202 com a exportação `pendente`.
   2. Acompanhe em `GET /me/exportacoes`. Quando `disponivel` for `true`, `GET /me/exportacoes/{id}/url` dá a URL (GET, 5 minutos). O ZIP vem como anexo; o `sha256` da lista confere o arquivo.
   3. O arquivo vale 7 dias. `python -m senpai_backend objetos limpar` apaga as exportações vencidas, além dos envios abandonados.
3. **Exclusão:**
   1. `POST /me/exclusao` com `{"senha": ..., "codigo": ...}` (código do aplicativo ou de recuperação). Responde 202 com `executar_em` (daqui a 7 dias), apaga o cookie e bloqueia a conta.
   2. Para desistir, abra o link do e-mail (`/cancelar-exclusao?token=...`), que chama `POST /auth/exclusao/cancelar` com `{"token": ...}`. Depois do prazo, o trabalhador apaga os dados e o link não vale mais.
   3. O responsável faz o mesmo pelo menor, em `/responsaveis/menores/{menor_id}/exportacao` e `/responsaveis/menores/{menor_id}/exclusao`, com a própria senha e o próprio MFA.
4. **Cuidados:**
   - Não há como desfazer a exclusão depois que o trabalhador roda. As cópias de segurança do volume guardam os dados até a rotação delas.
   - Quem é o único gestor ativo de um dojo recebe `ultimo-gestor`: outra pessoa precisa assumir a gestão antes.
   - Uma exclusão que falhe de vez (`exclusao.falhou` na auditoria) deixa a conta bloqueada: precisa da operação.
   - O downgrade desta revisão (`alembic downgrade 5e7a9c1d3f40`) para se houver tarefas da conta, exportações, contas em exclusão ou excluídas, ou tokens de cancelamento; apagá-los antes exige aprovação.

### Administração da plataforma (F06-08b)

Recomendações V1 a V9 em [F06-backend-apis.md](F06-backend-apis.md). Rotas em `/api/v1/admin`, só para o administrador da plataforma, com a sessão completa (com MFA). Sem dependência nova.

1. **Migração** (uma vez, com a `SENPAI_DATABASE_URL` do dono no ambiente do processo): `.venv-baseline\Scripts\python.exe -m alembic -c apps\backend\alembic.ini upgrade head`. Depois, reconstruir a imagem e subir `api` e `worker` de novo.
2. **Dojos:** `GET /admin/dojos` lista os dojos, do mais novo para o mais antigo, com as contagens de gestores, professores e kendocas ativos e de convites pendentes; sem nomes nem e-mails. Página de 50 (`limite` até 100); a seguinte vem com `antes` e `antes_id`, o `criado_em` e o `id` do último item.
3. **Suspensão:**
   1. `POST /admin/usuarios/{id}/suspender` com `{"motivo": ...}`: `seguranca`, `uso_indevido` ou `pedido_do_titular`. A conta para na hora: as sessões terminam e o login responde `conta-suspensa`. Dados, compartilhamentos e tarefas ficam.
   2. `POST /admin/usuarios/{id}/reativar` devolve a conta a `ativa`.
   3. O ID da conta aparece na lista de membros de cada dojo. Pela API, ninguém suspende a si mesmo nem outro administrador; só uma conta `ativa` é suspensa, e só uma `suspensa` é reativada (o resto responde 409 `situacao-incompativel`).
4. **Linha de comando** (com a URL do dono; vale também para administradores):
   ```
   .venv-baseline\Scripts\python.exe -m senpai_backend admin suspender --email <e-mail> --motivo seguranca
   .venv-baseline\Scripts\python.exe -m senpai_backend admin reativar --email <e-mail>
   ```
   O `reativar` também devolve a `ativa` o menor que ficou sem responsável (o responsável excluiu a conta). Com um responsável vigente, a decisão é dele.
5. **Menor sem responsável:** quando o responsável exclui a conta, o menor fica `suspensa_responsavel`, com as sessões encerradas. Volta a `ativa` sozinho no primeiro login depois da maioridade.
6. **Matriz de autorização:** [F06-matriz-autorizacao.md](F06-matriz-autorizacao.md) é gerado de `apps/backend/tests/matriz_autorizacao.py`. Depois de mudar a tabela (com aprovação), rode em `apps/backend`: `..\..\.venv-baseline\Scripts\python.exe tests\matriz_autorizacao.py`.
7. **Cuidados:** o downgrade desta revisão (`alembic downgrade 7c2e4a9b1d60`) para se houver suspensões registradas; apagá-las antes exige aprovação.

### Carga básica (F06-08c)

Recomendações W1 a W8 em [F06-backend-apis.md](F06-backend-apis.md). Mede a API do Compose local como linha de base, sem metas (U9). Detalhes dos cenários e das saídas em [tools/carga/README.md](../tools/carga/README.md). Sem dependência nova.

1. **Pré-requisitos:** `api` e `worker` no ar na porta 8080; a pasta dos e-mails da API (`SENPAI_EMAIL_DIR`) acessível pelo Windows; a `SENPAI_DATABASE_URL` do dono no ambiente do processo, para conceder o administrador.
2. **Execução** (cerca de 16 minutos com os padrões):
   ```
   .venv-baseline\Scripts\python.exe tools\carga\carga.py --saida D:\Projetos\Senpai-MS\test-runs\carga_<data> --emails D:\Projetos\Senpai-MS\emails --docker "wsl.exe -d Ubuntu-24.04 -- docker" --hardware "<processador, núcleos e memória>" --segredos <arquivo temporário fora do repositório>
   ```
   O resumo fica em `resumo.md` na pasta de saída.
3. **Cuidados:**
   - Cada execução cria 7 contas `demo-f0608c-*`, um dojo e análises no `senpai_db`. Apagá-los exige aprovação.
   - O cadastro aceita 10 contas por IP a cada 15 minutos: entre duas execuções, espere a janela seguinte.
   - Confira os logs dos contêineres contra o arquivo de `--segredos` e apague o arquivo depois.

## 15. Design system e site institucional (F07-02)

Requer o Node.js 26.15.0 LTS. Os comandos são rodados na raiz do repositório, que tem os npm workspaces `packages/browser-engine` (desde a F07-05a, seção 12), `packages/ui`, `apps/site` e `apps/frontend` (desde a F07-03) e um `package-lock.json` só.

```
npm ci --ignore-scripts
npm run check
npm run build
```

- **`npm run check`:** em cada pacote, `tsc`, ESLint, Prettier e Vitest com jsdom, com cobertura mínima de 80%. Um pacote só: `npm run check -w packages/ui` ou `-w apps/site`.
- **`npm run build`:** gera `apps/site/dist` e roda `apps/site/scripts/conferir-dist.mjs` (CSP, `noindex` só na subpágina, sem sitemap).
- **Site em desenvolvimento:** `npm run dev -w apps/site`, em `http://localhost:5175`. A homepage fica em `/` e a subpágina em `/ambientes/`. A CSP só entra no build; para vê-la, `npm run build` e depois `npm run preview -w apps/site`.
- **Configuração do site:** `apps/site/public/config.json` (endereço do sistema de produção) e `ambientes.json` (ambientes fora de produção), com os valores de desenvolvimento. Mais detalhes em `apps/site/README.md`.
- **Disco:** o `node_modules` da raiz fica no D:, junto do repositório.

## 16. Sistema e E2E (F07-03)

O sistema fica em `apps/frontend` (seção 15 para os comandos de qualidade e build). Para só ligar o sistema, use `tools/dev/ligar.sh` (manual, seção 4.4); esta seção é para o desenvolvimento e o E2E.

- **Em desenvolvimento:** `npm run dev -w apps/frontend` abre o sistema em `http://localhost:5173`. O Vite encaminha `/api`, WebSocket incluído, para a API na porta 8080. A API precisa aceitar essa origem, e os links dos e-mails precisam apontar para ela. Sem mudar o `.env`, suba o Compose (no Ubuntu) com:
  ```bash
  export SENPAI_API_PORT=8080 SENPAI_API_ORIGENS=http://localhost:5173,http://127.0.0.1:8080 SENPAI_APP_URL=http://localhost:5173
  docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core up -d --wait api worker
  ```
- **Motor de análise (F07-05a):** o servidor de desenvolvimento serve o modelo de pose local, `models/pose/yolo26/yolo26n-pose.onnx` (fora do Git, seção 11), em `/modelo/yolo26n-pose.onnx`, e acrescenta ao `/config.json` o bloco `modelo`, com o SHA-256 do `manifest.json`. Sem o arquivo, a tela `/motor` diz que a análise não está disponível. O build não leva o modelo, e o `scripts/conferir-dist.mjs` confere isso (decisão D3 da F04). O servidor manda os cabeçalhos de isolamento entre origens (COOP e COEP), que liberam várias threads no WebAssembly. A CSP do build ainda não libera o WebAssembly (`'wasm-unsafe-eval'`): a mudança tem proposta própria, junto da decisão da #5. Ela libera `blob:` só para vídeo (`media-src`), para o player do resultado reabrir o arquivo local (F07-06b).
- **Cookie de sessão:** o cookie é `Secure`, e o Chromium o aceita em `http://localhost` (S5; conferido pelo E2E em 2026-12-18). Use `localhost`, não `127.0.0.1`, no navegador.
- **Tipos da API:** `npm ci --ignore-scripts` em `tools/openapi-ts` (uma vez) e `npm run api:gerar -w apps/frontend` depois de cada mudança no `openapi.json`.
- **E2E (Playwright, local e, desde a F07-08b, também no CI):**
  - Os navegadores ficam no D:, fora do repositório. Instalação única, em `apps/frontend`, no Git Bash:
    ```bash
    export PLAYWRIGHT_BROWSERS_PATH='D:\Projetos\Senpai-MS\playwright-navegadores' NODE_OPTIONS=--use-system-ca
    npx playwright install chromium
    ```
    São cerca de 1 GB, com o Chromium, o *headless shell* e o ffmpeg.
  - Com a API no ar como acima, em `apps/frontend`:
    ```bash
    export PLAYWRIGHT_BROWSERS_PATH='D:\Projetos\Senpai-MS\playwright-navegadores'
    export SENPAI_E2E_EMAILS='<SENPAI_EMAIL_DIR do .env, visto do Windows>'
    npm run e2e
    ```
  - **`SENPAI_E2E_EMAILS`:** se a `SENPAI_EMAIL_DIR` do `.env` está em `/mnt/d/...`, use o caminho do Windows (`D:/...`). Se está dentro do Ubuntu, use `\\wsl.localhost\Ubuntu-24.04\...`.
  - O Playwright sobe o sistema (5173) e o site (5175), se ainda não estiverem no ar. O preparo (`e2e/preparo.mjs`) cria a cada execução uma conta `demo-f07-e2e-*@example.invalid` e confirma o e-mail pelo `.eml`; o `e2e/publicas.spec.ts` cria outra pela tela de cadastro e pede uma recuperação de senha; o `e2e/conta.spec.ts` cria um adulto e um menor com ele de responsável, pede uma exportação (precisa do trabalhador no ar) e agenda e cancela a exclusão do adulto. As contas ficam no banco local (decisão Y11). O `e2e/dojo.spec.ts` e o `e2e/ensino.spec.ts` criam, cada um, mais duas contas e um dojo e tornam uma das contas administradora pelo comando da seção 11, item 2. O `e2e/motor.spec.ts` cria mais uma conta, abre o modelo real e, com a mesma conta, que vira administradora, cria um dojo, se convida como kendoca e analisa duas lutas (a segunda com o vídeo enviado) e um treino com um vídeo sintético gerado no navegador, abrindo o resultado das lutas, pedindo a correção de Aka e Shiro da primeira e adicionando outro ângulo à sessão da segunda, e por fim filtra o histórico, exporta o resultado em JSON e Markdown e abre o painel (F07-05b, F07-06b, F07-06c, F07-07b e F07-07c); sem o `.onnx` local, ele é pulado sem criar conta. A análise precisa do trabalhador no ar e da `SENPAI_POSE_PESOS_SHA256` com o SHA-256 do `.onnx` (seção 14). Cada execução completa faz dez pedidos, o limite inteiro de 10 cadastros ou recuperações por IP a cada 15 minutos: espere 15 minutos entre duas execuções completas.
  - Para o `e2e/dojo.spec.ts`, o `e2e/ensino.spec.ts` e a análise do `e2e/motor.spec.ts`, defina no terminal `SENPAI_E2E_PYTHON` (o `python.exe` do `.venv-baseline`) e `SENPAI_DATABASE_URL` (a URL do dono do banco local, seção 13, item 3). Sem elas, esses testes são pulados com o motivo. Não grave a URL em arquivo.
  - Relatório em `apps/frontend/playwright-report/` e rastros das falhas em `test-results/`, fora do Git.
  - **MFA obrigatório:** o E2E segue o MFA obrigatório. Se a API estiver com `SENPAI_MFA_OBRIGATORIO=0` (MFA-1), o preparo para com o motivo: suba a API de novo sem a variável.
  - **Estados de falha (F07-08b):** o `e2e/acesso.spec.ts` corta os pedidos a `/api` no navegador (API indisponível), revoga a sessão de outro navegador e termina com 5 senhas erradas, que bloqueiam a conta do preparo por 15 minutos (429). O `e2e/dojo.spec.ts` confere a conta suspensa. Não há cadastro a mais.
  - **Nginx (F07-08b):** o `e2e/nginx.spec.ts` confere o site (8090) e o sistema (8091) da seção 17. Ele precisa do perfil `web` no ar e da origem `http://localhost:8091` em `SENPAI_API_ORIGENS`; sem o perfil, é pulado com o motivo. Com `SENPAI_E2E_EXIGIR_NGINX=1`, falha em vez de pular.
  - **No CI (HH7):** o job `E2E (Compose e Playwright)` sobe o Compose no runner e roda a suíte sem o modelo (o motor é pulado). O relatório fica como artefato por 7 dias. O job não é obrigatório no merge até 5 execuções verdes seguidas.

## 17. Site e sistema no Compose (F07-08a)

O `tools/dev/ligar.sh` faz os passos 1 e 2 desta seção, com as migrações pendentes antes; o `tools/dev/desligar.sh` desliga sem apagar dados (manual, seção 4.4, #177).

O perfil `web` serve o site (`senpai_site`) e o sistema (`senpai_web`) pelo nginx, a partir do mesmo build de produção (decisões HH2 a HH5). O sistema encaminha `/api` e o WebSocket para o serviço `api`, na mesma origem. Por isso, suba junto o perfil `core`.

1. **Construir as imagens** (no Ubuntu, na raiz do repositório). O build roda o `npm ci` pelo `package-lock.json` da raiz e o `npm run build` dos dois apps, com as conferências do `dist`. Atrás de um antivírus que inspeciona o HTTPS, a CA da seção 7 (`SENPAI_BUILD_CA_FILE`) vale também para o npm:
   ```bash
   docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile web build site web
   ```
2. **Subir tudo.** A API precisa aceitar a origem do sistema (`http://localhost:8091`). Os links dos e-mails abrem onde a `SENPAI_APP_URL` mandar. Sem mudar o `.env`:
   ```bash
   export SENPAI_API_PORT=8080 SENPAI_API_ORIGENS=http://localhost:5173,http://127.0.0.1:8080,http://localhost:8091 SENPAI_APP_URL=http://localhost:8091
   docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core --profile web up -d --wait
   ```
   Para continuar usando o servidor de desenvolvimento nos links (E2E da seção 16), mantenha `SENPAI_APP_URL=http://localhost:5173`.
   Para testes gerais sem MFA (MFA-1), acrescente `SENPAI_MFA_OBRIGATORIO=0` ao mesmo `export`, nunca ao `.env`. Para voltar ao MFA obrigatório, suba de novo sem a variável.
3. **Endereços:** site em `http://localhost:8090` (subpágina em `/ambientes/`) e sistema em `http://localhost:8091`. As portas mudam com `SENPAI_SITE_PORT` e `SENPAI_WEB_PORT`.
4. **Configuração por ambiente (Y7):** o `config.json` do sistema, o `config.json` do site e o `ambientes.json` vêm de `infrastructure/docker/web/config/`, montados só para leitura. Outro ambiente aponta `SENPAI_WEB_CONFIG`, `SENPAI_SITE_CONFIG` e `SENPAI_SITE_AMBIENTES` para os próprios arquivos, sem reconstruir a imagem.
5. **Cabeçalhos:** o nginx manda a mesma CSP do build, com `frame-ancestors 'none'`, além de `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options` e `Permissions-Policy` (no sistema, a câmera fica liberada para a própria origem, por causa da luta ao vivo; no site, bloqueada). No sistema, também `X-Robots-Tag: noindex` e o isolamento entre origens (COOP e COEP). No site, o `noindex` vale só para `/ambientes/`. Os arquivos com hash em `/assets/` têm cache de um ano; as páginas e os `.json`, `no-cache`.
6. **Limitações:**
   - **Análise:** fica indisponível no sistema servido aqui. O build não leva o modelo de pose nem libera o WebAssembly na CSP, até a decisão da #5. A análise continua só no servidor de desenvolvimento (seção 16).
   - **Limites por IP:** a API vê o IP do nginx, e não o do navegador. Os limites por IP (cadastro, recuperação) valem para todos os acessos pelo `senpai_web` juntos.
   - **Cookie `Secure`:** em `http://localhost`, o Chromium aceita o cookie de sessão; Firefox e Safari não foram testados.

## 18. Gateway RTSP (F08-08b)

O gateway (MediaMTX 1.23.0, [ADR 0016](adr/0016-gateway-rtsp-webrtc.md)) puxa o RTSP do celular ou da câmera IP e o repassa ao navegador por WebRTC. As decisões estão no [F08-streaming-multicamera.md](F08-streaming-multicamera.md), em B1 a B12.

1. **Ligar:** `SENPAI_GATEWAY_REDES` no `.env` e `tools/dev/ligar.sh --gateway` (manual, seção 4.4). O script sobe o serviço `gateway` no perfil `stream` e dá à API e ao gateway um segredo novo a cada partida.
2. **Variáveis da API:** `SENPAI_GATEWAY_API`, `SENPAI_GATEWAY_SEGREDO` e `SENPAI_GATEWAY_REDES` vêm juntas ou nenhuma. O segredo tem pelo menos 32 caracteres. As redes são IPv4 privadas, fora de loopback e de link-local. `SENPAI_GATEWAY_WHEP_URL` tem padrão `http://127.0.0.1:8889`. Sem elas, as rotas da fonte RTSP respondem `503 gateway-indisponivel`.
   - **Log do gateway (#266):** só avisos e erros. Para diagnosticar quedas, `tools/dev/ligar.sh --gateway --log-gateway` grava também cada conexão, com os IPs, naquela execução. Ligue de novo sem a opção ao terminar.
3. **Portas:** WHEP em 8889/TCP e mídia em 8189, por UDP e por TCP (F08-08c, W8), em `127.0.0.1`; com `SENPAI_GATEWAY_IP`, nesse IP. A API de controle (9997) fica só na rede do Compose.
4. **Configuração:** `infrastructure/docker/gateway/mediamtx.yml`, montado só para leitura. Os caminhos criados pela API ficam só na memória do gateway: reiniciá-lo apaga todos.
5. **Limitações:**
   - com o Docker no WSL em modo NAT, o `localhost` repassa o UDP e o TCP do WebRTC (conferido na F08-08c), mas o `SENPAI_GATEWAY_IP` não funciona: o WSL não abre portas no IP da rede local;
   - a luta ao vivo com a fonte RTSP funciona no servidor de desenvolvimento (seção 16). O sistema servido pelo nginx não tem o modelo, até a #5.
6. **E2E local com o celular falso (F08-08c):**
   ```bash
   tools/dev/ligar.sh
   tools/dev/celular-falso.sh            # mostra a rede a usar no passo seguinte
   SENPAI_GATEWAY_REDES=<rede mostrada> tools/dev/ligar.sh --gateway
   ```
   - Defina `SENPAI_E2E_RTSP_ARQUIVO` com o arquivo que o script indicou, além das variáveis da seção 16. O teste fica em `e2e/motor.spec.ts`, depois da luta ao vivo.
   - O endereço do celular falso, com a senha, fica só nesse arquivo.
   - O mesmo contêiner faz de câmera IP sem usuário e senha, nos caminhos `/aberta` (H.264) e `/h265` (F08-08e). O teste usa o primeiro.
   - No fim, rode `tools/dev/celular-falso.sh --parar` e `tools/dev/ligar.sh`.
7. **Celular na conta (F08-08f):** `tools/dev/ligar.sh --celular` liga o gateway e aceita o app SenpAI Camera, só nesta execução. Pede `SENPAI_GATEWAY_REDES` com a rede do Wi-Fi, como o `--gateway`.
   - **Pelo Wi-Fi (F08-08i):** o script abre a porta 8443 com HTTPS, só com as rotas do app, e mostra o endereço e o código a conferir no app. A porta fica aberta na rede até você ligar sem `--celular` ou desligar. O uso no app depende da etapa 3 da #262.
   - **Certificado:** fica em `%LOCALAPPDATA%\SenpAI\celular` e é reaproveitado. Não copie nem envie o `chave.pem`. Para trocar o certificado, tire os dois arquivos da pasta; o app vai pedir o código novo.
   - **Se o celular não alcançar o computador:** confira se os dois estão no mesmo Wi-Fi, sem ser o de visitantes, e se o firewall libera a porta 8443 na rede privada.
   - **Pelo cabo,** com a depuração ligada: `adb reverse tcp:8080 tcp:8080`. No app, o servidor é `http://127.0.0.1:8080`. O vídeo continua pelo Wi-Fi.
   - **Se o app abrir só com a senha, sem pedir o código ou a digital quando deveria:** ele pode estar sem servidor. Nesse caso, confere a senha no próprio celular e mostra só os dados locais. O túnel do `adb reverse` some quando o cabo ou a depuração reconecta: confira com `adb reverse --list`, refaça-o e, em Configurações > Conta SenpAI, toque em "Conectar", que exige o servidor.
   - Na luta ao vivo, os celulares aparecem em "Seus celulares" (F08-08g). O app precisa dos itens M7 a M9.
8. **Medição com um celular real (F08-08d):** o celular com o app SenpAI Camera e o computador ficam no mesmo Wi-Fi, numa rede de confiança.
   ```bash
   SENPAI_GATEWAY_REDES=<rede do Wi-Fi, como 192.168.1.0/24> tools/dev/ligar.sh --gateway
   npm run dev -w apps/frontend          # em outro terminal
   node tools/dev/medir-celular.mjs
   ```
   - Abrem duas janelas: o sistema e a tela de teste, que alterna entre claro e escuro a cada 2 a 3 s. Evite se alguém por perto tiver fotossensibilidade.
   - Filme só a tela de teste, sem pessoas, com ela ocupando a imagem. Na janela do sistema, entre na conta, adicione o celular e comece a luta ao vivo com a gravação desligada. No fim, cancele a luta.
   - Cada luta é uma rodada, com um JSON próprio em `senpai-medicao-celular`, na pasta temporária. Fechar a janela do sistema termina a medição.
   - `node tools/dev/medir-celular.mjs --autoteste` confere a medida do atraso em cerca de 30 s, sem o sistema e sem o celular.
