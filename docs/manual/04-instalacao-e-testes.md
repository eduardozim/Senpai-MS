# 4. Instalação, execução e testes

O procedimento detalhado e os cuidados desta máquina (certificados, espaço em disco) estão em [docs/SETUP.md](../SETUP.md). Este capítulo resume o que é preciso saber.

## 4.1 Requisitos

| Item | Valor de referência |
| --- | --- |
| Sistema operacional | Windows 11 com WSL2 (Ubuntu-24.04) e Docker Desktop. Os contêineres rodam em Linux. |
| Python | 3.11 (testado com 3.11.9) |
| GPU | Não é exigida pelo motor: a pose roda no navegador, com WebGPU quando houver e CPU como reserva (ADR 0006). O `.venv-baseline` ainda usa o PyTorch com CUDA 12.6 por causa do legado. Referência: RTX 4050 Laptop, **6 GB de VRAM** (ADR 0002). |
| RAM | 32 GB na máquina de referência |
| Git e GitHub CLI | Para branches, PRs e issues |

## 4.2 Ambiente Python

```
py -3.11 -m venv .venv-baseline
.venv-baseline\Scripts\python.exe -m pip install --upgrade pip
.venv-baseline\Scripts\python.exe -m pip install --require-hashes ^
    --extra-index-url https://download.pytorch.org/whl/cu126 ^
    -r requirements\baseline-py311-win-cu126.txt
.venv-baseline\Scripts\python.exe -m pip install -e packages\kendo-rules -e packages\schemas -e services\ai-engine -e services\video-engine
```

- Esse é o **único ambiente suportado**.
- Dependência nova ou atualizada exige aprovação. Depois da aprovação, o lockfile é regenerado com hashes (procedimento em SETUP.md).

## 4.3 Modelo de pose

- Os pesos não ficam no Git.
- Baixe `yolo26n-pose.pt` conforme `models/pose/yolo26/MODEL.md`. Os dados de referência estão em `models/pose/yolo26/manifest.json`: SHA-256 `eb3bb826…`, cabeça `Pose26` e licença AGPL-3.0.
- O motor recusa um arquivo com hash ou arquitetura diferente.

## 4.4 Ligar e desligar o sistema

