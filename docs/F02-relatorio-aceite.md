# Relatório de aceite da Fase 02: fundação arquitetural

- **Data:** 2026-12-11
- **Issues:** #6 (ambiente, fechada) e #59 (etapas F02-02 a F02-06)
- **Situação:** **aceita** pelo responsável em 2026-12-11, com as pendências da seção 8 transferidas (seção 12)

Este relatório segue o "Modelo de aceite da fase" do [ROADMAP](ROADMAP.md). Neste documento:
- **Observado** é o que foi executado e medido.
- **Inferido** é o que vem da leitura do código ou da configuração.
- **Pendente** é o que não foi feito.

Os detalhes de cada etapa e os achados E1 a E17 estão em [F02-fundacao.md](F02-fundacao.md).

## 1. Fase e escopo aprovado

O prompt da fase (`prompts/02_FASE_FUNDACAO_ARQUITETURAL.md`) pede:
- ADRs, monorepo, interfaces de domínio, contratos de API e eventos;
- Docker Compose com os perfis Core, AI e Full;
- validar Windows/WSL2, `nvidia-smi`, CUDA em contêiner e Kubernetes local desde o início;
- separar dev, test, homologação e prod;
- CI inicial, segredos, healthchecks e volumes;
- não subir todos os serviços sem necessidade comprovada.

O gate de aceite é o AC-08/10: execução local com Compose e Kubernetes comprovada, GPU validada ou bloqueio explícito, e build e testes reproduzíveis.

Durante a fase, o responsável decidiu que a inferência roda só no navegador ([ADR 0006](adr/0006-inferencia-somente-no-navegador.md)). Isso tirou a GPU do Kubernetes e do servidor do escopo.

## 2. Alterações autorizadas

| Etapa | Conteúdo | PR e merge |
| --- | --- | --- |
| F02-01 | ADR 0005, SETUP seção 5 e evidências do ambiente | #58, `c4601a7` |
| F02-02 | Lockfile de Linux e imagem do motor de IA, com teste rápido do YOLO26 | #60, `3f3ce6a` |
| F02-03 | Docker Compose com os perfis `core`, `ai`, `full` e `test` | #61, `b61efd1` |
| F02-04 | Kubernetes local: namespace, volume do modelo e Job de testes | #62, `031a321` |
| ADR 0006 | Inferência só no navegador, com WebGPU e fallback para CPU | #64, `5e5c689` (issue #63) |
| F02-05 | CI no GitHub Actions: ruff, mypy e testes sem GPU | #65, `f84330b` |
| F02-06 | ADR 0007 (ambientes e segredos), `.env.example`, este relatório e a proteção do `main` | PR desta etapa |

Antes da F02-01, o monorepo, o lockfile com hashes e o kit de governança já existiam, das fases anteriores.

## 3. Evidências (observado)

### 3.1 Ambiente (2026-12-10)

- **Máquina:** Windows 11 Home, WSL 2.7.12 e Ubuntu 24.04.
- **Docker:** Docker Desktop 4.102.0, motor 29.10.1.
- **Kubernetes:** v1.36.1, um nó `Ready`.
- **Uso pelo Ubuntu:** `docker` e `kubectl` são usados pelo Ubuntu, por causa do Norton (achado E1, ADR 0005).

### 3.2 Relatório de GPU

| Onde | Resultado |
| --- | --- |
| Ubuntu no WSL | `nvidia-smi` disponível pelo driver do Windows |
| Contêiner (`docker run --gpus all`) | RTX 4050 Laptop, driver 621.24, 6.141 MiB |
| Imagem do motor | Python 3.11.9, torch 2.14.1+cu126, CUDA 12.6; YOLO26 em modo estrito (SHA-256 `eb3bb826…22a9`), FP16; 4 pessoas em `bus.jpg` |
| Imagem do motor, sem GPU | falha explícita: "CUDA solicitada, mas indisponível. Não há fallback para CPU" |
| Compose (`ai-engine-smoke`) | mesmo resultado da imagem |
| Kubernetes | o plugin de GPU da NVIDIA falha com `ERROR_LIBRARY_NOT_FOUND`, com o runtime padrão `runc` e com `nvidia`; o driver não é injetado nos pods (achado E12). **Fora do escopo** pelo ADR 0006 |

