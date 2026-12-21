# ADR 0012: dados pessoais fora do dojo (preparação física do SenpAI Mobile)

- **Situação:** aceita (aprovada pelo responsável em 2026-12-21, com as recomendações D1 a D4)
- **Data:** 2026-12-21
- **Decisão de:** responsável pelo produto.
- **Issue:** [Senpai_Mobile_Android#2](https://github.com/eduardozim/Senpai_Mobile_Android/issues/2) (trilha "SenpAI Mobile", item A2). Depende da [ADR 0011](0011-autenticacao-cliente-movel.md) (Senpai_Mobile_Android#1).
- **Proposta de origem:** `docs/preparacao-fisica/propostas/A2-preparacao-consentimento-backup.md`, no repositório do app SenpAI Mobile.

## Contexto

A preparação física do kendoca, no app SenpAI Mobile, é da própria pessoa e não de um dojo. O app precisa de duas coisas no servidor:

1. registrar a autorização para mandar o perfil de treino (com restrições, que podem ser dados de saúde) e a foto de uma ficha para a IA;
2. guardar uma cópia do documento `senpai.treino` do app, para trocar de aparelho ou recuperar os dados.

Até aqui, todo conteúdo do Senpai-MS era de um dojo: `consentimento.dojo_id` era obrigatório e o RLS de conteúdo usa `dojo_id = app.dojo_atual()` ([ADR 0010](0010-backend-e-apis.md), Q4).

## Decisões

1. **Consentimento pessoal na mesma tabela (D1).**
   - `consentimento.dojo_id` passa a aceitar nulo, só para as finalidades pessoais (hoje `preparacao-ia`). A regra `ck_consentimento_dojo` impede o nulo em `servico` e `treino`, e o dojo nas pessoais.
   - Um vigente por titular e finalidade pessoal (`uq_consentimento_pessoal_vigente`): no índice por dojo, dois nulos não colidem.
   - A política `consentimento_pessoal` (`dojo_id IS NULL AND titular_id = app.usuario_atual()`) se soma à do dojo. Só o próprio titular vê, concede e revoga.
   - Mesmas regras dos consentimentos por dojo (T6): a versão do termo é conferida; conceder de novo na mesma versão devolve o vigente; numa versão nova, revoga o vigente e cria outro.
   - A exportação e a exclusão da conta, que já tratavam o consentimento por titular, cobrem os pessoais.
2. **Termo próprio.** `preparacao-ia`, para o titular, com versão própria (`2026-12-21-rascunho`): mudar este texto não obriga a aceitar de novo os outros termos. Também é rascunho, sem validação jurídica (N8).
3. **Menor de idade (D2 e D3).** Por enquanto o menor não concede `preparacao-ia` nem grava backup: 403 `consentimento-do-responsavel`. O documento tem dados de saúde do menor; o fluxo pelo responsável fica para depois (A2b).
4. **Backup inteiro, com versão.**
   - Tabela `preparacao_backup`: uma linha por usuário, com o documento em JSONB, a versão, o tamanho, o SHA-256 e a data.
   - RLS pelo dono (`usuario_id = app.usuario_atual()`). O `senpai_app` lê, grava e altera, mas não apaga: só a exclusão do titular (SECURITY DEFINER) apaga.
   - A versão é opaca para o app (texto) e volta no `ETag`. O primeiro envio vai com `If-None-Match: *`, os seguintes com `If-Match: "<versao>"`. A gravação é um `UPDATE ... WHERE versao = :v`: dois aparelhos ao mesmo tempo não se sobrescrevem, e um recebe 412 `versao-divergente`. Sem condição: 428 `versao-ausente`.
   - O servidor confere só `formato = "senpai.treino"` e `schemaVersion = 1` (422 `documento-invalido`); o app valida o resto ao importar.
5. **Tamanho (D4).** `SENPAI_PREPARACAO_BACKUP_MAX_MB`, padrão 5, de 1 a 20. O corpo é lido em partes, com o limite: 413 `objeto-grande`, com ou sem `Content-Length`.
6. **Sem acesso de terceiros.** Não há rota para professor, gestor ou administrador verem esses dados. Compartilhar com o professor é outra decisão.
7. **Nuvem.** Só PostgreSQL (JSONB), igual no RDS e no Azure Database for PostgreSQL; sem armazenamento de objetos nem SDK de nuvem.

## Consequências

- O `openapi.json` ganha 6 operações (`/me/consentimentos` e `/me/preparacao/backup`) e a chave `preparacao-ia` nos termos. O site percorre uma lista fixa de finalidades e não muda.
- A matriz de autorização ganha as 6 operações: anônimo 401; cada pessoa, só os próprios dados.
- O conteúdo do backup não vai para logs nem para a auditoria (`preparacao.backup_gravado` só com o usuário).
- **Rollback:**
  - código: reverter o commit;
  - banco: a migração `4e8a1c7d2b95` recusa o downgrade enquanto houver backups ou consentimentos pessoais. Apagá-los antes exige aprovação.
