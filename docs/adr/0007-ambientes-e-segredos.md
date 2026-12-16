# ADR 0007: ambientes e segredos

- **Situação:** aceita (aprovada pelo responsável em 2026-12-11, etapa F02-06)
- **Data:** 2026-12-11
- **Decisão de:** responsável pelo produto.
- **Issue:** #59.

## Contexto

O prompt da F02 pede para separar dev, test, homologação e prod e para configurar segredos, healthchecks e volumes. O PR-09 prevê os ambientes dev, test, homologação e prod, com pipeline e aprovação. O TECH_STACK prevê o GitHub Actions com ambientes protegidos e aprovação humana.

Situação em 2026-12-11:
- só existem os serviços do motor de IA e da leitura de vídeo;
- não há backend, banco, armazenamento de objetos, deploy nem nuvem;
- o código lê uma única variável de ambiente (`SENPAI_MODEL_MANIFEST`), e nenhuma delas é segredo;
- a inferência roda só no navegador ([ADR 0006](0006-inferencia-somente-no-navegador.md)).

## Decisões

### 1. Ambientes

| Ambiente | Onde roda | Situação |
| --- | --- | --- |
| dev | máquina de desenvolvimento: Docker Compose (projeto `senpai`) e Kubernetes do Docker Desktop (namespace `senpai-dev`) | em uso |
| test | GitHub Actions (`.github/workflows/ci.yml`) e o perfil `test` do Compose | em uso |
| homologação | a definir na F11 | não provisionado |
| prod | AWS, na F12 | não provisionado |

- **Nenhum recurso pago** é criado antes da aprovação, conforme as regras do projeto.
- **Ambientes do GitHub com aprovação humana:** são criados quando houver deploy, na F11 ou na F12.
- **Diferenças entre ambientes** ficam em configuração (variáveis e manifests), nunca no código.

### 2. Segredos

- **Nenhum segredo no Git.** O `.env` local é ignorado pelo Git. O [`.env.example`](../../.env.example) lista só nomes e valores sem segredo.
- **Variáveis:** o `.env.example` só ativa as variáveis que o código lê ou que a imagem define. As das fases futuras aparecem como comentário, sem valor.
- **Kubernetes:** `Secret` só quando existir um serviço que precise.
- **CI:** segredos do GitHub só com autorização. Hoje o CI não usa nenhum e tem permissão só de leitura.
- **Nuvem:** gerenciador de segredos (AWS Secrets Manager) na F12.
- **Logs:** nunca segredos, vídeos, dados de menores ou identificadores pessoais.

### 3. Healthchecks

Ainda não há serviço contínuo. O teste rápido do motor e o Job de testes fazem esse papel. Os healthchecks entram com a API, na F06.

## Consequências

- **Na F05 e na F06**, cada variável nova entra no `.env.example` junto com o código que a lê.
- **Homologação e prod** exigem ADR ou proposta própria quando forem provisionados, com custo estimado antes.
