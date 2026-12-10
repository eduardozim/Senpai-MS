# Fase 02: fundação arquitetural (andamento)

- **Issue:** #6
- **Requisitos:** PR-02, PR-09, PR-10
- **Gate:** AC-08/10, que exige três coisas:
  - execução local com Compose e Kubernetes comprovada;
  - GPU validada, ou bloqueio explícito;
  - build e testes reproduzíveis.

Decisões do ambiente: [ADR 0005](adr/0005-ambiente-local-de-conteineres.md).

## Etapas

| Etapa | Conteúdo | Situação |
|---|---|---|
| F02-01 | Registro do ambiente: ADR 0005, SETUP e evidências | em revisão |
| F02-02 | Lockfile para Linux e imagem do motor de IA, com teste rápido do YOLO26 em modo estrito | proposta pendente |
| F02-03 | Docker Compose com os perfis Core, AI e Full | proposta pendente |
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
