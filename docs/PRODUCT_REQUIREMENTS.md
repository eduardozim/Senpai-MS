# Requisitos consolidados do produto

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Requisitos consolidados do produto”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## PR-01 — Objetivo e escopo

Modernizar integralmente a aplicação Streamlit de visão computacional para Kendo, preservando funcionalidades e melhorando a experiência. Código-fonte completo disponível ao responsável; ainda não analisado. Módulos principais: Lutas (Shiai) e Treinamentos (Keiko), com análise gravada, streaming e tempo real. Público: kendocas e professores. Equivalência funcional antes de melhorias aprovadas em fases específicas.

## PR-02 — Execução e vídeo

Aplicação web sem instalação no cliente, conexão obrigatória, navegadores de computadores Windows, Linux e macOS. Inferência no navegador via WebGPU quando compatível, CUDA NVIDIA no servidor; seleção automática por capacidade, desempenho, disponibilidade e política de dados, com indicação do modo e motivo de fallback. Não prometer CUDA no navegador/macOS. Suportar até quatro câmeras, webcams/USB, IP/RTSP, arquivos, OBS, WebRTC e smartphones como fontes (não como clientes completos). Para RTSP/OBS, validar gateways e conectividade; navegador não consome RTSP diretamente. Captura local requer permissões e HTTPS/contexto seguro. Processamento paralelo adaptativo e monitoramento de FPS, latência e recursos. Vídeos persistidos apenas em armazenamento de objetos; MinIO local simula nuvem em desenvolvimento, sem persistência permanente no cliente. Uso real de nuvem e envio de vídeo dependem de autorização e disponibilidade.

## PR-03 — Experiência

Visual esportivo e tecnológico com elementos japoneses, temas claro/escuro seguindo SO, menu lateral retrátil, dashboard completo de performance. Idiomas português, inglês e japonês; arquitetura i18n sem textos fixos. Grid de até quatro câmeras, player com timeline de golpes, keypoints e indicadores, pontuação, gráficos, recomendações e evidências visuais. Histórico, filtros, configuração de fontes e diagnóstico. Interface desktop; smartphones somente como fonte. Preservar recursos inventariados; novos fluxos sujeitos à aprovação.

## PR-04 — Identidade e governança

SaaS multi-tenant: dojo obrigatório, um dojo por kendoca; cadastro livre e convites de professores. Proposta a validar: ativação após vínculo confirmado, transferência de dojo com preservação de privacidade e histórico. E-mail/senha com MFA, recuperação segura, sessões revogáveis. Perfis: administrador, gestor de dojo, professor, kendoca. Professores criam atividades, metas, avaliações e feedback de alunos autorizados. Perfil completo com graduação, histórico, dojo e características físicas opcionais. Privado por padrão, compartilhamento configurável e revogável. Revisões humanas preservam o original e podem gerar dados autorizados para retreinamento. Auditoria completa de acessos, avaliações, alterações e operações administrativas, sem expor conteúdo privado.

## PR-05 — Privacidade e comercialização

Preparar LGPD e GDPR, inclusive menores: fluxos de autorização do responsável quando aplicável, informação adequada à idade, minimização, direitos de acesso/exportação/correção/exclusão e revogação. Validar bases legais e requisitos por jurisdição com especialista antes de produção; não alegar conformidade automática. Consentimento de treinamento separado do serviço, incluindo terceiros filmados; rastrear origem e retirada, excluir de futuros datasets e avaliar impacto em modelos existentes. Freemium com quotas, funcionalidades e retenção configuráveis por plano, contabilização por usuário e dojo, estimativa de custos e alertas. Preços, cobrança e provedor de pagamentos ainda não definidos; não implementar cobrança real sem aprovação.

## PR-06 — Dados

Migrar integralmente JSON para PostgreSQL (dados estruturados e referências de objetos), sem perda de campos; mapear schemas, IDs, datas, unidades, nulos e duplicatas. Importação idempotente, auditável, validada e reversível. Keypoints completos e vídeos em object storage, resultados consolidados no PostgreSQL. Exportação JSON, CSV, Excel, PDF e formatos de datasets de IA. Retenção por plano com regras de exclusão, backups e consentimento; não manter dados indefinidamente por padrão sem política aprovada.

## PR-07 — IA e Kendo

YOLO26 Pose como baseline. Tracking automático com correção manual; sincronização avançada de até quatro câmeras, associação do mesmo praticante e fusão das avaliações, sem exigir reconhecimento facial. Registrar timestamps, confiança, perda de frames, associação e evidências; não duplicar golpes. Motor de regras versionado com parâmetros por graduação e tipo de treino. Separar pose, tracking, fusão, movimentos, regras e resultados. Não inferir Ki, Kiai, Zanshin ou Ippon apenas pela confiança de keypoints; preservar métodos existentes e sinalizar limitações. Reprocessar análises antigas comparando versões, sem sobrescrever resultados.

## PR-08 — Laboratório de IA

Ferramenta própria de rotulagem semiautomática, com importação/exportação compatível com ferramentas externas. Datasets próprios e dados autorizados, rastreabilidade e revisão humana. Arquitetura extensível a modelos adicionais. Retreinamento sob demanda, agendado e recomendado automaticamente (recomendação não publica modelo). Testes comparativos, aprovação humana, registro, publicação e rollback. Separar dados de treino/validação/teste por luta, sessão e praticante para reduzir vazamento. Métricas de pose, tracking, classificação, avaliação e desempenho conforme tarefa; limiares a aprovar.

## PR-09 — Infraestrutura

Windows como host de desenvolvimento; todos os serviços em containers Docker Linux, com backend de virtualização/WSL2 a validar. Ryzen 7, 32 GB RAM, SSD NVMe 1 TB, RTX 4050; 32 GB de VRAM informados, não confirmados. Medir hardware real. Kubernetes local implementado e validado desde o início, incluindo POC GPU; Docker Compose e Terraform. AWS principal, portabilidade para Azure por adaptadores e configuração. GitHub privado, ambientes dev/test/homologação/prod, pipeline build/test/security/deployment com aprovação. Escala independente, alocação GPU dinâmica, prioridades, limites de VRAM quando tecnicamente suportados, isolamento inferência/treino por admissão e scheduling. Observabilidade completa, backups e restauração testada, rollback, alta disponibilidade futura, custos e quotas. Dimensionamento progressivo por carga. Runbooks, troubleshooting e recuperação.

## PR-10 — Migração e qualidade

Incremental por módulos; branch Git específica para legado. Aprovação para cada alteração e gate por fase. Documentar problemas e propor correções, aprovação antes de alterar regra de negócio. Testes unitários, integração, E2E, regressão, segurança, carga e benchmarks. Cobertura geral mínima de 80% e integral das regras críticas. Dataset de referência, baseline e tolerâncias aprovadas, benchmarks por hardware e execução. GitHub Issues, milestones, backlog e documentação de progresso. Código tipado, lint, revisão automatizada; tarefa concluída somente se implementada, testada, documentada e aceita. Documentação técnica, usuário, administração e APIs em português.
