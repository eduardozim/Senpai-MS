# ADR 0014: graduação em lista fechada, atribuída pelo gestor do dojo e pelo administrador

- **Situação:** aceita (aprovada pelo responsável em 2026-12-22)
- **Data:** 2026-12-22
- **Decisão de:** responsável pelo produto.
- **Issue:** [#173](https://github.com/eduardozim/Senpai-MS/issues/173).
- **Substitui:** a decisão BB4 da F07 (graduação em texto livre, editada pela própria pessoa no perfil).

## Contexto

Até aqui, a graduação era um texto livre de até 40 caracteres em `usuario.graduacao`. Quem editava era a própria pessoa, no perfil (`PATCH /me`). Isso permitia valores fora do padrão ("2 dan", "faixa preta") e a autoatribuição.

A graduação aparece:
- na lista de membros do dojo;
- nos compartilhamentos;
- na revisão humana, que guarda a graduação de quem revisou no momento da revisão (`revisao.graduacao_revisor`, ADR 0003).

## Decisões

1. **Lista fechada, guardada como código.**
   - Os valores são:
     - `sem` (sem graduação);
     - `kyu6` a `kyu1`;
     - `dan1` a `dan10`.
   - **Nulo** quer dizer "não informada", o caso de quem nunca recebeu uma graduação. Ele fica separado de "sem graduação".
   - `ck_usuario_graduacao` recusa qualquer outro valor no banco. A API aceita só os mesmos códigos.
   - As telas mostram o nome no idioma da pessoa: "3º Dan", "3rd Dan", 三段.
2. **Quem atribui.**
   - O **gestor** do dojo atribui a graduação de qualquer membro ativo do próprio dojo, **inclusive a própria**.
   - O **administrador** da plataforma atribui a de qualquer membro de qualquer dojo.
   - O professor e o kendoca não atribuem, nem a própria.
3. **Onde atribui.**
   - **Rota:** `PUT /api/v1/dojos/{dojo_id}/membros/{usuario_id}/graduacao`, com `{"graduacao": "<código>" | null}`.
   - **Recusas:**
     - professor ou kendoca do dojo recebem 403 `sem-permissao`;
     - quem não participa do dojo recebe 404 `nao-encontrado`, como nas outras rotas do dojo;
     - uma pessoa que não é membro ativo do dojo também responde 404 `nao-encontrado`;
     - um código fora da lista responde 422 `entrada-invalida`.
   - **Conta sem dojo:** a tela do dojo não a mostra. Para ela há o comando `python -m senpai_backend admin graduacao --email ... --graduacao <código>|nao-informada`, com a URL do dono.
4. **O perfil só mostra.**
   - O `PATCH /me` deixa de aceitar `graduacao`. Se o campo vier, a resposta é 422 `entrada-invalida`, mesmo com nulo, para o cliente saber que não vale mais.
   - A tela do perfil mostra a graduação só para leitura.
5. **Auditoria.**
   - A rota registra `membro.graduacao_alterada`, com quem fez, o alvo e o dojo.
   - O comando registra `plataforma.graduacao_alterada`.
   - O valor não entra na trilha, que guarda só metadados (T4). Atribuir o mesmo valor não gera registro.
6. **Valores que já existiam.**
   - A migração `a24af0487aef` converte os textos reconhecíveis, sem diferenciar maiúsculas:
     - "3º Dan", "3 dan", "3o dan" e "3ª dan" viram `dan3`;
     - "1º Kyu" vira `kyu1`;
     - "sem graduação" vira `sem`.
   - O resto fica nulo.
   - O log da migração mostra só os totais.
7. **Histórico.** A `graduacao_revisor` das revisões fica como texto e não é migrada. As revisões novas guardam o código, e a tela mostra o nome. O texto antigo aparece como está.

## Consequências

- **Contrato:**
  - o `openapi.json` ganha 1 operação;
  - `Perfil.graduacao`, `MembroSaida.graduacao` e `PessoaSaida.graduacao` passam a ser o código, ou nulo;
  - a matriz de autorização ganha a linha da rota nova.
- **Clientes:** um cliente que ainda mande `graduacao` no `PATCH /me` recebe 422. O perfil de treino do app SenpAI Mobile tem a própria graduação e não muda.
- **Rollback:**
  - código: reverter o PR;
  - banco: `alembic downgrade 8c2e5a1f9d34` tira a restrição e devolve cada código como o nome em português ("3º Dan", "Sem graduação"). O texto que não foi reconhecido no upgrade não volta.
