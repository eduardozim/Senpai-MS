# F05: dicionário de dados dos JSON do legado

Gerado por `tools/legacy/inventory_json.py` a partir de `legacy/streamlit/data` e `legacy/streamlit/config` (F05-01, #86). Não edite à mão: gere de novo.

- **Sem valores:** só nomes de campos, tipos e contagens. Chaves de dicionário que não têm forma de nome de campo (IDs de vídeo, nomes de arquivo, identificadores em maiúsculas) aparecem como `*`.
- **Caminho:** `$` é a raiz; `.campo` entra num objeto; `[]` entra numa lista; `*` é qualquer chave de um mapa.
- **Presente:** quantas vezes o caminho aparece; **nulos:** quantas dessas são `null`.
- **Unidade:** sugerida só pelo sufixo do nome; confirmar na F05-03.
- **Pessoal:** marcado pelo nome do campo, numa lista revisada à mão no script.
- **Coleção principal:** a lista da raiz, ou a maior lista ou mapa no primeiro nível; 0 quando o arquivo é um objeto de configuração. **Itens idênticos:** itens com o mesmo conteúdo de outro item.

## Resumo

| Arquivo | Arquivos | Bytes | Itens da coleção principal | Itens idênticos | Erros |
| --- | --- | --- | --- | --- | --- |
| `config/ai_knowledge_base.json` | 1 | 157603 | 101 | 0 | — |
| `config/calibration_profiles.json` | 1 | 3814 | 0 | 0 | — |
| `config/exercise_catalog.json` | 1 | 19056 | 19 | 0 | — |
| `config/internet_sources.json` | 1 | 1538 | 3 | 0 | — |
| `config/settings.json` | 1 | 64 | 0 | 0 | — |
| `data/active_learning_curated_history.json` | 1 | 2408770 | 1240 | 0 | — |
| `data/active_learning_queue.json` | 1 | 67850 | 36 | 0 | — |
| `data/benchmark_golden/golden_dataset.json` | 1 | 3588 | 9 | 0 | — |
| `data/feedback_dataset.json` | 1 | 1044981 | 1212 | 0 | — |
| `data/internet/catalogo.json` | 1 | 324512 | 774 | 0 | — |
| `data/internet/preprocessados.json` | 1 | 2422 | 22 | 0 | — |
| `data/internet/regras.json` | 1 | 204758 | 101 | 0 | — |
| `data/internet/sessao.json` | 1 | 1097 | 21 | 0 | — |
| `data/kenshi_baselines.json` | 1 | 3265 | 2 | 0 | — |
| `data/label_bank.json` | 1 | 1255364 | 1517 | 0 | — |
| `data/match_labels/gabarito_lutas.json` | 1 | 19149 | 87 | 73 | — |
| `data/modality_suggestions.json` | 1 | 34 | 0 | 0 | — |
| `data/models/modality_classifier/modality_<instante>.json` | 5 | 84936 | 65 | 0 | — |
| `data/models/pose_encoder/active.json` | 1 | 188 | 0 | 0 | — |
| `data/models/pose_encoder/pose_encoder_<instante>.json` | 1 | 1023 | 15 | 0 | — |
| `data/models/strike_filter/strike_filter_<instante>.json` | 5 | 15408 | 80 | 0 | — |
| `data/models/technique_classifier/technique_<instante>.json` | 5 | 24908 | 85 | 0 | — |
| `data/reviewer_trust_registry.json` | 1 | 2 | 0 | 0 | — |
| `data/shinpan_reviewed_videos.json` | 1 | 2 | 0 | 0 | — |
| `data/strike_reference.json` | 1 | 10640 | 4 | 0 | — |
| `data/training_cycles.jsonl` | 1 | 17592 | 5 | 0 | — |
| `data/training_history.json` | 1 | 1759681 | 1214 | 0 | — |

## `config/ai_knowledge_base.json`

**Mapas** (chaves não listadas):

- `$.sources`: 101 chaves; formas: ID gerado (prefixo e hexadecimal) (101)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.version` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.last_updated` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.total_web_sources_indexed` | inteiro (1) | 1 | 0 | — | — | — |
| `$.sources` | objeto (1) | 1 | 0 | — | — | — |
| `$.sources.*` | objeto (101) | 101 | 0 | — | — | — |
| `$.sources.*.title` | texto (101) | 101 | 0 | texto (96), URL (5) | — | — |
| `$.sources.*.type` | texto (101) | 101 | 0 | texto (101) | — | — |
| `$.sources.*.url` | texto (101) | 101 | 0 | URL (101) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$.sources.*.authority` | texto (101) | 101 | 0 | texto (100), caminho (1) | — | — |
| `$.sources.*.focus` | texto (101) | 101 | 0 | texto (101) | — | — |
| `$.sources.*.key_rules` | lista (101) | 101 | 0 | — | — | — |
| `$.sources.*.key_rules[]` | texto (291) | 291 | 0 | texto (277), caminho (14) | — | — |
| `$.sources.*.summary` | texto (101) | 101 | 0 | texto (95), caminho (5), vazio (1) | — | — |
| `$.sources.*.coletado_em` | texto (101) | 101 | 0 | data e hora ISO (101) | — | — |
| `$.sources.*.origem` | texto (101) | 101 | 0 | texto (101) | — | — |
| `$.sources.*.modo_extracao` | texto (101) | 101 | 0 | texto (101) | — | — |
| `$.learned_parameters` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.auto_learning_sequence_step` | inteiro (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.general_kendo_principles` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.general_kendo_principles[]` | texto (7) | 7 | 0 | texto (6), caminho (1) | — | — |
| `$.learned_parameters.shiai_scoring` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.shiai_scoring.optimal_weights` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.shiai_scoring.optimal_weights.target_impact` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.shiai_scoring.optimal_weights.fumikomi_sync` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.shiai_scoring.optimal_weights.posture` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.shiai_scoring.optimal_weights.zanshin` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.shiai_scoring.sonkyo_robustness_factor` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.shiai_scoring.multi_camera_consensus_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.principles_learned[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ashi_sabaki.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.suburi.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.principles_learned[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.suburi.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.suburi.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.suburi.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.kihon.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.principles_learned[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.learned_parameters.training_modalities.kihon.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.kihon.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kihon.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.principles_learned[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kirikaeshi.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.principles_learned[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.uchikomi_geiko.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.principles_learned[]` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.kakari_geiko.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.principles_learned[]` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.yakusoku_geiko.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.principles_learned[]` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.waza_geiko.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.oji_waza.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.principles_learned[]` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.learned_parameters.training_modalities.oji_waza.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.oji_waza.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.oji_waza.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.principles_learned[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.ji_geiko.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.principles_learned[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shiai_geiko.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.principles_learned[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.nihon_kendo_kata.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.principles_learned[]` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.bokuto_kihon_waza.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.movement_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.precision_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.constancy_weight` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.cadence_tolerance_pct` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.posture_strictness` | decimal (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.last_calibrated` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.learned_parameters.training_modalities.shinsa.principles_learned` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.principles_learned[]` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.learned_parameters.training_modalities.shinsa.biomechanical_profile` | objeto (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.biomechanical_profile.cadence_optimal` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.biomechanical_profile.cadence_optimal[]` | inteiro (2) | 2 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.biomechanical_profile.focus_areas` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.biomechanical_profile.focus_areas[]` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.learned_parameters.training_modalities.shinsa.web_sources` | lista (1) | 1 | 0 | — | — | — |
| `$.learned_parameters.training_modalities.shinsa.evolution_log` | lista (1) | 1 | 0 | — | — | — |
| `$.training_sessions_completed` | inteiro (1) | 1 | 0 | — | — | — |

## `config/calibration_profiles.json`

**Mapas** (chaves não listadas):

- `$.permissivo.weights_by_strike_type`: 4 chaves; formas: identificador em maiúsculas (4)
- `$.normal.weights_by_strike_type`: 4 chaves; formas: identificador em maiúsculas (4)
- `$.rigido.weights_by_strike_type`: 4 chaves; formas: identificador em maiúsculas (4)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.permissivo` | objeto (1) | 1 | 0 | — | — | — |
| `$.permissivo.name` | texto (1) | 1 | 0 | caminho (1) | — | — |
| `$.permissivo.description` | texto (1) | 1 | 0 | texto (1) | — | **texto livre: pode ter dado pessoal** |
| `$.permissivo.min_total_score` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.weights` | objeto (1) | 1 | 0 | — | — | — |
| `$.permissivo.weights.target_impact` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.weights.fumikomi_sync` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.weights.posture` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.weights.zanshin` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.sub_thresholds` | objeto (1) | 1 | 0 | — | — | — |
| `$.permissivo.sub_thresholds.target_impact` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.sub_thresholds.fumikomi_sync` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.sub_thresholds.posture` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.sub_thresholds.zanshin` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.sub_thresholds.hasuji` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.weights_by_strike_type` | objeto (1) | 1 | 0 | — | — | — |
| `$.permissivo.weights_by_strike_type.*` | objeto (4) | 4 | 0 | — | — | — |
| `$.permissivo.weights_by_strike_type.*.target_impact` | decimal (4) | 4 | 0 | — | — | — |
| `$.permissivo.weights_by_strike_type.*.fumikomi_sync` | decimal (4) | 4 | 0 | — | — | — |
| `$.permissivo.weights_by_strike_type.*.posture` | decimal (4) | 4 | 0 | — | — | — |
| `$.permissivo.weights_by_strike_type.*.zanshin` | decimal (4) | 4 | 0 | — | — | — |
| `$.permissivo.platt_scaling` | objeto (1) | 1 | 0 | — | — | — |
| `$.permissivo.platt_scaling.a` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.platt_scaling.b` | decimal (1) | 1 | 0 | — | — | — |
| `$.permissivo.platt_scaling.is_fitted` | booleano (1) | 1 | 0 | — | — | — |
| `$.permissivo.last_calibrated_at` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.normal` | objeto (1) | 1 | 0 | — | — | — |
| `$.normal.name` | texto (1) | 1 | 0 | caminho (1) | — | — |
| `$.normal.description` | texto (1) | 1 | 0 | texto (1) | — | **texto livre: pode ter dado pessoal** |
| `$.normal.min_total_score` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.weights` | objeto (1) | 1 | 0 | — | — | — |
| `$.normal.weights.target_impact` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.weights.fumikomi_sync` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.weights.posture` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.weights.zanshin` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.sub_thresholds` | objeto (1) | 1 | 0 | — | — | — |
| `$.normal.sub_thresholds.target_impact` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.sub_thresholds.fumikomi_sync` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.sub_thresholds.posture` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.sub_thresholds.zanshin` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.sub_thresholds.hasuji` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.weights_by_strike_type` | objeto (1) | 1 | 0 | — | — | — |
| `$.normal.weights_by_strike_type.*` | objeto (4) | 4 | 0 | — | — | — |
| `$.normal.weights_by_strike_type.*.target_impact` | decimal (4) | 4 | 0 | — | — | — |
| `$.normal.weights_by_strike_type.*.fumikomi_sync` | decimal (4) | 4 | 0 | — | — | — |
| `$.normal.weights_by_strike_type.*.posture` | decimal (4) | 4 | 0 | — | — | — |
| `$.normal.weights_by_strike_type.*.zanshin` | decimal (4) | 4 | 0 | — | — | — |
| `$.normal.platt_scaling` | objeto (1) | 1 | 0 | — | — | — |
| `$.normal.platt_scaling.a` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.platt_scaling.b` | decimal (1) | 1 | 0 | — | — | — |
| `$.normal.platt_scaling.is_fitted` | booleano (1) | 1 | 0 | — | — | — |
| `$.normal.last_calibrated_at` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.rigido` | objeto (1) | 1 | 0 | — | — | — |
| `$.rigido.name` | texto (1) | 1 | 0 | caminho (1) | — | — |
| `$.rigido.description` | texto (1) | 1 | 0 | texto (1) | — | **texto livre: pode ter dado pessoal** |
| `$.rigido.min_total_score` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.weights` | objeto (1) | 1 | 0 | — | — | — |
| `$.rigido.weights.target_impact` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.weights.fumikomi_sync` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.weights.posture` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.weights.zanshin` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.sub_thresholds` | objeto (1) | 1 | 0 | — | — | — |
| `$.rigido.sub_thresholds.target_impact` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.sub_thresholds.fumikomi_sync` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.sub_thresholds.posture` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.sub_thresholds.zanshin` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.sub_thresholds.hasuji` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.weights_by_strike_type` | objeto (1) | 1 | 0 | — | — | — |
| `$.rigido.weights_by_strike_type.*` | objeto (4) | 4 | 0 | — | — | — |
| `$.rigido.weights_by_strike_type.*.target_impact` | decimal (4) | 4 | 0 | — | — | — |
| `$.rigido.weights_by_strike_type.*.fumikomi_sync` | decimal (4) | 4 | 0 | — | — | — |
| `$.rigido.weights_by_strike_type.*.posture` | decimal (4) | 4 | 0 | — | — | — |
| `$.rigido.weights_by_strike_type.*.zanshin` | decimal (4) | 4 | 0 | — | — | — |
| `$.rigido.platt_scaling` | objeto (1) | 1 | 0 | — | — | — |
| `$.rigido.platt_scaling.a` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.platt_scaling.b` | decimal (1) | 1 | 0 | — | — | — |
| `$.rigido.platt_scaling.is_fitted` | booleano (1) | 1 | 0 | — | — | — |
| `$.rigido.last_calibrated_at` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |

## `config/exercise_catalog.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$._sobre` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.versao` | inteiro (1) | 1 | 0 | — | — | — |
| `$.exercicios` | lista (1) | 1 | 0 | — | — | — |
| `$.exercicios[]` | objeto (19) | 19 | 0 | — | — | — |
| `$.exercicios[].id` | texto (19) | 19 | 0 | texto (19) | — | identificador: 19 distintos em 19 |
| `$.exercicios[].nome` | texto (19) | 19 | 0 | texto (19) | — | — |
| `$.exercicios[].corrige` | lista (19) | 19 | 0 | — | — | — |
| `$.exercicios[].corrige[]` | texto (22) | 22 | 0 | texto (22) | — | — |
| `$.exercicios[].reforca` | lista (19) | 19 | 0 | — | — | — |
| `$.exercicios[].formato` | texto (19) | 19 | 0 | texto (19) | — | — |
| `$.exercicios[].nivel` | texto (19) | 19 | 0 | texto (19) | — | — |
| `$.exercicios[].dose` | objeto (19) | 19 | 0 | — | — | — |
| `$.exercicios[].dose.leve` | texto (19) | 19 | 0 | texto (19) | — | — |
| `$.exercicios[].dose.moderada` | texto (19) | 19 | 0 | texto (19) | — | — |
| `$.exercicios[].dose.prioritaria` | texto (19) | 19 | 0 | texto (19) | — | — |
| `$.exercicios[].passos` | lista (19) | 19 | 0 | — | — | — |
| `$.exercicios[].passos[]` | texto (53) | 53 | 0 | texto (53) | — | — |
| `$.exercicios[].pontos_de_atencao` | lista (19) | 19 | 0 | — | — | — |
| `$.exercicios[].pontos_de_atencao[]` | texto (43) | 43 | 0 | texto (43) | — | — |
| `$.exercicios[].erros_comuns` | lista (19) | 19 | 0 | — | — | — |
| `$.exercicios[].erros_comuns[]` | texto (41) | 41 | 0 | texto (41) | — | — |
| `$.exercicios[].como_medir` | texto (19) | 19 | 0 | texto (19) | — | — |
| `$.exercicios[].reforca[]` | texto (11) | 11 | 0 | texto (11) | — | — |
| `$.exercicios[].modalidades` | lista (2) | 2 | 0 | — | — | — |
| `$.exercicios[].modalidades[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.exercicios[].manutencao` | booleano (1) | 1 | 0 | — | — | — |

## `config/internet_sources.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.regras` | lista (1) | 1 | 0 | — | — | — |
| `$.regras[]` | objeto (3) | 3 | 0 | — | — | — |
| `$.regras[].url` | texto (3) | 3 | 0 | URL (3) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$.regras[].titulo` | texto (3) | 3 | 0 | caminho (3) | — | — |
| `$.regras[].autoridade` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.videos` | objeto (1) | 1 | 0 | — | — | — |
| `$.videos.consultas` | lista (1) | 1 | 0 | — | — | — |
| `$.videos.consultas[]` | texto (15) | 15 | 0 | texto (15) | — | — |
| `$.videos.max_por_consulta` | inteiro (1) | 1 | 0 | — | — | — |
| `$.videos.max_duracao_min` | inteiro (1) | 1 | 0 | — | — | — |
| `$.videos.limite_disco_gb` | decimal (1) | 1 | 0 | — | — | — |
| `$.videos.max_downloads_por_ciclo` | inteiro (1) | 1 | 0 | — | — | — |
| `$.videos.baixar` | booleano (1) | 1 | 0 | — | — | — |
| `$.videos.somente_creative_commons` | booleano (1) | 1 | 0 | — | — | — |
| `$.videos.intervalo_sessao_min` | inteiro (1) | 1 | 0 | — | — | — |

## `config/settings.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.processing_device` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.vision_model` | texto (1) | 1 | 0 | texto (1) | — | — |

## `data/active_learning_curated_history.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | lista (1) | 1 | 0 | — | — | — |
| `$[]` | objeto (1240) | 1240 | 0 | — | — | — |
| `$[].id` | texto (1240) | 1240 | 0 | texto (1240) | — | identificador: 1238 distintos em 1240, **2 repetidos** |
| `$[].timestamp` | texto (1240) | 1240 | 0 | data e hora ISO (1240) | — | — |
| `$[].video_source` | texto (1240) | 1240 | 0 | caminho (1189), texto (51) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].clip_path` | nulo (1240) | 1240 | 1240 | — | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].strike_type` | texto (1240) | 1240 | 0 | texto (1240) | — | — |
| `$[].confidence` | decimal (1217), nulo (23) | 1240 | 23 | — | — | — |
| `$[].uncertainty_score` | decimal (1240) | 1240 | 0 | — | — | — |
| `$[].prioridade` | decimal (1240) | 1240 | 0 | — | — | — |
| `$[].tipo_duvida` | texto (1240) | 1240 | 0 | texto (1240) | — | — |
| `$[].motivo` | texto (1240) | 1240 | 0 | texto (1240) | — | **texto livre: pode ter dado pessoal** |
| `$[].opcoes` | objeto (1240) | 1240 | 0 | — | — | — |
| `$[].kenshi` | texto (1240) | 1240 | 0 | texto (1240) | — | **referência a praticante** |
| `$[].tempo_golpe_s` | decimal (1240) | 1240 | 0 | — | s | — |
| `$[].strike_data` | objeto (1240) | 1240 | 0 | — | — | — |
| `$[].strike_data.strike_type` | texto (1240) | 1240 | 0 | texto (1240) | — | — |
| `$[].strike_data.timestamp_seconds` | decimal (1240) | 1240 | 0 | — | s | — |
| `$[].strike_data.impact_frame` | inteiro (1238) | 1238 | 0 | — | — | — |
| `$[].strike_data.fps` | decimal (1238) | 1238 | 0 | — | — | — |
| `$[].strike_data.kenshi` | texto (1238) | 1238 | 0 | texto (1238) | — | **referência a praticante** |
| `$[].profile_name` | texto (1240) | 1240 | 0 | texto (1240) | — | — |
| `$[].llm_triage` | objeto (1217), nulo (23) | 1240 | 23 | — | — | — |
| `$[].status` | texto (1240) | 1240 | 0 | texto (1240) | — | — |
| `$[].decision` | texto (1240) | 1240 | 0 | texto (1240) | — | — |
| `$[].curated_label` | texto (1240) | 1240 | 0 | texto (1240) | — | — |
| `$[].curator_dan` | inteiro (1240) | 1240 | 0 | — | — | — |
| `$[].curator_notes` | texto (1240) | 1240 | 0 | texto (1240) | — | **texto livre: pode ter dado pessoal** |
| `$[].curated_at` | texto (1240) | 1240 | 0 | data e hora ISO (1240) | — | — |
| `$[].clip_deleted` | booleano (1240) | 1240 | 0 | — | — | — |
| `$[].strike_data.is_valid` | booleano (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.scores` | objeto (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.scores.target_impact` | decimal (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.scores.fumikomi_sync` | decimal (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.scores.posture` | decimal (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.scores.zanshin` | decimal (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.scores.hasuji` | decimal (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.scores.seme` | decimal (1217) | 1217 | 0 | — | — | — |
| `$[].strike_data.sub_scores` | objeto (1219) | 1219 | 0 | — | — | — |
| `$[].strike_data.sub_scores.target_impact` | decimal (1218) | 1218 | 0 | — | — | — |
| `$[].strike_data.sub_scores.fumikomi_sync` | decimal (1218) | 1218 | 0 | — | — | — |
| `$[].strike_data.sub_scores.posture` | decimal (1218) | 1218 | 0 | — | — | — |
| `$[].strike_data.sub_scores.zanshin` | decimal (1218) | 1218 | 0 | — | — | — |
| `$[].strike_data.sub_scores.hasuji` | decimal (1218) | 1218 | 0 | — | — | — |
| `$[].strike_data.sub_scores.seme` | decimal (1218) | 1218 | 0 | — | — | — |
| `$[].strike_data.total_score` | decimal (1218), nulo (1) | 1219 | 1 | — | — | — |
| `$[].strike_data.timestamp` | texto (1217) | 1217 | 0 | texto (1217) | — | — |
| `$[].llm_triage.verdict` | texto (1217) | 1217 | 0 | texto (1217) | — | — |
| `$[].llm_triage.recommended_p_ippon` | decimal (1217) | 1217 | 0 | — | — | — |
| `$[].llm_triage.primary_deficiency` | texto (1217) | 1217 | 0 | texto (1217) | — | — |
| `$[].llm_triage.fik_rule_rationale` | texto (1217) | 1217 | 0 | texto (1217) | — | — |
| `$[].llm_triage.coaching_advice` | texto (1217) | 1217 | 0 | texto (1217) | — | — |
| `$[].llm_triage.engine` | texto (1217) | 1217 | 0 | texto (1217) | — | — |
| `$[].corte_treino` | texto (21) | 21 | 0 | caminho (21) | — | — |
| `$[].clip_versao` | inteiro (71) | 71 | 0 | — | — | — |
| `$[].strike_data.impact_point` | objeto (160), nulo (14) | 174 | 14 | — | — | — |
| `$[].strike_data.impact_point.x` | decimal (160) | 160 | 0 | — | — | — |
| `$[].strike_data.impact_point.y` | decimal (160) | 160 | 0 | — | — | — |
| `$[].strike_data.impact_point.raio` | decimal (160) | 160 | 0 | — | — | — |
| `$[].strike_data.impact_point.fonte` | texto (160) | 160 | 0 | texto (160) | — | — |
| `$[].strike_data.clip_versao` | inteiro (174) | 174 | 0 | — | — | — |

## `data/active_learning_queue.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | lista (1) | 1 | 0 | — | — | — |
| `$[]` | objeto (36) | 36 | 0 | — | — | — |
| `$[].id` | texto (36) | 36 | 0 | texto (36) | — | identificador: 36 distintos em 36 |
| `$[].timestamp` | texto (36) | 36 | 0 | data e hora ISO (36) | — | — |
| `$[].video_source` | texto (36) | 36 | 0 | caminho (36) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].clip_path` | texto (36) | 36 | 0 | caminho (36) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].strike_type` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].confidence` | decimal (36) | 36 | 0 | — | — | — |
| `$[].uncertainty_score` | decimal (36) | 36 | 0 | — | — | — |
| `$[].prioridade` | decimal (36) | 36 | 0 | — | — | — |
| `$[].tipo_duvida` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].motivo` | texto (36) | 36 | 0 | texto (36) | — | **texto livre: pode ter dado pessoal** |
| `$[].opcoes` | objeto (36) | 36 | 0 | — | — | — |
| `$[].kenshi` | texto (36) | 36 | 0 | texto (36) | — | **referência a praticante** |
| `$[].tempo_golpe_s` | decimal (36) | 36 | 0 | — | s | — |
| `$[].strike_data` | objeto (36) | 36 | 0 | — | — | — |
| `$[].strike_data.strike_type` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].strike_data.is_valid` | booleano (36) | 36 | 0 | — | — | — |
| `$[].strike_data.kenshi` | texto (36) | 36 | 0 | texto (36) | — | **referência a praticante** |
| `$[].strike_data.fps` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.scores` | objeto (36) | 36 | 0 | — | — | — |
| `$[].strike_data.scores.target_impact` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.scores.fumikomi_sync` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.scores.posture` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.scores.zanshin` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.scores.hasuji` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.scores.seme` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.sub_scores` | objeto (36) | 36 | 0 | — | — | — |
| `$[].strike_data.sub_scores.target_impact` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.sub_scores.fumikomi_sync` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.sub_scores.posture` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.sub_scores.zanshin` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.sub_scores.hasuji` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.sub_scores.seme` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.total_score` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.timestamp_seconds` | decimal (36) | 36 | 0 | — | s | — |
| `$[].strike_data.timestamp` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].strike_data.impact_frame` | inteiro (36) | 36 | 0 | — | — | — |
| `$[].strike_data.impact_point` | objeto (36) | 36 | 0 | — | — | — |
| `$[].strike_data.impact_point.x` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.impact_point.y` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.impact_point.raio` | decimal (36) | 36 | 0 | — | — | — |
| `$[].strike_data.impact_point.fonte` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].strike_data.clip_versao` | inteiro (36) | 36 | 0 | — | — | — |
| `$[].profile_name` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].llm_triage` | objeto (36) | 36 | 0 | — | — | — |
| `$[].llm_triage.verdict` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].llm_triage.recommended_p_ippon` | decimal (36) | 36 | 0 | — | — | — |
| `$[].llm_triage.primary_deficiency` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].llm_triage.fik_rule_rationale` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].llm_triage.coaching_advice` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].llm_triage.engine` | texto (36) | 36 | 0 | texto (36) | — | — |
| `$[].status` | texto (36) | 36 | 0 | texto (36) | — | — |

