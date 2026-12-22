# ADR 0013: IA da preparação física por adaptador (tarefas e fotos do SenpAI Mobile)

- **Situação:** aceita (aprovada pelo responsável em 2026-12-22, com as recomendações D1 a D6). Complementada pela A4b (provedor `anthropic`), aprovada no mesmo dia: [Senpai_Mobile_Android#4](https://github.com/eduardozim/Senpai_Mobile_Android/issues/4).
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

9. **Provedor `anthropic` (A4b, Senpai_Mobile_Android#4).** Aprovado com as recomendações:
   - SDK oficial `anthropic` (Apache-2.0) no extra opcional `[ia]` do backend e no lockfile da imagem da API (`requirements/imagem-py311-linux.txt`), fora do ambiente de testes e do lockfile do CI: ele traz o `httpx2`, que o `TestClient` do Starlette passaria a usar. Só `do_ambiente` importa o SDK; os testes usam substitutos do cliente e das classes de erro (`ErrosSdk`). Fora do contêiner, o provedor real roda num ambiente separado (`.venv-ia`). Sem o SDK, `SENPAI_LLM_PROVEDOR=anthropic` impede a API e o trabalhador de subir.
   - Modelo `claude-opus-5-5` (`SENPAI_LLM_MODELO`), esforço `medium` explícito (`SENPAI_LLM_ESFORCO`), pensamento adaptativo (ligado nesse modelo). Saída estruturada com um esquema JSON que espelha `RespostaFicha` e `RespostaLeitura`, com todos os campos obrigatórios e os opcionais como nulos; os limites que a API não aplica ficam com a validação da decisão 4. Na leitura, a foto vai em base64.
   - Recusa do modelo: fallback no servidor (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`). Recusa final, resposta cortada ou fora de JSON: `ia-resposta-invalida`.
   - Falhas: sem conexão, tempo esgotado, 408, 409, 429 e 5xx são passageiras. 400, 413 e 422 são definitivas. Credencial, permissão, modelo ou cobrança (401, 402, 403, 404) voltam à fila com um log de erro de configuração; elas gastam as tentativas da tarefa, que termina em `tentativas-esgotadas` se a configuração não for corrigida.
   - Sem retentativa no SDK; cada chamada dura até 240 s. A reserva da tarefa de IA é renovada por 6 min antes da chamada (`RESERVA_IA`), para outro trabalhador não pegar a mesma tarefa no meio.
   - O prompt de sistema e o catálogo (JSON canônico) vêm primeiro e terminam com `cache_control`. O log de cada chamada guarda só tipo, modelo, situação, tokens, tempo e `request_id`.
   - Teto global: `SENPAI_LLM_LIMITE_GLOBAL_DIA` (padrão 30) tarefas de IA criadas por dia (UTC), somando todas as pessoas, contadas pela função `app.contar_tarefas_ia` (revisão `8c2e5a1f9d34`); acima dele, 503 `ia-indisponivel`. Vale até a A5 (limites por pessoa).
   - `SENPAI_AMBIENTE=producao` recusa o provedor `falso`.
   - Credencial: `ant auth login` no PC de desenvolvimento ou `ANTHROPIC_API_KEY` no `.env`; na F12, papel IAM (Bedrock) ou identidade gerenciada (Foundry). Nunca no app nem no repositório.
   - A medição de custo com a API real (cerca de 10 casos, teto de US$ 2) roda só com aprovação própria, depois dos testes; o resultado entra aqui.

## Consequências

- O `openapi.json` ganha 6 operações, e a matriz de autorização também: anônimo 401; cada pessoa, só as próprias fotos e tarefas (404 para as das outras).
- O título do problema `consentimento-ausente` fica genérico ("Falta o consentimento vigente para esta finalidade"), porque agora vale também para o consentimento pessoal.
- O trabalhador recebe o provedor na partida: mudar `SENPAI_LLM_PROVEDOR` exige reiniciar a API e o trabalhador.
- Agendar `objetos limpar` passa a ser também o que apaga as fotos e os resultados da IA.
- Com o `anthropic`, cada ficha ou leitura gera custo na organização do Claude Console da credencial. Estimativa antes da medição: US$ 0,06 a 0,12 por ficha e US$ 0,04 a 0,08 por leitura, no Opus 5.5.
- O termo `preparacao-ia` cita "um modelo de IA de um fornecedor", sem nomear a Anthropic; nomeá-la (ou mudar o texto) sobe a versão do termo e pede aceite de novo, por decisão do responsável.
- **Rollback:**
  - código: reverter o commit;
  - banco: a migração `6b1f3e8a2c47` recusa o downgrade enquanto houver tarefas de IA ou fotos. Apagá-las antes exige aprovação. A `8c2e5a1f9d34` (A4b) só cria uma função; o downgrade a apaga.