O sistema roda em contêineres no Docker Desktop: banco, API, trabalhador, site e sistema. Dois scripts fazem tudo na ordem certa (#177). Os comandos abaixo são para o **Git Bash**, na raiz do repositório. Os detalhes de cada peça estão no [SETUP.md](../SETUP.md), seções 13, 14, 16 e 17.

### Primeira vez (uma vez por máquina)

1. **Programas:** Docker Desktop com o WSL2 e o Ubuntu-24.04, Git Bash e o `.venv-baseline` (4.2).
2. **Arquivo `.env`:** copie o `.env.example` para `.env` e preencha as senhas e chaves. Os comandos para gerar cada valor estão no próprio `.env.example`. O `.env` nunca vai para o Git. As obrigatórias são:
   - `SENPAI_DB_PASSWORD`: senha do dono do banco;
   - `SENPAI_APP_DB_PASSWORD`: senha do usuário de banco da API;
   - `SENPAI_CHAVE_SEGREDOS`: chave que cifra o MFA, os vídeos e os keypoints. Perder a chave torna esses dados ilegíveis: guarde uma cópia junto com o backup;

   Recomendadas: `SENPAI_EMAIL_DIR` e `SENPAI_OBJETOS_DIR`, pastas fora do repositório para os e-mails locais e os arquivos cifrados. Sem elas, o Compose usa os volumes `senpai-emails` e `senpai-objetos`, e os e-mails ficam mais difíceis de abrir.
3. **Antivírus que inspeciona o HTTPS** (Norton nesta máquina): configure a `SENPAI_BUILD_CA_FILE` antes de construir as imagens (SETUP, seção 7). Nunca desligue a verificação de certificados.
4. **Ligar pela primeira vez:**
   ```bash
   tools/dev/ligar.sh --construir
   ```
   O script sobe o banco, cria o esquema e constrói as imagens. Nesta primeira vez, o usuário de banco da API ainda não tem login. Por isso, o script pode parar com erro na etapa 5/5 ou com `a API não ficou pronta`. Isso é esperado: siga o passo 5.
5. **Comandos com a URL do dono do banco.** No mesmo terminal, carregue as senhas no ambiente do processo. Elas não aparecem na tela nem vão para arquivo:
   ```bash
   export SENPAI_DATABASE_URL="postgresql+psycopg://senpai:$(grep -E '^SENPAI_DB_PASSWORD=' .env | cut -d= -f2- | tr -d '\r"')@127.0.0.1:5432/senpai_db"
   export SENPAI_APP_DB_PASSWORD="$(grep -E '^SENPAI_APP_DB_PASSWORD=' .env | cut -d= -f2- | tr -d '\r"')"
   PY=.venv-baseline/Scripts/python.exe
   ```
   Depois, rode:
   1. `$PY -m senpai_backend banco senha-app`: liga o login do usuário de banco da API;
   2. `$PY -m senpai_backend perfis registrar --origem legacy/streamlit/config/calibration_profiles.json --aprovador "responsável pelo produto"`: registra os perfis de regras aprovados, necessários para analisar lutas.

   Feche o terminal no fim, para descartar as variáveis.
6. **Ligar de novo:** `tools/dev/ligar.sh`. Agora ele deve terminar com "Sistema no ar."
7. **Primeira conta e administrador:**
   1. crie a conta pela tela "Criar conta" do sistema;
   2. abra o e-mail de confirmação, que fica como arquivo `.eml` na pasta da `SENPAI_EMAIL_DIR`;
   3. torne a conta administradora: com as variáveis do passo 5 de novo, rode `$PY -m senpai_backend admin conceder --email <e-mail da conta>`.

### Dia a dia

| O que fazer | Comando |
| --- | --- |
| Ligar | `tools/dev/ligar.sh` |
| Ligar para analisar vídeo (abre também o `http://localhost:5173`) | `tools/dev/ligar.sh --analise` |
| Ligar depois de atualizar o código (`git pull`, merge) | `tools/dev/ligar.sh --construir` |
| Ligar para testes locais sem MFA | `tools/dev/ligar.sh --sem-mfa` |
| Ligar com o gateway, para o celular ou uma câmera IP na luta ao vivo | `tools/dev/ligar.sh --gateway` (veja abaixo) |
| Ligar aceitando o app SenpAI Camera na conta, pelo Wi-Fi ou pelo cabo | `tools/dev/ligar.sh --celular` (docs/SETUP.md, seção 18) |
| Destravar o Docker e ligar | `tools/dev/ligar.sh --destravar` (fecha tudo no WSL: salve antes) |
| Desligar | `tools/dev/desligar.sh` |
| Ver as opções | `tools/dev/ligar.sh --ajuda` |

- **Ordem que o `ligar.sh` segue:**
  1. abre o Docker Desktop, se estiver fechado, e espera até 3 minutos ele responder e listar os contêineres. Se ele abriu há menos de 90 segundos, espera completar esse tempo (#342);
  2. sobe o banco;
  3. aplica as migrações pendentes, com a URL do dono montada só dentro do processo;
  4. reconstrói as imagens, com `--construir`;
  5. sobe a API, o trabalhador, o site e o sistema, um por vez;
  6. confere o `/api/v1/ready` e mostra os endereços;
  7. com `--analise`, liga o servidor de desenvolvimento (5173).
- **Se o Docker travar** (#328 e #342), o script para e avisa. Os prazos são de 3 minutos para o Docker, 3 para o banco e 5 para os serviços. Baixar ou construir imagens não tem limite. Para destravar, rode `tools/dev/ligar.sh --destravar`, com as opções de sempre. Ele para o banco, fecha o Docker e o WSL, abre de novo e liga o sistema. Isso fecha tudo o que estiver aberto no WSL: salve antes. Com o Docker respondendo, não fecha nada. Para fazer à mão:
  1. encerre o "Docker Desktop" no Gerenciador de Tarefas;
  2. no PowerShell, rode `wsl --shutdown`;
  3. abra o Docker Desktop, espere 2 minutos e rode o `ligar.sh`.

  O travamento foi observado ao subir contêineres logo depois de abrir o Docker. A causa, um provável defeito do Docker Desktop, não foi comprovada: a espera reduz o risco, mas não o elimina.

  Não use "Reset" nem "Clean / Purge data" no Docker Desktop: eles apagam o banco.
- **Gateway do celular (`--gateway`, F08-08b):**
  1. Ponha no `.env` a rede Wi-Fi do celular, por exemplo `SENPAI_GATEWAY_REDES=192.168.1.0/24`. Sem essa linha, o `ligar.sh --gateway` para com um aviso.
  2. Rode `tools/dev/ligar.sh --gateway`. Ele gera um segredo novo a cada partida, só no processo, e mostra o endereço do WebRTC no fim.
  3. O WebRTC fica só em `127.0.0.1`. Para assistir de outro computador, rode com `SENPAI_GATEWAY_IP=<IP deste computador>` antes do comando.
  4. Rodar o `ligar.sh` sem `--gateway` desliga o gateway e a fonte RTSP.
  5. Na luta ao vivo, use "Outra câmera (RTSP)". Preencha IP, porta, caminho, usuário e senha, ou cole o endereço que o app SenpAI Camera mostra. Numa câmera sem usuário e senha, deixe os dois em branco. O vídeo aparece ao começar. Com o Docker no WSL em modo NAT, o `SENPAI_GATEWAY_IP` não funciona.
- **Repetir não quebra nada:** com tudo no ar, rodar o `ligar.sh` de novo não recria nenhum contêiner.
- **Endereços:**
  - site: `http://localhost:8090`;
  - sistema: `http://localhost:8091` (aberto por `127.0.0.1`, redireciona para `localhost`, a única das duas origens que a API aceita);
  - API: `http://127.0.0.1:8080/api/v1/ready`, que deve responder `{"status":"pronto"}`.
- **Desligar:** o `desligar.sh` remove os contêineres e mantém os dados. O banco fica no volume `senpai-pgdata`; os e-mails e os arquivos, nas pastas do `.env`. Ele nunca usa `down -v`, que apagaria o banco. Também desliga o 5173 desta pasta, mesmo aberto à mão. O Docker Desktop continua aberto.
- **Sem MFA:** o `--sem-mfa` vale só até a próxima vez que o sistema for ligado, e só neste ambiente local. Para voltar ao MFA obrigatório, ligue de novo sem a opção. Nunca coloque `SENPAI_MFA_OBRIGATORIO=0` no `.env`.
- **Analisar vídeo:** o sistema servido em `http://localhost:8091` ainda não leva o modelo de pose (#5). Para analisar, ligue com `tools/dev/ligar.sh --analise` e use `http://localhost:5173`. Com o sistema já ligado, o mesmo comando só abre o que falta (SETUP, seção 16).
- **Se a API não ficar pronta**, o script mostra o código do `/ready`:

  | Código | O que fazer |
  | --- | --- |
  | `banco-indisponivel` | o banco não respondeu à API. Na primeira vez, o motivo costuma ser o login do usuário da API, que ainda não foi ligado: veja o passo 5.1 |
  | `esquema-desatualizado` | rode o `ligar.sh` de novo; ele aplica as migrações |
  | `armazenamento-indisponivel` | confira a pasta da `SENPAI_OBJETOS_DIR` |
  | sem resposta | veja `docker logs senpai_api` no Ubuntu |

### Legado (só para consulta)

O app Streamlit congelado não é necessário para usar o sistema. Ele serve de referência para os testes de caracterização. Para abri-lo:
```
cd legacy\streamlit
..\..\.venv-baseline\Scripts\python.exe -m streamlit run app.py
```

## 4.5 Testes

| Alvo | Comando (a partir da pasta do componente) | Resultado |
| --- | --- | --- |
| `packages/kendo-rules` | `..\..\.venv-baseline\Scripts\python.exe -m pytest --cov` | 138 aprovados, 100% de linhas e ramos (2026-12-10) |
| `packages/schemas` | idem | 89 aprovados, 100% (2026-12-10) |
| `services/ai-engine` | idem | 1.346 aprovados, 100% (2026-12-14, depois de #83) |
| `services/video-engine` | idem | 53 aprovados, 100% (2026-12-10) |
| Legado (na raiz) | `.venv-baseline\Scripts\python.exe tools\legacy\run_legacy_tests.py` | 581/581 aprovados (2026-12-10) |
| Lint e tipos (em cada componente) | `..\..\.venv-baseline\Scripts\ruff.exe check .` e `..\..\.venv-baseline\Scripts\mypy.exe` | sem achados nos quatro componentes (2026-12-10) |

- **Testes do legado:** nunca rode o `run_tests.py` do legado diretamente, porque ele grava em `data/` (#9).
- **Lint e tipos:** configuração e regras em SETUP.md, seção 3a.
- **Cobertura mínima:** cada pacote novo exige **100%** (`fail_under = 100`). O kit exige no mínimo 80% geral e 100% das regras críticas.
- **Marcadores de teste:**
  - `legacy`: teste diferencial que importa o código legado.

  Para rodar sem esse grupo: `pytest -m "not legacy"`. A marca `gpu` saiu em #83: os testes com o modelo real rodam em CPU, em `tools/model/tests`.

### Tipos de teste usados

| Tipo | Exemplo | Para quê |
| --- | --- | --- |
| Caracterização / diferencial | Mais de 150 mil casos comparando `decide_strike` com o `calibrator.py` legado | Garantir paridade com o legado |
| Unidade | Limites, valores nulos, validação de perfil | Comportamento de cada regra |
| Contrato | Documentos válidos e inválidos contra os JSON Schemas | Evitar quebra entre componentes |
| Modelo real (CPU) | Inferência YOLO26 em imagens de exemplo do Ultralytics, em `tools/model/tests/test_torch_pose.py` | Carregamento estrito e formato `pose.v1` |
| Mutação (manual) | Alterar constantes, como 33,3 ms → 33,0 ms, e verificar que os testes falham | Mostrar que os testes detectam mudança de regra |

### Tolerâncias aprovadas para equivalência

Aprovadas em 2026-12-10 ([ADR 0004](../adr/0004-aceite-condicional-f03-e-tolerancias.md)).

| Camada | Tolerância |
| --- | --- |
| Regras de decisão, rastreamento, golpes, Sonkyō, multimodal, leitura de vídeo, luta de ponta a ponta, treino e diagnóstico | 0 (idêntico; no treino, NaN igual a NaN) |
| Biomecânica | 1e-9 absoluto |
| Coordenadas normalizadas | 1e-6 absoluto |
| ReID | 1e-6 absoluto nos valores float; 0 no resto |

## 4.6 Limitações conhecidas desta versão

- Não há equivalência ponta a ponta em vídeo de Kendo. Faltam vídeos autorizados (#24).
- Só existe o ambiente local. Ambientes publicados ficam para a F12.
