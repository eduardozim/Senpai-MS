# 3. Funcionalidades

Legenda:
- ✅ **implementado e testado** no sistema novo;
- 🟡 **existe só no legado**, a portar;
- ⏳ **planejado**, ainda não existe;
- ⛔ **não será portado** como está, por decisão registrada.

## 3.1 Sistema novo (versão 1.0.0-alpha.1)

### Inferência de pose

- ✅ Estimativa de pose com **YOLO26n-pose real**, em CUDA e FP16:
  - 17 keypoints COCO, com confiança, timestamp e hash do modelo (`pose.v1`).
- ✅ Recusa de modelo errado ou adulterado, por hash e por arquitetura. Um teste comprova que o falso "YOLO26" do legado é recusado (#1).
- ✅ Sem fallback para CPU ou MediaPipe. Sem CUDA, o sistema dá erro explícito (#2).
- ℹ️ A inferência em CUDA no servidor sai do roadmap (ADR 0006). O código atual fica até a F04, e a remoção terá proposta própria.
- ⏳ Inferência no navegador: WebGPU, com fallback para CPU por WebAssembly (F04, ADR 0006).

### Avaliação de golpes

- ✅ **Decisão idêntica ao legado.** Resultado **idêntico** nos testes diferenciais, com mais de 150 mil casos. Cobre:
  - pesos por tipo de golpe;
  - Hasuji com peso de 15%;
  - sub-limiares;
  - eliminatórios FIK;
  - Ku-totsu;
  - Platt;
  - perfis.
- ✅ **Biomecânica idêntica ao legado** (alvo, fumikomi, postura, zanshin), com tolerância de 1e-9.
- ✅ **Veredito com medição explícita** (ADR 0001):
  - **VALIDO**, **INVALIDO** ou **INCONCLUSIVO**;
  - pilar sem medida fica `null`, com o motivo;
  - pontos de pose inventados (tornozelo, pulso espelhado) não são usados;
  - o fumikomi usa o fps real;
  - o zanshin sai marcado como aproximação.
- ✅ **Ku-totsu pelo Maai 3D:** limiar de 0,55 configurável por perfil, registrado como evidência e monitorado (`summarize_ku_totsu`).
- ✅ **Perfis de calibração versionados:** proposta → aprovação com aprovador identificado. Não há reescrita automática (#17).
- ⛔ **Detecção de Kiai e Datotsu-on por áudio:** no legado os valores eram simulados (#4). Volta só quando houver um detector real e validado.
- ✅ **Rastreamento Aka/Shiro** idêntico ao legado (tolerância 0):
  - filtragem da quadra e dos planos (árbitros, fundo, primeiro plano);
  - escolha do par e atribuição pela fita vermelha, barreira espacial e histerese;
  - shinai.

  Cada ponto sai com a origem. Pontos não observados (copiados, projetados, interpolados) ficam fora da medição explícita (adendo ao ADR 0001).
- ✅ **Detecção de golpes** idêntica ao legado (tolerância 0). O modo explícito (adendo ao ADR 0001) aplica três regras:
  - fps real;
  - tipo indeterminado quando faltam pontos;
  - golpes simultâneos de Aka e Shiro mantidos e marcados.

  Achado: o filtro de falsos disparos do legado nunca suprime (S10).
- ✅ **Detecção do Sonkyō** (limites da luta) idêntica ao legado (tolerância 0). O modo explícito (adendo ao ADR 0001):
  - não inventa limites quando o Sonkyō não aparece;
  - não estima pontos ocultos;
  - usa o fps real;
  - aplica a correção manual só ao vídeo corrigido.
- ✅ **Rastreamento do modo treino e ReID** idênticos ao legado. O modo explícito (adendo ao ADR 0001):
  - histórico alinhado ao vídeo;
  - sem Re-ID automático até calibração: quem volta ganha ID novo, com sugestão de junção;
  - religações registradas;
  - nenhuma imagem guardada.
- ✅ **Avaliação multimodal e câmera** (colisão shinai-bogu, Hasuji, Seme, contra-ataque, ângulo da câmera, Maai) idênticas ao legado (tolerância 0), sem o áudio simulado. O modo explícito (adendo ao ADR 0001):
  - o Hasuji não é medido e deixou de ser pilar exigido (o legado dava 0,75 a todo golpe);
  - sem atacante ou oponente, a colisão fica não medida;
  - só pontos observados; ponta do shinai do rastreador, ou projetada e marcada como aproximação;
  - Seme e contra-ataque com fps real; sem dados, "não determinado";
  - ângulo da câmera sem valor padrão, marcado como heurística; sem percentuais de confiabilidade.
- ✅ **Leitura de vídeo** (`services/video-engine`) com os mesmos frames do legado. O modo novo (adendo ao ADR 0001):
  - não inventa fps nem tamanho;
  - avisa quando o vídeo está truncado (o legado o analisava como completo);
  - dá o instante real de cada frame e sinaliza fps variável;
  - aceita só arquivo local;
  - cancela a cada frame, com resultado explícito.
- ✅ **Avaliação de ponta a ponta de um vídeo** (`ai-engine/pipeline`): vídeo → pose → rastreamento → Sonkyō → golpes → multimodal → pilares → veredito, num documento `match-analysis.v1`. O modo novo (adendo ao ADR 0001):
  - nunca usa a pose de outro lutador (P1);
  - exige perfil aprovado e versionado;
  - golpe de tipo indeterminado fica numa lista própria, com o motivo;
  - leitura incompleta e fps variável saem como ressalva;
  - sem placar, nome de arquivo nem imagens no resultado.
- ✅ **Análise do modo treino** (`ai-engine/training`): modalidade, trechos, blocos, pilares por praticante e repetições, num documento `training-analysis.v1`. A composição idêntica ao legado confere com tolerância 0. O modo novo (adendo ao ADR 0001):
  - a modalidade é informada pelo usuário, para o vídeo todo ou por trecho; a regra fixa do legado é só sugestão, sem confiança;
  - golpes do treino são repetições, sem veredito;
  - pilares sem nota padrão: o que não foi medido fica sem valor, com o motivo;
  - fps real e só pontos observados.
- ✅ **Diagnóstico pedagógico do treino** (`ai-engine/training.diagnosis`): achados com gravidade, onde aconteceram e causas, pontos fortes, exercícios do catálogo do legado, plano da semana e metas, idênticos ao legado com tolerância 0. O modo novo (adendo ao ADR 0001):
  - só o que foi medido entra; o resto aparece como não medido, com o motivo;
  - sem modalidade informada, não há exercícios;
  - o catálogo é identificado pela versão e pelo SHA-256 e ainda não foi revisado por um sensei.
- 🟡 Pendências futuras do treino (Markdown, narrativa, evolução, perfil cinestésico, edição do catálogo) e classificador treinado de modalidade (F09): ver [PROGRESSO.md](../PROGRESSO.md#pendências-futuras). Persistência das features na F05.

### Contratos e dados

- ✅ JSON Schemas versionados, com validação: `pose.v1`, `strike-evaluation.v1`, `strike-evaluation.v2`.
- ⏳ PostgreSQL, migração idempotente dos JSON do legado e storage de objetos (F05).

### Ferramentas de engenharia

- ✅ Executor seguro da suíte do legado (`tools/legacy/run_legacy_tests.py`):
  - tira uma foto de `data/` e `config/`;
  - restaura o que for alterado;
  - gera o vídeo demo;
  - grava o relatório fora do repositório.
- ✅ Publicação idempotente do backlog no GitHub Issues e geração do `BACKLOG.md` (`tools/backlog/publish_issues.py`).
- ✅ Ambiente Python reproduzível: lockfile com hashes, 105 pacotes, CUDA 12.6.

## 3.2 Funcionalidades do legado e destino na migração

O inventário vem do legado v0.4.2.0 (`legacy/streamlit/app.py` e `manual.md`). "Destino" indica em que fase cada item entra no sistema novo. Tudo continua disponível no legado.

| Funcionalidade do legado | Situação no novo | Fase / issue |
| --- | --- | --- |
| **Lutas:** análise de vídeo gravado (upload, YouTube, demo) com avaliação de Yūko-datotsu | Regras, biomecânica e pipeline de vídeo no motor ✅; interface e placar 🟡 | F03 (#25), F06–F07 |
| **Lutas:** tempo real com 1 a 4 câmeras (webcam/RTSP) e placar Sanbon-shobu | 🟡 | F08 |
| **Lutas:** análise de streaming (YouTube Live, Twitch, HLS, RTMP) | 🟡, depende de licença e direitos das fontes | F08 |
| **Lutas:** VAR quadro a quadro, decisão dos Shinpans, timeline | 🟡 | F07 |
| **Treinos:** 14 modalidades, contagem de repetições, golpes por minuto, HUD dos 3 pilares, relatório | Análise e diagnóstico no motor ✅; HUD, relatório e interface 🟡 | F03 (#25), F05, F07 |
| Rituais (Sonkyō ✅), invariância de câmera ✅, Maai 3D ✅ (é 2D: não há profundidade) | ✅ no motor e no pipeline de vídeo | F03 (#25) |
| Fusão multicâmera | 🟡 | F08 |
| Calibração por perfil e Platt | ✅ | F03 |
| Otimizador que reescreve perfis sozinho | ⛔ substituído por governança com aprovação | #17 |
| Monitoramento de drift | 🟡, compara com baseline sintética | #18 |
| Feedback e governança por Dan, aprendizado ativo, Golden Benchmark | 🟡, treino a refazer pelo processo novo | F09, ADR 0003 |
| Coleta na internet (vídeos e documentos) | 🟡, só para pesquisa e curadoria; não treina sem licença | F09, ADR 0003 |
| Assistente LLM de Kendo | 🟡 | F09 (a confirmar) |
| Exportação Markdown/JSON/Excel/PDF | 🟡 | F06–F07 |
| Painel de variáveis e chaves de API | 🟡, será substituído por gestão de segredos | F02/F10 |

## 3.3 Planejado (sem implementação nesta versão)

As funcionalidades abaixo vêm do PR-02 ao PR-10. **Nenhuma existe ainda.**

| Funcionalidade | Requisito | Fase |
| --- | --- | --- |
| Docker Compose, Kubernetes local (sem GPU, ADR 0006), CI | PR-09 | F02 |
| Pose no navegador: WebGPU, com fallback para CPU indicado na tela (ADR 0006) | PR-02 | F04 |
| PostgreSQL e migração dos JSON | PR-06 | F05 |
| APIs FastAPI, autenticação MFA, papéis, vínculo com dojo | PR-04 | F06 |
| Interface React com tema do sistema e PT/EN/JA, dashboard, player e timeline | PR-03 | F07 |
| Fontes de vídeo: arquivo, USB, RTSP, OBS, WebRTC, smartphone; sincronização | PR-02/07 | F08 |
| Laboratório de IA: rotulagem, datasets, retreinamento com aprovação | PR-08 | F09 |
| SaaS: quotas, privacidade, LGPD/GDPR, auditoria | PR-04/05 | F10 |
| Homologação | PR-01…10 | F11 |
| AWS/Terraform e runbooks | PR-09 | F12 |
