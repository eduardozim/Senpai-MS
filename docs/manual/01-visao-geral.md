# 1. Visão geral

## 1.1 O que é o SenpAI

O SenpAI (先輩 AI) analisa Kendo por visão computacional. Ele estima a pose dos praticantes com YOLO26 Pose e avalia os golpes pelos princípios de **Ki-Ken-Tai-Ichi**:
- alvo e precisão do impacto;
- sincronia do pisar (*fumikomi*);
- postura;
- *zanshin*.

O resultado é um veredito sobre o golpe (*Yūko-datotsu*), com as evidências usadas.

Há dois módulos principais (PR-01):
- **Lutas (Shiai):** avaliação de golpes e placar em combates.
- **Treinamentos (Keiko):** desempenho, repetições e evolução em treinos.

Os dois atendem vídeo gravado, streaming e tempo real. O público são kendocas e professores.

## 1.2 Objetivo da modernização

A versão original é um aplicativo **Streamlit** (v0.4.2.0) que roda numa única máquina. O objetivo é transformá-lo, de forma incremental, numa plataforma web **multi-tenant** (um dojo por kendoca), preparada para AWS e portável para outras nuvens. Os requisitos estão em [PRODUCT_REQUIREMENTS.md](../PRODUCT_REQUIREMENTS.md). Em resumo:

- **Frontend:** React/TypeScript, temas do sistema operacional e PT/EN/JA. A inferência de pose roda só no navegador: WebGPU quando disponível, senão CPU (WebAssembly), com o modo indicado na tela (ADR 0006).
- **Backend:** FastAPI + PostgreSQL. Vídeos e keypoints ficam em storage de objetos (MinIO local, S3 na nuvem).
- **Motor de IA:** desacoplado. A pose YOLO26 roda no navegador; o backend recebe só os pontos e aplica as regras de Kendo versionadas, o rastreamento e a fusão de até quatro câmeras (ADR 0006).
- **SaaS:** MFA, papéis, privacidade por padrão, freemium com quotas.
- **Operação:** Docker Compose, Kubernetes local e Terraform/AWS.

A migração segue 13 fases (F00–F12), cada uma com gate de aceite ([ROADMAP.md](../ROADMAP.md)). A regra principal é **equivalência funcional primeiro e melhorias aprovadas depois**.

## 1.3 Situação na versão 1.0.0-alpha.1

| Área | Situação |
| --- | --- |
| Legado Streamlit | Preservado e congelado: branch `legacy/streamlit-v0.4.2.0`, tag `v0.4.2.0-legacy` e cópia em `legacy/streamlit/`. A suíte passa com **581/581** pelo executor seguro. |
| Engenharia reversa e baseline (F00–F01) | Inventário, achados e baseline dos testes do legado concluídos. Falta medir a baseline em vídeo de Kendo autorizado (#24). |
| Motor de IA (F03) | **Em andamento.** Já estão prontos, com testes:<br>• regras de Kendo;<br>• contratos versionados;<br>• inferência YOLO26 estrita;<br>• biomecânica com medição explícita;<br>• rastreamento, detecção de golpes, Sonkyō, ReID, multimodal e câmera;<br>• leitura de vídeo (`video-engine`);<br>• análise de luta de ponta a ponta (PR #33).<br>Faltam a análise do modo treino, a gravação das features (F05) e a equivalência em vídeo real (#24). Situação detalhada em [PROGRESSO.md](../PROGRESSO.md). |
| Fundação (F02) | Iniciada só no monorepo, nos lockfiles e no kit de governança. Docker, Kubernetes e CI estão bloqueados até o ambiente ser instalado (#6). |
| Backend, frontend, banco, SaaS e nuvem (F04–F12) | **Não iniciados.** As pastas existem apenas como marcadores. |

> **O que significa "alpha":** a versão 1.0.0 final corresponde ao produto "Senpai AI 1.0" homologado (Fase 11). Até lá, as versões `1.0.0-alpha.N` e `1.0.0-beta.N` marcam pontos estáveis do desenvolvimento. Elas não são versões de produção. Veja o [capítulo 5](05-versionamento.md).

## 1.4 Princípios que orientam a solução

1. **Não afirmar o que não foi medido.**
   - Um pilar sem medida fica `null` e tem o motivo registrado.
   - O veredito pode ser **INCONCLUSIVO**.
   - Confiança de keypoint não é qualidade técnica nem Ippon (ADR 0001, PR-07).
2. **Sem fallback silencioso.**
   - O modelo de pose é conferido por hash e por arquitetura.
   - Sem CUDA, o carregador de referência atual falha de forma explícita, em vez de trocar de modelo ou de hardware.
   - No produto, o fallback do WebGPU para a CPU é aprovado (ADR 0006) e sempre fica visível na tela.
3. **Legado como oráculo.**
   - Cada regra portada tem um teste diferencial contra o código legado.
   - Mudanças de regra só entram por decisão aprovada (ADR).
4. **Privacidade por padrão.**
   - Vídeos são privados.
   - Os vídeos de treino são descartados após a extração.
   - Dados sem licença não treinam modelos (ADR 0003).
5. **Toda mudança é aprovada e rastreável:** issue → requisito → commit → teste → aceite ([AGENTS.md](../../AGENTS.md)).
