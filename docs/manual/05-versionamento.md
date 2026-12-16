# 5. Versionamento e controle de mudanças

## 5.1 O que tem versão

O SenpAI tem **uma versão de sistema** e várias **versões de componentes**. Elas são independentes de propósito: mudar a regra de Kendo não é o mesmo que publicar uma versão do sistema, e um resultado antigo precisa dizer exatamente com qual regra e qual modelo foi calculado.

| O quê | Onde fica | Formato | Exemplo atual |
| --- | --- | --- | --- |
| **Sistema** | `VERSION` (raiz) + tag Git | SemVer 2.0 | `1.0.0-alpha.1` |
| Pacote de regras | `packages/kendo-rules/pyproject.toml` e `__version__` | SemVer | `0.3.0` |
| Pacote de contratos | `packages/schemas/pyproject.toml` | SemVer | `0.5.0` |
| Motor de IA | `services/ai-engine/pyproject.toml` e `__version__` | SemVer | `0.1.0` |
| Contrato de dados | nome do schema | `nome.vN` | `pose.v1`, `strike-evaluation.v2`, `training-analysis.v1` |
| Perfil de calibração | `governance.ProfileVersion.version` | inteiro crescente | `profile_version` no resultado |
| Modelo de pose | `models/.../manifest.json` | nome + SHA-256 | `yolo26n-pose` / `eb3bb826…` |
| Ambiente Python | `requirements/*.txt` | lockfile com hashes | `baseline-py311-win-cu126` |
| Legado | tag `v0.4.2.0-legacy` | esquema próprio do legado | congelado |

Cada versão do sistema registra no [CHANGELOG.md](../../CHANGELOG.md) a **matriz de componentes** que a compõe.

## 5.2 Versão do sistema (SemVer)

Formato: `MAIOR.MENOR.CORREÇÃO[-pré-release]`.

| Muda | Quando |
| --- | --- |
| **MAIOR** (2.0.0) | Quebra de compatibilidade para quem usa o sistema: API pública, contrato removido, migração de dados obrigatória |
| **MENOR** (1.1.0) | Funcionalidade nova compatível |
| **CORREÇÃO** (1.0.1) | Correção compatível, sem funcionalidade nova |
| **pré-release** (`-alpha.N`, `-beta.N`, `-rc.N`) | Versões de desenvolvimento antes da versão final |

### Caminho até a 1.0.0

O "Senpai AI 1.0" do kit é o produto homologado (Fase 11). Até lá:

| Pré-release | Quando é publicada | Significado |
| --- | --- | --- |
| `1.0.0-alpha.N` | Ao fim de um conjunto aprovado de entregas das fases F00–F08 | Funcionalidades incompletas; não usar em produção |
| `1.0.0-beta.N` | Quando todos os fluxos do PR-01 ao PR-08 existirem (proposta: depois da F10) | Funcionalidades completas, em estabilização |
| `1.0.0-rc.N` | Durante a homologação (F11) | Candidata; só correções |
| `1.0.0` | Aceite da F11 pelo responsável | Primeira versão de produção |

A cada publicação, o `N` sobe (`alpha.1`, `alpha.2`…). Os marcos de `beta` e `rc` são proposta e podem ser ajustados por decisão do responsável.

### Versões de componentes

- **Pacotes** (`kendo-rules`, `schemas`, `ai-engine`) seguem SemVer próprio. Enquanto estiverem em `0.x`, a API pode mudar em versão MENOR.
- **Mudança de regra de Kendo** sempre muda a versão do `kendo-rules`, porque ela vai para `provenance.rules_version` de cada resultado. Isso inclui peso, limiar, eliminatório e fórmula. Exige issue com o rótulo `regra-kendo` e ADR aprovado.
- **Contrato** só ganha versão nova (`vN+1`) em mudança incompatível. Campo opcional novo entra na versão atual e muda a versão MENOR do pacote `schemas`.
- **Troca de modelo** exige manifesto novo (hash) e aprovação. Os resultados registram o hash do modelo usado.

