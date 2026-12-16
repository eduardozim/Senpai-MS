# 2. Arquitetura e estrutura

## 2.1 Organização do repositório (monorepo)

```
Senpai-MS/
├── VERSION                  versão do sistema (capítulo 5)
├── CHANGELOG.md             histórico de versões
├── README.md                apresentação do monorepo
├── AGENTS.md                regras permanentes para agentes (kit)
├── CLAUDE.md                instruções para Claude Code (kit + notas do projeto)
├── ANTIGRAVITY_RULES.md     instruções para Google Antigravity (kit)
├── LICENSE.txt              licença (decisão em andamento, ver capítulo 6)
│
├── legacy/streamlit/        app Streamlit v0.4.2.0 CONGELADO (oráculo dos testes)
├── packages/
│   ├── kendo-rules/         regras de Kendo (Python puro)          senpai-kendo-rules
│   └── schemas/             contratos versionados (JSON Schema)     senpai-schemas
├── services/
│   ├── ai-engine/           inferência YOLO26 + biomecânica         senpai-ai-engine
│   └── video-engine/        leitura de vídeo, cancelamento          senpai-video-engine
├── apps/
│   ├── backend/             FastAPI + PostgreSQL (vazio, fase futura)
│   └── frontend/            React + TypeScript (vazio, fase futura)
├── infrastructure/          Docker / Kubernetes / Terraform (vazio, bloqueado por #6)
├── models/pose/yolo26/      manifesto do modelo (pesos fora do Git)
├── requirements/            lockfile com hashes do ambiente Python
├── tools/
│   ├── legacy/              executor seguro da suíte do legado
│   └── backlog/             publicação do backlog no GitHub Issues
├── prompts/                 Prompt Mestre e prompts das fases 00–12 (kit)
└── docs/
    ├── manual/              este manual
    ├── adr/                 decisões de arquitetura aprovadas
    ├── backlog/             issues.json + BACKLOG.md (espelho do GitHub)
    ├── baseline/            baseline do legado (F01)
    ├── PRODUCT_REQUIREMENTS.md, TECH_STACK.md, ACCEPTANCE_CRITERIA.md, ROADMAP.md
    ├── F03-desacoplamento.md
    └── SETUP.md
```

Pastas ainda não criadas, previstas na referência do kit:
- `services/training-engine`;
- `packages/browser-engine`;
- `tests/` de integração na raiz.

Elas serão criadas na fase correspondente, com aprovação.

### O que nunca vai para o Git

- Pesos de modelo (`*.pt`).
- Vídeos.
- Datasets.
- Segredos (`.env`, `api_keys.local.json`, `*.pem`, `*.tfvars`).
- Ambientes virtuais.

No Git ficam apenas **manifestos**, com nome, hash, origem e licença. As regras estão no `.gitignore` da raiz e no `.gitignore` de `legacy/streamlit/`.

## 2.2 Componentes

### Dependências entre componentes

```
                ┌────────────────────┐
                │  senpai-schemas    │  contratos: pose.v1, strike-evaluation.v1/v2, match-analysis.v1, training-analysis.v1
                └─────────▲──────────┘
                          │ (dependência)
┌──────────────┐   ┌──────┴─────────────┐        ┌───────────────────────┐
│ senpai-video │──▶│ senpai-ai-engine   │──────▶ │ senpai-kendo-rules    │
│ -engine      │   │ pose → biomecânica │ notas  │ decisão + veredito    │
└──────────────┘   └────────────────────┘        └───────────────────────┘
                                │                         │
                                ▼                         ▼
                        pose.v1 (keypoints)    match-analysis.v1 (luta: golpes v2) e training-analysis.v1 (treino)
                                └──────────┬──────────────┘
                                           ▼
                     backend / storage / frontend (fases futuras)
```

O `kendo-rules` não depende de nada, nem do `schemas`. Ele recebe números e perfis e devolve decisões. O `ai-engine` depende do `schemas` e do `kendo-rules` (o pipeline aplica o veredito). Desde #83, o `ai-engine` não depende de torch nem de Ultralytics: a pose vem do navegador (ADR 0006). O `video-engine` depende só de numpy e OpenCV e não conhece o motor de IA: entrega frames com índice e instante, e o pipeline os passa ao estimador de pose que recebe (`PoseEstimator`).

### `packages/kendo-rules` — `senpai-kendo-rules` 0.3.0

Regras de decisão do Yūko-datotsu. É Python puro: sem I/O e sem visão computacional.

