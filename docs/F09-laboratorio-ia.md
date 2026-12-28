# Fase 09: laboratório de IA

- **Issue:** [#275](https://github.com/eduardozim/Senpai-MS/issues/275), com as etapas em issues próprias (F09-01: [#276](https://github.com/eduardozim/Senpai-MS/issues/276))
- **Requisitos:** PR-05, PR-07 e PR-08
- **Gate:** AC-07 e AC-06:
  - importação, exportação, treino e rollback testados;
  - conjuntos de treino, validação e teste separados, sem vazamento entre eles;
  - dados sem autorização excluídos do treino.
- **Entregáveis do kit:** ferramenta de rotulagem, gerenciadores de datasets, experimentos, modelos e regras, tarefas de treino, comparações e trilha de aprovação.

**Objetivo:** transformar vídeos licenciados em golpes revisados por kendocas, treinar com eles e só trocar o modelo em uso quando o novo provar que é melhor.

**Caminho de cada vídeo:** pasta no computador → poses → golpes sugeridos → revisão → dataset → treino → comparação → aprovação do responsável.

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
- **Consentimento de treino:** já existe separado do de serviço, mas só fica registrado. O termo atual diz que nenhum dado é usado em treino. Usar vídeos de contas do sistema pede termo novo e proposta própria.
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

- **Obtenção:** o dono do canal exporta os próprios vídeos (Google Takeout ou YouTube Studio) e entrega os arquivos. O sistema não baixa vídeos do YouTube: os termos dele proíbem o download automatizado sem autorização do próprio YouTube, mesmo com a licença do dono.
- **Títulos e descrições pela API oficial do YouTube:** proposta própria, porque exige uma chave do Google.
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
| LC6 | Se o vídeo é um dos 774 bloqueados do legado, o sistema avisa e pede confirmação, item a item |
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

**F09-03b-1,** em `/admin/laboratorio/{fonte}/importar`:

- **Hash:** `src/importacao/sha256.ts`, sem dependência, num worker por arquivo. Medido em 2026-12-28 no Edge desta máquina: um arquivo de 1,1 GB em cerca de 10 segundos, com o mesmo hash do Node.js. O limite de 1 GB saiu também do registro de um vídeo só, e a LD3 deixou de valer.
- **Lembrança:** fica no `localStorage`. A chave é um hash do caminho, do tamanho e da data do arquivo; o nome não é guardado.
- **Formatos aceitos na pasta:** MP4, M4V, MOV, WebM e MKV, ou o que o navegador disser que é vídeo. Aceitar no registro não garante que o navegador consiga abri-lo na extração.
- **ID do YouTube:** só o que está entre colchetes no fim do nome, como em `Luta [ficticio001].mp4`. Ele aparece no campo, para conferir e corrigir.
- **Falha no lote:** só o vídeo repetido não para os outros. Falta de conexão, de permissão ou de licença interrompe o lote, porque aconteceria com todos; dá para continuar dos que faltam.

**Limite:** quem tem um canal exportado só com os títulos precisa colar o link de cada vídeo.

## Etapas

Cada etapa tem proposta, issue, PR e merge próprios. Os detalhes (arquivos, contratos e migrações) são decididos na proposta de cada uma.

| Etapa | Conteúdo | Depende de |
| --- | --- | --- |
| F09-01 | Este plano | — |
| F09-02 | **Fontes, licenças e vídeos:** registro, hash, bloqueio do que não tem licença e retirada de um vídeo | F09-01 |
| F09-03 | **Importação da pasta e extração das poses,** com retomada, vídeos recusados e o motivo | F09-02 |
| F09-04 | **Revisão dos golpes:** trecho do vídeo, golpe ou não, técnica, "não dá para saber" e golpes que o sistema não viu | F09-03 |
| Piloto | Revisão de cerca de 30 vídeos pelo responsável e medição | F09-04 |
| F09-05 | **Datasets versionados:** divisão dos conjuntos, importação e exportação em formato aberto | piloto |
| F09-06 | **Treino e comparação:** registro de cada experimento, com dados, parâmetros e resultado | F09-05 |
| F09-07 | **Aprovação, publicação e volta à versão anterior;** reprocessar uma análise cria outra, sem sobrescrever | F09-06 |
| F09-08 | **Acesso dos colegas, treino agendado e aviso de quando treinar de novo,** sem publicar sozinho | F09-07 |
| F09-09 | **Medições e relatório de aceite** | todas |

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
| Treinar com vídeos das contas do sistema | proposta própria, com termo novo |
| Busca automática pela API do YouTube | proposta própria |
