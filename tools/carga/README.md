# Carga básica da API (F06-08c)

Ferramenta própria (decisão W1), com `httpx`, `asyncio` e `websockets`, que já estão no `.venv-baseline` e no
lockfile do CI. Mede a API do Compose local como **linha de base**, sem metas (U9): os números valem para o
equipamento e a configuração registrados em `ambiente.json`. As metas ficam para a F11.

## Cenários

| Cenário | O que faz | Medidas |
| --- | --- | --- |
| `leitura` | Rotas de leitura autenticadas, misturadas (kendocas, professor com compartilhamento, gestor e administrador), com 1, 10 e 50 conexões; cada nível com aquecimento descartado e repetições | req/s, p50, p95, p99, máximo e falhas por status |
| `login` | Logins seguidos de uma conta, um por vez | p50, p95 e falhas |
| `fila` | Análises da luta sintética do `ai-engine`, até 3 abertas por pessoa (o limite da fila) | espera na fila e processamento, lidos da tarefa; análises por minuto |
| `ws` | Conexões WebSocket abertas por um tempo fixo, cada uma assinando uma tarefa | abertura, primeira mensagem e conexões vivas no fim |

Durante os cenários, o `docker stats` dos contêineres `senpai_api`, `senpai_worker` e `senpai_db` é lido a cada 2 s.

## Como rodar

Pré-requisitos:
- `senpai_api` e `senpai_worker` no ar (docs/SETUP.md);
- a pasta dos e-mails da API (`SENPAI_EMAIL_DIR`) acessível pelo Windows;
- a `SENPAI_DATABASE_URL` do dono no ambiente, para conceder o administrador pela linha de comando.

A ferramenta cria 7 contas sintéticas `demo-f0608c-*`, um dojo e uma análise por kendoca. Os dados ficam no banco
(W6). O cadastro tem limite de 10 contas por IP a cada 15 minutos: entre duas execuções, espere a janela seguinte.

```
.venv-baseline\Scripts\python.exe tools\carga\carga.py ^
  --saida D:\Projetos\Senpai-MS\test-runs\carga_<data> ^
  --emails D:\Projetos\Senpai-MS\emails ^
  --docker "wsl.exe -d Ubuntu-24.04 -- docker" ^
  --hardware "<processador, núcleos e memória>" ^
  --segredos <arquivo temporário, fora do repositório>
```

- `--saida` precisa ser uma pasta nova, fora do repositório.
- `--segredos` grava senhas, cookies, segredos do MFA, códigos, tokens e e-mails das contas criadas, para conferir
  que não aparecem nos logs dos contêineres. Apague o arquivo depois da conferência.
- Para uma execução curta: `--niveis 1 --aquecimento 2 --repeticoes 1 --duracao 10 --pausa 1 --logins 3
  --analises 4 --ws 2`.

## Saída

| Arquivo | Conteúdo |
| --- | --- |
| `ambiente.json` | Data, equipamento, sistema, commit, versão do Docker, imagem da API, `/ready` e parâmetros |
| `brutos.jsonl` | Uma linha por requisição: cenário, nível, repetição, rota sem IDs, status, código, ms e instante |
| `fila.jsonl` | Uma linha por análise pedida: situação, quadros, espera e processamento |
| `ws.jsonl` | Uma linha por conexão WebSocket |
| `docker.jsonl` | As amostras do `docker stats`, marcadas com o cenário em curso |
| `resumo.json` e `resumo.md` | O resumo de tudo |

Nenhum arquivo tem senha, cookie, token ou e-mail.

## Testes

`python -m pytest tools/carga/tests` testa a estatística (percentis, falhas, resumo e tabela) e os argumentos; roda
no job `tools/model` do CI (W8). A carga em si não roda no CI.
