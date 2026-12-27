# ADR 0001: medição explícita e governança das regras de Kendo

- **Situação:** aceita
- **Data:** 2026-12-08
- **Decisão de:** responsável pelo produto, que aprovou as propostas das issues `regra-kendo`.
- **Issues:** #4, #10, #11, #13, #14, #15, #16 e #17.

## Contexto

A engenharia reversa (Fases 00–03) mostrou três problemas no legado:
- ele dá nota a pilares que não foram medidos;
- ele mede sobre pontos de pose inventados;
- ele supõe que todo vídeo tem 30 fps.

Além disso, o legado devolve dados de áudio simulados e altera perfis de calibração sem aprovação. Assim, um golpe pode sair "válido" sem nenhuma evidência real.

## Decisões

| Issue | Decisão | Onde |
| --- | --- | --- |
| #15 (B5) | Pilar não medido tem nota `null` e um motivo. Nunca recebe nota padrão. O veredito tem três estados: **VALIDO**, **INVALIDO** ou **INCONCLUSIVO**. Uma falha medida que elimina o golpe (Ku-totsu, pilar eliminatório, Action Spotting ou falta de contato) dá INVALIDO. Se faltar alguma medida, o resultado é INCONCLUSIVO, nunca válido. Com tudo medido, a decisão é exatamente a do legado. | `kendo-rules/verdict.py`, `post_rules.resolve_measured_inputs`, `ai-engine/measured.py` |
| #11 (A11) | Tornozelos inventados e pés copiados do tornozelo não são usados. Sem pé observado, o fumikomi fica não medido. | `ai-engine/measured.py` (`observed`, `measure_fumikomi`) |
| #14 (B4) | Pulso espelhado não é usado. Sem pulso observado, o alvo fica não medido. | `ai-engine/measured.py` (`measure_target`) |
| #10 (A10) | O fumikomi usa o fps real da fonte. A janela de busca (166,5 ms) e o limiar de deslocamento são convertidos de 30 fps para o fps real. Com fps = 1000/33,3, o resultado é idêntico ao do legado. | `ai-engine/measured.py` (`measure_fumikomi`) |
| #16 (B6) | O zanshin continua sendo a média da postura, mas é sempre marcado como aproximação (`approximated`), para a interface mostrar isso. | `kendo-rules/verdict.py`, `ai-engine/measured.py`, `strike-evaluation.v2` |
| #17 (B8) | Um perfil só muda por proposta seguida de aprovação humana identificada, o que gera uma nova versão imutável. A proposta passa por validação: pesos somando 1 e valores entre 0 e 1. A aprovação é recusada se a proposta foi feita sobre uma versão desatualizada. | `kendo-rules/governance.py`; `profile_version` em `strike-evaluation.v2` |
| #4 (A4) | A detecção de Kiai e Datotsu-on por áudio, que era simulada, **não é portada**. O contrato v2 não tem campo de áudio. Ela volta só quando houver um detector real e validado. | `strike-evaluation.v2` (sem `audio`) |

## O que não mudou

Pesos, sub-limiares, regras eliminatórias, a combinação com o Hasuji (15%), o Platt, o limiar de 0,55 para Ku-totsu e as fórmulas biomecânicas continuam iguais. As funções que reproduzem o legado (`decide_strike`, `evaluate_strike`, `motion.*`, `resolve_pillar_inputs`) continuam disponíveis e passam nos testes que comparam com o legado. As regras novas ficam ao lado delas, em funções separadas.

## Consequências

- **Mais golpes INCONCLUSIVOS.** Em vídeos com oclusão ou pose parcial, alguns golpes que antes saíam válidos passam a sair inconclusivos. Isso é intencional: o resultado deixa de afirmar algo que não foi medido.
- **Vídeos fora de 30 fps.** Em vídeos de 60 fps, o atraso pé-mão agora sai correto. Antes ele saía em dobro, ou nem era detectado quando passava de 83 ms.
- **O legado continua igual.** O app Streamlit congelado segue com o comportamento antigo, inclusive o otimizador que reescreve perfis. Ele não deve ser usado para calibrar perfis.

## Adendo 2026-12-08: #13, limiar de Ku-totsu pelo Maai 3D

**Decisão do responsável:** manter **0,55**, monitorar o resultado e permitir recalibração no futuro.

