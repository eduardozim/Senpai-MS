# Fase 09: laboratório de IA

- **Issue:** [#275](https://github.com/eduardozim/Senpai-MS/issues/275), com as etapas em issues próprias (F09-01: [#276](https://github.com/eduardozim/Senpai-MS/issues/276))
- **Requisitos:** PR-05, PR-07 e PR-08
- **Gate:** AC-07 e AC-06:
  - importação, exportação, treino e rollback testados;
  - conjuntos de treino, validação e teste separados, sem vazamento entre eles;
  - dados sem autorização excluídos do treino.
- **Entregáveis do kit:** ferramenta de rotulagem, gerenciadores de datasets, experimentos, modelos e regras, tarefas de treino, comparações e trilha de aprovação.

**Objetivo:** transformar vídeos licenciados em golpes revisados por kendocas, treinar com eles e só trocar o modelo em uso quando o novo provar que é melhor.

**Caminho de cada vídeo:** busca ou pasta no computador → poses → golpes sugeridos → curadoria → dataset → treino → comparação → aprovação do responsável.

## Plano em vigor: treinamento quase autônomo (2026-12-28)

O responsável pediu um fluxo como o do legado: o sistema procura e baixa os vídeos, analisa, separa as dúvidas para a curadoria e treina. Ele aprovou o plano desta seção em 2026-12-28. Onde ele difere das decisões LB a LF e CA, abaixo, vale este plano.

**O ciclo:**

1. **Busca** no YouTube, com os termos do legado, e nos regulamentos oficiais.
2. **Canal novo:** o sistema avisa que ainda não há autorização, e o responsável autoriza ou rejeita.
3. **Download** dos canais autorizados para uma pasta do computador.
4. **Extração das poses,** no navegador. Os vídeos que o responsável coloca direto na pasta entram aqui.
5. **Golpes sugeridos** e escolha das dúvidas.
6. **Curadoria:** o responsável responde Ippon, Golpe inválido, Não tem golpe ou Descartar, e corrige a técnica.
7. **Treino e comparação** com o modelo em uso. Cada rodada fica registrada.
8. **Troca do modelo,** só com a aprovação do responsável.

Uma etapa sem dados suficientes é pulada, com o motivo.

| # | Decisão |
| --- | --- |
| LG2 | Para os vídeos que o responsável coloca na pasta, uma confirmação por pasta: podem treinar IA, podem ter uso comercial, não têm menores, e todos os filmados autorizaram |
| LG3 | Um modelo novo só entra em uso com o clique do responsável |
| LG4 | O ciclo nunca muda sozinho os limiares das regras de Kendo; no máximo, sugere ([ADR 0001](adr/0001-regras-kendo-medicao-explicita.md)) |
| LG5 | A análise roda no navegador, com a página aberta e visível ([ADR 0006](adr/0006-inferencia-somente-no-navegador.md)) |
| LG6 | "Ippon" e "Golpe inválido" ensinam que foi um golpe. A resposta completa fica guardada, mas o modelo não decide Ippon |
| LG7 | A classificação da modalidade de treino fica para depois do piloto |
| LH1 | O canal encontrado fica como aguardando, autorizado ou rejeitado. Para autorizar: as quatro confirmações, a validade, se houver, e onde está o documento, nunca o contrato. O rejeitado não é avisado de novo, e dá para voltar atrás. O responsável também pode colar o link de um canal |
| LH2 | Só baixa sozinho de canal autorizado. Vídeo com licença Creative Commons passa pelo mesmo aviso |
| LH3 | Limites do legado, ajustáveis: 3 vídeos por rodada, até 20 minutos cada e 10 GB no total. Para se faltar espaço no disco |
| LH4 | A busca e o download rodam no computador do responsável, por um botão ou pelo Agendador de Tarefas do Windows |
| LH5 | O coletor pode usar os cookies de uma conta separada, cadastrada pelo responsável. Se o YouTube recusar, para e avisa, sem insistir (texto da LJ7; antes, sem conta nenhuma) |

A LG1 (não buscar na internet) foi retirada pelo responsável.

**Curadoria e treino:**
- até 100 dúvidas por vez, das que mais ensinam para as que menos ensinam, com uma amostra pequena do que o sistema dá como certo;
- só resposta de pessoa treina. O peso é o número do Dan, e abaixo de 2º Dan não treina (LB5);
- cerca de 20% das lutas servem só para testar (LB6);
- o modelo anterior fica guardado, e as análises antigas não mudam (LB7).

**Treino do zero na versão 1.0:** por decisão do responsável, nada do treinamento do legado é usado, nem os 774 vídeos, porque a eficácia dele não foi comprovada na prática. Apagar esses registros exige proposta própria.

**Termos do YouTube:** eles proíbem o download automatizado sem autorização do próprio YouTube, mesmo com a licença do dono do canal. O responsável foi avisado e aceitou o risco ([ADR 0003](adr/0003-dados-externos-treino-e-retencao-de-videos.md), adendo de 2026-12-28).

## Ponto de partida (em 2026-12-26)

**Informado pelo responsável, sem conferência documental:**
- há licença de 3 a 4 canais do YouTube, que permite treinar IA e o uso comercial; um deles tem mais de 900 vídeos;
- não aparecem menores, e há permissão de todos os filmados;
- os revisores são o responsável (2º Dan) e, depois dos primeiros testes, donos dos canais e praticantes de 2º, 3º e 4º Dan.

**Observado no código:**
- **Detecção de golpes e técnica:** regras fixas sobre as poses, portadas na F03. Nenhum modelo treinado está em uso; o YOLO26 só dá os pontos do corpo.
- **Modelos do legado,** não portados: o filtro de golpes (`strike_classifier.py`) é uma regressão logística sobre 16 medidas, e o classificador de técnica (`technique_classifier.py`), uma softmax sobre 17. Rodam em CPU, com numpy, e são salvos em JSON.
- **Dados do legado:** 1.180 falsos positivos contra 32 verdadeiros, 774 vídeos do YouTube sem licença e um conjunto de teste sintético. Ficam como histórico e não alimentam o treino novo ([ADR 0003](adr/0003-dados-externos-treino-e-retencao-de-videos.md)).
- **Revisão humana:** já existe na tela de resultado, guarda a graduação de quem revisou e não alimenta treino.
- **Consentimento de treino:** já existe separado do de serviço, mas só fica registrado. O termo atual diz que nenhum dado é usado em treino. Usar vídeos de contas do sistema pede o termo novo da parte 3b-2.
- **Espaço em disco:** cerca de 46 GB livres no D: e 25 GB no C:.

## Decisões do responsável (2026-12-26)

| # | Decisão |
| --- | --- |
| LB1 | **O que aprende:** primeiro, se o movimento foi mesmo um golpe; depois, a técnica (Men, Kote, Do, Tsuki). Modelos pequenos, do tipo que o legado já usa, sem GPU. O YOLO26 e as regras de Kendo não mudam |
| LB2 | **Extração das poses:** no navegador, com o mesmo motor do sistema, lendo uma pasta. O modelo aprende com as mesmas poses que verá no uso, e o [ADR 0006](adr/0006-inferencia-somente-no-navegador.md) continua valendo |
| LB3 | **Vídeos:** ficam na pasta do responsável até a revisão terminar, porque o revisor precisa assistir ao golpe. O descarte vem depois, sempre com a confirmação dele |
| LB4 | **Licença:** cada vídeo tem canal, licença, finalidade e hash. Sem licença registrada, não entra no treino. Os 774 vídeos antigos continuam bloqueados (#7) |
| LB5 | **Peso por Dan:** igual ao número do Dan, como no legado. Quem tem menos de 2º Dan não alimenta o treino |
| LB6 | **Teste separado:** cerca de 20% das lutas ficam fora do treino, sem repetir luta, evento nem, quando der para identificar, praticante. Nelas, dois revisores avaliam sem ver a resposta do outro, com um 3º ou 4º Dan |
| LB7 | **Troca de modelo:** só com melhora no teste separado e a aprovação do responsável. A versão anterior fica guardada, e as análises antigas não mudam |
| LB8 | **Piloto:** cerca de 30 vídeos de um canal, antes do acervo inteiro |

A LB3 e a LB5 estão também no adendo do ADR 0003.

### Diferença em relação ao legado

O filtro do legado aprende se o golpe **vira ponto**. Pela LB1, o novo aprende se o movimento **foi um golpe**. A técnica de cálculo pode ser reaproveitada, mas os rótulos são outros, e o resultado não é comparável com o do legado. Nenhum dos dois modelos decide Ippon, e a probabilidade deles não é nota de qualidade técnica.

## Origem dos vídeos

- **Obtenção:** pelo download dos canais autorizados (LH1 a LH5) ou pelos arquivos que o responsável coloca na pasta, como os exportados pelo dono do canal (Google Takeout ou YouTube Studio).
- **Licenças:** o registro guarda a referência e o alcance, nunca o contrato nem dados pessoais. A validação jurídica dos textos está pendente.

## Fontes, licenças e vídeos (F09-02, #278)

Decisões aprovadas pelo responsável em 2026-12-27:

| # | Decisão |
| --- | --- |
| LC1 | Tabelas próprias, separadas dos dojos |
| LC2 | Só o administrador da plataforma |
| LC3 | A licença é de um canal e guarda: treino permitido, uso comercial permitido, validade, declarações de que não há menores e de que todos os filmados autorizaram, e onde está o documento. O contrato nunca entra no sistema |
| LC4 | "Pode treinar" é calculado a cada consulta, com os motivos |
| LC5 | Retirar uma licença bloqueia todos os vídeos dela; retirar um vídeo bloqueia só ele. O histórico fica |
| LC6 | Se o vídeo é um dos 774 bloqueados do legado, o sistema avisa e pede confirmação, item a item. Desde a LI8, autorizar o canal na busca já vale como confirmação para os vídeos dele |
| LC7 | O manifesto do ADR 0003 é gerado sem nome nem endereço do canal, e só vai para o Git com aprovação |

### F09-02a: backend

- **Rotas:** `/api/v1/admin/laboratorio`, com fontes, licenças, vídeos e manifesto. Nenhuma recebe o arquivo do vídeo, só o hash e o tamanho.
- **Tabelas:** `app.lab_fonte`, `app.lab_licenca` e `app.lab_video`, com RLS para o administrador da plataforma. A API não consegue apagar vídeos nem alterar os termos de uma licença já registrada. Fonte e licença só se apagam como na seção "Corrigir e apagar uma fonte".
- **Regra:** `senpai_backend/laboratorio/regras.py`. O vídeo só pode treinar sem nenhum destes motivos:
  - vídeo retirado, com finalidade de referência ou bloqueado no legado sem confirmação;
  - sem licença, ou com licença retirada, vencida ou que ainda não começou;
  - licença sem permissão de treino ou de uso comercial, ou sem uma das duas declarações.

Escolhas da implementação, dentro das decisões acima:

- **Licença não se edita:** para corrigir ou renovar, registra-se outra e aplica-se aos vídeos da fonte de uma vez.
- **Retirada sem volta:** o vídeo retirado também não pode ser registrado de novo.
- **Tipo da fonte:** canal do YouTube ou gravações próprias. No canal, o ID do YouTube é obrigatório, porque é por ele que se reconhece um vídeo bloqueado do legado.
- **Finalidade:** treino ou referência. O vídeo de referência, que serve só para medir, nunca treina.
- **Validade:** conta o dia de São Paulo, com o primeiro e o último dia incluídos.

**Limites:**
- As permissões e as declarações são informadas pelo administrador; o sistema não confere os documentos.
- O bloqueio do legado compara o ID do YouTube. O mesmo vídeo com outro ID não é reconhecido.
- Só há o bloqueio se o legado tiver sido importado naquele banco.

### F09-02b: tela

> Substituída em 2026-12-28 pela página única da F09-03b-2. Fica como histórico.

Em `/admin/laboratorio`, com item próprio no menu: "Treinamento de IA", no grupo "Treinamento do Modelo" (#281). Decisões aprovadas pelo responsável em 2026-12-27:

| # | Decisão |
| --- | --- |
| LD1 | Página própria no menu, só para o administrador da plataforma |
| LD2 | Um vídeo por vez. O navegador calcula o hash, e o arquivo não é enviado. O registro em lote fica para a F09-03 |
| LD3 | Limite de 1 GB por arquivo, porque o cálculo carrega o arquivo inteiro na memória. A F09-03 precisa de leitura em partes |
| LD4 | O campo aceita o link do YouTube ou o ID, e recusa o que não for nenhum dos dois |
| LD5 | As permissões e declarações começam desmarcadas. Dá para salvar sem elas, com aviso de que os vídeos ficam bloqueados |
| LD6 | Aplicar, retirar e liberar pedem confirmação, com o efeito e se tem volta |
| LD7 | O manifesto é baixado em JSON; nada vai para o Git sozinho |

- **Resumo:** quantos vídeos podem treinar e quantos cada motivo bloqueia, contados a partir do manifesto.
- **E2E:** `e2e/laboratorio.spec.ts` só roda no CI, porque o laboratório não apaga vídeos.
- **Limite:** licença e vídeo cadastrados com erro não se editam. Para a licença, registra-se outra; o vídeo é retirado.

### Corrigir e apagar uma fonte (#299)

Pedido do responsável em 2026-12-28, depois de cadastrar um canal errado. Decisões aprovadas no mesmo dia:

| # | Decisão |
| --- | --- |
| CA1 | O nome e o endereço da fonte se corrigem a qualquer momento. O tipo não muda |
| CA2 | Só se apaga a fonte que nunca teve vídeo registrado. As licenças dela são apagadas junto |
| CA3 | A fonte com vídeos, mesmo retirados, não se apaga, para não perder o histórico da licença. A tela explica e sugere corrigir ou retirar a licença |
| CA4 | A confirmação mostra o nome e avisa que não tem volta |
| CA5 | Só o administrador da plataforma. As duas ações ficam na auditoria, sem o nome do canal |

- **Rotas:** `PUT` e `DELETE /api/v1/admin/laboratorio/fontes/{fonte_id}`.
- **Banco:** a migração `b2f6d8a41e73` só dá permissões ao `senpai_app`. A chave estrangeira do vídeo repete a trava da CA3.

## Importação da pasta e extração das poses (F09-03, #299)

Decisões aprovadas pelo responsável em 2026-12-28:

| # | Decisão |
| --- | --- |
| LE1 | A pasta é escolhida na tela. Os vídeos não são enviados nem copiados. Para continuar outro dia, escolhe-se a mesma pasta, e cada vídeo é reconhecido pelo hash |
| LE2 | Registro em lote, com uma licença e uma finalidade para todos. O ID do YouTube vem do nome do arquivo, quando está entre colchetes, ou do link colado; nunca é adivinhado pelo título |
| LE3 | Hash calculado em partes, sem o limite de 1 GB. Código próprio, sem dependência nova, conferido com o cálculo do próprio navegador |
| LE4 | Só extrai com licença válida, conferida pelo servidor no início e em cada envio. O vídeo de referência também é extraído, mas nunca treina |
| LE5 | Poses em tabela própria, só para o administrador, com os arquivos cifrados. Guarda o modelo, GPU ou CPU, os quadros, o fps medido e as falhas |
| LE6 | Retomada: as poses vão em pedaços de cerca de 1 minuto de vídeo, e a extração continua do último pedaço recebido |
| LE7 | Recusa automática só por fato: arquivo ilegível, nenhum quadro ou nenhuma pessoa. Fps baixo, falhas e menos de duas pessoas viram aviso com o número, sem limite inventado |
| LE8 | "Não serve" é marcado pela pessoa: cortes, câmera lenta, câmera em movimento, lutador fora do quadro ou outro. Pode ser desfeito |
| LE9 | Um vídeo por vez, com fila, progresso, tempo restante, pausa e cancelamento. Pede ao navegador para manter a tela ligada; com a aba escondida, a extração pausa |
| LE10 | Retirar um vídeo apaga as poses dele, sem volta; o registro da retirada fica. Retirar uma licença só bloqueia |

### F09-03a: servidor

- **Rotas,** em `/api/v1/admin/laboratorio`, só para o administrador da plataforma:

| Rota | O que faz |
| --- | --- |
| `POST /videos/procurar` | Devolve os vídeos já registrados com os hashes informados, até 200 por vez |
| `POST /videos/{id}/extracao` | Abre a extração, ou devolve a que está aberta |
| `PUT /extracoes/{id}/pedacos/{n}` | Recebe um pedaço das poses |
| `POST /extracoes/{id}/concluir` | Conclui, ou recusa se não houve quadro ou pessoa |
| `POST /extracoes/{id}/arquivo-ilegivel` | Recusa, porque o navegador não leu o arquivo |
| `POST /extracoes/{id}/cancelar` | Cancela e apaga os pedaços recebidos |
| `PUT` e `DELETE /videos/{id}/nao-serve` | Marca e desfaz o "não serve" |

- **Tabela:** `app.lab_extracao`, uma linha por tentativa, com RLS para o administrador. Cada vídeo tem no máximo uma extração aberta ou concluída. A API não apaga linhas.
- **Arquivos:** `laboratorio/poses/{extracao}/{n}`, cifrados como os demais.

Escolhas da implementação, dentro das decisões acima:

- **O que bloqueia a extração:** os mesmos motivos que bloqueiam o treino, menos a finalidade de referência. A marca "não serve" bloqueia os dois.
- **Licença perdida no meio:** o envio é recusado, mas nada é apagado. Com uma licença válida de novo, a extração continua.
- **Origem dos quadros:** o `source_id` de cada quadro tem de ser o ID do vídeo. As poses de um vídeo não entram em outro, e o nome do arquivo não é guardado.
- **Pedaço repetido:** aceito, sem mudar nada. Com outro conteúdo, ou fora de ordem, é recusado.
- **Pedaço inválido:** nada dele fica, e a extração continua aberta.
- **Medidas:** fps, maior intervalo entre dois quadros, quadros com alguém e quadros com duas pessoas ou mais. São contagens do motor, não uma nota do vídeo.
- **Depois de recusar ou cancelar,** o vídeo pode ser extraído de novo, do começo.

**Limites:**
- O servidor confere os quadros, mas não tem como saber se eles vieram mesmo daquele arquivo.
- Uma extração só continua com o mesmo modelo e no mesmo modo, GPU ou CPU. Para trocar, é preciso cancelar e recomeçar.
- Não há rota para refazer uma extração já concluída.
- A retirada apaga os arquivos em uso. As cópias de segurança já feitas da pasta dos objetos não mudam.
- A migração `a7d4e1c95b36` não volta enquanto houver extrações ou vídeos marcados.

### F09-03b: tela

Decisões aprovadas pelo responsável em 2026-12-28:

| # | Decisão |
| --- | --- |
| LF1 | Duas entregas: 03b-1, com pasta, hash, registro em lote e "não serve"; 03b-2, com a fila de extração |
| LF2 | Página "Importar pasta" dentro de cada fonte. Sair dela com a extração rodando pede confirmação; o que já foi enviado fica guardado |
| LF3 | Seletor de pasta comum do navegador, com as subpastas. A tela avisa que os vídeos não saem do computador, porque o navegador pode falar em "enviar" |
| LF4 | Hash em segundo plano e em partes, lembrado só neste navegador, com botão para esquecer. Antes de extrair, o arquivo é conferido de novo |
| LF5 | A lista separa os novos, os já registrados, os repetidos na pasta e os sem ID. A pessoa confere e confirma; a falha de um vídeo não para os outros |
| LF6 | Extrai todos os quadros, como a análise atual |
| LF7 | Sem conexão ou com a sessão vencida, a fila pausa e continua do último pedaço. Arquivo ilegível é recusado, e a fila segue |
| LF8 | Se a GPU cair para a CPU no meio, a fila pausa e pergunta se recomeça aquele vídeo |
| LF9 | Medidas na lista, só como números: fps, maior intervalo, quadros com duas pessoas e até onde o vídeo foi lido |
| LF10 | A confirmação de retirar um vídeo diz que as poses são apagadas, sem volta |

**F09-03b-1.** A página saiu na 03b-2; o hash, a lembrança e os formatos continuam em uso:

- **Hash:** `src/importacao/sha256.ts`, sem dependência, num worker por arquivo. Medido em 2026-12-28 no Edge desta máquina: um arquivo de 1,1 GB em cerca de 10 segundos, com o mesmo hash do Node.js. O limite de 1 GB saiu também do registro de um vídeo só, e a LD3 deixou de valer.
- **Lembrança:** fica no `localStorage`. A chave é um hash do caminho, do tamanho e da data do arquivo; o nome não é guardado.
- **Formatos aceitos na pasta:** MP4, M4V, MOV, WebM e MKV, ou o que o navegador disser que é vídeo. Aceitar no registro não garante que o navegador consiga abri-lo na extração.
- **Falha no lote:** só o vídeo repetido não para os outros. Falta de conexão, de permissão ou de licença interrompe o lote, porque aconteceria com todos; dá para continuar dos que faltam.

**F09-03b-2 (entrega 1 do plano em vigor),** em `/admin/laboratorio`. As telas de canais, licenças e registro de um vídeo, e a página de importação da 03b-1, saíram; as rotas delas no servidor continuam, para a entrega 2.

- **Uma página só:** escolher a pasta, confirmar uma vez (LG2), e o sistema separa os vídeos novos, registra e extrai as poses.
- **Confirmação:** cria no servidor uma fonte do tipo "gravações próprias", com o nome da pasta, e uma licença com as quatro garantias. Dá para retirá-la na mesma página. O nome da pasta vai para o servidor; o nome dos arquivos, não.
- **Pasta lembrada:** no Edge e no Chrome, fica guardada só naquele navegador e abre sozinha na volta, se ele ainda permitir. Nos outros, é escolhida a cada visita.
- **Fila:** um vídeo por vez e uma aba por vez, com andamento, tempo restante e pausa. Pede ao navegador para manter a tela ligada. Sair da página pede confirmação.
- **Pedaços:** 1 minuto de vídeo ou 16 MiB. Ao parar, perde-se só o que ainda não foi enviado.
- **Falhas:**
  - a falha de um vídeo não para os outros. Conta também o vídeo que fica 1 minuto sem entregar imagem com a página visível;
  - sem resposta do servidor, a fila tenta de novo a cada 30 segundos;
  - motor, sessão ou navegador sem suporte pausam a fila.
- **Modelo ausente:** sem o modelo de análise no endereço, os vídeos são registrados, e a página avisa que as poses não podem ser extraídas.

**Conferido em 2026-12-28,** no Edge desta máquina, com o modelo real, um vídeo sintético de 12 segundos e a API simulada:
- em três rodadas seguidas, os 360 quadros foram lidos, em ordem e sem falta;
- a retomada a partir do quadro 240 continuou no 241, sem repetir nem pular;
- um arquivo que não era vídeo foi recusado, e a fila seguiu.

O vídeo é um desenho, e o motor não achou pessoas nele: isso confere a leitura, não a qualidade das poses.

**Limites:**
- Outra pasta com o mesmo nome conta como a mesma, e a confirmação vale para ela. A tela avisa.
- A extração só funciona no endereço de desenvolvimento, porque a versão em contêiner não leva o modelo (#5).
- Se o navegador travar por um instante, alguns quadros se perdem: nas rodadas em que o teste capturou a tela no meio da leitura, faltaram de 3 a 6 dos 360. A medida "maior intervalo entre dois quadros" mostra essa falha.
- "Pode treinar" fala só da confirmação e das marcas do vídeo. Um vídeo com as poses recusadas também aparece assim.
- Ainda não foi testada com um vídeo real nem contra o servidor real.

## Busca, aviso de canal novo e download (entrega 2, #299)

Decisões aprovadas pelo responsável em 2026-12-28:

| # | Decisão |
| --- | --- |
| LI1 | Testar a busca e o download antes de construir |
| LI2 | O coletor, o programa que busca e baixa no computador do responsável, tem chave própria, criada na tela e cancelável a qualquer momento. Ela só serve para enviar achados, saber quais canais estão autorizados e registrar downloads |
| LI3 | O coletor liga junto com o sistema e espera o botão. O Agendador de Tarefas do Windows é opcional |
| LI4 | As 15 consultas do legado, com 5 resultados cada, e os canais autorizados. As consultas podem ser mudadas |
| LI5 | Os vídeos ficam numa pasta fora do repositório. Além dos limites da LH3, para se restarem menos de 10 GB no disco |
| LI6 | MP4 até 720p, sem áudio |
| LI7 | A confirmação por pasta (LG2) só é pedida para os vídeos que o responsável colocou nela |
| LI8 | Autorizar um canal libera também os vídeos dele que estão entre os 774 do legado (muda a LC6) |
| LI9 | Guarda nome e link do canal, título e duração do vídeo. De canal sem autorização, até 5 exemplos; de canal rejeitado, só o necessário para não avisar de novo |
| LI10 | Baixa os 3 regulamentos do legado e avisa se algum mudar. Nenhuma regra de Kendo muda por isso |
| LJ1 | Só o coletor recebe os cookies, e só para baixar de canal autorizado. A busca funciona sem eles |
| LJ2 | Depois de guardados, ninguém vê os cookies, nem o administrador. A tela mostra a data de envio e se funcionam. Podem ser trocados ou apagados |
| LJ3 | Só o administrador envia e apaga. Cada ação fica na auditoria, sem o conteúdo |
| LJ4 | Os valores nunca entram em logs, mensagens de erro ou Git |
| LJ5 | A conta é separada, não a pessoal |
| LJ6 | Só no sistema local. A F13 revê antes de publicar |
| LJ7 | Novo texto da LH5 |
| LK1 | A 2b em duas: a busca (2b-1) agora, e o download (2b-2) só se o teste com cookies válidos funcionar |
| LK2 | A chave do coletor é digitada uma vez, sem aparecer, e fica protegida pelo Windows, só para o usuário do responsável |
| LK3 | O coletor liga com o `ligar.sh` e para com o `desligar.sh`, uma cópia por vez. Sem chave, não liga e avisa |
| LK4 | De canal autorizado, lista todos os vídeos |
| LK5 | Os cookies ficam só na memória do coletor, nunca em arquivo |
| LK6 | Por vídeo, uma tentativa com a conta, se houver; sem conta, uma como Vision Pro e uma como Android. Se recusar, encerra a rodada |
| LK7 | O log do coletor tem só horários, contagens e tipo de erro |
| LK8 | Usa o `yt-dlp` já instalado. O `yt-dlp-ejs`, se fizer falta, precisa de aprovação própria |
| LM1 | Tudo na mesma página "Treinamento de IA". Os ajustes e os canais já decididos ficam recolhidos |
| LM2 | Para autorizar um canal: as quatro confirmações, uma a uma, onde está o documento e, se houver, até quando vale |
| LM3 | Rejeitar pede confirmação, porque bloqueia também os vídeos já baixados do canal |
| LM4 | A chave do coletor aparece uma vez só, com botão de copiar. O `guardar-chave.cmd`, aberto com dois cliques, evita digitar comandos |
| LM5 | O coletor aparece como ligado se falou com o sistema no último minuto |
| LM6 | A tela se atualiza a cada 5 segundos durante uma busca e a cada 30 fora dela |
| LM7 | Os canais autorizados não se repetem na lista de pastas confirmadas |
| LM8 | A caixa "Conta para download" e o que depende do download ficam fora até o teste com cookies válidos. A tela avisa que baixar ainda não está disponível |
| LN1 | Dois cartões no topo, "Do meu computador" e "Da internet". Só o caminho escolhido aparece abaixo |
| LN2 | Cada caminho tem passos numerados, na ordem de uso. Ninguém precisa voltar para cima |
| LN3 | Criar a chave é o passo 1 da internet. Com o coletor ligado, o passo fica numa linha só |
| LN4 | O próximo passo fica em destaque. O que ainda não pode ser feito fica apagado e diz por quê |
| LN5 | Leitura em Z: título à esquerda, situação à direita e o botão no fim do passo. No celular, uma coluna |
| LN6 | O que é raro fica recolhido no fim: regulamentos e trocar ou cancelar a chave. As consultas ficam junto da busca |
| LN7 | Trocar de caminho não para a análise nem a busca. O andamento da análise aparece nos dois |
| LN8 | O caminho escolhido fica no endereço da página (`?origem=`) |
| LN9 | No endereço sem o modelo, um aviso antes do passo 1 da pasta diz que ali os vídeos são só registrados e indica o outro |

### Teste de 2026-12-28

- **Busca:** funcionou, com cerca de 2 segundos por consulta de 5 resultados.
- **Download:** o YouTube recusou a consulta de um vídeo e pediu login, como cliente comum e também como os aplicativos do Vision Pro e do Android, que o legado usava. Com cookies já vencidos, recusou de novo. Nenhum vídeo foi baixado.
- **O que falta:** um teste com cookies válidos. Se ele falhar, os vídeos entram pela pasta, exportados pelos donos dos canais, e a busca serve só para achar canais.

A verificação de certificado fica sempre ligada; o legado a desligava.

### Partes

| Parte | Conteúdo | Situação |
| --- | --- | --- |
| 2a | Servidor: canais, buscas, chave do coletor, conta de download, ajustes e regulamentos | na `main` (PR #304) |
| 2b-1 | Coletor, em `tools/coletor/`: busca, canais e regulamentos | na `main` (PR #305) |
| 2b-2 | Coletor: download | depende do teste com cookies válidos |
| 2c | Tela: botão de busca, avisos de canal, progresso e ajustes. A caixa "Conta para download" só entra se o teste com cookies válidos funcionar | na `main` (PR #306), sem a caixa |
| Passos | Tela: os dois caminhos separados, cada um em passos (LN1 a LN9) | na `main` (PR #307) |

### Parte 2a: servidor

O servidor nunca fala com o YouTube.

- **Tabelas** (migração `c5a9e2f47b16`): `lab_canal`, `lab_busca`, `lab_candidato`, `lab_coletor`, `lab_conta`, `lab_ajuste` e `lab_regulamento`. O RLS só as mostra ao administrador da plataforma. O downgrade para se houver canais.
- **Rotas do administrador,** em `/api/v1/admin/laboratorio`: `canais`, `buscas`, `ajustes`, `coletor`, `conta` e `regulamentos`.
- **Rotas do coletor,** em `/api/v1/coletor`, com `Authorization: Bearer <chave>`:
  - uma sessão não entra nelas, e a chave não abre nenhuma outra rota;
  - o coletor age em nome de quem criou a chave. Se a pessoa deixar de ser administradora ou for suspensa, a chave para de valer;
  - o banco guarda só o SHA-256 da chave. Criar outra cancela a anterior.
- **Autorizar um canal** cria a fonte e uma licença com as quatro garantias. Renovar cria outra licença. Rejeitar retira as licenças, bloqueia os vídeos já baixados e apaga da lista os que não foram.
- **Download:** a licença é conferida ao listar e de novo ao registrar. Um vídeo que já está no laboratório não é baixado outra vez.
- **Uma busca por vez.** Cancelada na tela, ela para o coletor no próximo pedido dele.
- **Cookies:** do arquivo enviado, só as linhas do YouTube ficam, cifradas com uma chave derivada da `SENPAI_CHAVE_SEGREDOS`. Cada entrega ao coletor fica na auditoria.

**Limites:**
- Se o coletor parar de repente, a busca continua "em andamento" até ele voltar ou o administrador a cancelar.
- O limite da pasta e o espaço livre no disco são conferidos pelo coletor (2b-2), porque o servidor não vê a pasta.
- Trocar a `SENPAI_CHAVE_SEGREDOS` torna os cookies ilegíveis: é preciso enviá-los de novo.

### Parte 2b-1: coletor, só com a busca

Programa em [tools/coletor](../tools/coletor/README.md), sem dependência nova. A cada 10 segundos pergunta se há busca pedida. Numa rodada:

1. descobre o ID dos canais colados pelo @apelido;
2. faz as consultas, com 2 segundos de pausa entre elas, e lista os vídeos dos canais autorizados;
3. confere os 3 regulamentos, no máximo uma vez por dia, e guarda uma cópia de cada versão;
4. encerra a busca, com o aviso se parou antes do fim.

- **Recusa do YouTube ou falta de internet:** encerra na primeira, sem insistir. Outra falha numa consulta só pula aquela consulta.
- **Desligado no meio:** a busca fica aberta, e ele a recomeça ao voltar. O servidor ignora o que já recebeu.
- **Chave:** só vai para o próprio computador; um endereço de fora é recusado.

**Rodada real de 2026-12-28,** com servidor e banco temporários e sem baixar vídeo: 1 consulta, 5 vídeos e os canais deles enviados, 1 canal identificado pelo @apelido e os 3 regulamentos baixados, em 25 segundos. Listar um canal autorizado inteiro foi testado só com o YouTube simulado.

**Limites:**
- Uma rodada com as 15 consultas ainda não foi feita. O YouTube pode limitar buscas mais longas.
- "Mudou" é qualquer diferença no arquivo do regulamento, mesmo sem mudança no texto.

### Parte 2c: tela da busca

A busca é o caminho "Da internet" (LN1 a LN9). Ela não muda o servidor, o banco nem as dependências.

- **Coletor:** ligado, desligado ou sem chave, com o que fazer em cada caso.
- **Busca:** pedir, acompanhar e cancelar. Se parou antes do fim, a tela diz o motivo. Com o coletor desligado, o pedido espera por ele.
- **Canais esperando a decisão:** link, até 5 vídeos de exemplo, autorizar ou rejeitar, 10 por vez. Os novos entram no fim da lista, para não deslocar um formulário aberto.
- **Canais já decididos:** renovar, rejeitar ou voltar atrás numa rejeição.
- **Canal incluído pelo link:** só pode ser autorizado depois que uma busca o identificar.
- **"Mudar o que procurar":** as buscas a fazer e os vídeos por busca, no passo da busca. Os limites do download continuam no servidor, mas não aparecem.
- **Chave:** criada no passo 1 e trocada ou cancelada no fim da página. Fica só na memória da página, até "Já guardei a chave".
- **Caminho escondido:** continua montado. Sem isso, trocar de caminho pararia a análise e perderia a chave que está na tela.
- **Página sem uso:** depois de 10 minutos sem clique nem tecla, ela para de se atualizar. Sem isso, a sessão esquecida aberta nunca venceria.

As ações da busca, dos canais, da chave e da conta também ganharam nome na tela de auditoria, o que faltava desde a parte 2a.

## Golpes sugeridos e Fila de Curadoria (entrega 3, #310)

Decisões aprovadas pelo responsável em 2026-12-29:

| # | Decisão |
| --- | --- |
| LO1 | A pessoa marca os dois lutadores em cada vídeo. O acompanhamento novo vale só no laboratório: a análise de lutas não muda |
| LO2 | As regras e os limiares de Kendo não mudam ([ADR 0001](adr/0001-regras-kendo-medicao-explicita.md)) |
| LO3 | As sugestões cobrem o vídeo inteiro, e não só o trecho entre os Sonkyō |
| LO4 | Sem porcentagem de certeza: a tela mostra o motivo da dúvida |
| LO5 | Até 100 por vez, misturando os vídeos. Nada é descartado sozinho |
| LO6 | Respostas: Ippon, Golpe inválido, Não tem golpe ou Descartar, mais a técnica e quem golpeou |
| LO7 | A técnica sugerida não vem marcada |
| LO8 | Botão "Faltou um golpe aqui" |
| LO9 | Cada resposta guarda quem revisou e o Dan do momento. Corrigir cria outra, sem apagar |
| LO10 | O vídeo toca direto da pasta e não é enviado. Só o administrador acessa |

| Parte | Conteúdo | Situação |
| --- | --- | --- |
| 3a | Marcar os lutadores, acompanhar e sugerir os golpes (LO1 a LO4, LO7 e LO10) | na `main` (PR #311) |
| 3a-2 | Lutador encoberto e lados Aka e Shiro (LP1 a LP6, #312) | na `main` (PR #313) |
| 3a-3 | Nomes atrasados e trechos pulados (LQ1 a LQ3, #314) | na `main` (PR #315) |
| 3a-4 | Nome que alternava na mesma pessoa e refazer com as marcas (LR1 e LR2, #318) | na `main` (PR #319) |
| 3a-5 | Aviso de lados trocados pela cor da fita (LR3 a LR8, #320) | na `main` (PR #321) |
| 3b-1 | Fila de Curadoria com os vídeos da pasta (LO5 a LO7, LO9 e LS1 a LS12, #322) | na `main` (PR #323) |
| 3b-1b | Golpe marcado no vídeo da revisão (LU1 a LU7, #324) | na `main` (PR #325) |
| 3b-1c | Decisão ao lado do vídeo (LV1 a LV5, #330) | na `main` (PR #331) |
| 3b-4 | Marcar os golpes na luta inteira e resumo (LO8, LS13, LS14 e LW1 a LW9, #332) | na `main` (PR #333) |
| Lances | Revisão por lances, com as sugestões prováveis primeiro (LX1 a LX7, #334) | na `main` (PR #335) |
| Uma resposta por marca | LY1 a LY8 (#336) | na `main` (PR #337) |
| Ni-Waza | LZ1 a LZ5 (#338) | na `main` (PR #339) |
| Sem intervalo mínimo | LZ6 e LZ7 (#340) | na `main` (PR #341) |
| Três respostas por marca | RG1 a RG5 (#344) | implementada, sem merge |
| Aprender | A IA treina com as respostas e pergunta só o que tem dúvida | próxima, com proposta própria |
| 3b-2 e 3b-3 | Vídeos de usuários | cada uma com proposta própria |

**Por que marcar.** Os vídeos reais têm de 5 a 10 pessoas por quadro. A medida "quadros com duas pessoas ou mais" não diz se os lutadores foram achados. Na leitura dos dois primeiros vídeos, em 2026-12-29, o rastreador da análise de lutas, que escolhe os lutadores sozinho, só viu os dois ao mesmo tempo em 47% dos quadros de um e 8% do outro.

### Parte 3a

- **Marca:** a pessoa clica no lutador 1 e no lutador 2, no mesmo quadro. Um deles pode não aparecer. Cada marca abre um trecho, que vai até a marca seguinte ou o fim do vídeo. Marcar no meio refaz só aquele trecho.
- **Acompanhamento:** `senpai_ai_engine.tracking.MarkedTracker` segue os dois pelos pontos do corpo e desconta o movimento da câmera. Quem já estava em cena não pode ficar no lugar do lutador que sumiu. Depois de 500 ms sem ver um lutador, ele é dado como perdido, e a pessoa marca de novo. Nenhum ponto é inventado.
- **Sugestões:** as regras de golpe da análise, sem mudança, sobre os dois marcados. O quadro anterior a uma marca entra sem pose, para o salto de um corpo para o outro não parecer um golpe.
- **Motivos de dúvida:** golpes quase juntos, possível troca de pessoa, lutador que sumiu por um instante e técnica indefinida.
- **Tabelas** (migração `d8b3f6a05c27`): `lab_acompanhamento`, `lab_trilha` e `lab_sugestao`. Nenhuma tabela que já existia muda, e o RLS só as mostra ao administrador. A trilha guarda o número da pessoa em cada quadro, sem pontos do corpo. O downgrade para se houver lutadores marcados.
- **Sem apagar:** uma marca nova substitui as sugestões anteriores, que ficam no histórico. Retirar o vídeo esvazia a trilha e as substitui também.
- **Licença:** conferida em cada marca, acompanhamento e sugestão.
- **Sem o modelo:** marcar funciona também no endereço que não tem o modelo de análise, porque usa as poses já guardadas.

**Medido em 2026-12-29,** só com leitura, nas poses de dois vídeos reais e com lutadores escolhidos pelo desenvolvimento, a partir dos esqueletos:

| Vídeo | Marca em | Seguiu por | Golpes sugeridos | Sem motivo de dúvida |
| --- | --- | --- | --- | --- |
| 1 | 1:21 e 2:02 | 32 s e 14 s | 33 | 5 |
| 2, com um só lutador | 0:25 | 30 s | 9 | 3 |

**Limites:**
- São só dois vídeos, e as constantes do acompanhamento foram ajustadas neles. Em outros, o resultado pode ser pior.
- Pelo que foi medido, conte com uma marca nova a cada 15 a 30 segundos de luta. Quando os lutadores se cruzam muito ou a câmera corta, mais. No vídeo 2, com os dois marcados, ele se perdeu em 1,4 segundo.
- As sugestões são muitas, e ninguém conferiu ainda quantas estão certas. É o que a Fila de Curadoria vai mostrar.
- Se o sistema trocar de pessoa sem perceber, só a conferência no vídeo mostra: por isso a tela pede para tocar e conferir quem é quem.

### Parte 3a-2: encoberto, Aka e Shiro (#312)

No primeiro uso do responsável, com dois vídeos, 9 das 14 marcas usaram "O lutador 2 não aparece", quase sempre para alguém atrás do Shinpan ou do outro lutador. O sistema deixava de procurar essa pessoa até a marca seguinte, e as sugestões saíram quase todas de um lado só. Decisões aprovadas em 2026-12-31:

| # | Decisão |
| --- | --- |
| LP1 | Botão "Está encoberto": o sistema segue o outro lutador e continua procurando o encoberto. "Não aparece" fica só para quem saiu de cena |
| LP2 | Quando alguém aparece onde ele pode estar, o sistema para e pergunta "É o Shiro?". Não decide sozinho |
| LP3 | A marca é por Aka (fita vermelha) e Shiro (fita branca), nesta ordem, com os mesmos dois cliques |
| LP4 | "Não dá para ver a fita": o lado fica "não identificado". Nada é adivinhado |
| LP5 | As marcas já feitas são aproveitadas: o sistema pergunta quem é o Aka |
| LP6 | A leitura da cor da fita é medida primeiro. Se for segura, vira proposta de aviso, à parte |

- **Pergunta do encoberto:** o acompanhamento para quando alguém novo aparece por 200 ms, perto do outro lutador, no mesmo chão e com tamanho parecido. Quem já estava em cena, como a plateia e o Shinpan, não conta. A resposta é "Sim", "Não, continua encoberto" ou um clique em outra pessoa.
- **LP5, por marca:** a pergunta é feita em cada marca, e não uma vez por vídeo, porque nas marcas do primeiro uso o lutador 1 não era sempre a mesma pessoa. Se a marca antiga só tem um lutador, a tela oferece procurar o outro a partir dela.
- **Rota nova:** `PUT /api/v1/admin/laboratorio/extracoes/{extracao_id}/lados`, só do administrador, diz os lados de uma marca. Se o Aka era o lutador 2, os dois números são trocados naquele trecho, e as sugestões são refeitas.
- **Sem migração:** os campos novos ficam no JSON dos trechos.

**Medido em 2026-12-31,** nas poses dos dois vídeos e com o desenvolvimento no papel de quem responde:

- No vídeo mais longo, de 0:00 a 3:03, foram 8 paradas: 4 perdas e 4 perguntas.
- No vídeo mais curto, com a plateia logo atrás dos lutadores, algumas perguntas apontaram a pessoa errada, e foi preciso clicar na certa.
- **Troca sem aviso:** no corpo a corpo, o sistema trocou uma pessoa pela outra sem perceber cerca de três vezes no vídeo longo e uma no curto. Seguir um lutador sozinho por muito tempo aumenta esse risco. A tela avisa, e "Corrigir daqui" resolve.

**Leitura da cor da fita (LP6),** nos trechos em que se sabia quem era quem:

| Janela | Certas | Sem opinião | Erradas |
| --- | --- | --- | --- |
| 6 s | 20 | 8 | 0 |
| 2 s | 57 | 26 | 3 |

As janelas curtas também apontaram três das quatro trocas. O resultado anima, mas não prova: são só dois vídeos, e os limites foram ajustados neles. Nada disso está no sistema: o aviso "os lados podem estar trocados" pede proposta própria.

### Parte 3a-3: nomes atrasados e trechos pulados (#314)

No teste da 3a-2 com os dois vídeos reais, em 2026-12-31, o responsável viu os nomes trocados por alguns momentos. A conferência no servidor achou três coisas:

- **Nomes atrasados:** depois de uma resposta, a tela mostrava os nomes novos sobre as posições antigas até o servidor terminar. O que ficava salvo não era afetado.
- **Trechos pulados:** ao perder um lutador antes de uma marca já feita, o sistema ia para ela sem avisar. Ficaram três trechos sem acompanhamento: um de 47 s no vídeo longo, e dois, de 22 s e 20 s, no curto.
- **Troca salva:** no vídeo longo, os lados estão invertidos em cerca de 20 s. A marca seguinte e a cor da fita apontam a mesma troca. Esta parte não corrige isso: o aviso pela fita (LP6) segue para proposta própria.

Decisões aprovadas em 2026-12-31:

| # | Decisão |
| --- | --- |
| LQ1 | Os nomes só aparecem no vídeo quando as posições novas chegarem |
| LQ2 | Ao perder um lutador, o sistema para e pede a marca, mesmo havendo marcas adiante. Dá para responder "Deixar este trecho sem marcar" |
| LQ3 | Os trechos já pulados voltam como pendentes, sem perder as respostas dadas |

- **Ordem:** primeiro o sistema segue tudo o que falta; depois, mostra as paradas da mais cedo para a mais tarde no vídeo.
- **Avançar e marcar mais à frente** conta como resposta: o espaço entre as duas fica em "Trechos em que faltou um lutador", junto dos que a pessoa deixou sem marcar.
- **Sem migração e sem rota nova.** Os golpes sugeridos só são refeitos quando não há parada pendente.

### Parte 3a-4: o nome que alternava na mesma pessoa (#318)

Na conferência de 2026-12-31, por amostras de imagem dos dois vídeos reais, o desenvolvimento achou os lados trocados em cinco trechos: 0:14 a 0:36, 2:06 a 2:08 e 3:20 ao fim no longo; 0:22 a 0:27 e 0:50 a 0:51 no curto. São 29 dos 179 golpes sugeridos.

**Causa:** com um lutador só à vista, os dois nomes se alternavam nele a cada quadro. Como nenhum passava 0,5 s sumido, o sistema não parava. No vídeo longo, isso durou de 2:23 a 2:38, e também aconteceu no começo da troca de 2:06.

Decisões aprovadas em 2026-12-31:

| # | Decisão |
| --- | --- |
| LR1 | Quem já está sendo seguido como um lutador não pode virar o outro no quadro seguinte |
| LR2 | O botão "Refazer com as minhas marcas" refaz os vídeos já marcados: as marcas ficam, os golpes são refeitos, e a pessoa só responde às paradas novas |
| LR3 | Aviso da fita (3a-5): o navegador lê a cor no vídeo da pasta, que não é enviado ao servidor |
| LR4 | Se a fita contrariar o nome por cerca de 2 s, aparece "Os lados podem estar trocados", com o vídeo no ponto em que começou |
| LR5 | A pessoa responde "Trocar daqui em diante" ou "Está certo". O sistema nunca troca sozinho |
| LR6 | Sem fita visível, não opina |
| LR7 | Antes de entregar o aviso, medir de novo com a 3a-4 pronta. Com alarme falso demais, parar e avisar |

- **Rota nova:** `POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/refazer`, só do administrador. Sem migração: o que a pessoa já aceitou fica no JSON dos trechos.
- **Medido em 2026-12-31,** com as marcas reais e as respostas às paradas simuladas:

| | Antes | Depois |
| --- | --- | --- |
| Tempo com os lados trocados | 35 s | 13 s |
| Paradas | 5 | 12 |

- **O que sobra:** cerca de 8 s são uma troca nova, de 2:08 a 2:16. São só dois vídeos, e a referência foi feita pelo desenvolvimento, não por um revisor.

### Parte 3a-5: aviso de lados trocados pela cor da fita (#320)

Decisões LR3 a LR7, da tabela acima, e mais uma, também aprovada em 2026-12-31. No teste da 3a-4, a resposta "não aparece" deixou um lutador, que estava atrás do outro, 47 s sem ser seguido, e nada na tela mostrava isso.

| # | Decisão |
| --- | --- |
| LR8 | Depois de "não aparece", se o outro lutador for seguido sozinho por mais de 5 s, o trecho entra em "Trechos em que faltou um lutador". O botão vira "saiu de cena", com a diferença para "está encoberto" |

- **Onde roda:** quando o acompanhamento termina, a tela toca o arquivo da pasta, mudo, acelerado e fora da vista, e conta a parte vermelha e a parte branca das costas de cada lutador. Nem o vídeo nem as cores vão para o servidor.
- **Quando avisa:** só com os dois lutadores à vista. Numa janela de 2 s, com ao menos 5 leituras, a média precisa contrariar os nomes com folga. Com um só à vista, não opina: na medição, os alarmes falsos foram tão fortes quanto os certos.
- **Resposta:** "Trocar daqui em diante" ou "Está certo" grava uma marca no quadro em que a troca começou. A marca conferida não pergunta de novo.
- **Servidor, sem rota nova e sem migração:** `GET .../quadros` passa a mandar a caixa das costas dos dois lutadores (`troncos`), e a marca ganha `conferido`, no JSON dos trechos.

**Medido em 2026-12-31,** no Chrome, com os dois vídeos reais (204 s em 1080p e 64 s em 4K):

| | Resultado |
| --- | --- |
| Tempo de leitura | 37 s e 16 s; ao conferir de novo depois de uma correção, menos de 0,5 s |
| Acompanhamento atual | 1 aviso, a troca real de 2:08; nenhum alarme falso visto |
| Acompanhamento de antes da 3a-4 | as 5 trocas reais avisadas, com início até 3 s depois do real; nenhum alarme falso visto |
| Trocas de 10 s simuladas em vários pontos | 42 de 70 avisadas |
| Trocas de 2 s simuladas | 16 de 70 avisadas |

**Limites:** o aviso depende de a fita aparecer, e a falta dele não prova que os lados estão certos; a tela diz isso. São só dois vídeos, os limites foram escolhidos neles, e a referência foi feita pelo desenvolvimento.

### Parte 3b: Fila de Curadoria (#322 e seguintes)

O plano foi refeito em 2026-12-31, a pedido do responsável, para a fila incluir também as dúvidas dos vídeos de usuários que autorizaram o treino. São quatro partes, cada uma com proposta e aprovação próprias:

| Parte | Conteúdo |
| --- | --- |
| 3b-1 | Fila e respostas, com os vídeos da pasta. A tabela já aceita os golpes dos vídeos de usuários (#322) |
| 3b-2 | Termo de treino novo, declaração sobre os filmados e escolha por vídeo |
| 3b-3 | Dúvidas dos vídeos de usuários autorizados, na mesma fila |
| 3b-4 | "Faltou um golpe aqui" e resumo. Feita antes da 3b-2 e da 3b-3 (#332) |

Decisões aprovadas em 2026-12-31:

| # | Decisão |
| --- | --- |
| LS1 | Quatro partes, como acima |
| LS2 | Ordem sorteada, misturando os vídeos e as sugestões com e sem dúvida. Golpes quase juntos do Aka e do Shiro aparecem um depois do outro. Na 3b-3, entram também os vídeos de usuários |
| LS3 | O trecho vai de 2 s antes a 1 s depois do impacto, em velocidade normal, 1/2 ou 1/4. **Mudou com a LU1** |
| LS4 | A técnica sugerida e os motivos da dúvida só aparecem depois da resposta. **Mudou com a LU2:** só os motivos esperam a resposta |
| LS5 | Quem golpeou já vem marcado com o lutador sugerido, e dá para mudar. **Mudou com a #334:** nada vem marcado |
| LS6 | Técnicas: Men, Kote, Do, Tsuki ou "Não deu para ver" |
| LS7 | "Descartar" é "não dá para saber": fica guardado e não treina |
| LS8 | Cada resposta é salva na hora. Dá para parar e continuar outro dia |
| LS9 | Refazer o acompanhamento não perde respostas: cada uma vale para a sugestão nova do mesmo lado, a até 0,3 s da antiga. Sem correspondência clara, o golpe volta à fila, e a resposta fica no histórico |
| LS10 | Só vídeos da pasta aberta, com licença válida, acompanhamento terminado e lados definidos. Os de usuários tocarão do servidor |
| LS11 | Quem está abaixo do 2º Dan, ou sem graduação, pode responder. A tela avisa que não treina |
| LS12 | Retirar um vídeo da pasta mantém as respostas no histórico, mas elas deixam de contar para o treino. Os de usuários seguem a LT8 e a LT9 |
| LS13 | (3b-4, só vídeos da pasta) Assistir ao vídeo inteiro, marcar os golpes que o sistema perdeu e confirmar "Assisti até o fim" |
| LS14 | (3b-4) Resumo: quantas sugestões eram golpe, por técnica e por motivo de dúvida, sempre com a quantidade. Não é nota técnica, e as duas origens ficam separadas. **Mudou com a LW9:** o resumo é por vídeo, sem técnica nem motivo |

**Vídeos de usuários** (3b-2 e 3b-3, ainda não implementadas):

| # | Decisão |
| --- | --- |
| LT1 | Só vídeos com o termo novo aceito, com a declaração de que todos os filmados autorizaram o treino e de que não há menores, e com o arquivo ainda guardado |
| LT2 | O termo novo explica que um revisor assiste a trechos, para que servem, o possível uso comercial e como revogar. Tem versão própria: ninguém precisa aceitar de novo o termo de serviço |
| LT3 | Escolha por vídeo, desmarcada por padrão. O dono pode liberar depois um vídeo já enviado |
| LT4 | Vídeo de menor nunca entra, nem com autorização do responsável |
| LT5 | Dúvida é resultado inconclusivo, técnica indefinida, golpes quase simultâneos ou lutador perdido. Golpe sem dúvida desses vídeos não vai para a fila |
| LT6 | O revisor vê só o trecho do golpe, com o rótulo "Vídeo de usuário", sem nome, e-mail ou dojo. O rosto pode aparecer, e o termo avisa |
| LT7 | Por enquanto, só o administrador revisa. Cada trecho aberto fica na auditoria, e as outras sessões e análises continuam fechadas para ele ([ADR 0010](adr/0010-backend-e-apis.md)) |
| LT8 | Revogar vale na hora: os trechos saem da fila, e as respostas não entram em treinos novos. O efeito em modelos já treinados é avaliado à parte |
| LT9 | Excluir a conta apaga também as respostas sobre os vídeos dela. Descartar só o vídeo tira os trechos da fila, e as respostas dadas valem enquanto houver consentimento |
| LT10 | A resposta não muda a análise do usuário nem é entregue a ele como avaliação |
| LT11 | Só no sistema local. Fica desligado em ambientes publicados até a validação jurídica dos termos, que ainda são rascunho |

### Parte 3b-1: fila com os vídeos da pasta (#322)

É o passo 5 do caminho "Do meu computador". As rotas mudaram com a #334. Nenhum treino usa as respostas ainda: isso é a entrega 5.

- **Rotas,** só do administrador: `POST /api/v1/admin/laboratorio/curadoria/fila`, com as extrações da pasta aberta; `POST .../curadoria/respostas`; e `POST .../curadoria/respostas/{id}/corrigir`.
- **Dúvida:** os motivos só vêm com a resposta salva (LS4). A técnica sugerida vem na fila desde a 3b-1b.
- **Respostas imutáveis:** o banco recusa `UPDATE`. Corrigir cria outra linha, ligada à anterior. Cada uma guarda o revisor, o Dan do momento, o instante do golpe e o lutador sugerido.
- **Auditoria:** `laboratorio.golpe_respondido` e `laboratorio.resposta_corrigida`, sem o conteúdo da resposta.
- **Vídeo:** toca direto da pasta, repetindo o trecho, e não é enviado ao servidor.
- **Migração** (`b6d2f9c4a718`): cria `lab_resposta`, que aceita uma sugestão do laboratório ou um evento de análise (3b-3), e `lab_assistido` (3b-4), as duas com RLS só para o administrador. O downgrade é recusado se houver respostas, para não apagá-las.

**Observado em 2026-12-31,** só com leitura, nos dois vídeos já marcados: 187 sugestões em vigor, 129 com algum motivo de dúvida; nenhuma sugere Do. Entre as do mesmo lutador, a menor distância é de 1,167 s, bem acima do 0,3 s da LS9.

**Limites:**

- A tela foi conferida no Chrome com um vídeo sintético e a API simulada. Falta o uso com os vídeos reais.
- Até a 3b-4, os golpes que o sistema não sugeriu não têm como entrar: as respostas mostram os erros a mais, e não os golpes perdidos.
- A LS9 depende de os lados estarem certos. Convém resolver o aviso de lados trocados antes de começar a revisão.
- Com um só revisor, não há como medir concordância.

### Parte 3b-1b: golpe marcado no vídeo da revisão (#324)

No primeiro uso da fila, em 2026-12-31, o responsável não conseguia ter certeza do que o sistema tinha detectado: faltavam o nome, o instante e o local do golpe, que o legado mostrava. Decisões aprovadas em seguida, antes de qualquer resposta ser salva:

| # | Decisão |
| --- | --- |
| LU1 | O trecho tem 2 s antes e 2 s depois do impacto (muda a LS3) |
| LU2 | O nome do golpe e quem golpeou aparecem desde o início. Sem técnica identificada, aparece "Golpe" (muda a LS4). **Mudou com a LW8:** a técnica não aparece mais |
| LU3 | No impacto, o vídeo para por 1 s, com borda vermelha e o nome em destaque |
| LU4 | Um círculo mostra onde o golpe teria acertado o oponente, com a conta do legado. Sem o oponente visível, não há círculo. **Saiu com a LW8** |
| LU5 | Linha do tempo com um traço no impacto e o botão "Ir para o impacto" |
| LU6 | A técnica não vem marcada na resposta. Os motivos da dúvida continuam só depois |
| LU7 | Nas lutas separadas para teste, com dois revisores, o nome continua escondido. Essa parte ainda não existe |

- **Local do golpe:** `impact_point`, em `senpai_ai_engine.strikes`, dá o mesmo resultado do legado em 2.500 poses sorteadas, com tolerância zero. Não entra em nenhuma regra de golpe.
- **Servidor, sem rota nova e sem migração:** a fila passa a mandar `tecnica`, e `GET .../quadros` passa a mandar `alvos`, o local dos golpes sugeridos daquele pedaço. O local não vai na fila porque exigiria ler as poses de todos os vídeos a cada rodada.

**Limites:**

- **Influência:** ver o nome facilita a revisão, mas pode levar a concordar com o sistema. Das 187 sugestões atuais, 62 são Tsuki, o que parece demais. Por isso a LU6 e a LU7.
- **Círculo:** é uma estimativa pela posição do corpo e não prova que houve contato. A tela diz isso. Nas poses dos dois vídeos já marcados, ele existe em 130 das 187 sugestões: em 36, o oponente não foi visto no impacto; em 20, faltaram pontos do corpo dele; em 1, falta a técnica.

### Parte 3b-1c: decisão ao lado do vídeo (#330)

Depois de revisar 20 golpes, em 2027-01-01, o responsável pediu as perguntas ao lado do vídeo: antes, era preciso rolar a tela e perder o vídeo de vista. Decisões aprovadas no mesmo dia:

| # | Decisão |
| --- | --- |
| LV1 | Em tela larga, o vídeo fica à esquerda (cerca de 2/3) e a decisão à direita (1/3) |
| LV2 | À direita, de cima para baixo: o que foi, quem golpeou, qual golpe e "Salvar" |
| LV3 | A altura do vídeo se ajusta à janela, para vídeo, linha do tempo e botões caberem sem rolar num notebook comum |
| LV4 | A confirmação da resposta anterior fica abaixo do vídeo e da decisão |
| LV5 | No celular ou em janela estreita, um embaixo do outro |

**Observado nas 20 primeiras respostas** (uma pessoa, 2º Dan, dois vídeos):

| Sugestão | Golpes | Resposta |
| --- | --- | --- |
| Kote | 8 | 7 sem golpe; 1 Ippon, de Men |
| Men | 7 | 5 sem golpe; 2 Men inválidos |
| Tsuki | 5 | 5 sem golpe |

São 17 sugestões sem golpe em 20. A ordem da fila é sorteada (LS2), mas a amostra é pequena e vem de dois vídeos só: indica excesso de sugestões, sem dar uma taxa precisa. A causa foi investigada depois (veja a parte 3b-4).

### Parte 3b-4: marcar os golpes na luta inteira (#332)

Com 50 golpes revisados, só 7 eram golpes. O responsável pediu a investigação abaixo e, em 2027-01-01, aprovou marcar os golpes vendo a luta inteira, antes de mexer nas sugestões. A parte veio antes da 3b-2 e da 3b-3 porque, sem ela, não há como saber quantos golpes o sistema perde.

| # | Decisão |
| --- | --- |
| LW1 | Passo 5 novo, "Marcar os golpes", com a luta inteira à esquerda e as perguntas à direita. A revisão vira o passo 6. **Mudou com a LX1:** é opcional, dentro da revisão |
| LW2 | O botão "Golpe aqui", ou a tecla G, para o vídeo no instante do golpe. Dá para ajustar quadro a quadro |
| LW3 | À direita: quem golpeou, Ippon ou inválido, e a técnica. Ao salvar, o vídeo continua |
| LW4 | Os golpes já marcados, inclusive os da revisão, aparecem na linha do tempo e numa lista, e podem ser corrigidos |
| LW5 | Uma marca a até 0,3 s de uma sugestão do mesmo lutador responde a ela, sem duplicar |
| LW6 | "Assisti até o fim" só é liberado depois de ver o vídeo inteiro. Dá para parar e continuar depois |
| LW7 | Com a confirmação, as sugestões sem resposta daquele vídeo saem da fila. Elas não viram respostas do responsável |
| LW8 | Na revisão aparece só "Golpe", sem a técnica e sem o círculo (muda a LU2 e a LU4) |
| LW9 | Resumo por vídeo: golpes marcados, quantos o sistema viu, quantos perdeu e quantos alarmes falsos |

- **Rotas,** só do administrador: `POST /api/v1/admin/laboratorio/curadoria/marcas` (só leitura), `POST .../extracoes/{id}/marcas`, `POST .../curadoria/marcas/{id}/corrigir`, `POST .../curadoria/marcas/{id}/apagar` e `POST .../extracoes/{id}/assistido`. A rota dos quadros deixa de mandar `alvos`, e a fila, `tecnica`.
- **Banco, sem migração:** usa `lab_resposta` e `lab_assistido`, da 3b-1. Apagar uma marca grava outra resposta, "Descartar": nada some do histórico.
- **Auditoria:** `laboratorio.golpe_marcado` e `laboratorio.video_assistido`, sem o conteúdo.
- **O que conta como visto:** só o que passou tocando. Pular na linha do tempo não conta. O progresso fica neste navegador, pelo ID da extração, sem o nome do arquivo.
- **Resumo:** um golpe conta como visto pelo sistema se houver uma sugestão do mesmo lutador a até 0,5 s. Cada sugestão vale para um golpe só. Não é nota técnica de ninguém.

**Limites:**

- O "visto" é conferido na tela, e não no servidor: serve para não esquecer uma parte, e não como prova.
- Em outro navegador, ou com os dados do site apagados, o progresso recomeça. As marcas não se perdem.
- A tela foi conferida no Chrome com um vídeo sintético e a API simulada. Falta o uso com os vídeos reais.

#### Investigação das sugestões erradas (2027-01-01)

Só leitura, com as 50 primeiras respostas de uma pessoa (2º Dan) em dois vídeos, que somam 4 min 27 s e têm 187 sugestões:

| Sugestão | Respondidas | Eram golpe | Técnica vista pelo revisor |
| --- | --- | --- | --- |
| Kote | 26 | 3 | 1 Kote e 2 Men |
| Men | 12 | 4 | 4 Men |
| Tsuki | 11 | 0 | — |
| Sem técnica | 1 | 0 | — |

Dos 7 golpes, 1 era Ippon e 6 eram inválidos. Num deles, o lutador sugerido estava trocado. Causas prováveis das 43 sugestões sem golpe:

| Causa | Sugestões |
| --- | --- |
| Lutadores longe demais para um golpe | 12 |
| Perto, mas com as mãos quase paradas: o ponto do punho tremeu | 15 |
| Reação ou sobra de um golpe de verdade, a até 1,3 s dele | 6 |
| Movimento real, sem golpe | 10 |

- **Velocidade do punho não separa** golpe de não golpe (AUC de 0,56; 0,50 é acaso). A aproximação (0,80) e a subida dos braços (0,83) separam melhor.
- **A técnica sugerida não ajuda:** aplicada a todos os quadros, a regra dá Kote em 51% a 78% deles e Tsuki em 14% a 20%, porque a própria guarda se parece com esses golpes. Daí a LW8.

Filtros simulados sobre as mesmas respostas:

| Filtro | Golpes mantidos | Sugestões sem golpe | Sugestões nos dois vídeos |
| --- | --- | --- | --- |
| Nenhum (hoje) | 7 de 7 | 43 | 187 |
| Oponente perto | 7 de 7 | 31 | 148 |
| Perto, e duas mãos rápidas ou braços subindo | 6 de 7 | 17 | 92 |

**Não é uma medida de acerto.** A amostra é pequena, as mesmas respostas escolheram e avaliaram os filtros, e os golpes que o sistema não sugeriu ainda são desconhecidos. Nenhum filtro foi implementado. A detecção é a mesma da análise de lutas dos usuários: mudá-la seria mudar uma regra de Kendo ([ADR 0001](adr/0001-regras-kendo-medicao-explicita.md)).

**O que veio depois:** a revisão por lances, abaixo, com o filtro só no laboratório.

### Revisão por lances (#334)

No primeiro uso da 3b-4, em 2027-01-01, o responsável concluiu que marcar o vídeo inteiro à mão é custoso e pouco produtivo: **a IA deve procurar os golpes, tirar as dúvidas com a curadoria e aprender**. O plano passa a ter três partes, cada uma com proposta própria:

1. **Revisão curta** (#334): menos sugestões, agrupadas em lances.
2. **Aprender com as respostas:** a IA treina com elas, reordena as sugestões e pergunta só o que tem dúvida. O ganho é medido em lutas que ela não viu.
3. **Repetir com mais vídeos** da pasta e dos canais autorizados.

Decisões da parte 1, aprovadas no mesmo dia:

| # | Decisão |
| --- | --- |
| LX1 | "Marcar os golpes" deixa de ser obrigatório e vira opção dentro da revisão. Nada é apagado (muda a LW1) |
| LX2 | Sugestões próximas, a até 1,5 s, viram um só lance |
| LX3 | O filtro mostra primeiro os lances prováveis: lutadores perto, com as duas mãos rápidas ou os braços subindo |
| LX4 | As outras sugestões ficam guardadas, e 1 em cada 5 lances delas aparece sem aviso, para medir se o filtro perde golpes |
| LX5 | Em cada lance, "Não teve golpe" resolve com um clique. Se teve: quem, se valeu e a técnica |
| LX6 | No mesmo lance, dá para incluir outro golpe ou ajustar o instante |
| LX7 | Golpe já respondido aparece como respondido e não é perguntado de novo |

- **Lance:** tem no máximo 6 s de sugestões prováveis. Uma pouco provável a até 1,5 s de uma provável entra no mesmo lance.
- **Filtro** (`laboratorio/filtro.py`), só no laboratório: troncos a até 0,85 altura do lutador e, além disso, a mão mais lenta a 0,9 altura por segundo ou as mãos subindo 0,25 altura em relação aos ombros. Com o oponente encoberto, a distância não descarta. As regras de Kendo e a análise dos usuários não mudam.
- **Resposta do lance** (**mudou com a #336**): cada golpe fica no instante escolhido pela pessoa. As sugestões que sobram viram "Não tem golpe", menos as do mesmo lutador a até 0,5 s de um golpe: são o mesmo golpe repetido, e ficam como "Descartar", fora do treino.
- **Quem golpeou** não vem mais marcado (muda a LS5), porque nas marcas do responsável o sistema às vezes troca o lutador.
- **Rotas:** `POST .../curadoria/lances` substitui `POST .../curadoria/respostas` e `.../respostas/{id}/corrigir`. `POST .../curadoria/fila` passa a devolver lances e avalia as sugestões que o filtro ainda não viu.
- **Migração** (`c3e8a1f57b24`): cria `lab_sugestao.provavel`, e a API pode alterar só essa coluna a mais. O downgrade apaga a coluna, que é recalculável; as respostas ficam.

**Observado em 2027-01-01,** só com leitura. Nos primeiros 41 s do vídeo longo, com 9 golpes marcados pelo responsável:

| | Sem filtro | Com filtro |
| --- | --- | --- |
| Sugestões no trecho | 32 | 19 |
| Golpes com sugestão a até 0,5 s, de qualquer lutador | 9 de 9 | 9 de 9 |
| Golpes com sugestão a até 0,5 s, do mesmo lutador | 8 de 9 | 7 de 9 |
| Parte do trecho coberta por alguma sugestão, a até 0,5 s | 60% | 42% |

A última linha mostra quanto disso poderia ser acaso. Nos dois vídeos, as 187 sugestões viram 68 lances: 41 a responder (37 prováveis e 4 da amostra), 11 já respondidos e 16 guardados.

**Limites:**

- O filtro foi ajustado com poucas respostas, de uma pessoa e dois vídeos, e pode esconder golpes. A amostra da LX4 serve para medir isso.
- São 14 golpes confirmados até agora: poucos para treinar.
- A tela foi conferida no Chrome com um vídeo sintético e a API simulada. Falta o uso com os vídeos reais.

### Uma resposta por marca (#336)

No primeiro uso da #334, em 2027-01-01, o responsável não soube dizer se "Teve golpe" valia para uma marca ou para todas. O sistema gravava como golpe só o que ele marcou, mas gravava as outras marcas como "não teve golpe" sem avisar. E, com o vídeo tocando, "Teve golpe" pulava para a marca mais próxima. Nenhum treino usou essas respostas. Decisões aprovadas no mesmo dia:

| # | Decisão |
| --- | --- |
| LY1 | As marcas têm número na linha do tempo, no vídeo e numa lista à direita. Marcas a até 0,5 s têm um número só |
| LY2 | Cada número tem a própria resposta: "Foi golpe", "Não foi" ou "Não sei". Clicar no número leva o vídeo até ele |
| LY3 | "Foi golpe" abre as perguntas só daquela marca |
| LY4 | "Golpe fora das marcas" usa o quadro que está na tela e nunca pula para uma marca |
| LY5 | "Salvar" só libera com todas as marcas respondidas. Atalhos: "Não teve golpe", para o lance todo, e "As outras não foram golpe" |
| LY6 | Antes de salvar, a lista mostra o que será gravado em cada marca |
| LY7 | Uma marca "Não foi" a até 1 s de um golpe confirmado do mesmo lutador fica fora do treino |
| LY8 | Os lances com golpe respondidos na primeira versão voltam para conferência, já preenchidos. Nada é apagado |

- **Rota:** `POST .../curadoria/lances` recebe a resposta de cada sugestão (`golpe`, `nao-golpe` ou `descartar`) no lugar de `resto`. A fila devolve `resposta` e `treina` de cada sugestão, e `conferir` de cada lance. Sem migração e sem mudança de permissões.
- **"Foi golpe":** o golpe vira uma resposta com o instante, e as outras sugestões do mesmo número ficam como "Descartar". Um golpe fora das marcas não responde a uma marca que a pessoa disse que não foi.
- **LY7:** a resposta fica gravada como a pessoa a deu. `treina()`, em `laboratorio/curadoria.py`, diz se ela serve de exemplo, e o treino da próxima parte deve usá-la.
- **LY8:** vale para as respostas dadas entre 15:30 e 15:46 UTC de 2027-01-01 (`PRIMEIRA_VERSAO`). Salvar de novo cria respostas novas, e as antigas ficam no histórico.
- **Golpes do lance:** aparecem os que estão a até 2 s das marcas, o mesmo trecho que a tela toca.

**Limite:** a tela foi conferida no Chrome com um vídeo sintético e a API simulada. Falta o uso com os vídeos reais.

### Ni-Waza (#338)

Em 2027-01-01, a revisão recusou um golpe a menos de 0,3 s de outro do mesmo lutador. Era o mesmo golpe marcado duas vezes, mas o responsável apontou que o limite não pode existir: em Ni-Waza, como Kote-Men, os golpes são muito rápidos. Decisões aprovadas no mesmo dia:

| # | Decisão |
| --- | --- |
| LZ1 | Na lista, o golpe guardado antes aparece como "já salvo", e o incluído agora, como "novo" |
| LZ2 | Os instantes dos golpes aparecem com centésimos |
| LZ3 | A até 0,3 s de outro do mesmo lutador, a tela pergunta "É outro golpe (Ni-Waza)" ou "É o mesmo: mudar o instante" (trocada pela LZ6) |
| LZ4 | O limite de 0,3 s acaba. O servidor só recusa dois golpes do mesmo lutador no mesmo quadro do vídeo |
| LZ5 | O golpe guardado oferece "Incluir o golpe seguinte (Ni-Waza)": o vídeo continua desse quadro, para parar no segundo golpe |

- **Mesmo quadro:** dois instantes a até 5 ms, só para o arredondamento. A tela sempre guarda o instante de um quadro do vídeo.
- **Onde vale:** LZ2 a LZ4, também em "Assistir a uma luta inteira". A LZ5 aparece ainda nos golpes fora das marcas.
- **Observado, só com leitura:** nos dois vídeos revisados, a menor distância entre duas sugestões do mesmo lutador é 1,17 s. O sistema ainda não sugere os dois golpes de um Ni-Waza: eles só entram pela resposta da pessoa, e a próxima parte precisa aprender com eles.
- Sem migração e sem mudança de permissões, de regras de Kendo ou da análise dos usuários.

**Sem intervalo mínimo (#340).** A pergunta da LZ3 travava o botão de guardar até a resposta. O responsável pediu para marcar sem intervalo, em 2027-01-01:

| # | Decisão |
| --- | --- |
| LZ6 | A pergunta vira um aviso, e guardar fica liberado. "É o mesmo: mudar o instante" continua, opcional |
| LZ7 | A única recusa é a do mesmo lutador no mesmo quadro do vídeo. Os dois lutadores podem golpear no mesmo quadro |

Só muda a tela. **Risco aceito:** o mesmo golpe pode ser salvo duas vezes sem querer. O aviso e a lista do lance ajudam a perceber, e a marca pode ser apagada.

### Três respostas por marca (#344)

Antes, cada marca pedia "Foi golpe" e, depois, se valeu ponto. Em 2027-01-01, o responsável pediu três opções diretas:

| # | Decisão |
| --- | --- |
| RG1 | Cada marca tem "Foi Ippon", "Não foi Ippon" (teve golpe, sem ponto) e "Não tem golpe" |
| RG2 | Depois dos dois primeiros, a tela pergunta só quem golpeou e qual técnica |
| RG3 | Antes de salvar, clicar no outro botão troca entre Ippon e não Ippon, sem repetir o resto. O golpe já salvo, ou a marca com dois golpes, muda em cada golpe |
| RG4 | "Não sei" vira um link pequeno, "Não deu para ver" |
| RG5 | Os mesmos nomes valem fora das marcas, no Ni-Waza, em "Assistir a uma luta inteira" e nos atalhos |

Só muda a tela. No servidor, as respostas continuam `ippon`, `invalido`, `nao-golpe` e `descartar`. O botão de salvar fica sempre à vista, no rodapé do painel.

## Etapas

Cada etapa tem proposta, issue, PR e merge próprios. Os detalhes (arquivos, contratos e migrações) são decididos na proposta de cada uma.

A F09-01 (plano), a F09-02 (fontes, licenças e vídeos), a F09-03a (servidor da extração), a F09-03b-1 (leitura da pasta) e a entrega 1 (extração das poses) já estão na `main`. O que falta segue as entregas do plano em vigor:

| Entrega | Conteúdo | Observação |
| --- | --- | --- |
| 1 | **Pasta e extração das poses** (F09-03b-2) | na `main` (PR #303) |
| 2 | **Busca, aviso de canal novo e download** | em três partes; a 2a tem migração |
| 3 | **Golpes sugeridos e Fila de Curadoria** (#310) | em partes; a 3a tem migração, e a 3a-2 (#312), a 3a-3 (#314), a 3a-4 (#318) e a 3a-5 (#320) não; a 3b-1 (#322) tem migração, e a 3b-1b (#324) não |
| 4 | **Piloto:** 3 a 5 vídeos e, depois, cerca de 30 | decide se segue |
| 5 | **Treino, comparação e histórico,** com o botão "Rodar ciclo agora" | |
| 6 | **Aprovação do modelo e volta à versão anterior** | |
| 7 | **Acesso dos colegas e análise agendada** | |
| 8 | **Medições e aceite da F09** | |

## Piloto

Serve para decidir se o caminho funciona antes de gastar tempo com o acervo inteiro.

- **Vídeos:** de preferência com a luta inteira e a câmera parada. Algumas lutas filmadas por duas câmeras ajudam também o conjunto de referência da F08.
- **O que mede:**
  - quantos vídeos servem e por que os outros não (cortes, câmera lenta, câmera em movimento, lutador fora da imagem);
  - tempo de extração por minuto de vídeo e espaço usado;
  - golpes certos, golpes a mais e golpes perdidos do sistema atual;
  - tempo de revisão por golpe e quantas respostas foram "não dá para saber".
- **Ao final:** o responsável decide se segue, se ajusta ou se para. Os vídeos do piloto podem ir para o treino ou para o teste, mas nunca para os dois.

## Métricas

Nenhuma tem meta inventada: os limites são propostos depois da primeira medição.

| Métrica | Como mede |
| --- | --- |
| Detecção de golpes | precisão, revocação e F1 no teste separado, com o número de golpes e de lutas |
| Técnica | acerto por técnica e tabela de confusão no teste separado |
| Comparação | o modelo novo contra o sistema em uso, nas mesmas lutas |
| Concordância entre revisores | proporção de respostas iguais nas avaliações cegas, por técnica |
| Vazamento | nenhuma luta, evento ou praticante identificado em mais de um conjunto |

Com poucas lutas no teste, a melhora pode ser acaso. O resultado leva sempre o tamanho da amostra, e a regra para dizer que "melhorou" será aprovada na F09-06, antes de comparar.

## Testes

- **Autorização:** vídeo sem licença, com licença retirada ou da lista bloqueada nunca chega ao treino.
- **Divisão:** a mesma luta, o mesmo evento e o mesmo praticante identificado ficam num conjunto só.
- **Peso por Dan:** cada graduação da tabela, 1º Dan e Kyu recusados e graduação não informada recusada.
- **Dataset:** exportar e importar dá o mesmo conteúdo e o mesmo hash; arquivo alterado é recusado.
- **Treino:** com os mesmos dados e parâmetros, o mesmo modelo; dados insuficientes param com o motivo.
- **Publicação:** sem aprovação, não publica; voltar à versão anterior funciona; análises antigas não mudam.
- **Cobertura:** mínimo de 80% por pacote e integral nas regras acima.

## Riscos

- **Vídeos editados:** podem reduzir muito o acervo que serve.
- **Um só revisor no início:** testa o processo, mas não prova que o modelo melhorou.
- **Poucos exemplos de Tsuki e Do:** a técnica pode não ter dados suficientes, e o modelo precisa dizer isso.
- **Estilo dos canais:** o modelo pode aprender o jeito de filmar de um canal. O teste precisa de mais de um, quando houver.
- **Vídeo único no YouTube:** antes de qualquer descarte, o dono do canal precisa ter a cópia dele.
- **Espaço em disco:** a importação provavelmente será em lotes.
- **Descarte:** depois dele, não dá para extrair poses de novo com outro modelo sem receber o vídeo outra vez.
- **Retirada de autorização:** o vídeo sai dos próximos datasets; o efeito nos modelos já treinados precisa ser avaliado (PR-05).
- **Licença do YOLO (#5):** continua impedindo a publicação comercial.

## Fora da F09, ou com proposta própria

| Assunto | Onde |
| --- | --- |
| Treinar ou trocar o YOLO26 | não entra |
| Decidir Ippon | não entra |
| Mudar regras ou limiares de Kendo | proposta própria e ADR 0001 |
| Classificador de modalidade de treino (#50) e fontes por modalidade (#46) | proposta própria, depois do piloto |
| Perfil cinestésico por praticante (#45) | proposta própria, com autorização específica |
| Treinar com vídeos das contas do sistema | passou para a F09, partes 3b-2 e 3b-3 (LT1 a LT11) |
| Apagar os registros dos 774 vídeos do legado | proposta própria, com backup |