| Módulo | Responsabilidade |
| --- | --- |
| `decision` | Pesos dos pilares (global e por golpe), nota total, sub-limiares, eliminatórios FIK, Ku-totsu. Idêntico ao legado. |
| `evaluation` | Avaliação completa: decisão, probabilidade calibrada e relatório. Idêntico ao legado. |
| `platt` | Probabilidade calibrada de Ippon (Platt Scaling), só inferência. |
| `profiles` | Seleção de perfil de calibração, perfil de reserva e normalização de pesos ajustados na interface. |
| `post_rules` | Entradas multimodais e pós-regras. Há duas variantes:<br>• `resolve_pillar_inputs`, idêntica ao legado;<br>• `resolve_measured_inputs`, que não inventa nota e registra o Maai 3D e o limiar de Ku-totsu. |
| `verdict` | `evaluate_measured_strike`: veredito **VALIDO / INVALIDO / INCONCLUSIVO** com medição explícita (ADR 0001). |
| `governance` | Perfis versionados: `propose` → `approve`, com aprovador identificado, validação de faixas e diff. |
| `monitoring` | `summarize_ku_totsu`: distribuição do Maai 3D em torno do limiar, para recalibração futura (#13). |

### `packages/schemas` — `senpai-schemas` 0.5.0

| Contrato | Uso |
| --- | --- |
| `pose.v1` | Saída da inferência: frame, timestamp, pessoas, 17 keypoints COCO (x, y, confiança), modelo e hash. |
| `strike-evaluation.v1` | Resultado no formato do legado: notas sempre preenchidas. |
| `strike-evaluation.v2` | Resultado com medição explícita. Tem estes campos:<br>• `status` (VALIDO/INVALIDO/INCONCLUSIVO);<br>• pilares que aceitam `null`;<br>• `unmeasured`, com o motivo de cada pilar não medido;<br>• `approximated`;<br>• `fps` e `profile_version`;<br>• `evidence` opcional, com Maai 3D e limiar.<br>Não tem campo de áudio. |

| `match-analysis.v1` | Análise de uma luta. Contém:<br>• SHA-256 do vídeo, sem nome de arquivo;<br>• relatório da leitura e fps usado;<br>• modelo e perfil aprovado, com versão;<br>• ressalvas (`flags`) e limites da luta;<br>• golpes como `strike-evaluation.v2` mais o contexto;<br>• golpes de tipo indeterminado;<br>• contagem por veredito.<br>Não tem placar. |
| `training-analysis.v1` | Análise de um treino. Contém:<br>• SHA-256 do vídeo, leitura, fps e modelo (mesmos blocos do `match-analysis.v1`);<br>• modalidade e sua origem (informada, por trecho ou não informada);<br>• sugestão da regra fixa do legado, marcada como não calibrada;<br>• trechos e blocos por modalidade;<br>• por praticante: presença, repetições, cadência e pilares (Movimentação, Precisão, Constância) com valores `null` e motivo quando não medidos;<br>• diagnóstico pedagógico opcional (vídeo inteiro e blocos), com exercícios referidos ao catálogo identificado em `diagnosis_rules`.<br>Não tem veredito nem Ippon. |

Também oferece dataclasses Python (`PoseFrame`, `Person`, `Keypoint`, `ModelInfo`) e `validate()`, que valida documentos com o extra `validate` (jsonschema).

### `services/ai-engine` — `senpai-ai-engine` 0.1.0

| Módulo | Responsabilidade |
| --- | --- |
| `pose` | Saiu do motor em #83 (ADR 0006). No produto, a pose vem do motor do navegador (`packages/browser-engine`). A referência PyTorch de desenvolvimento, só em CPU, com o mesmo carregamento estrito (SHA-256 e arquitetura `Pose26`, `conf=0.25` e `imgsz=640`), está em `tools/model/torch_pose.py`. |
| `legacy_adapter` | Converte `pose.v1` para os landmarks do legado e informa os pontos `synthesized`. |
| `motion` | Biomecânica idêntica ao legado: ângulo 3D, alvo, fumikomi, postura e zanshin. |
| `origin` | Origem de cada ponto: `observed`, `synthesized`, `carried`, `persisted` ou `interpolated`. |
| `tracking` | Rastreamento Aka/Shiro idêntico ao legado: filtra a quadra, classifica árbitros, fundo e primeiro plano, escolhe o par e atribui Aka/Shiro (fita vermelha, barreira espacial, histerese). Também rastreia o shinai. `track()` informa a origem de cada ponto. Requer o extra `vision` (numpy, OpenCV). |
| `strikes` | Detecção de golpes idêntica ao legado:<br>• picos de velocidade do pulso;<br>• filtro de falsos disparos;<br>• combinação Aka/Shiro.<br>O modo explícito (`strikes.measured`) usa o fps real, deixa o tipo indeterminado sem pontos e marca golpes simultâneos. |
| `sonkyo` | Detecção do Sonkyō e dos limites da luta idêntica ao legado. O modo explícito (`sonkyo.measured`) não inventa limites, não estima pontos, usa o fps real e trata a correção manual só para o vídeo. |
| `reid` | Rastreamento de vários praticantes no modo treino e assinatura de aparência, idênticos ao legado. O modo explícito (`reid.measured`):<br>• alinha o histórico ao vídeo;<br>• não faz Re-ID automático (sugere junções);<br>• registra religações;<br>• não guarda imagens. |
| `multimodal` | Colisão shinai-bogu, Hasuji, Seme, contra-ataque, ângulo da câmera e Maai, idênticos ao legado (sem o áudio simulado). O modo explícito (`multimodal.measured`):<br>• não mede o Hasuji (opcional no veredito);<br>• não inventa colisão, ângulo nem Maai;<br>• usa o fps real;<br>• marca aproximações (ponta do shinai projetada, Seme, ângulo). |
| `pipeline` | Análise de luta de ponta a ponta. Há duas variantes:<br>• `legacy_match`, idêntica ao legado (para a equivalência);<br>• `match`, no modo explícito, que só usa pontos observados, exige perfil aprovado e devolve `match-analysis.v1`.<br>`analyze_video` lê o vídeo pelo `video-engine`. Nenhuma imagem é guardada. |
| `training` | Análise do modo treino. Há duas variantes:<br>• `training.legacy`, idêntica ao `TrainingAnalyzer` do legado (para a equivalência);<br>• `training.measured`, no modo explícito: modalidade informada pelo usuário, repetições sem veredito, pilares sem nota padrão e fps real;<br>• `training.diagnosis`: diagnóstico pedagógico com o catálogo de exercícios do legado, só com o que foi medido.<br>`analyze_training_video` lê o vídeo pelo `video-engine` e devolve `training-analysis.v1`. Nenhuma imagem é guardada. |
| `measured` | Biomecânica com medição explícita:<br>• ignora pontos sintetizados;<br>• o fumikomi usa o fps real;<br>• o zanshin sai marcado como aproximação.<br>Devolve `Measurement(value, reason, approximation, detail)`. |

### `services/video-engine` — `senpai-video-engine` 0.1.0

| Módulo | Responsabilidade |
| --- | --- |
| `source` | Só arquivo local (URLs recusadas). Abre o vídeo e mede tamanho, fps do arquivo e a origem dos instantes, sem valores padrão. |
| `reader` | Leitura em lote com prefetch numa thread. Cada frame tem índice real e instante em ms. O relatório diz se a leitura foi completa, o fps medido e se o fps é variável. |
| `cancel` | `CancelToken` e `Cancelled`: cancelamento a cada frame, com a thread aguardada. |
| `features` | Envelope JSON versionado para features (sem pickle), com SHA-256 do vídeo e do modelo; recusa caminho e nome do arquivo. Não grava em disco (F05). |

### `legacy/streamlit` — legado congelado

O app original fica no repositório como referência de comportamento. Ele **não recebe mudanças de comportamento**: os achados são registrados como issues e corrigidos apenas no código novo. Os módulos principais estão em `src/`:
- `vision`: pose, rastreamento, ReID, shinai;
- `analytics`: biomecânica, multimodal, fusão de câmeras, treino;
- `engine`: calibração, feedback, aprendizado ativo, coleta na internet, LLM;
- `utils`: painéis Streamlit, captura de vídeo, arquivos.

Mais detalhes em `legacy/streamlit/manual.md`.

## 2.3 Fluxo de dados

### Implementado nesta versão

```
imagem/frame ──▶ motor do navegador  ──▶ pose.v1 ──▶ legacy_adapter ──▶ CombatantTracker.track
                                            │                          (Aka/Shiro + origem dos pontos)
                    ┌───────────────────────┴──────────────────────┐
                    ▼                                              ▼
        legacy_adapter + motion                          measured.observed
        (paridade com o legado)                          + measure_* (fps real)
                    │                                              │
                    ▼                                              ▼
        evaluate_strike (v1)                  resolve_measured_inputs + evaluate_measured_strike
                                                                   │
                                                                   ▼
                                                    strike-evaluation.v2 (status, evidências)
```

### Planejado (fases F03 a F08)

1. Câmeras e fontes ao vivo (a leitura de arquivo local já existe no `video-engine`).
2. Fusão de até quatro câmeras.
3. Persistência:
   - keypoints completos no storage de objetos;
   - resultados consolidados no PostgreSQL.

## 2.4 Contratos e compatibilidade

- **Contratos imutáveis.** Mudanças compatíveis, como um campo opcional novo, podem entrar na mesma versão do contrato. Mudança incompatível cria uma versão nova (`v2`, `v3`…), e a versão anterior continua sendo aceita enquanto houver dados ou clientes que a usem.
- **Rastreabilidade do resultado.** Todo `strike-evaluation` registra em `provenance`:
  - `rules_version`, a versão do pacote de regras;
  - o perfil e o `profile_version`;
  - o SHA-256 do modelo de pose.

  Com isso, é possível **reprocessar sem sobrescrever** e comparar versões (PR-07).