- **Limiar por perfil:** o limiar passou a ser a chave `ku_totsu_maai_3d` do perfil, com padrão 0,55. Ele só muda pelo fluxo de proposta e aprovação (#17), e a validação exige um valor entre 0 e 1.
- **Evidência gravada:** `resolve_measured_inputs` devolve o Maai 3D medido e o limiar usado, e o contrato `strike-evaluation.v2` ganhou o campo opcional `evidence` com esses dois valores.
- **Monitoramento:** `monitoring.summarize_ku_totsu` resume a distribuição do Maai 3D. Ela conta os golpes acima do limiar e os que ficam perto dele (±0,05), que são os casos em que a decisão mudaria com uma recalibração pequena.
- **Comentário do legado:** o comentário que dizia "0,52" fica registrado como erro de documentação do legado. O legado está congelado.

## Adendo 2026-12-09: #25, pontos do rastreamento

**Decisão do responsável:** pontos que o rastreamento não observou ficam fora da medição explícita, como já acontece com os pontos sintetizados (#11, #14).

- **O que fica de fora:**
  - pulso ou pé copiado do frame anterior (`carried`);
  - pose projetada durante oclusão (`persisted`, até 60 frames);
  - pose interpolada numa lacuna (`interpolated`, até 10 frames).
- **Onde:** `tracking.CombatantTracker.track` informa a origem de cada ponto (`senpai_ai_engine.origin`). `measured.observed` e `measured.observed_track` usam só os pontos observados.
- **Consequência:** quando um lutador some por oclusão, o golpe daquele momento fica INCONCLUSIVO em vez de ser medido sobre uma pose projetada.
- **O que não mudou:** o modo idêntico ao legado (`associate_and_filter`, `interpolate_missing_poses`) continua devolvendo essas poses, com resultado verificado por teste diferencial.

## Adendo 2026-12-09: #25, detecção de golpes

**Decisões do responsável** (recomendações aprovadas):

| Achado | Decisão | Onde |
| --- | --- | --- |
| S1: limiares e janelas do detector em frames de 30 fps | Converter pelo fps real, como no fumikomi (#10): deslocamentos pela duração do frame e janelas em ms. Com fps = 1000/33,3 o resultado é idêntico ao do legado. | `strikes.measured.Timing` |
| S2: tipo "MEN" quando faltam pontos no impacto | O tipo fica indeterminado (`None`), com o motivo registrado. Isso vale também para a falta de cotovelo quando a mão está na altura do tronco, caso em que o legado não consegue chegar a DO. | `strikes.measured.classify_technique` |
| S7: golpe de Shiro descartado quando está a menos de 16 frames de um de Aka | Os dois golpes ficam, marcados como `simultaneous` para revisão. | `strikes.measured.detect_match_strikes_measured` |

- **O que não mudou:** a detecção usa só pontos observados (adendo anterior). O modo idêntico ao legado (`strikes.EventSpotter`, `strikes.detect_match_strikes`) continua disponível, com resultado verificado por teste diferencial.
- **Achado S10:** com o limiar padrão, o filtro de falsos disparos do legado nunca suprime um candidato. Ele foi portado como está; um filtro real depende de Maai e contra-ataque (S5) ou de um modelo treinado (Fase 09).

## Adendo 2026-12-09: #25, detecção do Sonkyō

**Decisões do responsável** (recomendações aprovadas):

| Achado | Decisão | Onde |
| --- | --- | --- |
| K1/K2: sem Sonkyō detectado, o legado inventa limites e informa "detectado" | Nenhum limite inventado: o limite fica ausente, a luta vai até a ponta do vídeo e o estado é `NAO_DETECTADO` ou `PARCIAL`. | `sonkyo.measured.detect_match_bounds` |
| K3/K8: limite fora do vídeo, fim de intervalo inconsistente, pontas suavizadas com zero | Limites sempre dentro do vídeo; fim inclusivo; pontas suavizadas com os vizinhos existentes. | idem |
| K4: correção manual altera limiares globais e grava em disco | A correção vale só para o vídeo, marcada como manual. Não há aprendizado automático; ele fica para a Fase 09, com autorização (ADR 0003). | idem |
| K6: joelho, cabeça e pé estimados quando faltam | Sem estimativas: cada nota só existe quando seus pontos foram observados. | `sonkyo.measured.pose_score`, `relative_score` |
| K7: janelas em frames de 30 fps | Convertidas pelo fps real, como S1. | `strikes.measured.Timing` |

- **O que não mudou:** a fórmula da nota, os pesos e os limiares (os do legado, em `SonkyoParams`). O modo idêntico ao legado (`sonkyo.SonkyoDetector`) continua disponível, verificado por teste diferencial.
- **Pendência:** o classificador de modalidade de treino passará a receber a presença real do Sonkyō quando a análise de treino for portada.

## Adendo 2026-12-09: #25, rastreamento do modo treino e ReID

**Decisões do responsável** (recomendações aprovadas):

| Achado | Decisão | Onde |
| --- | --- | --- |
| T1: histórico desalinhado do vídeo | Histórico pelo índice real do frame, incluindo os frames da confirmação; intervalos a partir de 0. | `reid.measured.TrainingTracker` |
| T2: Re-ID aceita aparências sem relação | Sem Re-ID automático até calibração com vídeos reais rotulados. Quem volta ganha ID novo, com sugestão de junção (nota não calibrada); a junção é do usuário. | `TrainingTracker.merge_suggestions` |
| T3: troca de ID por posição | A religação por posição continua, e cada uma é registrada (tempo sumido, distância). | `ReassociationEvent` |
| T4: janelas em frames processados | fps real e índice real do frame; velocidade por tempo decorrido. | `strikes.measured.Timing` |
| T5: valores estimados | Sem estimativas: proporções só com pontos observados e sem altura na imagem; nuca só com orelha; sem posição, sem associação. | `reid.measured.measured_biometrics`, `measured_snapshot` |
| T6: recorte do zekken guardado | Nenhuma imagem é guardada; uma miniatura futura depende de política de consentimento. | `measured_snapshot` |

- **Também corrigido no modo explícito (T10):** cada tentativa recebe no máximo uma pessoa por frame. Isso evita o mesmo praticante sob dois IDs.
- **O que não mudou:** os raios de associação (0,44, 0,42 e 0,32) e a nota de aparência do legado. O modo idêntico ao legado (`reid.TrainingMultiKenshiTracker`) continua disponível.

## Adendo 2026-12-09: #25, avaliação multimodal e invariância de câmera

**Decisões do responsável** (recomendações aprovadas):

| Achado | Decisão | Onde |
| --- | --- | --- |
| M1: o Hasuji nunca é medido; o legado dá 0,75 a todo golpe | O Hasuji fica não medido (`sem_medida_do_fio`) e deixa de ser pilar exigido: sem medida, aparece em `unmeasured` mas não torna o golpe inconclusivo, e a nota total é a dos outros quatro pilares. Com medida, entra na nota (15%) e na verificação eliminatória como antes. Ligar o ângulo do rastreador de shinai não foi adotado: é a inclinação na imagem, não o fio. | `kendo-rules/verdict.py` (`OPTIONAL_PILLARS`), `multimodal.measured.measure_hasuji` |
| M2/M4: colisão sem atacante vira Ku-totsu; sem oponente, nota pela altura do pulso na tela | Colisão não medida nos dois casos. | `multimodal.measured.measure_collision` |
| M5: pontos e ponta do shinai inventados | Só pontos observados, pulso e cotovelo do mesmo lado. A ponta vem do rastreador de shinai; sem ela, é projetada pelo antebraço (0,28, como no legado) e a colisão é marcada como aproximação, como o zanshin. | idem |
| M3: limite fixo de 0,52 antes do limiar do perfil | O limite não muda; o Maai horizontal e o limite vão com o resultado como evidência. | `Collision.maai_2d`, `Collision.ku_totsu_limit` |
| M7: Seme com quadris alternados e valores padrão | Ponto médio dos dois quadris observados, oponente observado, fps real; sempre aproximação; informativo (não entra no veredito). | `multimodal.measured.measure_seme` |
| M8: contra-ataque com pulsos misturados e "ataque direto" sem oponente | Só o pulso direito do oponente, fps real; sem dados, "não determinado". A regra de "mãos subindo" não muda. | `multimodal.measured.measure_counterattack` |
| M9: Tsubazeriai | Supressão com o Maai medido. Janela sem nenhum par de pulsos observados não suprime. | `multimodal.measured.check_action_with_maai` |
| C1/C2/C3: ângulo e Maai com valores padrão | Só pontos observados, sem 65° nem 0,40; ângulo marcado como heurística não calibrada; sem ângulo, postura sem compensação, registrado no detalhe. O "Maai 3D" mantém o campo e o limiar de 0,55, documentado como 2D. | `measure_camera_angle`, `measure_maai_3d`, `measure_posture_with_camera` |
| C4: confiabilidades inventadas | Sem percentuais e sem reconstrução 3D; ficam a categoria e as dicas de enquadramento. | `camera_framing` |

- **Consequência:** a nota total no modo explícito deixa de incluir os 0,75 inventados do Hasuji; com os quatro pilares medidos, ela é a nota base do legado sem a mistura de 15%.
- **O que não mudou:** zonas de alvo, tolerâncias, limites de Ku-totsu (0,52 e 0,55), notas do Seme e do contra-ataque, tabela de ângulos do Hasuji e fórmulas da câmera. O modo idêntico ao legado (`multimodal.yuko`, `multimodal.camera`) continua disponível, verificado por teste diferencial.

## Adendo 2026-12-09: #25, leitura de vídeo, cancelamento e persistência

**Decisões do responsável** (recomendações aprovadas):

| Achado | Decisão | Onde |
| --- | --- | --- |
| V1: fps e tamanho inventados | Sem valores padrão. Instantes do decodificador ou, se não forem crescentes, do fps do arquivo; sem nenhum dos dois, o vídeo é recusado. | `video-engine/source.probe` |
| V2/V3: vídeo truncado tratado como completo | O relatório traz os frames lidos e sai `INCOMPLETO` quando ficam abaixo do cabeçalho; erro da leitura chega a quem lê. | `video-engine/reader.VideoReader` |
| V4: fps variável ignorado | Cada frame leva índice real e instante; o fps é medido pelos instantes e o fps variável é sinalizado. | idem |
| V5: cancelamento por lote e resultado `None` | `CancelToken` checado a cada frame; `Cancelled` explícito; thread aguardada. | `video-engine/cancel` |
| V6: URLs aceitas | Só arquivo local; fontes remotas na F08, com autorização. | `source.local_path` |
| V7/V8: cache em pickle e caches sem retenção | Não portados. As features ganham um envelope JSON versionado, com SHA-256 do vídeo e do modelo, que recusa caminho e nome do arquivo. Nada é gravado em disco até a F05 definir retenção e armazenamento. | `video-engine/features` |
| V9: identificadores em logs | O `video-engine` não registra logs; os erros não trazem caminho nem nome. | `VideoError` |

- **Onde fica:** `services/video-engine`, como prevê o `TECH_STACK.md`; usa só numpy e OpenCV, já presentes no lockfile.
- **O que não mudou:** os frames entregues são os mesmos do legado, inclusive com `frame_step` (verificado por teste diferencial).

## Adendo 2026-12-09: #25, análise de luta de ponta a ponta

**Decisões do responsável** (recomendações aprovadas):

| Achado | Decisão | Onde |
| --- | --- | --- |
| Encadeamento | Pipeline de luta no modo explícito: pose → rastreamento → só pontos observados → Sonkyō → golpes → multimodal e câmera → pilares com o fps real → veredito com um perfil aprovado (`ProfileVersion`). A imagem só serve ao rastreamento e não é guardada. | `ai-engine/pipeline.match` |
| P1: pose de outro lutador | Sem pose observada do atacante no impacto, a postura fica sem medida; nunca se usa a pose de outro lutador. | `pipeline.match.evaluate_strike_measured` |
| P2: lutador principal | Os dois lutadores entram juntos nos limites da luta, sem lutador principal. | `pipeline.match.analyze_tracks` |
| P5: contrato | Novo contrato `match-analysis.v1`, que contém documentos `strike-evaluation.v2` sem mudá-lo. Ele traz o contexto de cada golpe, a lista de golpes de tipo indeterminado com o motivo e a contagem por veredito. Não traz placar (V10, F07), nome de arquivo nem quem aprovou o perfil. | `packages/schemas` |
| Leitura incompleta ou fps variável | O vídeo é analisado e o resultado sai com a ressalva (`flags`). | `pipeline.result.match_document` |
| Equivalência (AC-01) | Composição idêntica ao legado, comparada com a transcrição de `process_video` (passos 1 a 5) com tolerância 0. | `pipeline.legacy_match` |
| Modo treino | Fica para uma etapa separada da #25. | — |

- **Fora desta etapa:**
  - filtro de golpes aprendido e classificador de técnica, que o legado só usa com modelo promovido;
  - estilo individual (P3, F09);
  - curadoria, vídeo anotado e placar (F07).
- **O que não mudou:** nenhuma fórmula, limiar ou peso. O modo explícito usa as regras já aprovadas em cada módulo.
- **Registrado para decisão (P6):** nos perfis do legado, o sub-limiar do Hasuji (0,76) fica acima do valor fixo (0,75) e invalida todo golpe no fluxo do legado. No modo explícito, o Hasuji sem medida não entra na decisão. A aprovação da versão 1 dos perfis (#17) deve decidir esse sub-limiar.


## Adendo 2026-12-09: #25, análise do modo treino

**Decisões do responsável** (recomendações aprovadas):

| Achado | Decisão | Onde |
| --- | --- | --- |
| G1: todo golpe do treino sai "válido, nota 85", escrito no código | Os golpes do treino são repetições (frame, instante e tipo), sem veredito. | `ai-engine/training.measured` |
| G2: notas padrão nos pilares (50, 75, 80, 78, 72, 0,78, 0,75, ritmo 80, fadiga 85) | Submétrica sem medida fica `None` com o motivo; pilar com submétrica obrigatória sem medida fica `None`. O Ki-Ken-Tai-Ichi continua opcional, como no legado. | `training.measured.kenshi_training` |
| G3: regra fixa de modalidade com confianças escritas à mão | A modalidade é informada pelo usuário, para o vídeo inteiro ou por trecho. Sem ela, fica "não informada". A regra fixa vira sugestão, marcada como heurística e sem confiança. | `training.measured.analyze_training`, `suggest_modality` |
| K1 (pendência): a regra fixa recebia sempre "tem Sonkyō" (luta) ou "não tem" (treino) | A sugestão recebe a presença real do Sonkyō, detectada nos dois praticantes mais presentes. | `suggest_modality` |
| G4: classificador de modalidade treinado com vídeos sem licença | Não portado. Volta na F09, com dados licenciados (ADR 0003). | — |
| G5: amplitude do furikaburi acima de 100 | Limitada a 1 por frame no modo explícito; mantida no modo idêntico ao legado. | `kenshi_training` |
| G6: fps padrão de 30 | fps real; o tempo mínimo da fadiga (15 frames de 30 fps) e o mínimo de poses para detectar golpes são convertidos pelo fps. | idem |
| G6b: fadiga pode virar NaN | A fadiga compara as metades das próprias notas de postura. | idem |
| G8: praticante ausente num trecho é avaliado com as poses do vídeo todo | Não é avaliado no trecho em que não aparece. | `analyze_training` |
| G9: blocos com mais de um trecho leem as poses pelo frame errado | Cada bloco lê as poses pelas posições reais dos trechos. | `kenshi_training` |

- **Contrato:** novo `training-analysis.v1`, sem notas padrão, sem veredito, sem placar, sem nomes de pessoas e sem imagens. Ele reaproveita, pelo `$id`, os blocos de vídeo, leitura e modelo do `match-analysis.v1`.
- **Equivalência (AC-01):** composição idêntica ao legado (`training.legacy`), comparada com o `TrainingAnalyzer` do legado com tolerância 0.
- **O que não mudou:** fórmulas, pesos, faixas de cadência e a regra de presença de 70% do trecho. Elas são heurística não calibrada; a calibração depende de vídeos autorizados (#24).
- **Fora desta etapa:** o diagnóstico pedagógico e o catálogo de exercícios (próxima etapa da #25); o vídeo anotado, a narrativa, o PDF, o modo ao vivo e a edição de nomes (F05 e F07).

## Adendo 2026-12-10: #25, diagnóstico pedagógico do modo treino

**Decisões do responsável** (recomendações aprovadas):

| Achado ou ponto | Decisão | Onde |
| --- | --- | --- |
| D1: as notas padrão (G2) viravam achados e pontos fortes; um pilar nunca medido podia aparecer como "ponto forte" | Só o que foi medido entra no diagnóstico; o resto vai para `unmeasured`, com o motivo. | `ai-engine/training.diagnosis.diagnose` |
| Onde o diagnóstico aparece | Em cada praticante do vídeo inteiro e de cada bloco de modalidade, sem repetir por trecho. | `training.video.training_document` |
| Modalidade não informada | Achados e pontos fortes, sem exercícios (o formato solo, dupla ou bogu é desconhecido), com o motivo em `exercises_reason`. | `diagnose` |
| D5: catálogo editável sem versão efetiva | O catálogo do legado vai no pacote, como cópia idêntica, identificado pela versão e pelo SHA-256 do conteúdo canônico, e marcado `reviewed: false` até a revisão de um sensei. | `training/data/exercise_catalog.v1.json`, `diagnosis_rules` |
| Exercícios no documento | Referidos pelo `id` do catálogo, com motivo, gravidade e dose; passos e textos completos ficam no catálogo. | `training-analysis.v1` |
| D2: o nível e o equipamento do exercício não entram na escolha | Mantido como no legado; registrado como pendência (depende do nível do praticante, F04/F06). | — |
| D4 (= G7): recurso silencioso às regras antigas quando o diagnóstico falha | Não portado: o erro aparece. | — |
| D6: referências, gravidades, plano e metas sem calibração | Mantidos e marcados `calibrated: false`. | `diagnosis_rules` |

- **Contrato:** campo opcional `diagnosis` em cada praticante e bloco `diagnosis_rules` no `training-analysis.v1` (`schemas` 0.5.0, mudança compatível pela regra do manual 05).
- **Equivalência (AC-01):** `build_diagnosis` e a composição completa comparados com o legado com tolerância 0.
- **O que não mudou:** textos, referências, gravidades, escolha de exercícios, plano e metas do legado.
- **Pendências futuras** (fora desta etapa): texto em Markdown e narrativa por IA (F07); evolução entre sessões (F05); perfil cinestésico por praticante (F09, com autorização, porque grava dados de cada pessoa); princípios aprendidos e fontes da web (F09, ADR 0003); edição e gravação do catálogo pelo sensei (F05/F07); revisão do catálogo por um sensei; filtro por nível e equipamento (D2).

## Adendo 2026-12-26: treino com falta de imagem no meio do vídeo ([#272](https://github.com/eduardozim/Senpai-MS/issues/272))

**Decisões do responsável** (recomendações aprovadas):

| Achado ou ponto | Decisão | Onde |
| --- | --- | --- |
| TR1: com uma falta de mais de 1 s, o fps médio caía, e a presença, a cadência e as repetições saíam erradas | A falta é tempo não medido, como na luta (#252): o fps sai só dos trechos com imagem, e a falta não conta como presença, nem na regra dos 70% do trecho. | `analises/interrupcoes.py` e `kenshi_training` |
| TR2: o intervalo entre golpes que atravessa a falta virava uma pausa enorme no ritmo | Esse intervalo não entra na regularidade do ritmo. Com menos de 2 intervalos inteiros, a submétrica fica `None`, com o motivo. | `kenshi_training` |
| TR3: o resultado não dizia que faltou imagem | Campo opcional `interruptions` no `training-analysis.v1` (`schemas` 0.8.0), com o aviso da luta na tela e no Markdown. | `training-analysis.v1` |

- **O que não mudou:** fórmulas, pesos, faixas de cadência e limiares. Sem falta, o resultado do treino é o mesmo.
- **Medido** em 30 treinos sintéticos de suburi, de 75 s, com um praticante e um trecho retirado do meio, contra o que aparece no vídeo:

  | | Faltam 8 s, antes | Agora | Faltam 30 s, antes | Agora |
  | --- | --- | --- | --- | --- |
  | Tempo em cena, erro médio | 12% | 0% | 67% | 0% |
  | Cadência, erro médio | 9% | 0,6% | 34% | 0,8% |
  | Golpes achados | 615 de 669 | 664 | 427 de 454 | 443 |
  | Golpes a mais | 75 | 8 | 71 | 15 |
  | Regularidade do ritmo, diferença média | 15,9 | 0,3 | 18,6 | 1,8 |

- **Limites:** o rastreamento não vê a falta; quem troca de lugar durante ela pode ser confundido com outro praticante. Com dois praticantes, só foi testado que os dois continuam os mesmos em três lutas sintéticas com falta de cerca de 1,5 s. Nada disso foi medido com treinos reais.
