# Proposta: conectar celulares e câmeras RTSP na luta ao vivo

> **Situação:** decisões P1 a P9 aprovadas pelo responsável em 2026-12-25. A primeira etapa, a F08-08e (conexão direta), está na [#244](https://github.com/eduardozim/Senpai-MS/issues/244). As outras etapas ainda pedem proposta e aprovação próprias.
> **Revisão de 2026-12-25, a pedido do responsável:** o app SenpAI Camera deixa de ter usuário e senha. Onde este documento diz que o app sempre transmite com senha, vale esta revisão: a M10 e a P9 perdem o objeto, a M6 fica só com a pausa e a volta, e a exigência de senha no anúncio (seção 4.2) sai da F08-08f.
> **Revisão de 2026-12-26 (F08-08f, [#256](https://github.com/eduardozim/Senpai-MS/issues/256)):** o anúncio leva `{nome, estado, ip, porta}`, e não o endereço completo; um celular que volta de uma queda com outro IP é reconectado; câmera pausada é recusada; e a opção do `ligar.sh` é `--celular`. A reconexão automática (seção 9) existe desde a #253.
> **Data:** 2026-12-25, revista no mesmo dia a pedido do responsável: câmera de outra pessoa e câmera sem usuário e senha. **Fase:** F08 (#206). **Origem:** medição com o celular real (F08-08d, #241).
> **Vale para dois repositórios:** Senpai-MS (backend, tela e ambiente local) e Senpai_Mobile_Android (app). A seção 5 é a parte da trilha Mobile.
> **Código lido, sem alterar:** Senpai-MS `main` em `afa8613`; app `master` em `f49884f`.

## 1. Resumo

Hoje a pessoa copia do celular um endereço com senha e o digita no computador. Isso não serve para o dia a dia, e o próprio ato de copiar para o vídeo.

**Proposta:** três formas de conectar, na mesma tela. As três podem ser usadas juntas, até 4 câmeras por luta.

| Fonte | Como conecta | Usuário e senha |
| --- | --- | --- |
| **Meu celular** | Aparece sozinho na lista, pela conta da pessoa | Ninguém digita |
| **Câmera ou celular de outra pessoa** | Pelos dados que o dono informa | Obrigatórios no app SenpAI Camera; nas outras câmeras, os que ela tiver |
| **Câmera IP sem senha** (não é smartphone) | Pelo IP, porta e caminho | Não tem: a pessoa deixa os dois em branco |

Para o próprio celular, a mudança é esta:

| | Hoje | Com a proposta |
| --- | --- | --- |
| No celular | ligar a câmera, copiar o endereço, sair do app, mandar para o computador | ligar a câmera |
| No computador | colar ou digitar um endereço de cerca de 60 caracteres | marcar "Meu celular" |
| Se o app sai da tela | o vídeo para, e nada avisa | a lista mostra "pausada: volte ao app" |
| Senha do vídeo | a pessoa vê e transporta | ninguém vê; continua mudando a cada transmissão |

O vídeo segue o mesmo caminho de hoje: câmera → gateway → navegador, na rede local. A pose continua só no navegador (ADR 0006).

## 2. O problema

**Observado em 2026-12-25, com um celular real:**

1. Na primeira tentativa, o celular recusou a senha (401), e a tela disse que o gateway não respondeu. A mensagem estava errada.
2. Na segunda, a senha foi aceita e o gateway conectou, mas nenhum vídeo chegou em 10 s. O responsável relatou que a câmera para quando ele sai do app para enviar o endereço.
3. "Procurar câmeras" não mostra o celular, porque só lista as câmeras ligadas ao computador.

**Conferido na validação atual do backend, com endereços fictícios:**

| Endereço | Resultado hoje |
| --- | --- |
| Do app, ou de câmera IP com usuário e senha | aceito |
| De câmera **sem usuário e senha** | **recusado** |
| Com `?` no caminho, como `/cam/realmonitor?channel=1` | **recusado** |

**Observado no código do app:**

- `RtspCameraActivity` não trata a ida para segundo plano (`onPause`, `onStop`). A tela continua dizendo "SERVIDOR RTSP ATIVO" sem mandar imagem.
- Usuário e senha nascem em cada `startStreaming`. Pausar e religar troca os dois, e o endereço copiado antes deixa de valer.

**Inferido, a confirmar no aparelho:** a imagem para porque o Android tira a câmera de um app em segundo plano, e a superfície de prévia é destruída.

## 3. O que já existe

- **App:** login na conta com MFA, token no armazenamento seguro, cliente HTTP e endereço do servidor editável no desenvolvimento.
- **Backend:** sessão do app por `Authorization: Bearer` (ADR 0011), desligada por padrão. Gateway, validação do endereço e token de leitura prontos (ADR 0016).
- **Falta no ambiente local:** o Compose não repassa `SENPAI_API_CLIENTE_MOBILE` à API. A API também só atende em `127.0.0.1`, e o celular não a alcança pelo Wi-Fi.

## 4. Senpai-MS

### 4.1 Rotas do celular na conta

| Rota | Quem usa | O que faz |
| --- | --- | --- |
| `PUT /api/v1/me/cameras/{camera_id}` | app | Anuncia ou renova a câmera: `{nome, estado, endereco}`. `estado` é `pronta` ou `pausada`. Responde `{renovar_em_s, expira_em, em_uso}` |
| `DELETE /api/v1/me/cameras/{camera_id}` | app | A câmera foi desligada |
| `GET /api/v1/me/cameras` | tela | As câmeras da própria conta: `{id, nome, estado, em_uso}`. **Nunca devolve o endereço** |

`PUT .../fonte-rtsp`, que já existe, passa a aceitar **ou** `endereco` **ou** `camera_id`. Com `camera_id`, o backend usa o endereço anunciado, sem que ele passe pelo navegador.

### 4.2 Regras

- **Só a própria conta.** Câmera de outra pessoa responde `nao-encontrado`, também para professor, gestor e administrador.
- **O anúncio vence sozinho.** O app renova a cada 15 s; sem renovação por 45 s, a câmera some da lista. São valores iniciais, a ajustar no teste.
- **O endereço fica só na memória da API.** Não vai para o banco, para os logs nem para a auditoria. Se a API reiniciar, o app anuncia de novo em até 15 s. Assim a decisão 4 do ADR 0016 continua valendo, e não há migração.
- **O endereço anunciado pelo app sempre tem usuário e senha.** Sem eles, o anúncio é recusado. O IP tem de ser privado e estar nas redes permitidas, como hoje.
- **Limite:** até 4 câmeras por conta, o mesmo da luta. Uma câmera em uso numa transmissão não entra em outra (409 `camera-em-uso`).
- **Fim da sessão:** sair da conta ou revogar a sessão do app tira a câmera da lista.
- **Auditoria:** o uso da câmera numa luta, só com IDs, como já é com a fonte RTSP.

**Limitação:** a memória só serve com um processo da API, como é hoje no Compose. Com mais de um, será preciso um armazenamento compartilhado. O gateway também é só local, então as duas mudanças andam juntas.

### 4.3 Conexão direta: câmera de outra pessoa e câmera sem senha

Não depende de conta no app nem de anúncio. Usa a rota `PUT .../fonte-rtsp` que já existe, com duas mudanças na validação:

- **Usuário e senha passam a ser opcionais:** os dois ou nenhum. Só um dos dois continua recusado. Isso muda a decisão 4 do ADR 0016 e a B4.
- **O caminho passa a aceitar `?` e parâmetros,** com os mesmos limites de tamanho e de caracteres. Sem isso, parte das câmeras IP não conecta. Também muda a B4.

O resto não muda: só IPv4 nas redes permitidas, nada guardado no banco nem nos logs, limite de 4 fontes e apenas o titular da luta.

**Na tela,** um bloco "Outra câmera (RTSP)" com campos separados, no lugar de um endereço único:

| Campo | Regra |
| --- | --- |
| Nome | opcional, como "Câmera do fundo" |
| IP | obrigatório |
| Porta | 8554 para o app e 554 para câmera IP, editável |
| Caminho | `/live` para o app; o da câmera está no manual dela |
| Usuário e senha | opcionais: os dois ou nenhum (revista em 2026-12-25, a pedido do responsável: antes, só com uma caixa marcada) |

- **Colar o endereço inteiro** continua possível: a tela o separa nos campos.
- **Símbolos na senha** são convertidos pela tela, para a pessoa digitar a senha como ela é.
- **Aviso da câmera sem senha:** "Qualquer pessoa nesta rede pode ver esta câmera. Use só numa rede de confiança."
- **Se a pessoa deixar os dois em branco para um celular com o app,** o celular recusa, e a tela pede o usuário e a senha. O app nunca transmite sem senha.
- **Câmera de outra pessoa:** quem dá acesso é o dono, ao informar os dados. A câmera não fica guardada na conta de quem usou: na próxima luta, os dados são pedidos de novo.

**Limite do navegador:** a câmera precisa mandar H.264 sem quadros B. Muitas câmeras IP vêm em H.265, e é preciso mudar isso na configuração delas. Se o vídeo não abrir por isso, a tela sugere essa troca.

### 4.4 Tela da luta ao vivo

- **Lista "Seus celulares"** no passo 1, atualizada a cada 3 s enquanto a preparação estiver aberta. Cada linha traz nome, estado e a caixa para marcar.
- **Lista vazia:** "Abra a SenpAI Camera no celular, com esta mesma conta, e ligue a câmera."
- **Câmera pausada:** aparece, mas não pode ser marcada, com o aviso para voltar ao app.
- **"Procurar câmeras"** passa a se chamar "Procurar câmeras deste computador".
- **"Outra câmera (RTSP)"**, logo abaixo da lista, abre os campos da seção 4.3.
- **Mensagens separadas** para: gateway fora do ar; câmera que recusou ou não respondeu; câmera conectada, mas sem imagem. A segunda não diz qual das duas causas foi, para a tela não servir para sondar a rede.

### 4.5 Como o celular alcança a API

Só o celular na conta precisa disto. A conexão direta (4.3) funciona sem.

A senha da conta passa por esse caminho, então HTTP aberto no Wi-Fi não serve.

| Opção | Como | Avaliação |
| --- | --- | --- |
| **A. `adb reverse`** | O celular, ligado por cabo ou pela depuração sem fio, usa `http://127.0.0.1:8080`, e o adb leva até o computador | **Recomendada para desenvolver e testar.** Não abre porta na rede e não muda o backend. Exige o modo de desenvolvedor |
| **B. HTTPS no Wi-Fi** | Uma porta HTTPS do computador na rede local, com certificado próprio que o app confere, só com as rotas do app | **Necessária para o uso diário local.** Exige regra no firewall e contornar o Docker, que no WSL em modo NAT não abre portas no IP da rede |
| **C. Servidor publicado** | O app usa o endereço HTTPS do ambiente publicado | **É o destino.** Depende da F12 e de resolver como um servidor na internet comanda o gateway que está no dojo |

Com a opção A, só o login e o anúncio passam pelo adb. O vídeo continua pelo Wi-Fi.

A opção B pede proposta própria, com o desenho do certificado e do firewall. **Sem B ou C, o celular na conta funciona só nesta máquina de desenvolvimento, e no dojo se usa a conexão direta.**

## 5. SenpAI Mobile (trilha Mobile)

Os itens continuam a numeração M1 a M5 do ADR 0016.

| Item | O que muda | Onde |
| --- | --- | --- |
| **M6. Pausa e volta** | Tratar `onPause` e `onResume`. Ao sair, o estado vira "pausada", e a tela deixa de dizer que está ativa. Ao voltar, a imagem retorna **com o mesmo usuário e senha**. Só "Parar" encerra a transmissão | `RtspCameraActivity.kt` |
| **M7. Anúncio** | Ao ligar, renovar a cada 15 s, pausar, voltar e desligar, chamar as rotas da seção 4.1. Se o IP mudar, anunciar o novo | `MainActivity.kt` (canal com o Flutter), `cliente_senpai.dart`, `rotas_senpai.dart` |
| **M8. Tela** | Mostrar "Pronta: escolha este celular no computador", "Em uso na luta", "Sem conexão com o SenpAI" ou "Entre na sua conta". Um botão "Conectar em outra conta" mostra IP, porta, usuário e senha em letras grandes, para digitar no computador sem sair do app | `RtspCameraActivity.kt` |
| **M9. Nome** | Nome do aparelho editável. O padrão é o modelo do celular, sem o nome da pessoa. O `camera_id` é um UUID criado na instalação, e não um identificador do aparelho | configurações do app |
| **M10. Senha fácil de digitar** | Senha de 12 caracteres sorteados, em 3 grupos de 4, sem os que se confundem (`0`/`O`, `1`/`l`/`I`). Continua nova a cada transmissão | `RtspServer.kt` |

- **Quem fala com a API é o lado Flutter,** que já guarda o token. A tela nativa só avisa as mudanças pelo canal. É preciso confirmar no aparelho que a renovação continua com a tela nativa por cima da Flutter. Se não continuar, a renovação passa para o Kotlin.
- **Sem conta ou sem servidor, a câmera funciona pela conexão direta** (seção 4.3). É o caso do celular emprestado.
- **Segundo plano fica de fora.** Manter a câmera ligada com o app fechado exigiria um serviço em primeiro plano com notificação, gastaria mais bateria e poderia filmar sem a pessoa perceber. Com esta proposta, ninguém precisa sair do app.

## 6. Decisões do responsável

Aprovadas em 2026-12-25, como recomendadas.

| # | Pergunta | Recomendação |
| --- | --- | --- |
| P1 | O celular aparece pela conta da pessoa? | **Sim.** Busca na rede não resolve a senha e não funciona com o servidor em contêiner ou publicado |
| P2 | Onde fica o endereço anunciado? | **Só na memória da API,** por até 45 s sem renovação |
| P3 | A renovação conta como uso da sessão do app? | **Sim.** Sem isso, a câmera cairia da lista após 60 min. O limite de 12 h continua |
| P4 | Como o celular alcança a API no teste? | **`adb reverse`** agora; HTTPS no Wi-Fi em proposta própria, logo depois |
| P5 | Conectar em câmera de outra pessoa ou câmera IP? | **Sim,** pela conexão direta (pedido do responsável em 2026-12-25) |
| P6 | Aceitar câmera sem usuário e senha? | **Sim,** com o aviso (pedido do responsável em 2026-12-25; no mesmo dia, ele dispensou a caixa de confirmação). O app continua sempre com senha |
| P7 | Aceitar `?` e parâmetros no caminho? | **Sim.** Sem isso, parte das câmeras IP não conecta |
| P8 | Guardar as câmeras IP do dojo para a próxima luta? | **Não agora.** Exigiria guardar a senha no banco e definir quem pode usá-las; pede proposta própria |
| P9 | Encurtar a senha do app para 12 caracteres? | **Sim.** É mais fácil de digitar, vale só para uma transmissão e só na rede local |

## 7. Etapas

Cada etapa tem issue, PR e aprovação próprios.

| Etapa | Repositório | Conteúdo | Depende de |
| --- | --- | --- | --- |
| **08e** | Senpai-MS | **Conexão direta:** adendo ao ADR 0016, validação sem senha e com `?`, campos separados na tela e mensagens de erro | P5 a P7 |
| **M6 e M10** | App | Pausa e volta sem trocar a senha; senha fácil de digitar | P9, para a M10 |
| **08f** | Senpai-MS | **Celular na conta, backend:** adendo ao ADR 0011, rotas, `camera_id` na fonte RTSP e `SENPAI_API_CLIENTE_MOBILE` no Compose, ligado por uma opção do `ligar.sh` | P1 a P4 |
| **M7 a M9** | App | Anúncio, tela e nome | contrato da 08f |
| **08g** | Senpai-MS | **Celular na conta, tela:** lista "Seus celulares" | 08f |
| **08h** | os dois | Teste com o celular real, do login à luta | 08g e M7 |
| **08i** | os dois | Acesso por HTTPS no Wi-Fi, com proposta própria | 08h |

**A 08e vem primeiro** porque resolve sozinha o celular emprestado e as câmeras IP, sem depender do app nem do acesso pelo Wi-Fi. A M6 também é útil sem o resto: com ela, sair do app não troca a senha.

## 8. Testes

- **Conexão direta (pytest e Vitest):** com usuário e senha; sem os dois; só com um deles (recusado); caminho com `?`; IP fora da rede, ainda recusado sem senha; endereço colado e separado nos campos; senha com símbolos.
- **Backend do celular na conta (pytest):** anúncio, renovação, vencimento, pausa e desligamento; câmera de outra conta; limite de 4; câmera em uso; sessão revogada; endereço fora da rede; modo móvel desligado. A matriz de autorização ganha as três rotas. Um teste confere que o endereço não aparece em respostas, logs nem auditoria.
- **Tela (Vitest):** lista vazia, pronta, pausada e em uso; câmera que some antes de começar; cada mensagem de erro.
- **App:** testes Flutter do anúncio com o `servidor_falso.dart` que já existe, e testes Kotlin da permanência da senha entre pausa e volta.
- **E2E local:** o celular falso com senha, uma segunda fonte falsa sem senha e o celular falso anunciado por um script com uma conta de demonstração.
- **Câmera IP real:** só se houver uma disponível. Sem ela, essa parte fica declarada como não testada.
- **Celular real (08h):** ligar a câmera e vê-la na lista; sair do app e voltar; bloquear a tela; trocar de Wi-Fi; parar no meio da luta.

**Aceite:**

1. com a conta já aberta nos dois lados, a pessoa liga a câmera, marca o celular e começa a luta sem copiar nem digitar nada;
2. a pessoa conecta o celular de outra com o usuário e a senha mostrados no app, sem que ele saia da tela;
3. a pessoa conecta uma fonte RTSP sem usuário e senha, só com o IP, a porta e o caminho.

## 9. Riscos e limites

- **O vídeo segue sem criptografia no Wi-Fi.** É o risco já aceito no ADR 0016, com o aviso na tela.
- **Câmera sem senha:** quem está na mesma rede já consegue vê-la, com ou sem o SenpAI. O sistema não cria essa exposição, mas também não a resolve; por isso o aviso.
- **Câmera de outra pessoa:** o SenpAI não tem como confirmar que o dono autorizou. Numa câmera sem senha, não há nem essa barreira. A declaração sobre terceiros continua exigida ao gravar.
- **Token do app roubado:** permitiria anunciar uma câmera falsa na conta da pessoa. A sessão pode ser revogada em Conta, e a câmera só entra na luta se a pessoa a marcar.
- **Queda no meio da luta:** continua sem reconexão automática (W6). O anúncio facilita uma proposta futura.
- **iPhone:** fica de fora, porque o app é só Android.

## 10. Rollback

- **Senpai-MS:** desligar `SENPAI_API_CLIENTE_MOBILE` faz a API recusar o anúncio do app, e a conexão direta continua funcionando. Para voltar a exigir senha, basta reverter o PR da 08e. Sem migração, reverter os PRs basta.
- **App:** sem as rotas no servidor, a câmera continua pela conexão direta.
