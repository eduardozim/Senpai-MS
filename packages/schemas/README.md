# packages/schemas

Contratos versionados que o backend, o frontend e o ai-engine compartilham.

Os arquivos JSON Schema (draft 2020-12) em `src/senpai_schemas/json/` são a referência oficial. O pacote Python oferece tipos e validação. O frontend, em TypeScript, poderá gerar seus tipos a partir dos mesmos arquivos.

| Contrato | Arquivo | Conteúdo |
| --- | --- | --- |
| `pose.v1` | `pose.v1.schema.json` | Saída bruta do estimador para um frame: fonte, índice, timestamp, dimensões da imagem, modelo (SHA-256, runtime, precisão, parâmetros) e pessoas, cada uma com os 17 keypoints COCO e a confiança. **Só pontos observados.** |
| `strike-evaluation.v2` | `strike-evaluation.v2.schema.json` | Substitui a v1 nas regras aprovadas: `status` (VALIDO, INVALIDO ou INCONCLUSIVO), pilares que podem ser `null`, `unmeasured` com o motivo, `approximated`, `fps` e `profile_version`. Não tem campo de áudio (#4, #15, #16, #17). |
| `match-analysis.v1` | `match-analysis.v1.schema.json` | Análise de uma luta (#25): SHA-256 do vídeo (sem nome de arquivo), relatório da leitura, fps usado, modelo, perfil aprovado e versão, ressalvas (`flags`), frames por origem da pose, limites da luta, cada golpe como documento `strike-evaluation.v2` mais um bloco `context`, golpes de tipo indeterminado com o motivo e a contagem por veredito. **Não tem placar** (V10, F07). A ressalva `sem_imagem` (0.6.0, F06-06) marca a análise feita no servidor só sobre os pontos da pose. O campo opcional `interruptions` (0.7.0, #252) traz os trechos sem imagem no meio da luta e só existe quando houve algum; no `fused-match-analysis.v1`, fica em cada câmera. |
| `training-analysis.v1` | `training-analysis.v1.schema.json` | Análise de um treino (#25): reaproveita os blocos `video`, `read` e `pose_model` do `match-analysis.v1`; modalidade e sua origem; sugestão da regra fixa do legado marcada como não calibrada; trechos e blocos; por praticante, presença, repetições, cadência e os pilares Movimentação, Precisão e Constância, com `null` e motivo quando não medidos; diagnóstico pedagógico opcional (0.5.0), só com o que foi medido, com exercícios referidos ao catálogo identificado em `diagnosis_rules` (versão, SHA-256, revisão). **Não tem veredito** (G1). Também aceita a ressalva `sem_imagem` (0.6.0) e o campo opcional `interruptions` (0.8.0, #272), como o da luta. |
| `strike-evaluation.v1` | `strike-evaluation.v1.schema.json` | Avaliação de um golpe: identificadores, frames e timestamps de início, impacto e fim, notas dos pilares, a lista `defaulted` (pilares que não foram medidos), a decisão e a proveniência (versão das regras, perfil e SHA-256 do modelo de pose). |

## Regras de versionamento

- Mudança incompatível gera um arquivo novo (`*.v2`). O `v1` continua sendo aceito até ser descontinuado.
- `additionalProperties: false` em todos os objetos: campo novo só entra com nova versão.
- Um contrato pode conter outro pelo `$id`: `match-analysis.v1` referencia `strike-evaluation.v2`, e `training-analysis.v1` referencia blocos do `match-analysis.v1`. O `validate()` resolve essas referências sem acesso à rede.

## Testes

```
cd packages/schemas && ../../.venv-baseline/Scripts/python.exe -m pytest --cov
```

São 93 testes, com 100% de cobertura. Eles verificam três coisas:
- o documento sobrevive à ida e volta entre Python e JSON;
- o schema rejeita documentos inválidos;
- os códigos de falha do schema são os mesmos do `kendo-rules`.