## `data/benchmark_golden/golden_dataset.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | lista (1) | 1 | 0 | — | — | — |
| `$[]` | objeto (9) | 9 | 0 | — | — | — |
| `$[].id` | texto (9) | 9 | 0 | texto (9) | — | identificador: 9 distintos em 9 |
| `$[].category` | texto (9) | 9 | 0 | texto (9) | — | — |
| `$[].strike_type` | texto (9) | 9 | 0 | texto (9) | — | — |
| `$[].ground_truth` | booleano (9) | 9 | 0 | — | — | — |
| `$[].description` | texto (9) | 9 | 0 | texto (9) | — | **texto livre: pode ter dado pessoal** |
| `$[].metrics` | objeto (9) | 9 | 0 | — | — | — |
| `$[].metrics.target_impact` | decimal (9) | 9 | 0 | — | — | — |
| `$[].metrics.fumikomi_sync` | decimal (9) | 9 | 0 | — | — | — |
| `$[].metrics.posture` | decimal (9) | 9 | 0 | — | — | — |
| `$[].metrics.zanshin` | decimal (9) | 9 | 0 | — | — | — |
| `$[].metrics.hasuji_score` | decimal (9) | 9 | 0 | — | — | — |

## `data/feedback_dataset.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | lista (1) | 1 | 0 | — | — | — |
| `$[]` | objeto (1212) | 1212 | 0 | — | — | — |
| `$[].id` | texto (1212) | 1212 | 0 | caminho (1161), texto (51) | — | identificador: 1212 distintos em 1212 |
| `$[].id_event` | texto (1212) | 1212 | 0 | texto (1212) | — | identificador: 1212 distintos em 1212 |
| `$[].video_name` | texto (1212) | 1212 | 0 | caminho (1161), texto (51) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].video_url` | texto (1212) | 1212 | 0 | vazio (1212) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].profile_key` | texto (1212) | 1212 | 0 | texto (1212) | — | — |
| `$[].label` | texto (1212) | 1212 | 0 | texto (1212) | — | — |
| `$[].decision_category` | texto (1212) | 1212 | 0 | texto (1212) | — | — |
| `$[].strike_type` | texto (1212) | 1212 | 0 | texto (1212) | — | — |
| `$[].timestamp` | texto (1212) | 1212 | 0 | texto (1212) | — | — |
| `$[].total_score` | decimal (1212) | 1212 | 0 | — | — | — |
| `$[].sub_scores` | objeto (1212) | 1212 | 0 | — | — | — |
| `$[].notes` | texto (1212) | 1212 | 0 | texto (1212) | — | **texto livre: pode ter dado pessoal** |
| `$[].reviewer_dan` | inteiro (1212) | 1212 | 0 | — | — | — |
| `$[].reviewer_dan_name` | texto (1212) | 1212 | 0 | texto (1212) | — | **pessoal: nome** |
| `$[].is_shinpan_decision` | booleano (1212) | 1212 | 0 | — | — | — |
| `$[].review_date` | texto (1212) | 1212 | 0 | data e hora ISO (1212) | — | — |
| `$[].is_edited` | booleano (1212) | 1212 | 0 | — | — | — |
| `$[].is_included` | booleano (1212) | 1212 | 0 | — | — | — |
| `$[].sub_scores.target_impact` | decimal (1095) | 1095 | 0 | — | — | — |
| `$[].sub_scores.fumikomi_sync` | decimal (1095) | 1095 | 0 | — | — | — |
| `$[].sub_scores.posture` | decimal (1095) | 1095 | 0 | — | — | — |
| `$[].sub_scores.zanshin` | decimal (1095) | 1095 | 0 | — | — | — |
| `$[].sub_scores.hasuji` | decimal (1095) | 1095 | 0 | — | — | — |
| `$[].sub_scores.seme` | decimal (1095) | 1095 | 0 | — | — | — |

