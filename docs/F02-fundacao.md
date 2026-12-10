# Fase 02: fundação arquitetural (andamento)

- **Issues:** #6 (ambiente, fechada) e #59 (etapas F02-02 a F02-06)
- **Requisitos:** PR-02, PR-09, PR-10
- **Gate:** AC-08/10, que exige três coisas:
  - execução local com Compose e Kubernetes comprovada;
  - GPU validada, ou bloqueio explícito;
  - build e testes reproduzíveis.

Decisões do ambiente: [ADR 0005](adr/0005-ambiente-local-de-conteineres.md).

## Etapas

| Etapa | Conteúdo | Situação |
|---|---|---|
| F02-01 | Registro do ambiente: ADR 0005, SETUP e evidências | concluída (PR #58) |
| F02-02 | Lockfile para Linux e imagem do motor de IA, com teste rápido do YOLO26 em modo estrito | concluída (PR #60) |
| F02-03 | Docker Compose com os perfis Core, AI e Full | em revisão |
| F02-04 | Kubernetes: manifests, plugin de GPU da NVIDIA e job de teste | proposta pendente |
| F02-05 | CI no GitHub Actions: ruff, mypy e testes sem GPU | proposta pendente |
| F02-06 | Ambientes, modelo de variáveis sem segredos, plano de capacidade, relatório e aceite | proposta pendente |

Cada etapa tem proposta e aprovação próprias.

## Evidências do ambiente (observado em 2026-12-10)

| Verificação | Resultado |
|---|---|
| Windows e virtualização | Windows 11 Home 26H2; virtualização ligada no firmware |
| WSL | 2.7.12; distribuições `Ubuntu-24.04` e `docker-desktop`, ambas em WSL2 |
| Limites do WSL (`%USERPROFILE%\.wslconfig`) | 16 GB de memória, 8 processadores, 8 GB de swap |
| `nvidia-smi` no Ubuntu | disponível pelo driver do Windows (`/usr/lib/wsl/lib`) |
| Docker | 29.10.1 (Docker Desktop 4.102.0); runtimes `runc` e `nvidia` |
| GPU num contêiner | `docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi` mostra a RTX 4050 Laptop, driver 621.24, 6.141 MiB |
| Kubernetes | nó `docker-desktop` com estado `Ready`, v1.36.1, runtime `docker://29.10.1`, consultado pelo Ubuntu |
| `kubectl` no Windows | falha: o Norton troca o certificado do cluster (ADR 0005, decisão 2) |
| Discos virtuais | todos no D:: Docker com 3,6 GB e Ubuntu com 2,2 GB |
| Espaço livre | C: com 24,8 GB e D: com 50,5 GB |

## Achados

| # | Achado | Situação |
|---|---|---|
| E1 | O Norton intercepta a conexão local com o Kubernetes (`127.0.0.1:6443`) e o tráfego HTTPS dos programas do Windows. | Contornado usando `docker` e `kubectl` pelo Ubuntu (ADR 0005) |
| E2 | O repositório no GitHub é público. | Ligado à decisão #5; para o CI, os runners padrão do GitHub Actions não têm custo |
| E3 | A distribuição Kali, vista na F00, não existe mais no WSL. | Só registro |

## Imagem do motor de IA (F02-02, observado em 2026-12-10)

| Verificação | Resultado |
|---|---|
| Lockfile de Linux | 70 pacotes com hashes, com as mesmas versões do ambiente de referência (torch 2.14.1+cu126, ultralytics 8.4.230, numpy 1.26.4, opencv 4.11.0.86). Só existem no Linux: as bibliotecas CUDA da NVIDIA e o `triton`, que no Windows vêm dentro do torch |
| Base | `python:3.11.9-slim-bookworm`, fixada pelo digest `sha256:8fb0991…c317` (glibc 2.36) |
| Build | estágios `runtime` (`senpai/ai-engine:dev`) e `test` (`senpai/ai-engine:dev-test`), cerca de 12 GB cada, com camadas compartilhadas |
| Usuário | `senpai` (uid 1000), sem privilégios |
| Teste rápido com GPU | Python 3.11.9, torch 2.14.1+cu126, CUDA 12.6, RTX 4050; YOLO26 carregado em modo estrito (SHA-256 `eb3bb826…22a9`), FP16; 4 pessoas em `bus.jpg`. Os ~2,9 s da primeira inferência incluem o ajuste inicial da GPU e não medem desempenho |
| Sem GPU | falha com "CUDA solicitada, mas indisponível. Não há fallback para CPU" |
| Suíte no contêiner, com GPU e sem a marca `legacy` | kendo-rules 97, schemas 89, video-engine 47, ai-engine 379 aprovados; 1 pulado: o teste do achado A1 precisa do `.pt` falso do legado, que fica fora da imagem e roda no Windows |

**O que a suíte no contêiner não cobre:**
- **Testes contra o legado:** 41 do kendo-rules, 6 do video-engine e 981 do ai-engine não rodam aqui, porque o legado não entra na imagem. Eles continuam rodando no Windows.
- **Cobertura:** não é medida no contêiner. Continua sendo medida no Windows.

## Achados da imagem

| # | Achado | Situação |
|---|---|---|
| E4 | 37 testes do motor sem a marca `legacy` leem arquivos de configuração do legado (`calibration_profiles.json`, `exercise_catalog.json`). | Os dois arquivos entram só no estágio `test`, sem o resto do legado |
| E5 | Os pacotes de sistema (`libgl1`, `libglib2.0-0`) não ficam fixados por versão: um build futuro pode trazer outra versão. | Limite registrado da reprodutibilidade |
| E6 | Sem o volume do modelo, a carga falha com `FileNotFoundError` do manifesto, e não com `ModelLoadError`. Falha do mesmo jeito, mas com outra mensagem. | Só registro; mudar exige proposta |
| E7 | O disco virtual do Docker chegou a 26,6 GB: cerca de 13,7 GB de imagens e 11,9 GB de cache de build. O D: ficou com 29,3 GB livres. | Limpeza do cache só com autorização |
| E8 | O pytest e o pytest-cov entram também no estágio `runtime`, porque o lockfile é único. | Separar no endurecimento da F06 |
| E9 | A suíte não roda numa única chamada do pytest para os quatro pacotes: cada um tem marcas próprias e precisa da sua configuração. | Resolvido com `run-tests.sh`, um pacote por vez |

## Docker Compose (F02-03, observado em 2026-12-10)

| Verificação | Resultado |
|---|---|
| `docker compose config --quiet` (Compose v5.8.1) | arquivo válido |
| Serviços por perfil | `core`: nenhum; `ai` e `full`: `ai-engine-smoke`; `test`: `ai-engine-tests`; sem perfil: nenhum |
| Volume do modelo | bind somente leitura `models/pose/yolo26` → `/app/models/pose/yolo26` |
| `ai-engine-smoke`, com GPU reservada pelo Compose | RTX 4050, CUDA 12.6, YOLO26 estrito (SHA `eb3bb826…`), FP16; 4 pessoas |
| `ai-engine-tests` | kendo-rules 97, schemas 89, video-engine 47, ai-engine 379 aprovados; 1 pulado (A1). Igual ao `docker run` da F02-02 |
| Limpeza | o `run` deixa a rede `senpai_default`; o `down` a remove |

**Achado E10:** o perfil `core` está vazio. O kit pede os perfis Core, AI e Full, mas o ADR 0005 proíbe subir serviços sem necessidade comprovada. O `core` recebe os serviços na F05/F06.
