# ADR 0013: IA da preparação física por adaptador (tarefas e fotos do SenpAI Mobile)

- **Situação:** aceita (aprovada pelo responsável em 2026-12-22, com as recomendações D1 a D6)
- **Data:** 2026-12-22
- **Decisão de:** responsável pelo produto.
- **Issue:** [Senpai_Mobile_Android#3](https://github.com/eduardozim/Senpai_Mobile_Android/issues/3) (trilha "SenpAI Mobile", itens A3 e A4). Depende da [ADR 0011](0011-autenticacao-cliente-movel.md) e da [ADR 0012](0012-dados-pessoais-fora-do-dojo.md).
- **Proposta de origem:** `docs/preparacao-fisica/propostas/A3-A4-tarefas-fotos-ia.md`, no repositório do app SenpAI Mobile.

## Contexto

O app SenpAI Mobile pede à IA duas coisas, sempre com o consentimento `preparacao-ia` (ADR 0012):

1. **gerar uma ficha** de preparação física a partir de um pedido em texto, do perfil de treino (sem identificação) e do catálogo de exercícios do aparelho;
2. **ler a foto de uma ficha** em papel, para o app importar os exercícios.

A chave da API do modelo de linguagem nunca fica no app (D-002 do app): a chamada sai do Senpai-MS. A resposta pode demorar, então o pedido vira uma tarefa na fila que já atende as análises e a exportação (F06-06 e F06-07c2).

## Decisões

1. **Tarefas da conta, na fila existente.**
   - Tipos novos `ia-ficha` e `ia-leitura`, sem dojo, com o titular igual a quem pede (como `exportacao` e `exclusao`).
   - `POST /me/preparacao/ia/fichas` e `.../leituras` exigem `Idempotency-Key` (202; a mesma chave e o mesmo pedido devolvem a tarefa com 200; outro pedido, 409 `idempotencia-conflito`).
   - No máximo 3 tarefas de IA abertas por pessoa (429 `fila-cheia`); mesmas tentativas e esperas das outras tarefas (3, com 30 s, 2 min e 8 min).
   - `GET /me/tarefas/{id}` e `POST /me/tarefas/{id}/cancelar` só mostram as tarefas de IA da própria pessoa (D3); as outras respondem 404.
2. **Resultado na tarefa (D1).** A coluna `tarefa.resultado` (JSONB) guarda a ficha ou a leitura, só em tarefa de IA concluída (`ck_tarefa_resultado_ia`). O erro é um código em texto (D6). A limpeza (`objetos limpar`) apaga o resultado e o pedido das tarefas de IA encerradas há mais de 24 h.
3. **Adaptador do provedor (D2 e D4).**
   - `SENPAI_LLM_PROVEDOR` escolhe o provedor. Vazio: a IA fica desligada, e os pedidos respondem 503 `ia-indisponivel`.
   - Nesta etapa só existe o `falso`: determinístico, sem rede e sem custo, para os testes e o desenvolvimento do app. Ele escolhe itens do catálogo, evita os que citam uma região sensível e falha de propósito com `#falhar` no pedido.
   - Um provedor real (`anthropic`) entra numa etapa própria (A4b), com aprovação da dependência, do custo e da chave.
4. **O servidor confere tudo o que volta da IA.** Esquemas do contrato v1 (Pydantic, `extra="forbid"`), com os mesmos limites do app. Na ficha, sai o exercício fora do catálogo, com um aviso; ficha sem nenhum item é recusada. Na leitura, o exercício desconhecido vira `null`. Resposta fora do esquema: falha definitiva `ia-resposta-invalida`. Provedor fora do ar: falha passageira, de volta à fila.
5. **Consentimento conferido duas vezes (D5).** Na rota e de novo no trabalhador, antes de chamar o provedor: consentimento retirado ou termo novo fazem a tarefa falhar (`consentimento-ausente`, `termo-desatualizado`) sem enviar nada. O menor ainda não usa a IA (403 `consentimento-do-responsavel`, como na ADR 0012).
6. **Fotos de ficha.**
   - Mesmo envio em três passos dos vídeos: `POST /me/preparacao/fotos` declara (SHA-256, tamanho e tipo: JPEG, PNG ou WebP), o `PUT` na URL temporária envia, e `POST .../fotos/{id}/concluir` confere o resumo e move o arquivo cifrado para `contas/<usuario>/fotos/<foto>`.
   - Até `SENPAI_PREPARACAO_FOTO_MAX_MB` (padrão 8, de 1 a 20). A assinatura do arquivo precisa bater com o tipo declarado.
   - Tabela `preparacao_foto` com RLS pelo dono; o `senpai_app` não apaga linhas.
   - A foto serve a uma leitura só, e é apagada logo depois dela (com sucesso, falha definitiva ou cancelamento). A falha passageira mantém a foto para a próxima tentativa. Foto pendente ou parada há mais de 24 h é apagada pela limpeza.
7. **LGPD.** As tarefas de IA e as fotos (sem o caminho do arquivo) entram na exportação; a exclusão da conta apaga as linhas e os arquivos. Pedido, perfil e resultado não vão para logs nem para a auditoria.
8. **Nuvem.** Só PostgreSQL e a pasta de objetos já existente; sem SDK de nuvem nem serviço pago.

## Consequências

- O `openapi.json` ganha 6 operações, e a matriz de autorização também: anônimo 401; cada pessoa, só as próprias fotos e tarefas (404 para as das outras).
- O título do problema `consentimento-ausente` fica genérico ("Falta o consentimento vigente para esta finalidade"), porque agora vale também para o consentimento pessoal.
- O trabalhador recebe o provedor na partida: mudar `SENPAI_LLM_PROVEDOR` exige reiniciar a API e o trabalhador.
- Agendar `objetos limpar` passa a ser também o que apaga as fotos e os resultados da IA.
- **Rollback:**
  - código: reverter o commit;
  - banco: a migração `6b1f3e8a2c47` recusa o downgrade enquanto houver tarefas de IA ou fotos. Apagá-las antes exige aprovação.
