# Changelog

Todas as mudanças relevantes do sistema SenpAI ficam registradas aqui.
- **Formato:** [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
- **Numeração:** [SemVer 2.0](https://semver.org/lang/pt-BR/).
- **Regras de versionamento:** [docs/manual/05-versionamento.md](docs/manual/05-versionamento.md).

## [Não publicado]

### Segurança

- **Logs sem IP, identificadores e tokens (#266; LG1 a LG4):** o nginx do sistema e o do site deixam de gravar o log de acesso, onde iam os tokens dos links de e-mail e das URLs temporárias. Na API, a linha do uvicorn para cada WebSocket, com o IP e o caminho, é trocada por uma própria, com o modelo da rota. O gateway grava só avisos e erros; `ligar.sh --log-gateway` volta ao detalhe.
- **Porta HTTPS do app no Wi-Fi (F08-08i, #262; WF1 a WF5):** `ligar.sh --celular` abre a porta 8443 com um certificado deste computador e só com as rotas do app; o resto responde 404. O código do certificado aparece no fim, para conferir no app. Ligar sem a opção fecha a porta. É a única porta do SenpAI aberta na rede local.
- **Gateway RTSP fechado por padrão (F08-08b, #233; ADR 0016, B1, B5 e B6):** o MediaMTX só repassa para WebRTC, sem RTSP, RTMP, HLS, SRT, gravação, métricas nem interface web. O WHEP e a mídia ficam em `127.0.0.1`, salvo com `SENPAI_GATEWAY_IP`. Cada leitura e cada chamada à API de controle passam pelo gancho interno `POST /api/v1/interno/gateway/autorizar`, com um segredo novo a cada partida, comparado em tempo constante. A leitura pede um token HMAC de 15 min e confere de novo a transmissão, a conta e o vínculo de kendoca. Publicar no gateway é sempre recusado. O nginx responde 404 a `/api/v1/interno/`. O endereço e a senha da fonte não vão para o banco, os logs, a auditoria nem as respostas de erro.
- **Câmera liberada só no sistema (F08-06b, #225; V9):** o `Permissions-Policy` do nginx passa a ser definido por servidor, como a CSP. O sistema libera a câmera para a própria origem (`camera=(self)`), por causa da luta ao vivo; microfone, localização e pagamento continuam bloqueados. O site não muda (`camera=()`).
- **Reinício do MFA por usuário (MFA-2, #164, adendo do ADR 0010), backend:** `POST /api/v1/me/mfa/reiniciar` (a própria pessoa, com a senha e um código do aplicativo ou de recuperação), `POST /api/v1/admin/usuarios/{usuario_id}/mfa/reiniciar` (só o administrador da plataforma; recusa a própria conta e a de outro administrador) e `python -m senpai_backend admin reiniciar-mfa --email <e-mail>`. Apaga o segredo, dá como usados os códigos de recuperação, encerra as sessões e avisa a pessoa por e-mail; no próximo login ela configura o MFA de novo. Sem dispensa por usuário. Conta sem MFA ativo: 409 `mfa-nao-configurado`. Auditoria `identidade.mfa_reiniciado` e `plataforma.mfa_reiniciado`. Sem migração.
- **Reinício do MFA por usuário (MFA-2, #164), frontend:** em Conta, com o MFA ativo, o formulário "Reiniciar a verificação em duas etapas" (senha e código do aplicativo ou de recuperação); depois do reinício, a tela vai para a entrada com um aviso e o próximo acesso configura o MFA de novo. Na página de membros, o administrador da plataforma tem "Reiniciar a verificação" na conta ativa, com confirmação. O texto do erro `mfa-nao-configurado` passa a ser "A verificação em duas etapas não está ativa nesta conta.", que serve ao login e à administração.
- **MFA opcional em ambiente local (MFA-1, ADR 0010):** com `SENPAI_MFA_OBRIGATORIO=0`, a conta sem MFA ativado entra sem configurá-lo (etapa `concluido`, auditoria `identidade.login_sem_mfa`); a conta com MFA ativo continua verificando. A API recusa subir com 0 se `SENPAI_APP_URL` ou alguma origem não for local. Padrão 1, sem mudança fora dos testes locais. Sem migração.
- **Autenticação do cliente móvel (ADR 0011, trilha SenpAI Mobile A1):** com `SENPAI_API_CLIENTE_MOBILE=1` e `X-Senpai-Cliente: senpai-mobile`, o login e o MFA devolvem o token da sessão no corpo, sem cookie, e o app o envia por `Authorization: Bearer`. Mesma sessão, MFA e regras de expiração do navegador; desligado por padrão. Cookie e Bearer juntos: 400 `credencial-ambigua`. Sem migração.
- **Revisão de segurança do backend (F06-08a, #124):** [docs/F06-seguranca.md](docs/F06-seguranca.md), com ferramentas, dependências, análise estática, revisão manual e os achados pendentes S1 a S7.
- **Dependências com vulnerabilidades conhecidas:** `starlette` 0.52.1 → 1.10.0 (D1) e `setuptools` 78.1.0 → 84.1.0 (D2), nos lockfiles de referência e do CI. O `pillow`, o `filelock` e o `protobuf`, só no ambiente de referência, ficaram como risco aceito (D3).
- **Job de segurança no CI (D4):** `pip-audit` no lockfile da imagem, `bandit` e `npm audit`, com as ferramentas no lockfile próprio `requirements/seguranca-py311-linux.txt`.
- **Senhas vazadas (U3):** o cadastro e a recuperação de senha recusam (`senha-fraca`) as 46.146 senhas de 12 a 128 caracteres da lista do SecLists (MIT), conferida pelo SHA-256. `SENPAI_SENHAS_VAZADAS=0` desliga.
- **Limite de convites (U4):** 50 pendentes por dojo e 20 por hora por pessoa em cada dojo; acima disso, 429 `limite-convites`. Configurável por `SENPAI_CONVITES_PENDENTES_MAX` e `SENPAI_CONVITES_POR_HORA`.
- **Swagger (U5):** `/api/v1/docs` só liga com `SENPAI_API_DOCS=1`; o `openapi.json` continua servido.
- **Teste de autorização em massa (F06-08b, #126; V8 e V9):** cada operação do OpenAPI (78) é chamada por nove personas e comparada com a tabela versionada `apps/backend/tests/matriz_autorizacao.py`; uma operação nova sem linha na tabela faz o teste falhar. A matriz conferida está em [docs/F06-matriz-autorizacao.md](docs/F06-matriz-autorizacao.md), gerada da tabela.

### Removido

- **Auditoria do dojo para o gestor (#281, etapa 3b; AU2 e AV1):** saem a tela e a rota `GET /api/v1/dojos/{dojo_id}/auditoria`. Só o administrador consulta, pela auditoria da plataforma. O endereço antigo da tela o leva a ela, já filtrada; os registros continuam sendo gravados.
- **Inferência CUDA no motor (#83, ADR 0006):** o `services/ai-engine` não tem mais o carregador do YOLO26 (`pose.py`), a extra `cuda` (torch e ultralytics) nem a marca de teste `gpu`. A imagem Docker não tem mais torch nem CUDA e usa o lockfile do CI; saem `requirements/engine-py311-linux-cu126.txt` e `requirements/engine.in`. O Compose não reserva GPU nem monta os pesos; sai o volume do modelo do Kubernetes (`model-pvc.yaml`). As variáveis `SENPAI_MODEL_MANIFEST`, `YOLO_CONFIG_DIR` e `YOLO_OFFLINE` saem do `.env.example`.

### Alterado

- **Gateway com ICE também por TCP (F08-08c, #237; W8):** a porta 8189 do WebRTC aceita TCP, além do UDP, ainda só em `127.0.0.1`. O `tools/dev/ligar.sh --gateway` aceita `SENPAI_GATEWAY_REDES` do ambiente do processo, que prevalece sobre o `.env`.

- **Separador decimal pelo idioma (#189, D2):** tempos, durações, fps, pontuações, presença, cadência, o tamanho do modelo baixado e a exportação em Markdown usam vírgula em português e ponto em inglês e japonês. As casas e o arredondamento não mudam.

- **Aviso de privacidade no cadastro e no login (#189, D1):** o cadastro mostra as regras de privacidade que o sistema já cumpre (gravação combinada, menores com responsável, envio com o consentimento do dojo, sem treino de modelos sem autorização e isolamento por dojo); o login mostra a versão de uma linha. Não é um consentimento novo.

- **Baixa confiança no player (#187, ADR 0015, decisão 10):** o trecho do esqueleto com um ponto de confiança entre 0,20 e 0,50 sai tracejado; nesses quadros aparece o aviso "Baixa confiança em parte do esqueleto", e uma legenda explica a linha. A análise e o modelo não mudam.

- **Site v2.1 (#184, ADR 0015, decisão 9):**
  - páginas novas Tecnologia, Metodologia e Dojo, com navegação no cabeçalho; os números delas são exemplos rotulados;
  - cabeçalho fixo com o símbolo completo da marca;
  - abertura em duas colunas: marcador, botão "Começar agora" para o cadastro, e um celular com a ilustração de um dojo e um cartão de telemetria marcado como exemplo;
  - superfícies brancas, bordas e raios do handoff de design v2.1 no tema claro, e menu e bordas novos no escuro.

- **Identidade visual v2.0, parte b (#175, ADR 0015, decisão 8):** símbolo da marca (pincelada circular e shinai, sem o selo hanko) no cabeçalho do site e do sistema, com o "AI" do nome em Bambu; favicon novo, que se adapta ao tema escuro da aba.

- **Identidade visual v2.0, parte c (#175, ADR 0015, decisão 7):**
  - **Overlay do esqueleto:** Bambu Shinai com contorno escuro, com a espessura medida na tela. Antes, num vídeo maior que o player, a linha ficava com cerca de 1 px.
  - **Abertura do site:** "Seu Kendo, visto em detalhes.", com a assinatura "Evolua no seu tempo.". Título e assinatura também em inglês e japonês; o resto do site nesses idiomas continua em português.
  - **Ilustração do site:** no mesmo estilo do overlay.

- **Identidade visual v2.0, parte a (#175, ADR 0015):**
  - **Paleta:** Washi, Sumi, Índigo e Bambu nos dois temas do site e do sistema. O índigo (claro) e o Bambu Shinai (escuro) passam a ser a cor das ações; o Hanko fica para o AKA e para os erros.
  - **Contraste:** os tons do manual que falhavam em AA foram ajustados na mesma família. O teste confere 63 pares nos dois temas.
  - **Estados:** componente `Estado`, com cor, ícone e texto juntos. Já é usado no carregamento, na falha ao carregar e nos alertas.
  - **Fontes:** Sora 600 e 700 nos títulos (`@fontsource/sora` 5.3.1, OFL-1.1), com Noto Sans JP em japonês; algarismos de largura fixa em tabelas e datas.

- **Graduação em lista fechada (#173, ADR 0014):**
  - **Valores:** a graduação passa a ser um código, `sem`, `kyu6` a `kyu1` ou `dan1` a `dan10`. Nulo quer dizer "não informada". As telas mostram o nome em pt, en e ja.
  - **Quem atribui:** o gestor do dojo, para qualquer membro ativo, inclusive ele mesmo, e o administrador, na página de membros (`PUT /api/v1/dojos/{dojo_id}/membros/{usuario_id}/graduacao`).
  - **Conta sem dojo:** `admin graduacao`, pela linha de comando.
  - **Perfil:** a graduação aparece só para leitura, e o `PATCH /api/v1/me` recusa o campo com 422.
  - **Auditoria:** `membro.graduacao_alterada` e `plataforma.graduacao_alterada`, sem o valor.
  - **Migração `a24af0487aef`:** converte os textos reconhecíveis ("3º Dan", "1 kyu", "sem graduação") e deixa o resto nulo; a restrição `ck_usuario_graduacao` recusa outros valores. O downgrade devolve o nome em português.
- **Motor do navegador nos workspaces npm (F07-05a, #147; decisão DD3):** o `packages/browser-engine` passa a usar o `package-lock.json` da raiz, sem dependência nova. O job de CI do motor instala pela raiz, e o `npm run check` da raiz verifica também o motor.
- **Servidor de desenvolvimento do site (#144, em observação):** `optimizeDeps.include` em `apps/site/vite.config.ts`, para o Vite otimizar juntas, na partida, as dependências do site e do `@senpai/ui`. É um reforço contra a falha intermitente do teste E2E da homepage (`Invalid hook call`), que não se reproduziu sob controle; a issue continua aberta. O build não muda.
- **Usuário de banco da API (F06-04, #110):** o `senpai_api` conecta como `senpai_app`, sujeito ao RLS, e não recebe mais a senha do dono. O `/api/v1/ready` responde 503 `banco-usuario-dono` se a API estiver conectada como dona. Num ambiente já criado: aplique a revisão `57a81cceaa61`, defina `SENPAI_APP_DB_PASSWORD` e rode `python -m senpai_backend banco senha-app` (docs/SETUP.md, seção 14).
- **Papel `administrador` (F06-04, #110):** sai dos papéis de vínculo de dojo e passa a ser papel da plataforma (`administrador_plataforma`).
- **Cache das respostas da API (#108):** todas saem com `Cache-Control: no-store`; antes, só as de erro.
- **Nome do contêiner do banco (#98):** `senpai_db`, no lugar de `senpai-postgres-1`. Convenção `senpai_<função>` para os serviços contínuos. Num ambiente já criado, `docker compose … up -d postgres` recria o contêiner com o mesmo volume e os mesmos dados.
- **Nome do banco (#92):** `senpai_db` no Compose, no CI, no `.env.example` e na documentação; o usuário continua `senpai`. Num volume já existente, crie o banco `senpai_db` e rode `alembic upgrade head` (docs/SETUP.md, seção 13).
- **Referência PyTorch (#83):** o carregamento estrito do YOLO26 passa para `tools/model/torch_pose.py`, só em CPU e FP32 (decisão D1 da F04). As ferramentas `export_onnx.py`, `compare_onnx.py` e `make_ts_fixtures.py` passam a usá-lo. Os testes com o modelo real rodam em CPU em `tools/model/tests/test_torch_pose.py`.
- **Imagem do motor (#83):** o teste rápido (`smoke.py`) confere os pacotes e uma `pose.v1` sintética, sem modelo.
- **CI (#258):** o limite de tempo do job do backend passa de 20 para 30 minutos. Ele leva de 11 a 20 minutos, conforme a máquina do GitHub, e chegou a ser cancelado no limite.
- **CI (#81):** o merge no `main` passa a exigir também os jobs `browser-engine` e `ferramentas-modelo`, além do job Python.

### Corrigido

- **Treino com um trecho faltando no vídeo (#272; TR1 a TR3, adendo do ADR 0001):** a falta de mais de 1 s passa a ser tempo não medido, como na luta. Antes, o tempo em cena, a cadência, as repetições e o ritmo saíam errados. O intervalo entre golpes que atravessa a falta sai do ritmo. `training-analysis.v1` ganha o campo opcional `interruptions` (`senpai-schemas` 0.8.0), e a tela e o Markdown mostram o aviso. Sem falta, nada muda. Sem migração.
- **Trecho perdido ao trocar de janela durante o processamento de um vídeo (#270; VE1 a VE3):** com a página escondida, o vídeo seguia tocando sem ser lido, e o trecho ficava fora da análise, sem aviso. Agora o processamento pausa e, na volta, continua do último quadro. A tela pede para deixar a janela visível e diz quanto tempo ficou parado.
- **Motor parado ao abrir (#268; MT1 a MT4):** "Preparar o motor" agora desiste em 30 s, encerra o motor preso e oferece "Tentar de novo"; aos 10 s, avisa que está demorando. Antes, a tela podia esperar para sempre. Fechar um motor preso também deixa de esperar sem fim.
- **Aviso quando a imagem da câmera muda de tamanho (#264):** na luta ao vivo, se o celular gira, os quadros novos não entram na análise, e o cartão agora diz isso. Antes, eles eram descartados sem explicação. O aviso some quando a posição volta.
- **Player parado no fim do vídeo (#260):** quando a câmera caiu durante a luta, o vídeo acaba antes da análise. O player agora segue até o fim, só com o esqueleto, e a navegação funciona na luta inteira. Numa interrupção, aparece "Câmera sem imagem", e ninguém é desenhado.
- **Reconexão automática da câmera RTSP (#253; RC4 a RC9):** na luta ao vivo, a câmera que fica 5 s sem vídeo deixa de ser dada como perdida: a tela tenta reconectar por até 2 minutos, na mesma transmissão, e as outras câmeras seguem. O vídeo gravado dela termina na primeira queda, com aviso. Se a fonte saiu do gateway, a perda é na hora. Testada com o gateway, um celular falso e um celular real.
- **Vídeo gravado da câmera RTSP não era guardado (#253):** a API recusava os quadros por segundo informados pelo navegador, com casas demais. Agora vão com 3 casas.
- **Falsa interrupção no começo da luta ao vivo (#253):** o primeiro cálculo do motor, de cerca de 2 s, saía no resultado como falta de imagem da câmera. Agora ele é feito em "Preparar o motor", que demora um pouco mais.
- **Análise da luta com uma interrupção no meio (#252; RC1 a RC3):** quando faltam quadros por mais de 1 s, o fps passa a sair só dos trechos com imagem, e a falta conta como tempo sem pose. Antes, o fps médio caía e os instantes dos golpes saíam errados, também na análise fundida. Sem interrupção, o resultado não muda. O resultado diz de quando a quando a câmera ficou sem imagem e marca, sem mudar o veredito, os golpes até 0,5 s depois da volta: `match-analysis.v1` e `fused-match-analysis.v1` ganham o campo opcional `interruptions` (`senpai-schemas` 0.7.0). Sem migração.
- **Luta ao vivo com a janela escondida (#250; J1 a J5):** a captura parava, sem aviso, com a janela coberta, minimizada ou atrás de outra aba. Agora os quadros são lidos direto da câmera, e a luta continua, com menos quadros calculados. Na volta, a tela diz por quanto tempo a janela ficou escondida. O instante do quadro passa a ser o da leitura, também nas webcams. Num navegador sem `MediaStreamTrackProcessor`, a captura ainda para, e o aviso diz isso.
- **Aviso de câmera RTSP perdida em cerca de 5 s (#247; Q1 a Q4):** na luta ao vivo, a tela confere a cada segundo se o vídeo continua chegando. Com 2 s sem vídeo, o cartão mostra, sobre a imagem, "Sem sinal da câmera", que some se ele voltar; com 5 s, a câmera é dada como perdida. Antes, o aviso levava de 10 a 12 s. Sem reconexão automática.
- **Transação gravada antes da resposta (#239):** o commit da transação de cada requisição roda antes de a resposta sair. Antes, rodava depois: a chamada seguinte do cliente podia chegar antes de a sessão do login ser gravada e receber 401, e uma falha no commit aparecia como sucesso. Era a causa das falhas intermitentes do E2E (#235), e a repetição do clique em `conta.spec.ts` sai. Sem migração.
- **Procurar câmeras de novo na luta ao vivo (#244):** depois da primeira busca, o botão continua na tela, sem precisar recarregar. As câmeras marcadas são mantidas; a desconectada sai da lista e deixa de contar no limite de 4.
- **Mensagem errada quando a câmera RTSP não conecta (#244):** a senha recusada ou a câmera sem resposta apareciam como "O gateway não respondeu". Agora há uma mensagem para o gateway fora do ar, outra para a câmera que recusou ou não respondeu e outra para a câmera conectada sem imagem.
- **Duração dos vídeos WebM na grade (#228):** o WebM gravado pelo `MediaRecorder` (os vídeos da luta ao vivo e os sintéticos do E2E) chega sem a duração no cabeçalho. A grade agora salta ao fim do vídeo para o navegador medir a duração, guarda o valor e volta ao zero; antes, a linha do tempo ficava em 0 s, e "Ver nos vídeos" não andava. Vídeos com a duração no cabeçalho não mudam.
- **E2E do motor (#227):** o seletor "Quadro seguinte" casava também o botão da grade, e o teste do painel esperava a contagem e o texto de antes da #194. Só o teste muda.
- **Outro ângulo no treino e painel com ângulos sem análise (#213, correção da F08-03):** o treino volta a aceitar outros ângulos, com até 4 vídeos por sessão, como a luta (D1 revista). Com `sem_substituidas`, o histórico só deixa de fora as sessões com análises de 2 ou mais vídeos diferentes (D3 revista); a luta com um ângulo sem análise (EE11) volta ao painel. O texto de `limite-videos` passa a ser "A sessão já tem o máximo de 4 vídeos". Sem migração.
- **Exclusão de conta sem MFA ativo (#204):** o código da reautenticação (exclusão da conta, exclusão do menor pelo responsável e reinício do MFA) só vale com o MFA ativado. Antes, uma conta sem MFA ativo recebia 500 com um código de 6 dígitos, e o código de um segredo configurado e não ativado era aceito. Agora as duas respondem 403 `reautenticacao-invalida`. Só acontecia com `SENPAI_MFA_OBRIGATORIO=0`, em ambiente local. Sem mudança de contrato nem migração.
- **Página do histórico pulando análises (F07-07a, #154):** com `antes` e `antes_id`, duas análises do mesmo instante não se perdem entre uma página e a seguinte. Só com `antes`, o corte continua o antigo.
- **API travando com muitas requisições simultâneas (achado C1, #131):** a sessão completa deixa de travar a linha da sessão durante a requisição (X1). O último uso é gravado no máximo a cada 60 s, sem esperar (X2), e uma revogação vale a partir da requisição seguinte (X3). No máximo `SENPAI_API_CONEXOES_DB` requisições (padrão 20) usam o banco ao mesmo tempo, com pool do mesmo tamanho; as outras esperam sem ocupar thread e, depois de 10 s, recebem 503 `servidor-ocupado` com `Retry-After` (X4). Um pool esgotado também responde 503, e não 500 (X5). Variável nova no `.env.example` e no Compose. Sem dependência nova nem migração.
- **Perda do dispositivo WebGPU durante a inferência (F04-04, #73):** a inferência em andamento falha com o motivo, e o motor passa para a CPU no quadro seguinte. Antes, ela podia nunca terminar, e a CPU não processava nenhum quadro.

### Adicionado

- **Perfis novos, telas (#281, etapa 4c-2; PN1 a PN10):** em "Perfis de usuários", o administrador cria, renomeia, ajusta e exclui perfis a partir de Sensei ou Gestor. Convites e Membros passam a escolher o perfil, e o nome dele aparece nas telas. "Sensei" substitui "Professor" nos textos. No servidor, o gestor de perfil reduzido não revoga nem substitui o convite pendente de quem teria mais permissões. Sem migração nem rota nova.
- **Perfis novos, servidor (#281, etapa 4c-1; PD1 a PD10, adendo do ADR 0010):** o administrador pode criar perfis a partir de Sensei ou Gestor, com menos permissões, e renomear ou excluir os que criou. O convite e a troca de vínculo aceitam o perfil, e `GET /dojos/{id}/perfis` lista os que a pessoa pode atribuir. Quem tem um perfil derivado não dá a ninguém uma permissão que não tem, e só o Gestor original conta como gestor do dojo. Nada muda até alguém criar um perfil. Migração `f1c8a47d3e90`. 
- **Permissões do Sensei e do Gestor, telas (#281, etapa 4b-2; PT1 a PT9):** "Perfis de usuários" ganha interruptores nas permissões configuráveis do Sensei e do Gestor, com confirmação, resumo do que está desligado e aviso das dependências. O menu e as telas passam a esconder o que a pessoa não pode fazer. A auditoria mostra de qual perfil é cada mudança. Sem migração nem rota nova.
- **Permissões do Sensei e do Gestor, servidor (#281, etapa 4b-1; PC1 a PC12, adendo do ADR 0010):** o administrador pode desligar e religar, para todos os dojos, permissões que o Sensei e o Gestor já têm, por `GET /admin/perfis` e `PUT /admin/perfis/{id}/permissoes/{permissao}`. Tudo começa ligado, então nada muda até alguém desligar. Toda mudança vai para a auditoria. Migração `d3a9f6b27c14`. A tela vem na etapa 4b-2.
- **Perfis de usuários, consulta (#281, etapa 4a; PU1 a PU6):** "Perfis de usuários" em "Administração", só para o administrador, com o que cada perfil pode fazer. Só leitura; nenhuma permissão muda.
- **Auditoria da plataforma, telas (#281, etapa 3b; AU1 a AU9 e AV1 a AV7):** "Auditoria" em "Administração", só para o administrador, com os registros de todos os dojos, nomes, filtros por período, grupo, ação e dojo, e "Ver na auditoria" em cada conta.
- **Celular confiável, servidor (#287; proposta A6; C1 a C4 e CF1 a CF6, adendo do ADR 0011):** num celular registrado, o app entra com a senha e a digital por 30 dias, no lugar do código do autenticador. Rotas `/api/v1/me/celulares` e `/api/v1/auth/mfa/celular`, até 3 celulares por conta, com aviso por e-mail. Redefinir a senha, reiniciar o MFA, suspender a conta ou pedir a exclusão remove todos. Migração `c4e8b2d95f17`. A tela em "Conta" fica para a parte 2.
- **Auditoria da plataforma, backend (#281, etapa 3a; AU1 a AU9, adendo do ADR 0010):** `GET /api/v1/admin/auditoria`, só para o administrador, com os registros de todos os dojos e os sem dojo, o nome de quem fez, filtros por período, grupo de ações, ação, dojo e pessoa, e páginas. Sem e-mail. Cada consulta fica registrada. Migração `a6d1f8c37e25`: função `app.auditoria_da_plataforma` e índice por data, sem alterar registros. Ainda sem tela.
- **Lista de contas, telas (#281, etapa 2b; CV1 a CV8):** "Contas" em "Administração". O administrador vê todas as contas da plataforma, com busca, filtros e as ações de suspender, reativar e reiniciar a verificação em duas etapas. O gestor vê as do próprio dojo, só para consulta. Em tela estreita, cada conta vira um cartão.
- **Lista de contas, backend (#281, etapa 2a; CT1 a CT8, adendo do ADR 0010):** `GET /api/v1/admin/contas`, só para o administrador da plataforma, com busca, filtros por situação, dojo e "sem dojo" e páginas; `GET /api/v1/dojos/{dojo_id}/contas`, para o gestor e o administrador, com o e-mail dos membros adultos. O e-mail do menor sai mascarado para o administrador e não sai para o gestor. Cada consulta fica na auditoria. Sem migração.
- **Endereço `127.0.0.1` leva a `localhost` no ambiente local (#283):** o sistema do Compose (8091) aberto por `127.0.0.1` redireciona a página para `localhost`, a origem que a API aceita. Antes, o acesso falhava com "O pedido veio de um endereço não autorizado". As origens aceitas pela API não mudam.
- **Menu por grupos e papéis (#281, etapa 1; ME1 a ME8):** o menu lateral passa a ter "Análise", "Treinamento do Modelo", "Conta", "Desempenho do Dojo" (ou "Meu acompanhamento", para o kendoca) e "Administração", no lugar das abas de "Dojo" e "Conta". "Laboratório" passa a se chamar "Treinamento de IA", e o motor de análise fica só para o administrador. Em tela estreita, o menu começa recolhido. Trocar de dojo numa tela de nova luta, luta ao vivo ou novo treino mantém a tela. Os endereços não mudam.
- **Tela do laboratório de IA (F09-02b, #278; LD1 a LD7):** item "Laboratório" no menu do administrador da plataforma. Cadastra canais e gravações próprias, registra, aplica e retira licenças, registra vídeos pelo hash calculado no navegador (até 1 GB, sem enviar o arquivo) e mostra por que cada um pode ou não treinar. Baixa o manifesto em JSON. Sem dependência nova.
- **Laboratório de IA, fontes, licenças e vídeos (F09-02a, #278; LC1 a LC7), backend:** rotas em `/api/v1/admin/laboratorio`, só para o administrador da plataforma. Cada vídeo é registrado pelo hash, sem enviar o arquivo, e volta com `pode_treinar` e os motivos, calculados na hora. Retirar uma licença bloqueia os vídeos dela; um vídeo bloqueado do legado (#7) pede confirmação própria. O manifesto sai sem nome nem endereço do canal. **Migração** `e3b7c5a90d42`: três tabelas com RLS; o downgrade recusa se houver fontes.
- **Lista "Seus celulares" na luta ao vivo (F08-08g, #258; GG1 a GG4):** a pessoa marca o próprio celular, anunciado pelo app SenpAI Camera, e começa sem digitar o endereço. Um celular marcado que pausa ou some bloqueia o começo, com aviso. Sem o gateway ou com o app desligado no servidor (`app-desligado`), a lista não aparece. Nenhum celular real aparece até a parte do app (M7 a M9).
- **Celular na conta, backend (F08-08f, #256; P1 a P4 e CC1 a CC4):** rotas `/api/v1/me/cameras`, em que o app SenpAI Camera anuncia o celular (nome, estado, IP e porta) e o renova a cada 15 s, e a lista das câmeras da própria conta, sem o endereço. `PUT .../fonte-rtsp` aceita `camera_id` no lugar do endereço, e a reconexão segue o celular que voltou com outro IP. O endereço fica só na memória da API. Códigos `so-no-app`, `limite-cameras`, `camera-pausada` e `camera-em-uso`. `ligar.sh --celular` aceita o app no ambiente local. Ainda sem tela e sem a parte do app; sem migração.
- **Conexão direta com outra câmera RTSP (F08-08e, #244; P5 a P8; adendo ao ADR 0016):** na luta ao vivo, "Outra câmera (RTSP)" troca o endereço único por campos de nome, IP, porta, caminho, usuário e senha. Um endereço colado é separado nos campos, e os símbolos da senha são codificados pela tela. Usuário e senha são opcionais, os dois ou nenhum. O caminho aceita `?` e parâmetros. "Procurar câmeras" passa a "Procurar câmeras deste computador". Sem migração e sem mudança nas rotas.
- **Ferramenta de medição da fonte RTSP (F08-08d, #241; N1 a N7), só para desenvolvimento:** `tools/dev/medir-celular.mjs` mede, com um celular real, o atraso de ponta a ponta, os quadros, as perdas e as quedas da luta ao vivo, sem guardar imagem, endereço nem senha. O produto não muda. Medição de 2026-12-25 com um Motorola Edge 50 Pro: atraso de cerca de 150 ms até o navegador e 29 quadros por segundo, estáveis por 20 min; as condições e os limites estão no [F08-streaming-multicamera.md](docs/F08-streaming-multicamera.md).
- **Celular ou câmera IP na luta ao vivo (F08-08c, #237; W1 a W10), frontend:** "Adicionar celular ou câmera IP" recebe o endereço RTSP do app SenpAI Camera, num campo de texto visível, e a fonte entra no limite de 4 câmeras. Ao começar, a tela cadastra a fonte no gateway, recebe o vídeo por WHEP (`analise/whep.ts`, sem dependência nova) e usa o mesmo motor, a mesma transmissão e a mesma gravação das câmeras do navegador; o instante de cada quadro é a chegada ao navegador. Sem prévia antes de começar e sem reconexão automática: se a conexão cair, o cartão avisa e só essa câmera para. O cartão e o cadastro avisam que o vídeo passa sem criptografia pelo Wi-Fi. `tools/dev/celular-falso.sh` sobe um celular falso (MediaMTX com ffmpeg, só para desenvolvimento) para o E2E local, que no CI é pulado.
- **Fonte RTSP pelo gateway (F08-08b, #233; ADR 0016, B1 a B12), backend e Compose:** serviço `gateway` (MediaMTX 1.23.0, MIT, imagem por digest) no perfil `stream`, ligado por `tools/dev/ligar.sh --gateway`. Rotas `PUT`, `DELETE` e `POST .../token` em `/api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp`, com as regras da transmissão: cadastram ou trocam o endereço `rtsp://usuario:senha@IP:porta/caminho` do celular ou da câmera IP, renovam o token de leitura e tiram a fonte. O IP precisa estar numa rede de `SENPAI_GATEWAY_REDES`; sem essa variável, o recurso fica desligado. O fim, o cancelamento e a falha da transmissão apagam o caminho, e uma limpeza a cada 60 s apaga os vencidos (2 h). Códigos novos: `422 endereco-recusado`, `503 gateway-indisponivel` e `409 fonte-ausente`. Auditoria `transmissao.fonte_rtsp`, sem o endereço. Sem a tela (F08-08c), sem migração e sem dependência nova.
- **Luta ao vivo (F08-06b, #225), frontend:** a tela `dojo/:dojoId/lutas/ao-vivo` ("Luta ao vivo", só o kendoca com o consentimento de serviço vigente) usa até 4 câmeras do navegador (webcam, USB, câmera virtual do OBS). Cada câmera tem o próprio motor de pose num worker, com o modelo baixado uma vez; na CPU, no máximo metade dos núcleos, e as câmeras a mais dividem um motor, com aviso (V3). Os pontos vão pela transmissão da F08-06a, com troca de relógio, lotes de 500 ms ou 30 quadros, até 300 quadros sem confirmação e reconexão (V4 e V5). A gravação em WebM é opcional, com a declaração sobre terceiros (V6). A tela mostra, por câmera, a situação, os quadros aceitos, as perdas, o fps, o modo e a latência medida no servidor (V8). "Parar" cria as poses, pede a análise de cada câmera e abre o resultado com a grade; "Cancelar" apaga tudo, com confirmação (V7). Sem mudança no backend, no contrato, no modelo ou nas regras de Kendo.
- **Transmissão ao vivo dos pontos de cada câmera (F08-06a, #223), backend:**
  - **HTTP:** `POST /api/v1/dojos/{id}/sessoes/{sessao_id}/transmissoes` abre a transmissão (L3 e L4):
    - só o titular, com os pesos configurados e o consentimento de serviço vigente;
    - até 4 abertas por sessão; acima disso, 409 `limite-transmissoes`.

    `GET /api/v1/dojos/{id}/transmissoes/{id}` mostra a situação e as métricas (L7). `POST .../cancelar` apaga os quadros recebidos; numa transmissão já encerrada, responde 409 `transmissao-encerrada`.
  - **WebSocket** `/api/v1/ws/transmissoes/{id}?dojo_id=...`:
    - recebe lotes numerados de quadros `pose.v1`, validados como no envio do arquivo;
    - quadros repetidos depois de uma reconexão são ignorados;
    - confirma o último quadro aceito;
    - faz a troca de relógio (L5), dá o estado para retomar, conclui e cancela.

    Quadro inválido encerra a transmissão como `falhou`. Dez minutos sem mensagem fecham a conexão.
  - **Fim (L2, L6 e L8):** os pedaços guardados viram a pose pelo mesmo caminho do envio do arquivo. Com o vídeo gravado junto, a pose aponta o vídeo, e o deslocamento dele passa a ser a diferença de início para a primeira câmera da sessão.
  - **Limpeza:** abandona as transmissões paradas há mais de 10 minutos e apaga os pedaços.
  - **Dados do titular:** a exclusão da conta apaga as transmissões e os pedaços; a exportação traz `transmissoes.json`.
  - **Migração `4c7a2e9d1b58`:**
    - tabela `transmissao`, com RLS por dojo;
    - `app.arquivos_do_titular` e `app.excluir_titular` atualizadas;
    - o downgrade recusa enquanto houver transmissões.

  Sem a tela (F08-06b). Nenhuma regra de Kendo muda.
- **Análise fundida dos ângulos da luta (F08-05b, #221), tela, histórico, painel e E2E:**
  - **Grade da luta (R1 e R3):** com 2 ou mais ângulos com análise vigente, o titular pede "Analisar a luta com todos os ângulos" e acompanha a tarefa; a grade mostra o link para a fundida vigente e avisa quando ela não reflete mais a grade (outra análise vigente ou outro deslocamento salvo), com "Analisar de novo" para o titular.
  - **Tela do resultado fundido (R2):** "Resultado da luta com N ângulos", golpes por lado e veredito (sem placar), os ângulos usados com o deslocamento e o link de cada análise, e cada golpe com o veredito, o quórum ("V de N ângulos confirmaram; quórum Q"), os motivos traduzidos, as médias dos pilares e, num bloco recolhido, o que cada ângulo viu. "Ver nos vídeos" leva a linha do tempo da grade ao instante do golpe. Sem player de esqueleto, exportação nem revisão dos golpes fundidos (R5).
  - **Histórico e painel (R4):** o histórico lista a fundida ("Luta com N ângulos de …"), com a contagem por lado pelo `attacker_id` de cada golpe fundido. No painel, a luta de vários ângulos conta uma vez, pela fundida vigente; sem fundida, continua fora. Parâmetro novo `tipo=luta|treino` no histórico (luta junta a de um ângulo e a fundida), usado pelo filtro da lista; `esquema` continua aceito e passa a aceitar a fundida. O item do histórico ganha `angulos` (só na fundida).
  - **E2E (E1):** os dois ângulos da luta com vídeo recebem pela API os pontos da luta sintética do ai-engine (`apps/frontend/e2e/luta_sintetica.py`) e são analisados; a fusão é pedida e lida pela tela, e o histórico e o painel são conferidos.
  - Teste novo da recusa do downgrade da migração `9b4d2f6e8a31` com análise fundida ou tarefa de fusão gravada. Sem migração nova. Nenhuma regra de Kendo, quórum, janela, intervalo ou limiar muda.
- **Análise fundida dos ângulos da luta (F08-05a, #219), backend:** `POST /api/v1/dojos/{id}/sessoes/{sessao_id}/analise-fundida` (só o titular, com `Idempotency-Key`; 409 `sessao-nao-e-luta` e `angulos-insuficientes`) pede a fusão dos vídeos com análise vigente (F2), com o perfil pedido (padrão `normal`), cujo nome escolhe também o quórum e o limiar da fusão (F7). A tarefa guarda a análise, a pose, o deslocamento e a troca de lados de cada vídeo no momento do pedido (F3). O trabalhador analisa cada ângulo de novo e funde os golpes com `fusion.match` (F4): os golpes detectados, no tempo comum, disparam a fusão do modo explícito, e um golpe a menos de 666 ms da última fusão é absorvido por ela, de qualquer lado, como no legado ao vivo. Esquema novo `fused-match-analysis.v1` (F5); o `match-analysis.v1` não muda. Pedir de novo cria uma análise que aponta a anterior. Sem eventos nem avaliações (F6). A saída da tarefa passa a aceitar `pose_id` nulo, e o título do problema `sessao-nao-e-luta` fica genérico. O histórico deixa a análise fundida de fora até a F08-05b; a tela do resultado mostra o aviso de formato ainda não lido. Migração `9b4d2f6e8a31`: `ck_analise_esquema` aceita o esquema novo; o downgrade recusa enquanto houver análise ou tarefa de fusão. Nenhuma regra de Kendo, quórum, janela, intervalo ou limiar muda.
- **Análise por ângulo da luta (F08-04b, #217):** o detalhe da sessão lista as análises da sessão (`analises`, com o vídeo, a pose, `substitui_id` e `lados_invertidos`), com a mesma autorização. Na grade da luta, cada vídeo mostra a sua análise vigente, a mais recente que nenhuma correção substituiu (A3), com os lados de Aka e Shiro, o link para a análise e, para o titular, a correção daquele vídeo. O titular analisa um ângulo sem análise: escolhe de novo o arquivo, conferido pelo SHA-256 com o vídeo enviado (A1), a pose roda no navegador, e os pontos vão para a API ligados ao vídeo. Logo depois de adicionar um ângulo, a tela oferece analisá-lo com o mesmo arquivo (A4). Só na luta (A2). Sem migração; nenhuma regra de Kendo, modelo ou parâmetro muda.
- **Sincronia dos vídeos na grade (F08-04a, #215), frontend:** os vídeos da sessão tocam juntos numa linha do tempo comum, cada um em `t − deslocamento`, e o vídeo que se afasta mais de 100 ms é reposicionado (S2). Os controles do navegador dão lugar a controles comuns: tocar e pausar, uma linha do tempo e avançar ou voltar 1 quadro. O vídeo fora do seu trecho fica parado, com aviso. O titular ajusta o deslocamento de cada vídeo (botões de −1 s a +1 s, ou um campo em ms), salva (`PATCH /videos/{id}`) ou desfaz; quem tem o compartilhamento só vê. "Adicionar outro ângulo" some quando a sessão chega a 4 vídeos. A data da gravação ainda não é lida do arquivo (S3). Sem mudança no backend.
- **Sessão com vários vídeos (F08-03, #211), backend:** a sessão de luta aceita até 4 vídeos, um por câmera, e o treino 1 (D1; revista na #213: 4 também no treino); o vídeo expirado não conta, o descartado conta, e um vídeo a mais responde 409 `limite-videos`, com a sessão travada durante a criação. Cada vídeo guarda `deslocamento_ms` (padrão 0, entre −600.000 e 600.000) e `gravado_em` (informada pelo navegador, não conferida); `POST .../sessoes/{id}/videos` aceita os dois, e `PATCH /api/v1/dojos/{id}/videos/{video_id}` muda o deslocamento (só o titular; auditoria `video.deslocamento_alterado`). Sem coluna de lado por vídeo: a correção de Aka e Shiro já vale por análise (D2). Com `sem_substituidas`, o histórico deixa de fora as análises de sessões com 2 ou mais vídeos enviados, para o painel não contar a mesma luta uma vez por câmera (D3; revista na #213: só vídeos com análise). Migração `7f3a9c2e5b18`: colunas `video.deslocamento_ms` e `video.gravado_em`, com a restrição do deslocamento; o downgrade apaga as colunas e os valores gravados.
- **Fusão entre câmeras (F08-02, #209):** `services/ai-engine/fusion`, com o porte fiel do `MultiCameraFusionEngine` e do texto do diagnóstico do legado (diferencial com tolerância 0, achados MC1 a MC7 preservados) e o modo explícito das decisões FU1 a FU6: tempo em ms com fps e deslocamento por câmera, só pontos observados, veredito VALIDO, INVALIDO ou INCONCLUSIVO por câmera e no conjunto pelo quórum, técnica pela maioria e `pillars_valid` em vez de `is_ippon`. Quórum, janela, intervalo e limiares iguais aos do legado. Ainda sem uso pelo backend (F08-05). `detect_strikes_measured` ganha o parâmetro `velocity_threshold` (padrão 0,025, sem mudança para quem já o usa).
- **Lado do kendoca na luta (#194), interface:** a nova luta pergunta o lado (Aka, Shiro ou "Não sei", o padrão). O resultado da luta mostra o lado; o titular o muda ali, e quem tem o compartilhamento só lê. O painel de desempenho conta só os golpes do lado do kendoca quando ele é conhecido, soma os dois lados quando não é, diz quantas lutas entraram de cada jeito e não conta de novo a análise substituída por uma correção de Aka e Shiro. A descrição de cada barra usa o nome curto do lado ("como Aka"), e o titular vê o lado salvo só na própria escolha, sem a linha repetida de quem só lê.
- **Lado do kendoca na luta (#194), backend:** a sessão de luta guarda se o kendoca é Aka ou Shiro (`lado`; nulo quer dizer "não sei"). `POST /api/v1/dojos/{id}/sessoes` aceita `lado` (só na luta; no treino, 422 `entrada-invalida`), e as respostas de sessão o devolvem. `PATCH /api/v1/dojos/{id}/sessoes/{sessao_id}` muda o lado; só o titular, com a auditoria `sessao.lado_alterado`; no treino, 409 `sessao-nao-e-luta`. O histórico traz `lado` e `contagem_por_lado` (golpes por veredito de cada lado, contados pelo `attacker_id` do documento; o `counts` não muda) e aceita `sem_substituidas=true`, que deixa de fora a análise substituída por uma correção de Aka e Shiro. Nenhuma regra de Kendo muda. Migração `5d8e2b7c4a19`: coluna `sessao_analise.lado`, com as restrições de valor e de "só na luta"; o downgrade apaga a coluna e os lados gravados.
- **Ligar e desligar o sistema local (#177):** `tools/dev/ligar.sh` (Docker Desktop, banco, migrações pendentes, API, trabalhador, site e sistema, com a conferência do `/ready`; opções `--construir` e `--sem-mfa`) e `tools/dev/desligar.sh` (remove os contêineres e mantém os dados). Passo a passo da primeira vez e do dia a dia no manual, seção 4.4.
- **Provedor real da IA da preparação física (ADR 0013, [Senpai_Mobile_Android#4](https://github.com/eduardozim/Senpai_Mobile_Android/issues/4), trilha A4b):** `SENPAI_LLM_PROVEDOR=anthropic` chama a API do Claude com o SDK oficial `anthropic` (extra opcional `[ia]` do backend, instalado na imagem da API pelo novo `requirements/imagem-py311-linux.txt`; fica fora do ambiente de testes e do lockfile do CI, para o `TestClient` não trocar o `httpx` pelo `httpx2` que o SDK traz). Modelo `claude-opus-5-5` (`SENPAI_LLM_MODELO`), esforço `medium` (`SENPAI_LLM_ESFORCO`), saída estruturada no contrato v1 e fallback no servidor em caso de recusa; a validação do servidor continua igual. Falhas da API viram passageiras (fila) ou `ia-resposta-invalida`. Teto global `SENPAI_LLM_LIMITE_GLOBAL_DIA` (padrão 30 tarefas de IA por dia, de todas as pessoas; acima, 503 `ia-indisponivel`), pela função `app.contar_tarefas_ia` (migração `8c2e5a1f9d34`). `SENPAI_AMBIENTE=producao` recusa o provedor `falso`. A reserva de uma tarefa de IA passa a 6 min. O log guarda só tokens, tempo e `request_id`. Desligado por padrão: o `anthropic` gera custo e precisa de credencial (`ant auth login` ou `ANTHROPIC_API_KEY`).
- **IA da preparação física do app SenpAI Mobile (ADR 0013, [Senpai_Mobile_Android#3](https://github.com/eduardozim/Senpai_Mobile_Android/issues/3), trilha A3 + A4):** tarefas de IA da conta na fila existente, `ia-ficha` (`POST /api/v1/me/preparacao/ia/fichas`) e `ia-leitura` (`POST .../ia/leituras`), com `Idempotency-Key`, até 3 abertas por pessoa, acompanhadas por `GET /api/v1/me/tarefas/{id}` e canceladas por `POST .../cancelar`; e fotos de ficha (`POST /api/v1/me/preparacao/fotos` e `.../concluir`), JPEG, PNG ou WebP, até `SENPAI_PREPARACAO_FOTO_MAX_MB` (padrão 8), apagadas depois da leitura. O provedor é um adaptador escolhido por `SENPAI_LLM_PROVEDOR`: vazio desliga a IA (503 `ia-indisponivel`), e por enquanto só há o `falso`, sem rede e sem custo. O servidor confere a resposta da IA contra o contrato v1 e o catálogo (`ia-resposta-invalida`) e confere o consentimento `preparacao-ia` de novo antes de chamar o provedor. A limpeza apaga as fotos paradas e os resultados com mais de 24 h. Entram na exportação e saem na exclusão da conta. Migração `6b1f3e8a2c47`: tipos de tarefa novos, coluna `tarefa.resultado` e tabela `preparacao_foto` (RLS pelo dono); o downgrade recusa enquanto houver esses dados. O título do problema `consentimento-ausente` passa a ser genérico.
- **Preparação física do app SenpAI Mobile (ADR 0012, [Senpai_Mobile_Android#2](https://github.com/eduardozim/Senpai_Mobile_Android/issues/2), trilha A2):** consentimento pessoal, fora de dojo, para a finalidade `preparacao-ia` (`GET`, `POST` e `DELETE /api/v1/me/consentimentos`), com o termo em `GET /api/v1/termos` e versão própria; e backup na nuvem do documento `senpai.treino` do app (`GET /api/v1/me/preparacao/backup`, `GET .../backup/versao` e `PUT .../backup`), um por usuário, com `ETag` e `If-Match` ou `If-None-Match: *` (412 `versao-divergente`, 428 `versao-ausente`), até `SENPAI_PREPARACAO_BACKUP_MAX_MB` (padrão 5). Só a própria pessoa lê e grava (RLS); o menor ainda não concede nem grava (403 `consentimento-do-responsavel`). Os dois entram na exportação de dados e saem na exclusão da conta. Migração `4e8a1c7d2b95`: `consentimento.dojo_id` passa a aceitar nulo só para as finalidades pessoais, e entra a tabela `preparacao_backup`; o downgrade recusa enquanto houver esses dados.
- **Manual de uso, guia administrativo e relatório de aceite da F07 (F07-08c, #162; decisões HH8 a HH10):** `docs/manual/07-uso-do-sistema.md`, por papel e sem capturas de tela; `docs/manual/08-guia-administrativo.md`, remetendo ao SETUP; `docs/F07-relatorio-aceite.md`, com as evidências e as pendências.
- **E2E completos e no CI (F07-08b, #162; decisões HH6 e HH7):** matriz fluxo × teste (AC-03) em `docs/F07-frontend.md`; E2E dos estados de falha (API indisponível, sessão revogada, 429 e conta suspensa) e fumaça do nginx (`e2e/nginx.spec.ts`: cabeçalhos, cache, configuração e API na mesma origem). Job `E2E (Compose e Playwright)` no CI, com o Compose no runner, o motor pulado sem o modelo e o relatório como artefato por 7 dias; não obrigatório no merge até 5 execuções verdes seguidas. O preparo do E2E para se a API estiver com o MFA opcional. Sem dependência nova.
- **Site e sistema no Compose (F07-08a, #162; decisões HH2 a HH5):** imagens `senpai_site` e `senpai_web` (build Node e nginx fixados por digest), no perfil novo `web` (portas `127.0.0.1:8090` e `8091`), com cabeçalhos de segurança, `config.json` por volume e, no sistema, `/api` e o WebSocket encaminhados à API na mesma origem. A análise fica indisponível nesse sistema até a #5. Variáveis novas no `.env.example`: `SENPAI_SITE_PORT`, `SENPAI_WEB_PORT`, `SENPAI_SITE_CONFIG`, `SENPAI_SITE_AMBIENTES` e `SENPAI_WEB_CONFIG`.
- **Administração da plataforma no sistema (F07-07d, #154; decisões FF8 e GG1 a GG8):**
  - item "Administração" no menu, só para o administrador; `/admin/dojos` com os dojos da plataforma (metadados e contagens, páginas de 50) e "Criar dojo", com o e-mail do primeiro gestor e confirmação;
  - na página de membros, só para o administrador: a situação da conta que não está ativa, "Suspender a conta" (motivo da lista fechada, com confirmação) e "Reativar a conta";
  - `GET /dojos/{id}/membros` ganhou o campo opcional `conta_situacao`, preenchido só para o administrador da plataforma; sem migração.
- **Painel de desempenho (F07-07c, #154; decisões FF6 e FF7):** `/dojo/:dojoId/desempenho`, com as até 100 análises mais recentes do período: indicadores, golpes por luta e por veredito (os dois lados somados, sem placar) e as notas dos treinos de um praticante, em gráficos SVG com legenda, descrição por mouse e teclado e tabela equivalente.
- **Histórico com filtros e exportação do resultado (F07-07b, #154; decisões FF4 e FF5):**
  - `/dojo/:dojoId/analises` com filtros de tipo e período na query string e, para professor e gestor, a escolha do aluno que compartilhou;
  - "Exportar em JSON" e "Exportar em Markdown" no resultado, gerados no navegador, no idioma escolhido, sem placar, sem o vídeo e sem os keypoints.
- **Filtros do histórico e notas do treino na API (F07-07a, #154; decisões FF2 e FF3):**
  - `GET /dojos/{id}/historico` aceita `esquema`, `desde`, `ate` e `antes_id`, todos opcionais;
  - o item de treino traz `treino`, com a nota geral e a de cada pilar de cada kenshi, sem texto.
- **Revisões, correção e grade no resultado (F07-06c, #150; decisões EE3, EE10 e EE11):**
  - revisões de cada golpe: o titular e quem tem o compartilhamento leem; o professor confirma, discorda ou marca falso positivo, com notas, prévia e confirmação; a avaliação original fica como está;
  - "Corrigir Aka e Shiro" para o titular, com o acompanhamento da tarefa até a análise corrigida;
  - vídeos da sessão em grade (até 4, sem sincronizar) e "adicionar outro ângulo", com o fps medido no navegador e a declaração sobre terceiros.
- **Resultado da análise no sistema (F07-06b, #150; decisões EE4 a EE9):**
  - `/dojo/:dojoId/analises`: lista das próprias análises; `/dojo/:dojoId/analises/:analiseId`: o resultado, aberto pelo botão "Ver o resultado" no fim da nova análise;
  - player com o vídeo enviado (URL temporária renovada), o arquivo do computador (dimensões e duração conferidas) ou só o esqueleto; esqueleto COCO 17 pelo quadro mais próximo, linha do tempo com os golpes e quadro a quadro pelo teclado;
  - luta: golpes por lado e veredito, sem placar, e cada golpe com os 6 pilares (não medido com o motivo), falhas e contexto; treino: pilares, repetições e o diagnóstico com os momentos clicáveis;
  - CSP do build com `media-src 'self' blob:`, só para o vídeo do player.
- **Keypoints por URL e correção de Aka e Shiro na API (F07-06a, #150; decisões EE2 e EE3):**
  - `GET /dojos/{id}/poses/{pose_id}/url`: URL temporária de leitura dos keypoints guardados, para os overlays; compartilhado, só com o escopo `videos`;
  - `POST /dojos/{id}/analises/{analise_id}/correcoes`: o titular pede a análise da mesma luta com Aka e Shiro trocados depois do rastreamento; a original fica como está, e a nova aponta para ela (`substitui_id`, `lados_invertidos`). As regras dos golpes não mudam; sem migração;
  - código de erro novo `correcao-indisponivel` (409).
- **Nova luta e novo treino (F07-05b, #147; decisões DD6 a DD12):**
  - `/dojo/:dojoId/lutas/nova` e `/dojo/:dojoId/treinos/novo`, só para o kendoca do dojo e com o consentimento de serviço vigente;
  - o vídeo é processado no navegador, quadro a quadro, com o fps medido, andamento e Cancelar; só os keypoints vão para a API, em NDJSON com gzip;
  - envio do vídeo opcional e desligado, com a declaração sobre terceiros e o SHA-256 calculado no navegador;
  - a análise é acompanhada pelo WebSocket, com consulta de reserva, até o resumo: golpes por veredito (não é placar) ou praticantes encontrados, e as ressalvas;
  - E2E local com o modelo real e um vídeo sintético gerado no navegador.
- **Motor de análise no sistema (F07-05a, #147; decisões DD2 a DD5):**
  - tela `/motor`: baixa o modelo de pose, confere o SHA-256 e abre o motor no navegador; mostra o modo (WebGPU ou CPU), a GPU e o motivo do fallback;
  - o modelo só é servido pelo servidor de desenvolvimento; os demais ambientes mostram que a análise não está disponível até a decisão da licença (#5); a conferência do build recusa um build com o modelo;
  - isolamento entre origens (COOP e COEP) no servidor de desenvolvimento do sistema, para várias threads no WebAssembly;
  - E2E local com o modelo real.
- **Telas de ensino (F07-04c, #141; decisões BB11 e BB12):**
  - `/dojo/:dojoId/atividades`: atividades do dojo; gestor e professor criam, e quem criou ou um gestor cancela;
  - `/dojo/:dojoId/metas`: o kendoca vê as próprias; o professor escolhe o aluno entre os compartilhamentos recebidos, cria e conclui ou cancela as metas que criou;
  - `/dojo/:dojoId/pareceres`: o professor escreve avaliações e feedbacks, com prévia e confirmação antes de enviar, porque o parecer não se altera; o kendoca lê os próprios;
  - E2E local do ensino, com o gestor também professor e um kendoca.
- **Telas do dojo (F07-04b, #141; decisões BB2, BB3, BB9 e BB10):**
  - `/dojo/:dojoId`: visão geral, membros, convites e auditoria, com as abas pelos papéis; seletor do dojo no cabeçalho;
  - o gestor e o administrador renomeiam o dojo, trocam o papel, encerram vínculos e revogam convites, com confirmação; o professor convida kendocas;
  - auditoria só com metadados, filtro por período e ação e páginas pelo cursor da API;
  - `/convite`: o token fica só na aba, fora do endereço; aceito como kendoca, a pessoa vai para os consentimentos;
  - E2E local do dojo, com um administrador demo criado pela linha de comando.
- **Telas da conta (F07-04a, #141; decisões BB1 a BB12):**
  - `/conta`: perfil, com nome e graduação editáveis, e as sessões ativas;
  - consentimentos por dojo, com o termo vigente e o aviso de rascunho; compartilhamentos concedidos e recebidos;
  - exportação dos dados, com download por link de 5 minutos, e exclusão da conta com senha, código e frase de confirmação;
  - área do responsável: menores, consentimentos, exportação e exclusão;
  - `/responsavel/confirmar`: o token fica só na aba, fora do endereço, e sobrevive ao login;
  - confirmação das ações num `<dialog>` nativo, sem dependência nova; E2E local da conta.
- **Cadastro, recuperação e links dos e-mails (F07-03b, #138; decisões AA1 e AA9):**
  - `/cadastro`, com o e-mail do responsável opcional e a recusa de menor sem ele mostrada pelo `codigo`;
  - `/recuperar`, com a mesma resposta com ou sem conta;
  - `/confirmar-email`, `/recuperar-senha` e `/cancelar-exclusao`: o token sai da barra de endereços na hora, e a ação só acontece com o clique;
  - links "Criar conta" e "Esqueci a senha" em `/entrar`;
  - E2E local do cadastro e da recuperação pelos links dos `.eml`.
- **Base do sistema e tela de acesso (F07-03a, #138; decisões AA1 a AA12):**
  - `apps/frontend` nos workspaces, com o Vite encaminhando `/api` para a API;
  - cliente tipado gerado do `openapi.json`, conferido no CI, com o gerador em `tools/openapi-ts/` (TypeScript 5 só ali);
  - `config.json` por ambiente, faixa fora de produção e `noindex` fixo;
  - estrutura com menu retrátil e Início com o perfil;
  - `/entrar` com login, configuração do MFA por QR code, códigos de recuperação e verificação;
  - erros traduzidos pelo `codigo` da API;
  - E2E local com Playwright, que conferiu o cookie `Secure` em `http://localhost` (S5).
- **Design system e site institucional (F07-02, #136; decisões Z1 a Z8):**
  - npm workspaces na raiz, com `packages/ui` e `apps/site`;
  - `packages/ui`: tema claro, escuro ou do sistema, paleta sumi, washi, aka e ai com contraste AA conferido, fontes Inter e Noto Sans JP sem CDN, componentes `Botao`, `SeletorTema`, `SeletorIdioma` e `Marca`, e i18n com PT-BR e os dicionários de EN e JA preparados, em branco;
  - `apps/site`: homepage com o botão "Entrar" e a subpágina `/ambientes/`, só por link direto e com `noindex`; endereços lidos de `config.json` e `ambientes.json`; CSP no build;
  - CI: job "frontend (ui e site)" e `npm audit` da raiz no job de segurança.
- **Carga básica da API (F06-08c, #128):** ferramenta `tools/carga/carga.py` (W1), com os cenários de leitura autenticada, login, fila de análises e WebSocket, contra o Compose local, e o `docker stats` dos contêineres. Mede a linha de base, sem metas (U9); os resultados ficam fora do repositório. Testes da estatística no job `tools/model` do CI. [Relatório de aceite da F06](docs/F06-relatorio-aceite.md) e [ADR 0010](docs/adr/0010-backend-e-apis.md). Sem dependência nova.
- **Administração da plataforma (F06-08b, #126):** `GET /api/v1/admin/dojos` lista os dojos com as contagens de membros por papel e de convites pendentes, sem nomes nem e-mails. `POST /api/v1/admin/usuarios/{id}/suspender`, com motivo de uma lista fechada, suspende uma conta ativa e encerra as sessões dela; `POST /api/v1/admin/usuarios/{id}/reativar` a devolve. Pela API, ninguém suspende a si mesmo nem outro administrador; pela linha de comando (`admin suspender` e `admin reativar`), sim. O menor cujo responsável exclui a conta fica suspenso (`suspensa_responsavel`) até a maioridade ou a reativação pela linha de comando. Revisão `9d4b2f7a6c18`, com a tabela `suspensao` e a função `app.dojos_da_plataforma`. Sem dependência nova.
- **Exportação e exclusão da conta (F06-07c2, #118):** `POST /api/v1/me/exportacao` gera, pela fila, um ZIP cifrado com os dados da pessoa em JSON (e, se pedido, os vídeos e os keypoints), válido por 7 dias, com download por URL de 5 minutos (`GET /api/v1/me/exportacoes/{id}/url`). `POST /api/v1/me/exclusao`, com senha e MFA de novo, bloqueia a conta na hora e agenda a exclusão para 7 dias depois, cancelável pelo link do e-mail (`POST /api/v1/auth/exclusao/cancelar`); depois do prazo, o trabalhador apaga os arquivos e os dados (função `app.excluir_titular`) e anonimiza a linha do usuário. O conteúdo que a pessoa escreveu sobre outras fica, com o autor "Conta excluída"; o único gestor de um dojo não pede a exclusão. O responsável faz os dois pelo menor. O envio de keypoints passa a exigir o consentimento de serviço, como o de vídeo. `objetos limpar` também apaga as exportações vencidas. Revisão `7c2e4a9b1d60`, com a tabela `exportacao` e as tarefas da conta. Sem dependência nova.
- **Consentimentos e responsável pelo menor (F06-07c1, #118):** termos de consentimento em `GET /api/v1/termos`, marcados como rascunho, sem validação jurídica. O kendoca concede, lista e revoga os consentimentos de serviço e de treino por dojo (`/api/v1/dojos/{id}/consentimentos`), com a versão do termo; o de treino só fica registrado. Criar um vídeo passa a exigir o consentimento de serviço vigente e a declaração de que as outras pessoas filmadas autorizaram o uso (`declaracao_terceiros`); o vídeo guarda os dois. O cadastro de menor de idade exige o e-mail do responsável, que confirma com uma conta adulta, com MFA (`/api/v1/responsaveis`); só ele concede e revoga os consentimentos do menor, vê o perfil, os vínculos e os consentimentos, e a revogação do serviço suspende a conta do menor. A tutela termina quando o menor atinge a idade mínima. Comando `python -m senpai_backend admin data-nascimento`. Revisão `5e7a9c1d3f40`, com a tabela `responsavel` e a função `app.dojos_do_menor`.
- **Ensino (F06-07b, #117):** atividades do dojo, criadas por professor ou gestor e vistas pelos membros ativos (`/api/v1/dojos/{id}/atividades`, com cancelamento); metas por aluno, criadas pelo professor com o compartilhamento do aluno, com título, descrição, prazo e situação (`aberta`, `concluida` ou `cancelada`); e pareceres (`avaliacao` ou `feedback`) em texto, imutáveis, com ligação opcional a uma sessão ou análise do aluno. Sem notas nem escalas. O aluno lê as próprias metas e pareceres; quem tem o compartilhamento, os dele. Revisão `8b2d4f6e1a93` (tabelas `atividade`, `meta` e `parecer`, com RLS). Sem dependência nova.
- **Compartilhamento, revisão e auditoria do dojo (F06-07a, #116):** o kendoca concede a um professor ou gestor do próprio dojo a leitura das próprias sessões, análises, eventos e histórico, e, se quiser, dos vídeos (`/api/v1/dojos/{id}/compartilhamentos`, com revogação que vale na requisição seguinte). Quem recebe lê pelas rotas que já existiam (`kendoca_id` nas listas de sessões e no histórico), sem pedir análise nem descartar. O professor revisa a avaliação de um golpe (`confirma`, `discorda` com o próprio veredito, ou `falso_positivo`), numa linha nova e imutável, com a graduação da época; a avaliação original não muda, e o kendoca vê as revisões recebidas. Gestor e administrador consultam a trilha de auditoria do dojo (`GET /api/v1/dojos/{id}/auditoria`), só com metadados. Revisão `3c5e8f0a7b21` (tabela `compartilhamento`, com RLS; `revisao` ganha `veredito` e `graduacao_revisor` e passa a recusar `UPDATE`). Sem dependência nova.
- **Fila e análises (F06-06, #114):** rotas `/api/v1/dojos/{id}/sessoes` (listagem das próprias), `/api/v1/dojos/{id}/sessoes/{sessao_id}/analises` (pedido com `Idempotency-Key` obrigatório), `/api/v1/dojos/{id}/tarefas/{tarefa_id}` (andamento e cancelamento), `/api/v1/dojos/{id}/analises/{analise_id}` (documento e eventos) e `/api/v1/dojos/{id}/historico`, e o WebSocket `/api/v1/ws`, que acompanha as tarefas assinadas. Fila no PostgreSQL (tabela `tarefa`, com RLS, e função `app.reservar_tarefa` com `SKIP LOCKED`) e trabalhador separado (`python -m senpai_backend trabalhador`, serviço `senpai_worker` no Compose), com reserva renovada por lote, até 3 tentativas para falha de banco ou disco, 30 min por tentativa e até 3 tarefas abertas por pessoa. A análise roda o `ai-engine` sobre os keypoints guardados, sem a imagem: luta com o perfil de regras escolhido (`match-analysis.v1`, golpes gravados como eventos com avaliação imutável) e treino (`training-analysis.v1`). Comando `python -m senpai_backend perfis registrar`, que grava os 3 perfis do legado como versão 1. Revisão `1dbbb6926ea1` (`tarefa`, `analise.pose_id`; sai `pose_ref.analise_id`). Os contratos `match-analysis.v1` e `training-analysis.v1` ganham o aviso `sem_imagem` (`senpai-schemas` 0.6.0). A imagem da API passa a instalar `kendo-rules`, `video-engine` e `ai-engine`, com as bibliotecas de sistema do OpenCV. Dependência nova no lockfile do CI: `websockets` 16.1.1 (BSD-3-Clause, a mesma versão do ambiente de referência), sem a qual o uvicorn recusa o WebSocket.
- **Vídeos e keypoints (F06-05, #112):** rotas `/api/v1/dojos/{id}/sessoes` (criar e ver a própria sessão; declarar vídeo; enviar keypoints `pose.v1` em NDJSON, com ou sem gzip), `/api/v1/dojos/{id}/videos/{video_id}` (concluir o envio, URL de leitura e descarte) e `/api/v1/objetos/{token}` (envio e leitura por URL temporária assinada com HMAC, com `Range`). Só o kendoca dono acessa; o administrador da plataforma, não. Armazenamento em pasta local, com cada objeto cifrado em AES-256-GCM por blocos e chave própria, embrulhada pela `SENPAI_CHAVE_SEGREDOS`. Envio em três passos, com tamanho, tipo (MP4 ou WebM) e SHA-256 conferidos; keypoints validados contra o `pose.v1` e só de pesos aprovados. Comando `python -m senpai_backend objetos limpar`. Revisão `6a273a868f7c` (colunas em `video` e `pose_ref`). Variáveis novas: `SENPAI_OBJETOS_DIR`, `SENPAI_POSE_PESOS_SHA256`, `SENPAI_VIDEO_MAX_BYTES` e `SENPAI_POSE_MAX_BYTES`; volume `senpai-objetos` no Compose. O backend passa a depender do `senpai-schemas[validate]` do monorepo (o `jsonschema` já estava no lockfile).
- **Dojos, convites, vínculos e RLS (F06-04, #110):** rotas `/api/v1/dojos` (criar, ver e renomear o dojo; convidar, listar e revogar convites; listar membros; trocar o papel e encerrar vínculos) e `POST /api/v1/convites/aceitar`; o `GET /api/v1/me` ganha `administrador` e `vinculos`. Só o administrador da plataforma cria dojos; o professor convida só kendocas; um dojo ativo por kendoca; o último gestor não sai. Dojo alheio responde 404, e toda negação vai para a auditoria. No banco: papel `senpai_app` sem DDL e sem acesso ao `legado`, RLS na `dojo` e nas 12 tabelas com `dojo_id`, e o dojo técnico do legado fechado também no banco. Comandos `python -m senpai_backend admin conceder|revogar --email` e `python -m senpai_backend banco senha-app`. Revisão `57a81cceaa61`. Variável nova: `SENPAI_APP_DB_PASSWORD`. Nenhuma dependência nova.
- **Identidade (F06-03, #108):** rotas `/api/v1/auth` (cadastro, confirmação de e-mail, login, MFA por TOTP obrigatório com códigos de recuperação, sessões, logout e recuperação de senha) e `GET`/`PATCH /api/v1/me`. Senhas em argon2id; segredo do MFA cifrado (AES-GCM); sessões opacas no PostgreSQL em cookie HttpOnly, Secure e SameSite=Strict; tokens de uso único; limites de tentativas por conta e por IP (IP só como HMAC); conferência de `Origin`; e-mail local em `.eml` fora do repositório; cadastro de menor recusado até a F06-07. Revisão `087507b56aad`. Variáveis novas: `SENPAI_CHAVE_SEGREDOS`, `SENPAI_EMAIL_DIR`, `SENPAI_API_ORIGENS`, `SENPAI_APP_URL`, `SENPAI_IDADE_MINIMA`, `SENPAI_SESSAO_INATIVIDADE_MIN` e `SENPAI_SESSAO_MAXIMA_H`. Dependências novas: argon2-cffi, argon2-cffi-bindings e pyotp (MIT); no CI, também cryptography, cffi e pycparser, nas versões do ambiente de referência.
- **Esqueleto da API (F06-02, #106):** pacote `senpai_backend.api`, com FastAPI 0.163.2 em `/api/v1`. Rotas `GET /api/v1/health` e `GET /api/v1/ready` (banco na revisão mais nova do Alembic). Erros RFC 9457 (`application/problem+json`) com `codigo` estável e sem os valores enviados. Uma linha de log JSON por requisição, sem caminho bruto, query, cabeçalhos, cookies ou corpo. Telemetria do FastAPI desligada. Contrato `apps/backend/openapi.json`, conferido por teste, e comando `python -m senpai_backend openapi [--conferir]`. Imagem `infrastructure/docker/api/Dockerfile` e serviço `api` (contêiner `senpai_api`) nos perfis `core` e `full`, com a variável `SENPAI_API_PORT`. Dependências novas: fastapi, pydantic, pydantic-core, annotated-types, typing-inspection, annotated-doc (MIT) e opentelemetry-api (Apache-2.0), sem mudar nenhuma versão existente.
- **CA local no build das imagens (#106):** segredo opcional `ca_local` do BuildKit nos Dockerfiles da API e do motor, lido de `SENPAI_BUILD_CA_FILE`. Serve para antivírus que inspecionam o HTTPS: a verificação continua ligada e a CA não fica na imagem. Sem a variável, o build é igual ao de antes.
- **ADR 0009 e relatório de aceite da F05 (F05-06, #100):** consolida as decisões do banco e da migração do legado (`docs/adr/0009-banco-e-migracao-do-legado.md`) e avalia o AC-05 critério a critério (`docs/F05-relatorio-aceite.md`). O object storage (G5) fica para a F06.
- **Rollback, backup e exportações do legado (F05-05, #96):** revisão `a467db8067c2`, em que o `registro_legado` e as tabelas tipadas só aceitam DELETE no rollback de um lote e nunca aceitam TRUNCATE. Comandos `reverter-lote`, `conferir-legado` e `exportar-legado` (JSON remontado e conferido contra a origem; CSV das tabelas tipadas com o `id_legado` em SHA-256). Scripts `tools/db/backup.sh` e `tools/db/restore.sh` (`pg_dump` pelo contêiner, com SHA-256; restauração só em banco novo).
- **Importador do legado (F05-04, #94):** comando `python -m senpai_backend importar-legado`, que importa os 39 arquivos JSON do legado num lote: divisão explícita por arquivo, staging, uma transação, chave idempotente `(arquivo, posição, SHA-256)`, rejeições sem valores, reconciliação e remontagem conferida de cada arquivo. O dry-run é a importação completa, desfeita no fim. Aceita só o estado commitado do legado e grava os relatórios fora do repositório, sem dados pessoais. Datas sem fuso lidas como America/Sao_Paulo. Dependência nova só no Windows: `tzdata` (Apache-2.0), já presente no lockfile.
- **Esquema do banco (F05-03, #90):** revisão inicial do Alembic com os schemas `app` (14 tabelas do domínio: dojo, usuários, vínculos, sessões, vídeos, análises, referências de pose e de features, eventos, avaliações, perfis versionados, revisões, consentimento e auditoria) e `legado` (lotes, registros com o original em `jsonb`, rejeições e 5 tabelas tipadas sem colunas pessoais), a view `legado.configuracao_vigente`, triggers de imutabilidade e o dojo técnico "Legado v0.4.2.0". Modelos SQLAlchemy em `senpai_backend.models`.
- **Banco local e backend (F05-02, #88):** PostgreSQL 17 (imagem oficial fixada por digest) no perfil `core` do Compose; pacote `apps/backend` (`senpai-backend`) com a conexão pela `SENPAI_DATABASE_URL`, o comando `python -m senpai_backend verificar` e o Alembic, ainda sem revisões. O job Python do CI sobe um PostgreSQL próprio e roda os testes do backend. Dependências novas: SQLAlchemy 2.1.10, Alembic 1.20.1, Mako 1.4.3 (MIT) e psycopg 3.3.10 (LGPL-3.0, usado sem modificação).
- **F05-01 (#86):** plano da F05 com as decisões G1 a G7 (`docs/F05-banco-migracao.md`), dicionário de dados dos JSON do legado (`docs/F05-dicionario-legado.md`) e ERD inicial (`docs/F05-erd.md`). O dicionário é gerado por `tools/legacy/inventory_json.py`, que lista só nomes de campos, tipos e contagens, sem valores.
- **ADR 0008 (F04-06, #78):** roteamento do motor no navegador (seleção automática por calibração, a implementar), critérios de fallback, um Web Worker por fonte, tolerâncias da pose (0,01 px e 0,0001) e limitações explícitas. Relatório de aceite da F04 em `docs/F04-relatorio-aceite.md`.
- **CI (F04-06, #78):** jobs `browser-engine` (tsc, ESLint, Prettier, Vitest e build da POC, com Node.js 26.15.0) e `ferramentas-modelo` (pytest de `tools/model`, sem modelo e sem PyTorch).
- **Benchmark no navegador (F04-05, #76), Parte A:** página local `poc/bench.html`, que roda um roteiro fixo e exporta `senpai.bench-report.v1`:
  - operadores no WebGPU (P7), pela leitura do console do worker;
  - equivalência nos quadros RGBA da referência local, em WebGPU e CPU;
  - desempenho com aquecimento separado e 5 repetições, e captura reduzida só medida (D8);
  - 1 a 4 fontes com um worker por fonte e com um worker compartilhado (D6);
  - perda do dispositivo com 1 e 4 fontes.
  
  `tools/model/compare_browser.py` compara a pose do navegador com o ONNX em Python e o WebGPU com a CPU.
- **Resultados do benchmark (F04-05, #76), Partes B e C:** rodadas em Chrome 159, Edge 159 e Firefox 162, no Windows 11, com a RTX 4050 e a AMD integrada. A pose ficou equivalente à do ONNX em Python em todos (até 0,0004 px), e a perda do dispositivo levou à CPU nos 12 cenários. Números, achados B1 a B8 e matriz de compatibilidade em `docs/F04-poc-navegador.md`. Os JSONs ficam fora do Git.
- **Página da POC (F04-04, #73):** `packages/browser-engine/poc/`, só para desenvolvimento e só local:
  - imagem, vídeo e webcam, com o esqueleto sobre o quadro;
  - painel com modo, GPU usada, FPS, captura, latências p50/p95, tamanho do `pose.v1` e descartes, por fonte e por modo;
  - exportação em JSON (`senpai.poc-report.v1`), sem imagens e com nomes genéricos de fonte;
  - botão de diagnóstico que simula a perda do dispositivo WebGPU;
  - Vite 8.4.2 como dependência de desenvolvimento.
- **Escolha da GPU no motor (F04-04, #73):** preferência de GPU (`gpuPreference`, padrão alto desempenho), adaptador passado ao ONNX Runtime e GPU usada informada no `ready` e nos parâmetros do `pose.v1`.
- **Motor de pose no navegador (F04-03, #71):** `packages/browser-engine` em TypeScript, com ONNX Runtime Web 1.31.1:
  - WebGPU com fallback para CPU (WebAssembly), informando o modo e o motivo, e tratamento da perda do dispositivo;
  - pré e pós-processamento iguais a `onnx_pose.py`, com redimensionamento igual ao do OpenCV (decisão D4);
  - saída em `pose.v1`, Web Worker e cliente;
  - 135 testes no Vitest; casos de referência gerados por `tools/model/make_ts_fixtures.py`.
- **YOLO26 em ONNX (F04-02, #68):** `tools/model/` com exportação (`export_onnx.py`), pré e pós-processamento de referência com letterbox de retângulo mínimo e NMS (`onnx_pose.py`, 51 testes) e comparação com o PyTorch em CPU (`compare_onnx.py`). O `.onnx`, com entrada dinâmica e cabeça tradicional, fica fora do Git, registrado no bloco `exports.onnx` do manifesto. Lockfile do `.venv-baseline` com `onnx`, `onnxruntime` e `onnxslim` (114 pacotes).
- **Plano da F04** (#68): `docs/F04-poc-navegador.md`, com etapas, protocolos de equivalência e benchmark, matriz de compatibilidade e as decisões D1 a D3 (referência no PyTorch em CPU, dados de teste e POC só local por causa da licença).
- **Aceite da F02** (2026-12-11): registrado no relatório e no PROGRESSO; #59 fechada.
- **Ambientes e relatório da F02 (F02-06):** ADR 0007 (ambientes e segredos), `.env.example` sem segredos e `docs/F02-relatorio-aceite.md`, com relatório de GPU e plano de capacidade. O `main` passa a exigir o check do CI no merge.
- **CI no GitHub Actions (F02-05):** `.github/workflows/ci.yml`, com ruff, mypy e testes sem GPU e sem legado em cada PR e push no `main`; lockfile `requirements/ci-py311-linux.txt` sem torch (ADR 0006); cobertura mínima de 80% no CI.
- **Kubernetes local (F02-04):** `infrastructure/kubernetes/`:
  - namespace `senpai-dev`, volume com os pesos do YOLO26 e Job da suíte sem GPU;
  - sem GPU no cluster: a inferência roda só no navegador (ADR 0006); no Docker Desktop com WSL, a GPU nem chega aos pods (achado E12).
- **Docker Compose (F02-03):** `infrastructure/docker/compose.yaml`:
  - perfis `core` (vazio até a F05/F06), `ai`, `full` e `test`;
  - GPU reservada pelo Compose;
  - modelo montado como volume somente leitura.
- **Imagem do motor de IA (F02-02):**
  - `infrastructure/docker/ai-engine` com os estágios `runtime` e `test`, teste rápido do YOLO26 em CUDA e suíte no contêiner;
  - lockfile de Linux `requirements/engine-py311-linux-cu126.txt`, com as mesmas versões do ambiente de referência;
  - `.dockerignore` e `.gitattributes` (fim de linha LF nos scripts e no Dockerfile).
- **ADR 0006** (#63): inferência só no navegador, com WebGPU e fallback para CPU; sem CUDA no servidor; regras de Kendo no backend recebendo só os pontos. Manuais 01, 03 e 06 ajustados.
- **Ambiente de contêineres (F02-01):** ADR 0005, seção 5 do SETUP e relatório `docs/F02-fundacao.md`, com Docker, GPU no contêiner e Kubernetes validados.
- **Aceite condicional da F03** (2026-12-10): registrado no relatório, no ADR 0004 e no PROGRESSO; issues #42 a #56 espelhadas no backlog.
- **Relatório de aceite da F03** (`docs/F03-relatorio-aceite.md`): evidências, testes não realizados, riscos, critérios AC-01/06/10 e estado consolidado de todos os achados da fase.
- **ADR 0004:** aceite condicional da F03, pendências transferidas e tolerâncias de equivalência aprovadas.
- **Registro de progresso** (`docs/PROGRESSO.md`): situação por fase, entregas da F03, testes, decisões pendentes e passagem de contexto.
- **`ai-engine`: rastreamento Aka/Shiro e shinai (`tracking`)**, portado do legado com resultado idêntico (#25):
  - `track()` informa a origem de cada ponto;
  - novo extra `vision` (numpy, opencv), com versões que já estavam no lockfile.
- **`ai-engine`: detecção de golpes (`strikes`)**, portada do legado com resultado idêntico (#25):
  - detector por velocidade do pulso;
  - filtro de falsos disparos;
  - combinação Aka/Shiro.
- **`ai-engine`: detecção do Sonkyō (`sonkyo`)**, portada do legado com resultado idêntico (#25). O perfil aprendido entra como parâmetro; nada é lido nem gravado em disco.
- **`ai-engine`: rastreamento do modo treino e ReID (`reid`)**, portados do legado (#25):
  - resultado idêntico, com tolerância de 1e-6 nos valores float, porque o legado varia entre execuções;
  - `scipy` passa a fazer parte do extra `vision` (versão já presente no lockfile).
- **`ai-engine`: avaliação multimodal e câmera (`multimodal`)**, portadas do legado com resultado idêntico (#25): colisão shinai-bogu, Hasuji, Seme, contra-ataque, ângulo da câmera, Maai 3D e diagnóstico do enquadramento. O áudio simulado não foi portado.
- **`kendo-rules`: `OPTIONAL_PILLARS`**, com o Hasuji.
- **`ai-engine`: análise de luta de ponta a ponta (`pipeline`)** (#25):
  - vídeo → pose → rastreamento → Sonkyō → golpes → multimodal → pilares → veredito;
  - composição idêntica ao legado, verificada contra a transcrição de `process_video` com tolerância 0;
  - modo explícito com perfil aprovado;
  - extra `video` para ler o vídeo pelo `video-engine`;
  - `kendo-rules` passa a ser dependência do `ai-engine`.
- **`schemas` 0.3.0: contrato `match-analysis.v1`**, que contém documentos `strike-evaluation.v2` (referência pelo `$id`, resolvida sem rede), o contexto de cada golpe, os golpes de tipo indeterminado e a contagem por veredito. Não tem placar.
- **`ai-engine`: análise do modo treino (`training`)** (#25):
  - composição idêntica ao `TrainingAnalyzer` do legado, verificada com tolerância 0;
  - modo explícito com modalidade informada pelo usuário, para o vídeo todo ou por trecho;
  - `analyze_training_video` lê o vídeo pelo `video-engine`.
- **`schemas` 0.4.0: contrato `training-analysis.v1`**, com modalidade e origem, sugestão não calibrada, trechos, blocos, pilares por praticante e repetições. Não tem veredito.
- **`ai-engine`: diagnóstico pedagógico do treino (`training.diagnosis`)** (#25):
  - composição idêntica ao `build_diagnosis` do legado, verificada com tolerância 0;
  - catálogo de exercícios do legado no pacote, identificado pelo SHA-256 do conteúdo e marcado como não revisado;
  - diagnóstico no documento, em cada praticante do vídeo inteiro e dos blocos.
- **`schemas` 0.5.0:** campo opcional `diagnosis` e bloco `diagnosis_rules` no `training-analysis.v1`.
- **`video-engine` (novo serviço)**: leitura de vídeo local com frames idênticos aos do legado, índice e instante reais de cada frame, relatório de leitura (completo ou incompleto), cancelamento explícito e envelope JSON versionado para features (#25). Usa só numpy e OpenCV, já presentes no lockfile.

### Alterado

- **Lint e tipos** (ruff 0.17.7 e mypy 2.4.1, licença MIT, no lockfile junto com as dependências do mypy: `mypy-extensions`, `librt`, `ast-serialize`, MIT, e `pathspec`, MPL-2.0):
  - os quatro componentes passam sem achados;
  - as correções não mudam comportamento: anotações modernas (`X | None`, `dict`), imports ordenados, `ClassVar`, `if` aninhados unidos e `cast` ou `type: ignore` com motivo onde o mypy não acompanha uma guarda;
  - variáveis mortas e `except Exception` amplo do legado foram mantidos, com `noqa` e motivo (achados L1 a L4 em `docs/F03-desacoplamento.md`).
- **Medição explícita:** pontos copiados, projetados ou interpolados pelo rastreamento não são usados (adendo de 2026-12-09 ao ADR 0001).
- **Detecção de golpes no modo explícito** (adendo de 2026-12-09 ao ADR 0001):
  - fps real;
  - tipo indeterminado quando faltam pontos;
  - golpes simultâneos de Aka e Shiro mantidos e marcados para revisão.
- **Limites da luta no modo explícito** (adendo de 2026-12-09 ao ADR 0001):
  - sem Sonkyō detectado, nenhum limite é inventado;
  - sem estimativa de pontos ocultos;
  - fps real;
  - correção manual só para o vídeo, sem aprendizado automático.

- **Modo treino no modo explícito** (adendo de 2026-12-09 ao ADR 0001):
  - histórico alinhado ao vídeo;
  - sem Re-ID automático, com sugestões de junção;
  - religações registradas;
  - sem estimativas;
  - nenhuma imagem guardada;
  - um praticante por tentativa em cada frame.

- **Veredito no modo explícito:** o Hasuji deixou de ser pilar exigido (adendo de 2026-12-09 ao ADR 0001, M1). O legado nunca o media e dava 0,75 a todo golpe. Sem medida, ele aparece em `unmeasured` e a nota total é a dos outros quatro pilares.
- **Avaliação multimodal e câmera no modo explícito** (mesmo adendo):
  - sem atacante ou oponente, a colisão fica não medida (o legado declarava Ku-totsu ou usava a altura do pulso na tela);
  - só pontos observados; ponta do shinai do rastreador ou projetada e marcada como aproximação;
  - Seme e contra-ataque com fps real e sem valores padrão;
  - ângulo da câmera e Maai sem valores padrão; sem percentuais de confiabilidade.

- **Leitura de vídeo** (adendo de 2026-12-09 ao ADR 0001):
  - sem fps nem tamanho inventados;
  - vídeo truncado sai como incompleto (o legado o analisava como completo);
  - fps variável sinalizado;
  - só arquivo local;
  - o cache de poses em pickle não foi portado; a gravação das features fica para a F05.

- **Análise de luta no modo explícito** (adendo de 2026-12-09 ao ADR 0001):
  - nunca usa a pose de outro lutador (o legado usava a do lutador que mais aparece, P1);
  - os dois lutadores entram juntos nos limites da luta (P2);
  - golpe de tipo indeterminado não é avaliado e é listado com o motivo;
  - leitura incompleta e fps variável viram ressalvas do resultado.

- **Análise do modo treino no modo explícito** (adendo de 2026-12-09 ao ADR 0001):
  - a modalidade é informada pelo usuário; a regra fixa do legado é só sugestão, sem confiança, e passa a usar o Sonkyō real (K1);
  - o classificador treinado de modalidade não foi portado (dados sem licença; volta na F09);
  - golpes do treino são repetições, sem veredito (G1);
  - pilares sem nota padrão: valor não medido fica `null`, com o motivo (G2);
  - fps real nas janelas e na fadiga (G6); amplitude do furikaburi limitada a 100 (G5).

- **Diagnóstico do treino no modo explícito** (adendo de 2026-12-10 ao ADR 0001):
  - só o que foi medido vira achado ou ponto forte; o resto aparece como não medido, com o motivo (D1);
  - sem modalidade informada, não há exercícios;
  - sem recurso silencioso às regras antigas (D4);
  - perfil cinestésico, conhecimento aprendido, narrativa, evolução e edição do catálogo ficam como pendências futuras.

### Corrigido

- Cópia do detector de Sonkyō: cada detector tem seu próprio perfil (no legado, exemplares aprendidos vazavam para o perfil padrão do módulo, K9).

## [1.0.0-alpha.1] — 2026-12-08

Primeira versão do sistema novo. Marca o início do versionamento da plataforma "Senpai AI 1.0". É uma versão de desenvolvimento, não de produção. Cobre as fases F00–F01 e parte da F02 e da F03.

### Componentes

| Componente | Versão |
| --- | --- |
| `senpai-kendo-rules` | 0.3.0 |
| `senpai-schemas` | 0.2.0 (`pose.v1`, `strike-evaluation.v1`, `strike-evaluation.v2`) |
| `senpai-ai-engine` | 0.1.0 |
| Modelo de pose | `yolo26n-pose`, SHA-256 `eb3bb8268828aeaf515cec23a4bfafd793944a86fe9af94ba7823609c14522a9` |
| Ambiente Python | `requirements/baseline-py311-win-cu126.txt` (Python 3.11, CUDA 12.6) |
| Legado de referência | `v0.4.2.0-legacy` |

### Adicionado

- **Monorepo:**
  - estrutura `legacy/`, `packages/`, `services/`, `apps/`, `infrastructure/`, `models/`, `tools/`, `docs/`;
  - legado preservado na branch `legacy/streamlit-v0.4.2.0`.
- **`kendo-rules`:**
  - regras de decisão portadas do legado, com resultado idêntico nos testes diferenciais;
  - veredito VALIDO/INVALIDO/INCONCLUSIVO com medição explícita;
  - governança de perfis (proposta e aprovação);
  - limiar de Ku-totsu configurável por perfil;
  - monitoramento do Maai 3D.
- **`schemas`:** contratos `pose.v1`, `strike-evaluation.v1` e `strike-evaluation.v2`, com validação.
- **`ai-engine`:**
  - inferência YOLO26 Pose com carregamento estrito (hash, arquitetura, CUDA, sem fallback);
  - adaptador para o formato do legado;
  - biomecânica idêntica ao legado e versão com medição explícita (fps real).
- **Ferramentas:**
  - executor seguro da suíte do legado;
  - publicação do backlog no GitHub Issues.
- **Ambiente:** lockfile com hashes e guia de ambiente.
- **Governança:**
  - kit (AGENTS.md, CLAUDE.md, ANTIGRAVITY_RULES.md, docs normativos, prompts 00–12);
  - ADRs 0001–0003;
  - manual da solução (`docs/manual/`);
  - arquivos `VERSION` e `CHANGELOG.md`.

### Corrigido (no sistema novo; o legado continua congelado)

| Issue | Correção |
| --- | --- |
| #1 | O falso "YOLO26" (na verdade um YOLOv8n) é recusado. |
| #2 | Sem fallback de CPU ou MediaPipe. |
| #10 | O fumikomi usa o fps real. |
| #11, #14 | Pontos de pose sintetizados não são usados. |
| #15 | Pilar não medido não recebe nota padrão. |
| #17 | Perfis não são reescritos sem aprovação. |
| #4 | O áudio simulado não foi portado. |
| #9 | Registros de teste foram removidos dos dados do legado, e a suíte agora roda isolada. |
| #20 | O vídeo demo é gerado para os testes. |
| #19 | As dependências foram fixadas. |
| #22 | O `.venv` incompleto foi aposentado. |

### Testes

- **Novos pacotes:** 135 (`kendo-rules`) + 33 (`schemas`) + 60 (`ai-engine`) testes aprovados, com 100% de cobertura de linhas e ramos.
- **Legado:** 581/581 testes aprovados pelo executor seguro.

### Limitações conhecidas

- Não há equivalência ponta a ponta em vídeo de Kendo (#24).
- Rastreamento, detecção de golpes, multimodal e persistência ainda não foram portados (#25).
- Docker, Kubernetes e CI ainda não existem (#6).
- A licença está em definição (#5).

[Não publicado]: https://github.com/eduardozim/Senpai-MS/compare/v1.0.0-alpha.1...HEAD
[1.0.0-alpha.1]: https://github.com/eduardozim/Senpai-MS/releases/tag/v1.0.0-alpha.1