### 3.3 Testes

| Onde | Resultado |
| --- | --- |
| Contêiner da imagem `test` e Compose (`ai-engine-tests`), com GPU, sem legado | kendo-rules 97, schemas 89, video-engine 47 e ai-engine 379 aprovados; 1 pulado (achado A1, `.pt` falso do legado fora da imagem) |
| Kubernetes, Job `ai-engine-tests-cpu`, sem GPU e sem legado | `Complete` em 95 s: 97, 89, 47 e 370 aprovados |
| GitHub Actions, 3 execuções (PR #65 e push no `main`) | aprovadas; ruff e mypy sem problemas; 97, 89, 47 e 370 aprovados |
| mypy do ai-engine no Windows, depois do ajuste da F02-05 | sem problemas |

### 3.4 Reprodutibilidade

- **Lockfiles com hashes**, todos nas mesmas versões do ambiente de referência:
  - Windows: `baseline-py311-win-cu126.txt`;
  - imagem do motor no Linux: `engine-py311-linux-cu126.txt`, 70 pacotes;
  - CI: `ci-py311-linux.txt`, 23 pacotes.
- **Imagem base:** fixada por digest.
- **Ações do CI e imagem auxiliar do Kubernetes:** fixadas por SHA ou digest.

## 4. Cobertura

| Onde | kendo-rules | schemas | video-engine | ai-engine |
| --- | --- | --- | --- | --- |
| CI, sem legado e sem GPU (mínimo de 80%) | 100% | 100% | 100% | 87,56% |
| Windows, suíte completa (última execução: F03, 2026-12-10, commit `ce98945`) | 100% | 100% | 100% | 100% |

A F02 não mudou código de produção. A única mudança em código de configuração do motor foi o ajuste do mypy na F02-05. Por isso a suíte completa do Windows não foi repetida.

## 5. Testes não realizados e motivo

- **Teste do YOLO26 com GPU no Kubernetes:** a GPU não chega aos pods (E12). Ficou fora do escopo pelo ADR 0006.
- **Suíte completa do Windows e suíte do legado:** não foram repetidas na F02, porque não houve mudança de código de produção.
- **Dry-run do Kubernetes em 2026-12-11:** não foi repetido, porque o Docker Desktop estava parado. Os manifests são os mesmos validados em 2026-12-10.
- **Do AC-08, dependem de serviços que ainda não existem:** testes concorrentes e política de admissão; métricas e alertas; restauração; Terraform; portabilidade.
- **Healthchecks:** não há serviço contínuo. Entram com a API, na F06.

## 6. Plano de capacidade (valores medidos)

| Recurso | Valor | Fonte |
| --- | --- | --- |
| GPU | RTX 4050 Laptop, 6 GB de VRAM | ADR 0002 |
| RAM e CPU da máquina | 32 GB, Ryzen 7 | ADR 0002 |
| Limite do WSL | 16 GB de memória, 8 processadores, 8 GB de swap | `.wslconfig` |
| Nó do Kubernetes (alocável) | 16 CPUs, cerca de 15,9 GiB | `kubectl get node` |
| Job de testes no Kubernetes | pedido: 2 CPUs e 2 GiB; limite: 4 CPUs e 6 GiB; 95 s | F02-04 |
| Imagens do motor | cerca de 12 GB cada, com camadas compartilhadas | F02-02 |
| Disco do Docker | 26,6 GB: cerca de 13,7 GB de imagens e 11,9 GB de cache de build; D: com 29,3 GB livres | achado E7 |
| CI | cerca de 2,5 min por execução; sem custo, porque o repositório é público | F02-05 |

O que ainda precisa ser medido e em que fase:
- **F04:** desempenho da pose no navegador, com WebGPU e com CPU.
- **F08:** número de câmeras simultâneas e concorrência.
- **F11:** carga.

Nenhuma dessas capacidades é prometida antes da medição (ADR 0002).

**Disco:** o cache de build do Docker pode ser limpo para liberar cerca de 11,9 GB. A limpeza depende de autorização (achado E7). Com o ADR 0006, a imagem CUDA de cerca de 12 GB também está marcada para sair, por proposta própria.

## 7. Riscos

- **Norton:** atualizações podem mudar a interceptação do tráfego local (E1). O contorno pelo Ubuntu está documentado.
- **Docker Desktop:** atualizações podem mudar menus e comportamento. As versões estão registradas no ADR 0005.
- **Imagens locais:** os Jobs do Kubernetes dependem de imagens construídas na máquina, porque não há registro (E14).
- **Pacotes de sistema da imagem:** não são fixados por versão (E5).
- **CI sem legado:** o CI não roda os testes contra o legado nem os de GPU; eles dependem de execução no Windows.

## 8. Critérios aceitos e pendentes

| Critério | Situação |
| --- | --- |
| Execução local com Compose comprovada | cumprido (F02-03) |
| Execução local com Kubernetes comprovada | cumprido, sem GPU (F02-04) |
| GPU validada ou bloqueio explícito | validada no Docker e no Compose; no Kubernetes, bloqueio registrado (E12) e fora do escopo pelo ADR 0006 |
| Build e testes reproduzíveis | cumprido: lockfiles com hashes, imagens fixadas e CI |
| Separação de ambientes e segredos | definida no ADR 0007; homologação e prod não provisionados |
| CI inicial e revisão automatizada | cumprido (F02-05); desde 2026-12-11 o merge no `main` exige o CI verde (E17) |
| Contratos de API e eventos | **pendente:** dependem do backend (F06). Os contratos de domínio já são versionados em `packages/schemas` |
| Healthchecks | **pendente:** F06 |
| Restante do AC-08 (concorrência, métricas, alertas, restauração, Terraform, portabilidade) | **pendente:** fases F06, F11 e F12 |

## 9. Rollback

- **Cada etapa:** reverter o merge correspondente (seção 2).
- **Cluster:** `kubectl delete namespace senpai-dev`.
- **Compose:** `docker compose ... down`.
- **Proteção do `main`:** reaplicar a regra com `required_status_checks: null`, mantendo o resto. Não usar `DELETE`: ele apagaria também a proteção anterior (PR obrigatório, regra para administradores, sem force-push e sem exclusão).

## 10. Decisão solicitada ao responsável

Aceite da F02, com as pendências da seção 8 transferidas para as fases indicadas.

## 11. Próxima fase proposta

A F04, POC de pose no navegador. Pelo ADR 0006, ela passa a ser WebGPU com fallback para CPU, sem CUDA no servidor. Inclui:
- converter o YOLO26 para o formato do navegador, com conferência de hash;
- medir o desempenho com WebGPU e com CPU;
- comparar com o legado e propor as tolerâncias;
- verificar a licença do modelo para distribuição ao navegador.

## 12. Decisão registrada (2026-12-11)

O responsável deu o **aceite da F02** em 2026-12-11, depois do merge do PR #66 (`05daff2`).

- **Pendências transferidas:**
  - **F06:** contratos de API e eventos; healthchecks.
  - **F06, F11 e F12:** testes concorrentes e política de admissão, métricas, alertas, restauração, Terraform e portabilidade (restante do AC-08).
  - **Propostas próprias depois da F04 (ADR 0006):** remover o código CUDA do `ai-engine`, a imagem CUDA e a GPU do Compose.
  - **Com autorização própria:** limpeza do cache de build do Docker (achado E7).
- **Ações no GitHub:** a #59 foi fechada em 2026-12-11. A #6 já estava fechada desde a F02-01.
- **Próxima fase proposta:** F04 (seção 11), com proposta e aprovação próprias.