## 5.3 Branches

| Branch | Papel | Regras |
| --- | --- | --- |
| `main` | Linha principal; cada versão do sistema é uma tag nela | Recebe mudanças **somente por PR** revisado. Sem push direto, sem force-push. Hoje é regra de processo; a proteção técnica da branch no GitHub ainda não está configurada. |
| `legacy/streamlit-v0.4.2.0` | Legado preservado | Nunca alterada |
| `feat/<assunto>` | Funcionalidade nova | Criada a partir da `main` |
| `fix/<assunto>` | Correção | idem |
| `chore/<assunto>` | Manutenção, ambiente, ferramentas | idem |
| `docs/<assunto>` | Só documentação | idem |
| `release/<versão>` | Opcional, para estabilizar uma versão (a partir da beta) | Só correções |

Diretrizes:
- **Uma branch por assunto.** Ao terminar, abre-se um PR para a `main`. Depois do merge, a branch pode ser apagada no GitHub.
- **Merge só com autorização** do responsável. O agente abre o PR, mas não faz o merge.
- **Um agente por árvore de trabalho.** Antes de trocar de ferramenta (Claude Code ↔ Antigravity), registre branch, commit, issue e aprovações.

## 5.4 Commits

O padrão é **Conventional Commits**, com a descrição em português:

```
<tipo>(<escopo opcional>): <resumo no imperativo>

<corpo: o que mudou e por quê>

Fixes #N            ← fecha a issue quando o PR entra na main
Co-Authored-By: ... ← quando houver coautoria (por exemplo, agente de IA)
```

| Tipo | Uso | Efeito na versão |
| --- | --- | --- |
| `feat` | Funcionalidade nova | MENOR |
| `fix` | Correção | CORREÇÃO |
| `docs` | Documentação | nenhum |
| `test` | Testes | nenhum |
| `refactor` | Reestruturação sem mudar comportamento | nenhum |
| `chore` | Ambiente, ferramentas, dependências | nenhum ou CORREÇÃO |
| `feat!` / `BREAKING CHANGE:` | Quebra de compatibilidade | MAIOR |

Escopos usados: `kendo-rules`, `schemas`, `ai-engine`, `legado`, `dados`, `backlog`, `infra`.

## 5.5 Tags e publicação de versão

Uma versão do sistema só é publicada **com autorização do responsável**. O processo é este:

1. Confirmar que a `main` contém tudo o que entra na versão e que as suítes passam: os três pacotes com 100% de cobertura e o legado pelo executor seguro.
2. Atualizar, num PR para a `main`:
   - o `VERSION`, com o novo número;
   - o `CHANGELOG.md`: mover "Não publicado" para a nova versão, com data e matriz de componentes;
   - o cabeçalho de `docs/manual/README.md`.
3. Depois do merge, criar a tag **anotada** no commit de merge e enviá-la:
   ```
   git tag -a v1.0.0-alpha.2 -m "SenpAI 1.0.0-alpha.2"
   git push origin v1.0.0-alpha.2
   ```
4. Opcionalmente, criar a *GitHub Release* a partir da tag, com o trecho do CHANGELOG.

Uma tag publicada **nunca é movida nem apagada**. Para corrigir uma versão, publica-se outra.

## 5.6 Fluxo de uma mudança

```
issue (requisito, objetivo, risco, rollback)
   → proposta (arquivos, diff, testes)          ← aprovação explícita do responsável
   → branch + commits (Fixes #N)
   → testes executados e evidências
   → push + PR para a main                      ← autorização de push
   → revisão e merge                            ← autorização de merge
   → issue fechada; BACKLOG.md atualizado
   → (quando autorizado) nova versão + tag
```

- **Cada aprovação vale só para a alteração descrita.** A aprovação de uma fase não autoriza escrita futura (AGENTS.md).
- **Rollback de uma mudança:** `git revert <commit>` num PR novo.
- **Rollback de uma versão:** publicar uma nova versão de correção. Ninguém reescreve o histórico da `main`.
