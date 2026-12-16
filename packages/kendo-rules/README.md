# packages/kendo-rules

Este pacote contém as regras de decisão de Kendo (Yūko-datotsu) do SenpAI.

- É Python puro (3.11+): sem dependências, sem leitura ou gravação de arquivos e sem visão computacional.
- As regras vieram do legado Streamlit (`legacy/streamlit`, tag `v0.4.2.0-legacy`) **sem nenhuma alteração**.
- Os testes diferenciais garantem que o resultado é idêntico ao do legado.

## Uso

```python
import senpai_kendo_rules as kr

perfil = {...}  # um perfil de calibration_profiles.json
resultado = kr.evaluate_strike(perfil, target, fumikomi, posture, zanshin,
                               strike_type="MEN", hasuji_score=0.8, seme_score=0.7)
```

## Mapeamento legado → novo

| Regra | Legado | Novo |
| --- | --- | --- |
| Pesos globais e por tipo de golpe; ordem de resolução: perfil por golpe → padrão por golpe → global | `src/engine/calibrator.py:21,32-43`, `mathematical_calibrator.py:36-62` | `decision.resolve_weights` |
| Nota total: soma ponderada de 4 pilares; Hasuji entra com 15% | `calibrator.py:22,66-72` | `decision.decide_strike` |
| Validade: nota ≥ mínimo; Ku-totsu invalida; sub-limiares com códigos de falha; eliminatórios FIK estritos por padrão | `calibrator.py:23-29,74-92` | `decision.decide_strike` |
| Avaliação completa (probabilidade, relatório, notas 0–100) | `calibrator.py:207-267` | `evaluation.evaluate_strike` |
| Platt: sigmoide com corte em ±35; parâmetros vindos do perfil ou a=12, b=−12·mínimo | `mathematical_calibrator.py:65-150`, `calibrator.py:143-149` | `platt.*` |
| Perfil de reserva e seleção de perfil | `calibrator.py:102-141` | `profiles.FALLBACK_PROFILES`, `profiles.select_profile` |
| Ajuste pelos controles da interface: normalização de pesos e recentragem do Platt | `calibrator.py:158-192` | `profiles.normalize_custom_weights` |
| Valores padrão dos pilares (colisão 0,60; hasuji 0,75; seme 0,70) | `src/pipeline.py:611-614` | `post_rules.resolve_pillar_inputs` |
| Maai 3D > 0,55 força Ku-totsu | `pipeline.py:618-619` | `post_rules.resolve_pillar_inputs` |
| Supressão por Action Spotting; golpe sem contato é invalidado | `pipeline.py:637-649` | `post_rules.apply_post_rules` |

## Diferenças em relação ao legado

Nenhuma muda o resultado.

1. **Funções puras.** No legado, `CalibrationEngine` lê arquivo e guarda estado. Aqui o perfil e os parâmetros de Platt entram como argumentos, e a gravação de perfis fica a cargo do backend.
2. **Entradas não são alteradas.** `apply_post_rules` e `normalize_custom_weights` devolvem objetos novos, enquanto o legado altera os dicionários originais. O valor final é o mesmo.
3. **Valores padrão ficam sinalizados.** `PillarInputs.defaulted` lista os pilares que receberam valor padrão porque a medida estava ausente. O legado não sinaliza isso; o sinal atende o PR-07. A regra em si não mudou.
4. **Divergência dentro do próprio legado.** Um comentário no legado diz "> 0.52", mas o código usa `0.55`. O pacote segue o código.

## Fora deste pacote

Estes itens têm destino proposto, ainda pendente.

- **Ajuste de Platt** (`fit`), otimizador bayesiano e detecção de drift (KS): usam scipy e pertencem a treinamento e monitoramento. Vão para `services/training-engine`.
- **Cálculo dos pilares a partir da pose** (biomecânica, colisão, Hasuji, Maai): é interpretação de pose e vai para `services/ai-engine`, numa próxima etapa da Fase 03.

## Testes

```
cd packages/kendo-rules
../../.venv-baseline/Scripts/python.exe -m pytest --cov            # tudo (inclui diferencial com o legado)
../../.venv-baseline/Scripts/python.exe -m pytest -m "not legacy"  # só o pacote
```

- **Diferenciais (`-m legacy`):** comparam com tolerância zero em mais de 100 mil combinações em grade, 50 mil amostras aleatórias concentradas nos limiares e os perfis reais de `calibration_profiles.json`.
- **Cobertura:** 100% em linhas e ramos, também sem os testes do legado.
- **Mutação (verificação manual em 2026-12-08):** três alterações foram introduzidas de propósito e todas foram detectadas:
  - sub-limiar de 0,30 para 0,31;
  - `HASUJI_BLEND` de 0,15 para 0,16;
  - Ku-totsu deixando de invalidar o golpe.

## Regras aprovadas em 2026-12-08 (v0.2.0)

As funções acima continuam reproduzindo o legado. As regras novas ficam ao lado delas, em módulos próprios. A decisão completa está em `docs/adr/0001-regras-kendo-medicao-explicita.md`.

| Módulo | Regra | Issue |
| --- | --- | --- |
| `verdict.evaluate_measured_strike` | Veredito VALIDO, INVALIDO ou INCONCLUSIVO; pilar não medido nunca recebe nota padrão. O Hasuji é opcional (`OPTIONAL_PILLARS`): sem medida, aparece em `unmeasured` mas não torna o golpe inconclusivo (adendo de 2026-12-09, M1) | #15, #16, #25 |
| `post_rules.resolve_measured_inputs` | Entradas multimodais ausentes ficam `None` (antes eram 0,60, 0,75 e 0,70) | #15 |
| `governance.propose` / `governance.approve` | Perfil só muda com aprovação humana e ganha nova versão | #17 |

São 138 testes, com 100% de cobertura. Com todos os pilares medidos, `evaluate_measured_strike` dá a mesma decisão do legado; um teste compara 5 mil casos.