## `data/internet/catalogo.json`

**Mapas** (chaves não listadas):

- `$`: 774 chaves; formas: ID de 11 caracteres (forma de ID do YouTube) (774)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.*` | objeto (774) | 774 | 0 | — | — | — |
| `$.*.id` | texto (774) | 774 | 0 | texto (774) | — | identificador: 774 distintos em 774 |
| `$.*.url` | texto (774) | 774 | 0 | URL (774) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$.*.titulo` | texto (774) | 774 | 0 | texto (716), caminho (58) | — | — |
| `$.*.canal` | texto (725), nulo (49) | 774 | 49 | texto (725) | — | — |
| `$.*.duracao_s` | inteiro (774) | 774 | 0 | — | s | — |
| `$.*.licenca` | nulo (774) | 774 | 774 | — | — | — |
| `$.*.consulta` | texto (774) | 774 | 0 | texto (774) | — | — |
| `$.*.modalidade_titulo` | texto (658), nulo (116) | 774 | 116 | texto (658) | — | — |
| `$.*.status` | texto (774) | 774 | 0 | texto (774) | — | — |
| `$.*.encontrado_em` | texto (774) | 774 | 0 | data e hora ISO (774) | — | — |
| `$.*.motivo` | texto (9) | 9 | 0 | texto (9) | — | **texto livre: pode ter dado pessoal** |
| `$.*.arquivo` | texto (87) | 87 | 0 | texto (87) | — | — |
| `$.*.baixado_em` | texto (87) | 87 | 0 | data e hora ISO (87) | — | — |

