# 7. Uso do sistema

Manual de uso inicial do sistema SenpAI (F07-08c, #162; decisão HH8). Ele descreve as telas como estão nesta versão, por papel, sem capturas de tela. Os nomes entre aspas são os textos da interface em português.

> **Avaliação técnica, não decisão de arbitragem.** O sistema avalia a técnica a partir da pose. Ele não dá placar, não declara ippon e não substitui a decisão dos shinpans.

## 7.1 Antes de começar

- **Navegador:** o sistema foi testado no Chromium (Chrome e Edge). Firefox e Safari não foram testados.
- **Endereço:** cada ambiente tem o próprio endereço. Fora de produção, uma faixa no topo de todas as telas mostra o nome do ambiente ("Ambiente de Desenvolvimento", por exemplo). Os ambientes fora de produção não estão no site; quem precisa recebe o endereço.
- **Idioma e tema:** no cabeçalho, "Idioma" (português, English e 日本語) e "Tema" (claro, escuro ou do sistema). As escolhas ficam só no navegador. **Inglês e japonês ainda não têm tradução:** nesses idiomas, a interface mostra o texto em português.
- **Menu:** o menu lateral mostra só o que o seu papel permite. Clicar num grupo abre ou fecha os itens dele; "Análise" já começa aberto.
  - O menu pode ser recolhido ("Recolher o menu") e então mostra só os ícones. Em tela estreita, ele começa recolhido; aberto, ocupa a tela e se recolhe depois da escolha.
  - A permissão é sempre conferida no servidor; esconder um item não é a proteção.

| Grupo | Itens | Para quem |
| --- | --- | --- |
| "Início" | | todos |
| "Análise" | "Nova luta gravada", "Luta ao vivo", "Novo treino" | kendoca |
| "Análise" | "Análises", "Desempenho" | quem tem vínculo com o dojo |
| "Treinamento do Modelo" | "Treinamento de IA", "Motor de análise" | administrador |
| "Conta" | "Perfil", "Consentimentos", "Compartilhamentos", "Dados e exclusão" e, para o responsável, "Menores" | todos |
| "Desempenho do Dojo" | "Atividades", "Metas", "Pareceres" | professor e gestor; para o kendoca, o grupo se chama "Meu acompanhamento" |
| "Guia de uso" | | todos |
| "Administração" | "Contas" | administrador (toda a plataforma) e gestor (só o dojo) |
| "Administração" | "Lista de dojos" | administrador |
| "Administração" | "Visão geral" | gestor e administrador |
| "Administração" | "Membros", "Convites" | professor, gestor e administrador |
| "Administração" | "Auditoria", "Perfis de usuários", "Configurações" | administrador |

O administrador pode desligar funções do professor e do gestor, em todos os dojos ("Perfis de usuários"). A função desligada some do menu, e a tela aberta pelo endereço avisa que ela está desligada para o seu perfil. Os próprios vídeos e análises do kendoca não dependem disso.

- **Análise de vídeo:** a pose roda no seu navegador. **Nesta versão, a análise só está disponível no ambiente local de desenvolvimento**, até a decisão sobre a licença do modelo (#5). Nos outros ambientes, as telas de análise avisam que ela não está disponível.

## 7.2 Papéis

| Papel | Onde vale | O que faz |
| --- | --- | --- |
| Kendoca | no dojo | analisa as próprias lutas e treinos, vê o próprio histórico e desempenho, concede consentimentos e compartilha com o professor |
| Professor | no dojo | convida kendocas, vê as análises compartilhadas com ele, revisa golpes, cria atividades e metas e escreve pareceres |
| Gestor | no dojo | administra o dojo: nome, membros, papéis, convites e atividades |
| Responsável | pela conta do menor | confirma o vínculo e decide os consentimentos, a exportação e a exclusão da conta do menor |
| Administrador | na plataforma | cria dojos e suspende ou reativa contas (seção 7.10) |

Uma pessoa pode ter mais de um papel no mesmo dojo, como professor e kendoca. A tela mostra o que cada papel permite.

## 7.3 Conta e acesso

### Criar a conta

1. Na tela "Entrar", use "Criar conta".
2. Informe nome, e-mail, senha e data de nascimento. Quem tem menos que a idade mínima informa o e-mail do responsável; sem ele, o cadastro é recusado com o motivo.
3. Abra o link do e-mail de confirmação e clique em "Confirmar e-mail". O link vale uma vez.

A tela diz a mesma coisa com ou sem conta existente, para não revelar quem está cadastrado.

### Primeiro acesso: verificação em duas etapas

O acesso pede um código de um aplicativo autenticador (TOTP), como o Google Authenticator ou o Microsoft Authenticator. A opção "Não pedir o código neste navegador", já marcada, dispensa o código nos próximos acessos durante o prazo mostrado (24 horas, se a administração não mudar); a senha continua sendo pedida. Desmarque num computador compartilhado. Um código de recuperação não conta para esse prazo.

1. Entre com e-mail e senha.
2. Em "Configure a verificação em duas etapas", leia o QR code com o aplicativo ou digite o segredo mostrado.
3. Digite o código do aplicativo e use "Ativar".
4. Guarde os **códigos de recuperação** num lugar seguro. Eles aparecem uma única vez, e cada um vale uma vez. Marque "Guardei os códigos num lugar seguro" e use "Continuar".

Nos acessos seguintes, depois da senha, digite o código do aplicativo ou um código de recuperação.

### Esqueci a senha

Em "Esqueci a senha", informe o e-mail. O link do e-mail leva à nova senha, digitada duas vezes. **Todas as sessões da conta terminam** quando a senha muda.

### Sessão

- "Sair", no cabeçalho, encerra a sessão.
- A sessão termina sozinha depois de um tempo sem uso e depois de uma duração máxima, configurados no servidor. Aí o sistema volta à tela "Entrar" e, depois do acesso, à tela em que você estava.
- Se uma tela mostrar "Não foi possível carregar esta tela", com o motivo (por exemplo, sem conexão com o servidor), use "Tentar de novo".

## 7.4 Conta: perfil, consentimentos e dados

O grupo "Conta" do menu tem os itens abaixo.

- **"Perfil":** só o nome é editável. A graduação, o e-mail, a data de nascimento e a situação do MFA aparecem só para leitura. A graduação é atribuída pelo gestor do dojo ou pela administração. Mostra as sessões ativas. Se não reconhecer uma sessão, redefina a senha por "Esqueci a senha": todas as sessões terminam.
- **"Consentimentos":** por dojo em que você é kendoca. O consentimento de **serviço** é preciso para analisar e enviar vídeos e keypoints; o de **treino de modelos** só fica registrado. Revogar vale para os envios seguintes; o que já foi enviado continua guardado. Os termos são rascunho, sem validação jurídica.
- **"Compartilhamentos":** você concede ao professor ou gestor do dojo, pelo e-mail dele, acesso às suas análises; os vídeos ficam de fora, salvo se você incluí-los. A revogação vale na hora. Professor e gestor veem aqui os compartilhamentos recebidos.
- **"Dados e exclusão":**
  - **Exportação:** pede um arquivo com os seus dados, preparado pelo servidor. O link de download é gerado no clique e vale 5 minutos.
  - **Exclusão da conta:** pede a senha, um código do MFA e uma frase digitada. A exclusão fica agendada por um prazo, e a sessão termina. Até lá, o link do e-mail cancela o pedido.
- **"Menores":** só para quem é responsável por alguém (seção 7.9).

## 7.5 Dojo

As telas do dojo ficam no grupo "Administração". O kendoca, que não tem esse grupo, chega à "Visão geral" por "Abrir dojo", no cartão do dojo em "Início". Com mais de um dojo, o menu vale para o dojo mostrado no seletor do cabeçalho; o navegador guarda só qual foi o último.

- **"Visão geral":** os seus vínculos e "Sair do dojo". O gestor também renomeia o dojo.
- **"Contas"** (gestor): as pessoas com vínculo ativo no dojo, com e-mail, papéis, graduação e data de entrada, e busca por nome. É só para consulta; as mudanças ficam em "Membros". O e-mail de menores não aparece. Cada consulta fica registrada na auditoria.
- **"Membros":** o professor vê nome e graduação.
  - O gestor atribui a graduação de qualquer membro, inclusive a própria. A lista tem "Não informada", "Sem graduação", do 6º ao 1º Kyu e do 1º ao 10º Dan; escolha e use "Salvar a graduação".
  - O gestor também troca o papel e encerra o vínculo, sempre com confirmação.
- **"Convites":** o professor convida só kendocas. O gestor convida qualquer papel, vê os pendentes e revoga. Quem recebe o convite abre o link do e-mail, entra (ou cria a conta) e usa "Aceitar o convite". O kendoca vai em seguida para os consentimentos.
- **Auditoria:** o que acontece no dojo fica registrado, e só o administrador da plataforma consulta (seção 8.5). O gestor pode pedir a consulta a ele.

## 7.6 Ensino

Itens do grupo "Desempenho do Dojo" (professor e gestor) ou "Meu acompanhamento" (kendoca).

- **"Atividades":** todos os membros veem as atividades. Professor e gestor criam, com título, descrição e data opcionais. Quem criou, ou um gestor, cancela.
- **"Metas":** o kendoca vê as próprias. O professor escolhe um aluno entre os compartilhamentos recebidos, cria a meta e a conclui ou cancela.
- **"Pareceres":** o kendoca lê os próprios. O professor escreve uma avaliação ou um feedback; antes de enviar, vê a prévia. **O parecer não se altera nem se apaga** depois de enviado.

## 7.7 Analisar uma luta ou um treino (kendoca)

Só no ambiente local de desenvolvimento, nesta versão (seção 7.1). É preciso o consentimento de serviço vigente no dojo; sem ele, a tela leva aos consentimentos.

1. No menu, em "Análise", abra "Nova luta gravada" ou "Novo treino" e escolha o vídeo no computador. **O vídeo não sai do computador**, salvo se você ligar o envio (passo 4).
2. A tela mostra como a pose está rodando: **WebGPU** (placa de vídeo) ou **CPU**, com o motivo quando é CPU. Na CPU, a análise é bem mais lenta.
3. O processamento anda quadro a quadro, com o tempo processado, os quadros e quantos tiveram alguém. "Cancelar" para a qualquer momento. Sem ninguém no vídeo, a tela avisa que o resultado pode sair com dados insuficientes.
4. **Envio do vídeo (opcional, desligado):** ligado, a tela mostra a declaração sobre as outras pessoas que aparecem no vídeo, e o vídeo só vai depois do aceite. Aceita MP4 e WebM.
5. Os keypoints vão ao servidor, que faz a análise. O andamento aparece na tela. Se o envio falhar, dá para tentar de novo sem processar outra vez.
6. No fim, o resumo e "Ver o resultado".

### Escolher a placa de vídeo no Windows

Em computadores com duas placas de vídeo, o SenpAI pede a de maior desempenho, mas a configuração do Windows pode mandar o navegador usar a econômica. A página não consegue mudar isso. Durante a análise, a tela mostra a placa em uso, em "Placa de vídeo".

1. No Windows, abra Configurações → Sistema → Tela → Elementos gráficos.
2. Escolha o seu navegador na lista. Se ele não aparecer, adicione-o.
3. Em "Preferência de GPU", marque "Alto desempenho".
4. Feche todas as janelas do navegador e abra de novo.

Cada navegador tem a sua própria configuração. "Alto desempenho" gasta mais bateria: em notebooks, prefira usar na tomada.

## 7.8 Resultado, histórico e desempenho

### Resultado da análise

- **Player:** três fontes de imagem. A primeira é o vídeo enviado. A segunda é o arquivo do seu computador, reaberto: a tela confere tamanho e duração, mas não garante que seja o mesmo arquivo. A terceira é só o esqueleto, sobre fundo neutro.
  - O esqueleto acompanha o tempo de cada quadro.
  - A linha do tempo tem os golpes e as repetições, e clicar num marcador leva ao momento dele.
  - "Quadro anterior" e "Quadro seguinte" andam quadro a quadro, também pelas setas do teclado; a barra de espaço toca e pausa.
- **Luta:**
  - Golpes por lado (Aka e Shiro) e por veredito: VÁLIDO, INVÁLIDO ou INCONCLUSIVO, sem placar.
  - Cada golpe mostra os 6 pilares. Um pilar **não medido** mostra o motivo, nunca uma nota.
  - Também aparecem os golpes sem tipo determinado, o acompanhamento de Aka e Shiro e as ressalvas da análise.
- **Treino:** por praticante, a presença, a cadência, as repetições, a nota geral e os pilares de 0 a 100 (ou o motivo de não haver nota). Também o diagnóstico: o que melhorar, onde e por quê, com os momentos clicáveis, mais os pontos fortes e os exercícios recomendados. Os textos do diagnóstico ficam em português.
- **"Corrigir Aka e Shiro"** (kendoca, na luta): sem a imagem, o sistema pode trocar os lados. A correção gera uma **análise nova**, com os lados trocados; a original fica como está, e as duas apontam uma para a outra.
- **"Revisões do professor":** o professor com o compartilhamento confirma, discorda ou marca falso positivo, com notas e prévia. A avaliação original fica ao lado, sem mudança.
- **"Vídeos da sessão":** até 4 vídeos da mesma sessão, lado a lado, sem sincronizar. O kendoca pode "Adicionar outro ângulo à sessão"; esse vídeo não é analisado.
- **Exportar:** "Exportar em JSON" (a análise como o servidor entregou) e "Exportar em Markdown" (o conteúdo da tela, no idioma escolhido). O arquivo é gerado no navegador, sem o vídeo e sem os keypoints. Não há PDF nem planilha nesta versão.

### Histórico ("Análises")

- O kendoca vê as próprias análises. Professor e gestor escolhem um aluno entre os compartilhamentos recebidos.
- Filtros por tipo (lutas, treinos ou os dois) e por período, guardados no endereço. "Limpar os filtros" volta à lista inteira.
- Cada item mostra a contagem por veredito (luta) ou a nota geral de cada praticante (treino).

### Desempenho

- Usa as até 100 análises mais recentes do período, com aviso quando há mais.
- **Lutas:** colunas por veredito, uma por luta, com **os dois lados somados**, porque o sistema não sabe qual lado é você.
- **Treinos:** gráficos da nota geral e dos pilares, de 0 a 100, só com os treinos de um praticante. Um ponto sem medida interrompe a linha e nunca vira zero.
- Com menos de 2 pontos, o gráfico dá lugar a "dados insuficientes". Cada gráfico tem uma tabela equivalente, com o link para cada análise.

## 7.9 Responsável pelo menor

- O menor se cadastra com o e-mail do responsável. O responsável recebe um link, entra (ou cria a conta, com MFA) e confirma.
- Em "Conta" → "Menores": a lista dos menores e, para cada um, os consentimentos por dojo, a exportação e a exclusão da conta do menor.
- Revogar o consentimento de serviço do menor suspende a conta dele até que o consentimento seja concedido de novo.
- Na maioridade, a tutela termina e o próprio titular passa a decidir.

## 7.10 Administração da plataforma

Em "Administração", o administrador tem "Contas", com todas as contas da plataforma, busca, filtros e as ações de suspender, reativar e reiniciar a verificação em duas etapas, e "Lista de dojos". O administrador também tem o grupo "Treinamento do Modelo", com o registro de fontes, licenças e vídeos e o motor de análise. Os procedimentos estão no [guia administrativo](08-guia-administrativo.md).

### Trazer vídeos para o treinamento

Em "Treinamento de IA", escolha de onde vêm os vídeos: "Do meu computador" ou "Da internet". Cada caminho tem passos numerados, e o próximo fica em destaque.

**Do meu computador:**

1. Clique em "Escolher a pasta".
2. Na primeira vez, confirme a origem dos vídeos da pasta.
3. A análise começa sozinha e segue a fila da pasta inteira. Deixe a aba aberta e visível. Se o endereço não tiver o modelo de análise, um aviso no alto diz que ali os vídeos são só registrados.
4. Em "Marcar os lutadores", abra um vídeo já analisado e clique primeiro no Aka (fita vermelha) e depois no Shiro (fita branca), num momento em que os dois apareçam bem e separados.
   - A fita fica nas costas. Se não der para ver, avance ou volte o vídeo, ou use "Não dá para ver a fita": os dois viram lutador 1 e lutador 2.
   - O sistema segue os dois. Se perder um deles, ele para nesse ponto, mesmo que você já tenha marcado mais à frente: avance até os dois aparecerem e clique de novo. Se não quiser marcar aquele pedaço, use "Deixar este trecho sem marcar".
   - Se um lutador estiver atrás do Shinpan ou do outro lutador, use "O Shiro está encoberto" (ou o Aka). O sistema segue o outro e, quando alguém aparece ali, para e pergunta se é ele.
   - Use "O Shiro saiu de cena" só para quem saiu mesmo: o sistema para de procurar por ele até a próxima marca. Se a luta acabou, use "Ninguém luta daqui em diante".
   - No fim, aparecem os golpes sugeridos. Toque o vídeo e confira se cada nome fica na mesma pessoa: no corpo a corpo, o sistema pode trocar os dois. Se trocar, pare ali e use "Corrigir daqui".
   - O sistema também confere a cor das fitas, no seu computador. Se elas não combinarem com os nomes, ele mostra o ponto e pergunta: olhe as costas dos dois e responda "Trocar daqui em diante" ou "Está certo". Ele só opina quando vê as fitas, então confira você também.
   - Em "Trechos em que faltou um lutador", veja se alguém ficou de fora por engano.
   - Se o vídeo foi acompanhado por uma versão anterior do sistema, use "Refazer com as minhas marcas". As suas marcas ficam, os golpes sugeridos são refeitos, e o sistema só para nos pontos que você ainda não respondeu.
   - Nos vídeos marcados antes dos lados, use "Dizer quem é o Aka" e responda em cada marca.
   - Os golpes são só sugestões, e muitas podem estar erradas. Quem diz o que foi é você, no passo 5.
5. Em "Revisar os golpes", assista a cada golpe sugerido e responda. São até 100 por vez, em ordem sorteada, só dos vídeos da pasta aberta.
   - Acima do vídeo está o que o sistema detectou, por exemplo "Men de Aka". O trecho tem 2 segundos antes e 2 depois.
   - No impacto, o vídeo para por 1 segundo, com o nome do golpe e um círculo onde ele teria acertado. O círculo é uma estimativa e não prova que houve contato.
   - O trecho se repete sozinho. Para rever o impacto, use "Ir para o impacto". Use 1/2 ou 1/4 para ver mais devagar, ou avance quadro a quadro.
   - Escolha "Ippon", "Golpe inválido", "Não tem golpe" ou "Descartar", que quer dizer "não dá para saber".
   - Se houve golpe, confira quem golpeou e escolha a técnica. Se ela não aparece bem, use "Não deu para ver".
   - O nome mostrado pode estar errado: responda pelo que você vê. Por isso a técnica não vem marcada, e os motivos de dúvida só aparecem depois da sua resposta.
   - Cada resposta é salva na hora: você pode parar e continuar outro dia. Para mudar uma, abra "Últimas respostas" e clique em "Corrigir".
   - Só treina a resposta de quem tem 2º Dan ou mais no cadastro. Por enquanto, as respostas ficam guardadas: o treino ainda não existe.

**Da internet:** o sistema procura vídeos de Kendo no YouTube. Baixar os vídeos ainda não está disponível.

1. **Na primeira vez,** crie a chave no passo 1 e guarde-a com o arquivo `tools/coletor/guardar-chave.cmd`, aberto com dois cliques. A tela passa a mostrar "Coletor ligado".
2. Clique em "Buscar vídeos". Os canais novos aparecem no passo 3.
3. Em cada canal, clique em "Autorizar" só se você tem a permissão do dono: confirme os quatro itens e escreva onde está o documento. Senão, clique em "Rejeitar".

Dá para mudar a decisão depois, em "Canais já decididos". Para um canal que a busca não achou, use "Incluir um canal pelo link" e faça uma busca antes de autorizar.

## 7.11 Mensagens frequentes

| Mensagem | O que significa |
| --- | --- |
| "E-mail ou senha incorretos." | Os dados não conferem. A mensagem é a mesma com ou sem conta |
| "Muitas tentativas. Aguarde um pouco e tente de novo." | Tentativas demais na conta ou no endereço. Espere alguns minutos |
| "Esta conta está suspensa." | A administração suspendeu a conta. Procure o gestor do seu dojo |
| "Sua sessão expirou. Entre de novo." | A sessão terminou por tempo ou foi encerrada |
| "Sem conexão com o servidor. Confira a internet e tente de novo." | O navegador não alcançou o servidor |
| "O servidor está ocupado. Tente de novo em alguns segundos." | Pedidos demais ao mesmo tempo |
| "Link inválido, usado ou expirado." | O link do e-mail já foi usado ou venceu. Peça outro |

## 7.12 Limitações desta versão

- A análise só funciona no ambiente local de desenvolvimento (#5).
- A análise não foi validada com vídeo real de Kendo: os testes usam vídeos sintéticos (#24).
- Inglês e japonês mostram o texto em português até a tradução.
- O sistema não sabe se o kendoca é Aka ou Shiro numa luta.
- Sem PDF nem planilha do resultado; sem trocar a senha estando logado, encerrar outra sessão ou gerar novos códigos de recuperação. A administração do MFA por usuário está na #164.
- Testado só no Chromium, no computador. O smartphone não é cliente completo (PR-03).
