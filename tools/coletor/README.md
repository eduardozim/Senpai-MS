# Coletor do laboratório de IA

Programa que busca vídeos no YouTube a pedido do sistema (F09, [#299](https://github.com/eduardozim/Senpai-MS/issues/299)). Roda no Windows do responsável, fora do Docker, com o `.venv-baseline`. As decisões e os limites estão em [F09-laboratorio-ia.md](../../docs/F09-laboratorio-ia.md).

**Por enquanto, nenhum vídeo é baixado.** Ele procura vídeos, avisa o sistema dos canais novos e confere os 3 regulamentos oficiais.

## Primeira vez

1. Em "Treinamento de IA", escolha "Da internet". No passo 1, crie a chave do coletor e copie-a. Ela só aparece uma vez.
2. Abra o arquivo `tools/coletor/guardar-chave.cmd` com dois cliques, cole a chave com o botão direito do mouse e tecle Enter. A chave não aparece enquanto você cola e fica protegida pelo Windows, só para o seu usuário.
3. O coletor já fica ligado. Nas próximas vezes, ele liga junto com o sistema, pelo `tools/dev/ligar.sh`.

Quem prefere o terminal pode rodar, na raiz do repositório:

```
.venv-baseline\Scripts\python.exe tools\coletor\coletor.py chave
.venv-baseline\Scripts\python.exe tools\coletor\coletor.py ligar
```

## Comandos

| Comando | O que faz |
| --- | --- |
| `chave` | Guarda a chave, ou troca a anterior |
| `esquecer` | Apaga a chave deste computador. Para ela deixar de valer, cancele-a também na tela |
| `ligar` e `parar` | Ligam e desligam o coletor. O `ligar.sh` e o `desligar.sh` já fazem isso |
| `situacao` | Diz se há chave e se o coletor está ligado |
| `agendada` | Faz uma busca na hora, para o Agendador de Tarefas do Windows. O sistema precisa estar ligado |

## Arquivos

- **`%LOCALAPPDATA%\SenpAI\coletor`:** a chave protegida, a trava de uma cópia só e o `coletor.log`. O log tem só horários, contagens e tipos de erro.
- **`videos-treino`**, ao lado da pasta do repositório: os regulamentos, em `regulamentos`. Uma versão nova não apaga a anterior.

## Se algo der errado

| O log diz | O que fazer |
| --- | --- |
| a chave não vale mais | Crie outra na tela e guarde-a com o `guardar-chave.cmd` |
| o sistema não respondeu | Ligue o sistema. O coletor tenta de novo a cada minuto |
| aviso `youtube-recusou` | O YouTube limitou o acesso. Espere algumas horas antes de buscar de novo |
| aviso `sem-conexao` | Confira a internet |

## Testes

```
.venv-baseline\Scripts\python.exe -m pytest -p no:cacheprovider -q tools\coletor\tests
```

O YouTube e o servidor são simulados. Cada pedido é conferido com o `apps/backend/openapi.json`. Os testes da chave e do programa em segundo plano só rodam no Windows.