## `data/internet/preprocessados.json`

**Mapas** (chaves não listadas):

- `$.videos`: 22 chaves; formas: nome de arquivo de vídeo (22)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.versao` | inteiro (1) | 1 | 0 | — | — | — |
| `$.videos` | objeto (1) | 1 | 0 | — | — | — |
| `$.videos.*` | objeto (22) | 22 | 0 | — | — | — |
| `$.videos.*.em` | texto (22) | 22 | 0 | data e hora ISO (22) | — | — |
| `$.videos.*.golpes` | inteiro (22) | 22 | 0 | — | — | — |
| `$.videos.*.duvidas` | inteiro (22) | 22 | 0 | — | — | — |

## `data/internet/regras.json`

**Mapas** (chaves não listadas):

- `$.fontes`: 101 chaves; formas: outro identificador (97), texto com espaço ou acento (4)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.fontes` | objeto (1) | 1 | 0 | — | — | — |
| `$.fontes.*` | objeto (101) | 101 | 0 | — | — | — |
| `$.fontes.*.titulo` | texto (101) | 101 | 0 | texto (96), URL (5) | — | — |
| `$.fontes.*.autoridade` | texto (101) | 101 | 0 | texto (100), caminho (1) | — | — |
| `$.fontes.*.nivel` | inteiro (101) | 101 | 0 | — | — | — |
| `$.fontes.*.origem` | texto (101) | 101 | 0 | texto (101) | — | — |
| `$.fontes.*.coletado_em` | texto (101) | 101 | 0 | data e hora ISO (101) | — | — |
| `$.fontes.*.caracteres` | inteiro (101) | 101 | 0 | — | — | — |
| `$.fontes.*.consulta` | texto (101) | 101 | 0 | texto (101) | — | — |
| `$.fontes.*.resumo` | texto (101) | 101 | 0 | texto (95), caminho (5), vazio (1) | — | — |
| `$.fontes.*.modo` | texto (101) | 101 | 0 | texto (101) | — | — |
| `$.fontes.*.fatos` | objeto (101) | 101 | 0 | — | — | — |
| `$.fontes.*.regras` | objeto (101) | 101 | 0 | — | — | — |
| `$.fontes.*.regras.zanshin` | objeto (23) | 23 | 0 | — | — | — |
| `$.fontes.*.regras.zanshin.rotulo` | texto (23) | 23 | 0 | texto (23) | — | — |
| `$.fontes.*.regras.zanshin.trechos` | lista (23) | 23 | 0 | — | — | — |
| `$.fontes.*.regras.zanshin.trechos[]` | texto (55) | 55 | 0 | texto (53), caminho (2) | — | — |
| `$.fontes.*.regras.aiuchi` | objeto (4) | 4 | 0 | — | — | — |
| `$.fontes.*.regras.aiuchi.rotulo` | texto (4) | 4 | 0 | texto (4) | — | — |
| `$.fontes.*.regras.aiuchi.trechos` | lista (4) | 4 | 0 | — | — | — |
| `$.fontes.*.regras.aiuchi.trechos[]` | texto (6) | 6 | 0 | texto (6) | — | — |
| `$.fontes.*.regras.conteudo` | objeto (100) | 100 | 0 | — | — | — |
| `$.fontes.*.regras.conteudo.rotulo` | texto (100) | 100 | 0 | texto (100) | — | — |
| `$.fontes.*.regras.conteudo.trechos` | lista (100) | 100 | 0 | — | — | — |
| `$.fontes.*.regras.conteudo.trechos[]` | texto (287) | 287 | 0 | texto (271), caminho (16) | — | — |
| `$.fontes.*.regras.jogai` | objeto (6) | 6 | 0 | — | — | — |
| `$.fontes.*.regras.jogai.rotulo` | texto (6) | 6 | 0 | texto (6) | — | — |
| `$.fontes.*.regras.jogai.trechos` | lista (6) | 6 | 0 | — | — | — |
| `$.fontes.*.regras.jogai.trechos[]` | texto (10) | 10 | 0 | texto (10) | — | — |
| `$.fontes.*.regras.tsubazeriai` | objeto (16) | 16 | 0 | — | — | — |
| `$.fontes.*.regras.tsubazeriai.rotulo` | texto (16) | 16 | 0 | texto (16) | — | — |
| `$.fontes.*.regras.tsubazeriai.trechos` | lista (16) | 16 | 0 | — | — | — |
| `$.fontes.*.regras.tsubazeriai.trechos[]` | texto (45) | 45 | 0 | texto (45) | — | — |
| `$.fontes.*.regras.datotsu_bui` | objeto (10) | 10 | 0 | — | — | — |
| `$.fontes.*.regras.datotsu_bui.rotulo` | texto (10) | 10 | 0 | texto (10) | — | — |
| `$.fontes.*.regras.datotsu_bui.trechos` | lista (10) | 10 | 0 | — | — | — |
| `$.fontes.*.regras.datotsu_bui.trechos[]` | texto (19) | 19 | 0 | texto (18), caminho (1) | — | — |
| `$.fontes.*.regras.hansoku` | objeto (6) | 6 | 0 | — | — | — |
| `$.fontes.*.regras.hansoku.rotulo` | texto (6) | 6 | 0 | texto (6) | — | — |
| `$.fontes.*.regras.hansoku.trechos` | lista (6) | 6 | 0 | — | — | — |
| `$.fontes.*.regras.hansoku.trechos[]` | texto (23) | 23 | 0 | texto (23) | — | — |
| `$.fontes.*.regras.yuko_datotsu` | objeto (7) | 7 | 0 | — | — | — |
| `$.fontes.*.regras.yuko_datotsu.rotulo` | texto (7) | 7 | 0 | texto (7) | — | — |
| `$.fontes.*.regras.yuko_datotsu.trechos` | lista (7) | 7 | 0 | — | — | — |
| `$.fontes.*.regras.yuko_datotsu.trechos[]` | texto (8) | 8 | 0 | texto (6), caminho (2) | — | — |
| `$.fontes.*.regras.invalidacao` | objeto (3) | 3 | 0 | — | — | — |
| `$.fontes.*.regras.invalidacao.rotulo` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.fontes.*.regras.invalidacao.trechos` | lista (3) | 3 | 0 | — | — | — |
| `$.fontes.*.regras.invalidacao.trechos[]` | texto (3) | 3 | 0 | texto (3) | — | — |
| `$.fontes.*.fatos.shiaijo_lado_m` | objeto (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.shiaijo_lado_m.rotulo` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.shiaijo_lado_m.valor` | objeto (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.shiaijo_lado_m.valor.min` | decimal (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.shiaijo_lado_m.valor.max` | decimal (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.shiaijo_lado_m.unidade` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.shiaijo_lado_m.evidencia` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.tempo_luta_min` | objeto (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.tempo_luta_min.rotulo` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.tempo_luta_min.valor` | decimal (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.tempo_luta_min.unidade` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.tempo_luta_min.evidencia` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.encho_min` | objeto (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.encho_min.rotulo` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.encho_min.valor` | decimal (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.encho_min.unidade` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.encho_min.evidencia` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.pontos_para_vencer` | objeto (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.pontos_para_vencer.rotulo` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.pontos_para_vencer.valor` | decimal (1) | 1 | 0 | — | — | — |
| `$.fontes.*.fatos.pontos_para_vencer.unidade` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.fontes.*.fatos.pontos_para_vencer.evidencia` | texto (1) | 1 | 0 | texto (1) | — | — |

## `data/internet/sessao.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.ativa` | booleano (1) | 1 | 0 | — | — | — |
| `$.inicio` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.fim_previsto` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.horas_planejadas` | decimal (1) | 1 | 0 | — | — | — |
| `$.baixar` | booleano (1) | 1 | 0 | — | — | — |
| `$.etapa` | nulo (1) | 1 | 1 | — | — | — |
| `$.encerrada_por` | texto (1) | 1 | 0 | texto (1) | — | — |
| `$.erro` | nulo (1) | 1 | 1 | — | — | — |
| `$.rodadas` | inteiro (1) | 1 | 0 | — | — | — |
| `$.novos` | inteiro (1) | 1 | 0 | — | — | — |
| `$.baixados` | lista (1) | 1 | 0 | — | — | — |
| `$.baixados[]` | texto (21) | 21 | 0 | texto (21) | — | — |
| `$.rotulos` | inteiro (1) | 1 | 0 | — | — | — |
| `$.duvidas` | inteiro (1) | 1 | 0 | — | — | — |
| `$.textos_lidos` | inteiro (1) | 1 | 0 | — | — | — |
| `$.textos_carregados` | inteiro (1) | 1 | 0 | — | — | — |
| `$.encerrada_em` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |

## `data/kenshi_baselines.json`

**Mapas** (chaves não listadas):

- `$.profiles`: 2 chaves; formas: identificador em maiúsculas (2)
- `$.profiles.*.strike_extensions`: 8 chaves; formas: identificador em maiúsculas (8)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.schema_version` | texto (1) | 1 | 0 | número em texto (1) | — | — |
| `$.updated_at` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.profiles` | objeto (1) | 1 | 0 | — | — | — |
| `$.profiles.*` | objeto (2) | 2 | 0 | — | — | — |
| `$.profiles.*.kenshi_id` | texto (2) | 2 | 0 | texto (2) | — | **referência a praticante**; identificador: 2 distintos em 2 |
| `$.profiles.*.display_name` | texto (2) | 2 | 0 | texto (2) | — | **pessoal: nome** |
| `$.profiles.*.created_at` | texto (2) | 2 | 0 | data e hora ISO (2) | — | — |
| `$.profiles.*.last_updated_at` | texto (2) | 2 | 0 | data e hora ISO (2) | — | — |
| `$.profiles.*.sessions_count` | inteiro (2) | 2 | 0 | — | — | — |
| `$.profiles.*.strikes_count` | inteiro (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics` | objeto (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.posture_resting_angle_deg` | objeto (2) | 2 | 0 | — | graus | — |
| `$.profiles.*.metrics.posture_resting_angle_deg.count` | inteiro (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.posture_resting_angle_deg.mean` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.posture_resting_angle_deg.std_dev` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.posture_resting_angle_deg.m2` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.fumikomi_window_ms` | objeto (2) | 2 | 0 | — | ms | — |
| `$.profiles.*.metrics.fumikomi_window_ms.count` | inteiro (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.fumikomi_window_ms.mean` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.fumikomi_window_ms.std_dev` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.fumikomi_window_ms.m2` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.cadence_cpm` | objeto (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.cadence_cpm.count` | inteiro (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.cadence_cpm.mean` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.cadence_cpm.std_dev` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.cadence_cpm.m2` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.spine_tilt_strike_deg` | objeto (2) | 2 | 0 | — | graus | — |
| `$.profiles.*.metrics.spine_tilt_strike_deg.count` | inteiro (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.spine_tilt_strike_deg.mean` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.spine_tilt_strike_deg.std_dev` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.spine_tilt_strike_deg.m2` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.zanshin_duration_s` | objeto (2) | 2 | 0 | — | s | — |
| `$.profiles.*.metrics.zanshin_duration_s.count` | inteiro (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.zanshin_duration_s.mean` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.zanshin_duration_s.std_dev` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.metrics.zanshin_duration_s.m2` | decimal (2) | 2 | 0 | — | — | — |
| `$.profiles.*.strike_extensions` | objeto (2) | 2 | 0 | — | — | — |
| `$.profiles.*.strike_extensions.*` | objeto (8) | 8 | 0 | — | — | — |
| `$.profiles.*.strike_extensions.*.count` | inteiro (8) | 8 | 0 | — | — | — |
| `$.profiles.*.strike_extensions.*.mean` | decimal (8) | 8 | 0 | — | — | — |
| `$.profiles.*.strike_extensions.*.std_dev` | decimal (8) | 8 | 0 | — | — | — |
| `$.profiles.*.strike_extensions.*.m2` | decimal (8) | 8 | 0 | — | — | — |

## `data/label_bank.json`

**Mapas** (chaves não listadas):

- `$.rotulos`: 1517 chaves; formas: outro identificador (1382), texto com espaço ou acento (135)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.versao` | inteiro (1) | 1 | 0 | — | — | — |
| `$.rotulos` | objeto (1) | 1 | 0 | — | — | — |
| `$.rotulos.*` | objeto (1517) | 1517 | 0 | — | — | — |
| `$.rotulos.*.origin` | texto (1517) | 1517 | 0 | texto (1517) | — | — |
| `$.rotulos.*.video_name` | texto (1517) | 1517 | 0 | texto (1517) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$.rotulos.*.claim` | texto (1517) | 1517 | 0 | texto (1517) | — | **texto livre: pode ter dado pessoal** |
| `$.rotulos.*.value` | booleano (1189), texto (328) | 1517 | 0 | texto (328) | — | — |
| `$.rotulos.*.time_sec` | decimal (1517) | 1517 | 0 | — | s | — |
| `$.rotulos.*.fim_s` | nulo (134) | 134 | 134 | — | s | — |
| `$.rotulos.*.kenshi` | nulo (1321), texto (196) | 1517 | 1321 | texto (196) | — | **referência a praticante** |
| `$.rotulos.*.ref` | texto (1517) | 1517 | 0 | caminho (1136), texto (381) | — | — |
| `$.rotulos.*.confidence` | decimal (1517) | 1517 | 0 | — | — | — |
| `$.rotulos.*.fonte` | texto (1274) | 1274 | 0 | texto (1187), URL (87) | — | — |
| `$.rotulos.*.titulo` | texto (87) | 87 | 0 | texto (84), caminho (3) | — | — |
| `$.rotulos.*.reviewer_weight` | decimal (1517) | 1517 | 0 | — | — | — |
| `$.rotulos.*.id` | texto (1517) | 1517 | 0 | caminho (1136), texto (381) | — | identificador: 1517 distintos em 1517 |
| `$.rotulos.*.created_at` | texto (1517) | 1517 | 0 | data e hora ISO (1517) | — | — |
| `$.rotulos.*.updated_at` | texto (1517) | 1517 | 0 | data e hora ISO (1517) | — | — |
| `$.rotulos.*.notes` | texto (192) | 192 | 0 | texto (192) | — | **texto livre: pode ter dado pessoal** |
| `$.rotulos.*.pontos_completos` | booleano (4) | 4 | 0 | — | — | — |
| `$.rotulos.*.is_shinpan` | booleano (1187) | 1187 | 0 | — | — | — |
| `$.rotulos.*.strike_type` | texto (1187) | 1187 | 0 | texto (1187) | — | — |
| `$.rotulos.*.sub_scores` | objeto (1187) | 1187 | 0 | — | — | — |
| `$.rotulos.*.total_score` | decimal (1187) | 1187 | 0 | — | — | — |
| `$.rotulos.*.sub_scores.target_impact` | decimal (1070) | 1070 | 0 | — | — | — |
| `$.rotulos.*.sub_scores.fumikomi_sync` | decimal (1070) | 1070 | 0 | — | — | — |
| `$.rotulos.*.sub_scores.posture` | decimal (1070) | 1070 | 0 | — | — | — |
| `$.rotulos.*.sub_scores.zanshin` | decimal (1070) | 1070 | 0 | — | — | — |
| `$.rotulos.*.sub_scores.hasuji` | decimal (1070) | 1070 | 0 | — | — | — |
| `$.rotulos.*.sub_scores.seme` | decimal (1070) | 1070 | 0 | — | — | — |

## `data/match_labels/gabarito_lutas.json`

**Mapas** (chaves não listadas):

- `$.videos`: 87 chaves; formas: nome de arquivo de vídeo (87)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.versao` | inteiro (1) | 1 | 0 | — | — | — |
| `$.videos` | objeto (1) | 1 | 0 | — | — | — |
| `$.videos.*` | objeto (87) | 87 | 0 | — | — | — |
| `$.videos.*.origem` | texto (87) | 87 | 0 | texto (87) | — | — |
| `$.videos.*.aka` | texto (87) | 87 | 0 | vazio (86), número em texto (1) | — | **referência a praticante** |
| `$.videos.*.shiro` | texto (87) | 87 | 0 | vazio (86), número em texto (1) | — | **referência a praticante** |
| `$.videos.*.pontos_completos` | booleano (87) | 87 | 0 | — | — | — |
| `$.videos.*.inverter_aka_shiro` | booleano (4) | 4 | 0 | — | — | — |
| `$.videos.*.tipo` | texto (87) | 87 | 0 | texto (87) | — | — |
| `$.videos.*.ignorar` | booleano (87) | 87 | 0 | — | — | — |
| `$.videos.*.pontos` | lista (87) | 87 | 0 | — | — | — |
| `$.videos.*.pontos[]` | objeto (2) | 2 | 0 | — | — | — |
| `$.videos.*.pontos[].kenshi` | texto (2) | 2 | 0 | texto (2) | — | **referência a praticante** |
| `$.videos.*.pontos[].tecnica` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.videos.*.pontos[].tempo` | texto (2) | 2 | 0 | texto (2) | — | — |
| `$.videos.*.observacoes` | texto (4) | 4 | 0 | vazio (4) | — | **texto livre: pode ter dado pessoal** |

## `data/modality_suggestions.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.versao` | inteiro (1) | 1 | 0 | — | — | — |
| `$.videos` | objeto (1) | 1 | 0 | — | — | — |

## `data/models/modality_classifier/modality_<instante>.json`

**Mapas** (chaves não listadas):

- `$.params`: 25 chaves; formas: outro identificador (20), identificador em maiúsculas (5)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (5) | 5 | 0 | — | — | — |
| `$.schema` | inteiro (5) | 5 | 0 | — | — | — |
| `$.tipo` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$.trained_at` | texto (5) | 5 | 0 | data e hora ISO (5) | — | — |
| `$.features` | lista (5) | 5 | 0 | — | — | — |
| `$.features[]` | texto (65) | 65 | 0 | texto (65) | — | — |
| `$.encoder` | texto (4), nulo (1) | 5 | 1 | caminho (4) | — | — |
| `$.params` | objeto (5) | 5 | 0 | — | — | — |
| `$.params.*` | lista (25) | 25 | 0 | — | — | — |
| `$.params.*[]` | decimal (429), lista (193), texto (43) | 665 | 0 | texto (43) | — | — |
| `$.params.*[][]` | decimal (1871) | 1871 | 0 | — | — | — |
| `$.dados` | objeto (5) | 5 | 0 | — | — | — |
| `$.dados.trechos` | inteiro (5) | 5 | 0 | — | — | — |
| `$.dados.por_classe` | objeto (5) | 5 | 0 | — | — | — |
| `$.dados.por_classe.kihon` | inteiro (5) | 5 | 0 | — | — | — |
| `$.dados.por_classe.luta` | inteiro (5) | 5 | 0 | — | — | — |
| `$.dados.videos` | lista (5) | 5 | 0 | — | — | — |
| `$.dados.videos[]` | texto (192) | 192 | 0 | texto (192) | — | — |
| `$.validacao_por_video` | objeto (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.acuracia` | decimal (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.chute_mais_comum` | decimal (5) | 5 | 0 | — | — | — |
| `$.limiar_confianca` | nulo (3), objeto (2) | 5 | 3 | — | — | — |
| `$.limiar_confianca.valor` | decimal (2) | 2 | 0 | — | — | — |
| `$.limiar_confianca.acerto` | decimal (2) | 2 | 0 | — | — | — |
| `$.limiar_confianca.trechos` | inteiro (2) | 2 | 0 | — | — | — |
| `$.limiar_confianca.cobertura` | decimal (2) | 2 | 0 | — | — | — |
| `$.limiar_confianca.alvo` | decimal (2) | 2 | 0 | — | — | — |
| `$.variantes_validadas` | objeto (5) | 5 | 0 | — | — | — |
| `$.variantes_validadas.sem_encoder` | decimal (5) | 5 | 0 | — | — | — |
| `$.variantes_validadas.com_encoder` | decimal (4) | 4 | 0 | — | — | — |
| `$.dados.por_classe.ashi_sabaki` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.bokuto_kihon_waza` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.ji_geiko` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.kakari_geiko` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.kirikaeshi` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.nihon_kendo_kata` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.oji_waza` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.shinsa` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.suburi` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.uchikomi_geiko` | inteiro (3) | 3 | 0 | — | — | — |
| `$.dados.por_classe.waza_geiko` | inteiro (3) | 3 | 0 | — | — | — |

## `data/models/pose_encoder/active.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.model_path` | texto (1) | 1 | 0 | caminho (1) | — | — |
| `$.ativado_em` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.motivo` | texto (1) | 1 | 0 | texto (1) | — | **texto livre: pode ter dado pessoal** |

## `data/models/pose_encoder/pose_encoder_<instante>.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.schema` | inteiro (1) | 1 | 0 | — | — | — |
| `$.modelo` | texto (1) | 1 | 0 | caminho (1) | — | — |
| `$.treinado_em` | texto (1) | 1 | 0 | instante compacto (AAAAMMDDTHHMMSS) (1) | — | — |
| `$.embed_dim` | inteiro (1) | 1 | 0 | — | — | — |
| `$.janela` | inteiro (1) | 1 | 0 | — | — | — |
| `$.frame_dim` | inteiro (1) | 1 | 0 | — | — | — |
| `$.epocas` | inteiro (1) | 1 | 0 | — | — | — |
| `$.perda_por_epoca` | lista (1) | 1 | 0 | — | — | — |
| `$.perda_por_epoca[]` | decimal (15) | 15 | 0 | — | — | — |
| `$.janelas` | objeto (1) | 1 | 0 | — | — | — |
| `$.janelas.treino` | inteiro (1) | 1 | 0 | — | — | — |
| `$.janelas.validacao` | inteiro (1) | 1 | 0 | — | — | — |
| `$.videos_validacao` | lista (1) | 1 | 0 | — | — | — |
| `$.videos_validacao[]` | texto (10) | 10 | 0 | texto (10) | — | — |
| `$.reconhecimento_do_par` | objeto (1) | 1 | 0 | — | — | — |
| `$.reconhecimento_do_par.antes_do_treino` | decimal (1) | 1 | 0 | — | — | — |
| `$.reconhecimento_do_par.depois_do_treino` | decimal (1) | 1 | 0 | — | — | — |

## `data/models/strike_filter/strike_filter_<instante>.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (5) | 5 | 0 | — | — | — |
| `$.schema` | inteiro (5) | 5 | 0 | — | — | — |
| `$.tipo` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$.trained_at` | texto (5) | 5 | 0 | data e hora ISO (5) | — | — |
| `$.features` | lista (5) | 5 | 0 | — | — | — |
| `$.features[]` | texto (80) | 80 | 0 | texto (80) | — | — |
| `$.encoder` | nulo (5) | 5 | 5 | — | — | — |
| `$.variantes_validadas` | objeto (5) | 5 | 0 | — | — | — |
| `$.variantes_validadas.sem_encoder` | decimal (5) | 5 | 0 | — | — | — |
| `$.params` | objeto (5) | 5 | 0 | — | — | — |
| `$.params.mean` | lista (5) | 5 | 0 | — | — | — |
| `$.params.mean[]` | decimal (80) | 80 | 0 | — | — | — |
| `$.params.std` | lista (5) | 5 | 0 | — | — | — |
| `$.params.std[]` | decimal (80) | 80 | 0 | — | — | — |
| `$.params.weights` | lista (5) | 5 | 0 | — | — | — |
| `$.params.weights[]` | decimal (80) | 80 | 0 | — | — | — |
| `$.params.bias` | decimal (5) | 5 | 0 | — | — | — |
| `$.threshold` | decimal (5) | 5 | 0 | — | — | — |
| `$.l2` | decimal (5) | 5 | 0 | — | — | — |
| `$.dados` | objeto (5) | 5 | 0 | — | — | — |
| `$.dados.candidatos` | inteiro (5) | 5 | 0 | — | — | — |
| `$.dados.positivos` | inteiro (5) | 5 | 0 | — | — | — |
| `$.dados.negativos` | inteiro (5) | 5 | 0 | — | — | — |
| `$.dados.videos` | lista (5) | 5 | 0 | — | — | — |
| `$.dados.videos[]` | texto (93) | 93 | 0 | texto (93) | — | — |
| `$.validacao_por_video` | objeto (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.sem_filtro` | objeto (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.sem_filtro.precisao` | decimal (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.sem_filtro.recall` | decimal (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.sem_filtro.f1` | decimal (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.com_filtro` | objeto (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.com_filtro.precisao` | decimal (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.com_filtro.recall` | decimal (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.com_filtro.f1` | decimal (5) | 5 | 0 | — | — | — |
| `$.variantes_validadas.com_encoder` | decimal (4) | 4 | 0 | — | — | — |

## `data/models/technique_classifier/technique_<instante>.json`

**Mapas** (chaves não listadas):

- `$.params`: 25 chaves; formas: outro identificador (20), identificador em maiúsculas (5)
- `$.dados.por_tecnica`: 20 chaves; formas: identificador em maiúsculas (20)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (5) | 5 | 0 | — | — | — |
| `$.schema` | inteiro (5) | 5 | 0 | — | — | — |
| `$.tipo` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$.trained_at` | texto (5) | 5 | 0 | data e hora ISO (5) | — | — |
| `$.features` | lista (5) | 5 | 0 | — | — | — |
| `$.features[]` | texto (85) | 85 | 0 | texto (85) | — | — |
| `$.encoder` | nulo (5) | 5 | 5 | — | — | — |
| `$.variantes_validadas` | objeto (5) | 5 | 0 | — | — | — |
| `$.variantes_validadas.sem_encoder` | decimal (5) | 5 | 0 | — | — | — |
| `$.params` | objeto (5) | 5 | 0 | — | — | — |
| `$.params.*` | lista (25) | 25 | 0 | — | — | — |
| `$.params.*[]` | decimal (190), lista (85), texto (20) | 295 | 0 | texto (20) | — | — |
| `$.params.*[][]` | decimal (340) | 340 | 0 | — | — | — |
| `$.dados` | objeto (5) | 5 | 0 | — | — | — |
| `$.dados.golpes` | inteiro (5) | 5 | 0 | — | — | — |
| `$.dados.por_tecnica` | objeto (5) | 5 | 0 | — | — | — |
| `$.dados.por_tecnica.*` | inteiro (20) | 20 | 0 | — | — | — |
| `$.dados.videos` | lista (5) | 5 | 0 | — | — | — |
| `$.dados.videos[]` | texto (86) | 86 | 0 | texto (86) | — | — |
| `$.validacao_por_video` | objeto (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.acuracia` | decimal (5) | 5 | 0 | — | — | — |
| `$.validacao_por_video.chute_mais_comum` | decimal (5) | 5 | 0 | — | — | — |
| `$.variantes_validadas.com_encoder` | decimal (4) | 4 | 0 | — | — | — |

## `data/reviewer_trust_registry.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |

## `data/shinpan_reviewed_videos.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | lista (1) | 1 | 0 | — | — | — |

## `data/strike_reference.json`

**Mapas** (chaves não listadas):

- `$.tecnicas`: 4 chaves; formas: identificador em maiúsculas (4)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | objeto (1) | 1 | 0 | — | — | — |
| `$.gerado_em` | texto (1) | 1 | 0 | data e hora ISO (1) | — | — |
| `$.minimo` | objeto (1) | 1 | 0 | — | — | — |
| `$.minimo.golpes` | inteiro (1) | 1 | 0 | — | — | — |
| `$.minimo.videos` | inteiro (1) | 1 | 0 | — | — | — |
| `$.tecnicas` | objeto (1) | 1 | 0 | — | — | — |
| `$.tecnicas.*` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.golpes` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.videos` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.por_origem` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.por_origem.curadoria` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.medido` | booleano (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.n` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.valores` | lista (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.valores[]` | lista (30) | 30 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.valores[][]` | decimal (60) | 60 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.p5` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.p25` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.p50` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.p75` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.target_impact.p95` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.n` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.valores` | lista (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.valores[]` | lista (30) | 30 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.valores[][]` | decimal (60) | 60 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.p5` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.p25` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.p50` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.p75` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.fumikomi_sync.p95` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.n` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.valores` | lista (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.valores[]` | lista (30) | 30 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.valores[][]` | decimal (60) | 60 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.p5` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.p25` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.p50` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.p75` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.posture.p95` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.n` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.valores` | lista (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.valores[]` | lista (30) | 30 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.valores[][]` | decimal (60) | 60 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.p5` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.p25` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.p50` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.p75` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.zanshin.p95` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji` | objeto (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.n` | inteiro (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.valores` | lista (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.valores[]` | lista (30) | 30 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.valores[][]` | decimal (60) | 60 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.p5` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.p25` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.p50` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.p75` | decimal (4) | 4 | 0 | — | — | — |
| `$.tecnicas.*.pilares.hasuji.p95` | decimal (4) | 4 | 0 | — | — | — |

## `data/training_cycles.jsonl`

**Mapas** (chaves não listadas):

- `$[].etapas.referencia.golpes`: 20 chaves; formas: identificador em maiúsculas (20)

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$[]` | objeto (5) | 5 | 0 | — | — | — |
| `$[].id` | texto (5) | 5 | 0 | texto (5) | — | identificador: 5 distintos em 5 |
| `$[].iniciado_em` | texto (5) | 5 | 0 | data e hora ISO (5) | — | — |
| `$[].pasta` | texto (5) | 5 | 0 | caminho (5) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].etapas` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.cache` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.cache.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.cache.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.cache.novos` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.cache.ignorados` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.cache.falhas` | lista (5) | 5 | 0 | — | — | — |
| `$[].etapas.preprocessamento` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.preprocessamento.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.preprocessamento.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.preprocessamento.restantes` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.rotulos.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.rotulos.sincronizados` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.sincronizados.gabarito` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.sincronizados.revisao` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.sincronizados.excel` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.sincronizados.curadoria` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.sincronizados.ignorados_derivados` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.sincronizados.ignorados_sem_tempo` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.total` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_origem` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_origem.internet` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_origem.curadoria` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_origem.gabarito` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_afirmacao` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_afirmacao.modalidade` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_afirmacao.tecnica` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_afirmacao.ponto` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.por_afirmacao.golpe` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.rotulos.banco.videos` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.pretreino` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.pretreino.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.pretreino.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.filtro` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.filtro.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.filtro.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.filtro.modelo` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.filtro.promovido` | booleano (5) | 5 | 0 | — | — | — |
| `$[].etapas.filtro.validacao_por_video` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.filtro.validacao_por_video.precisao` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.filtro.validacao_por_video.recall` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.filtro.validacao_por_video.f1` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.tecnica` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.tecnica.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.tecnica.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.tecnica.modelo` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.tecnica.promovido` | booleano (5) | 5 | 0 | — | — | — |
| `$[].etapas.tecnica.validacao_por_video` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.tecnica.validacao_por_video.acuracia` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.tecnica.validacao_por_video.chute_mais_comum` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.modalidade` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.modalidade.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.modalidade.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.modalidade.modelo` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.modalidade.promovido` | booleano (5) | 5 | 0 | — | — | — |
| `$[].etapas.modalidade.validacao_por_video` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.modalidade.validacao_por_video.acuracia` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.modalidade.validacao_por_video.chute_mais_comum` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.sugestao` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.sugestao.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.sugestao.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.calibracao` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.calibracao.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.calibracao.perfis` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.normal` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.normal.gravado` | booleano (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.normal.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.calibracao.perfis.normal.f1` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.normal.mudancas` | lista (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.normal.mudancas[]` | texto (10) | 10 | 0 | texto (10) | — | — |
| `$[].etapas.calibracao.perfis.rigido` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.rigido.gravado` | booleano (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.rigido.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.calibracao.perfis.rigido.f1` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.rigido.mudancas` | lista (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.rigido.mudancas[]` | texto (11) | 11 | 0 | texto (11) | — | — |
| `$[].etapas.calibracao.perfis.permissivo` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.permissivo.gravado` | booleano (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.permissivo.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.calibracao.perfis.permissivo.f1` | decimal (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.permissivo.mudancas` | lista (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.perfis.permissivo.mudancas[]` | texto (11) | 11 | 0 | texto (11) | — | — |
| `$[].etapas.calibracao.conflitos_na_fila` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.calibracao.revisoes_na_fila` | inteiro (5) | 5 | 0 | — | — | — |
| `$[].etapas.referencia` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.referencia.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.referencia.detalhe` | texto (5) | 5 | 0 | caminho (5) | — | — |
| `$[].etapas.referencia.medidas` | lista (5) | 5 | 0 | — | — | — |
| `$[].etapas.referencia.golpes` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.referencia.golpes.*` | inteiro (20) | 20 | 0 | — | — | — |
| `$[].etapas.medicao` | objeto (5) | 5 | 0 | — | — | — |
| `$[].etapas.medicao.status` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].etapas.medicao.detalhe` | texto (5) | 5 | 0 | texto (5) | — | — |
| `$[].terminado_em` | texto (5) | 5 | 0 | data e hora ISO (5) | — | — |
| `$[].promoveu_modelo` | booleano (5) | 5 | 0 | — | — | — |
| `$[].etapas.pretreino.ativado` | booleano (1) | 1 | 0 | — | — | — |
| `$[].etapas.pretreino.qualidade` | decimal (1) | 1 | 0 | — | — | — |

## `data/training_history.json`

| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |
| --- | --- | --- | --- | --- | --- | --- |
| `$` | lista (1) | 1 | 0 | — | — | — |
| `$[]` | objeto (1214) | 1214 | 0 | — | — | — |
| `$[].id` | texto (1214) | 1214 | 0 | texto (1214) | — | identificador: 1214 distintos em 1214 |
| `$[].timestamp` | texto (1214) | 1214 | 0 | data e hora ISO (1214) | — | — |
| `$[].reviewer_dan` | inteiro (1214) | 1214 | 0 | — | — | — |
| `$[].reviewer_dan_name` | texto (1214) | 1214 | 0 | texto (1214) | — | **pessoal: nome** |
| `$[].is_shinpan_decision` | booleano (1214) | 1214 | 0 | — | — | — |
| `$[].video_name` | texto (1214) | 1214 | 0 | caminho (1163), texto (51) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].video_url` | texto (1214) | 1214 | 0 | vazio (1214) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].video_identifier` | texto (1214) | 1214 | 0 | texto (1214) | — | referência a arquivo ou vídeo: pode identificar pessoas |
| `$[].profile_key` | texto (1214) | 1214 | 0 | texto (1214) | — | — |
| `$[].items_count` | inteiro (1214) | 1214 | 0 | — | — | — |
| `$[].curation_decision` | texto (1214) | 1214 | 0 | texto (1214) | — | — |
| `$[].optimization_summary` | objeto (1214) | 1214 | 0 | — | — | — |
| `$[].optimization_summary.status` | texto (1214) | 1214 | 0 | texto (1214) | — | — |
| `$[].optimization_summary.profile_key` | texto (1214) | 1214 | 0 | texto (1214) | — | — |
| `$[].optimization_summary.fps_analyzed` | inteiro (1214) | 1214 | 0 | — | — | — |
| `$[].optimization_summary.tps_analyzed` | inteiro (1214) | 1214 | 0 | — | — | — |
| `$[].optimization_summary.fns_analyzed` | inteiro (1214) | 1214 | 0 | — | — | — |
| `$[].optimization_summary.optimization_method` | texto (1204), nulo (10) | 1214 | 10 | texto (1204) | — | — |
| `$[].optimization_summary.f1_score` | decimal (1204), nulo (10) | 1214 | 10 | — | — | — |
| `$[].optimization_summary.accuracy` | decimal (1204), nulo (10) | 1214 | 10 | — | — | — |
| `$[].optimization_summary.loss_reduction_pct` | decimal (1204), nulo (10) | 1214 | 10 | — | — | — |
| `$[].optimization_summary.validacao_por_video` | objeto (1163), nulo (51) | 1214 | 51 | — | — | — |
| `$[].optimization_summary.descartados_sem_notas` | inteiro (1214) | 1214 | 0 | — | — | — |
| `$[].optimization_summary.changes` | lista (1214) | 1214 | 0 | — | — | — |
| `$[].optimization_summary.changes[]` | texto (3653) | 3653 | 0 | texto (3653) | — | — |
| `$[].optimization_summary.validacao_por_video.videos` | lista (1163) | 1163 | 0 | — | — | — |
| `$[].optimization_summary.validacao_por_video.videos[]` | texto (2878) | 2878 | 0 | caminho (2877), texto (1) | — | — |
| `$[].optimization_summary.validacao_por_video.amostras` | inteiro (1163) | 1163 | 0 | — | — | — |
| `$[].optimization_summary.validacao_por_video.perda_atual` | decimal (1163) | 1163 | 0 | — | — | — |
| `$[].optimization_summary.validacao_por_video.perda_nova` | decimal (1163) | 1163 | 0 | — | — | — |
| `$[].optimization_summary.validacao_por_video.f1_atual` | decimal (1163) | 1163 | 0 | — | — | — |
| `$[].optimization_summary.validacao_por_video.f1_novo` | decimal (1163) | 1163 | 0 | — | — | — |
| `$[].optimization_summary.validacao_por_video.aceito` | booleano (1163) | 1163 | 0 | — | — | — |
