# ADR 0010: backend e APIs da F06

- **Situação:** aceita (decisões aprovadas pelo responsável de 2026-12-14 a 2026-12-16, etapa a etapa)
- **Data:** 2026-12-16
- **Decisão de:** responsável pelo produto.
- **Issue:** #128 (F06-08c), dentro da #103 (F06).
- **Fase:** F06 aceita pelo responsável em 2026-12-16 ([relatório de aceite](../F06-relatorio-aceite.md), seção 12).

## Contexto

O PR-04 pede contas com MFA, dojos com papéis, privacidade por padrão, compartilhamento revogável, auditoria e cuidado com menores. O PR-05 pede APIs para sessões, análises, eventos, revisão, metas, atividades e histórico, com filas, progresso, idempotência e cancelamento. O gate da F06 (AC-04, AC-05 e AC-10) pede fluxos permitidos e negados testados, nenhuma fuga entre dojos e contratos e erros documentados.

Os detalhes de cada etapa, com as decisões, o que foi feito e o que ficou pendente, estão em [F06-backend-apis.md](../F06-backend-apis.md). A matriz conferida está em [F06-matriz-autorizacao.md](../F06-matriz-autorizacao.md) e a revisão de segurança, em [F06-seguranca.md](../F06-seguranca.md). Este ADR consolida só as decisões que valem daqui em diante.

## Decisões

### Plataforma (N6, N10, O1 a O4)

- FastAPI e Pydantic v2, rotas em `/api/v1/<domínio>`, erros RFC 9457 com `codigo` estável. O OpenAPI fica versionado em `apps/backend/openapi.json` e o CI falha se ele divergir do código.
- Serviços `senpai_api` (uvicorn) e `senpai_worker` no Compose, na mesma imagem, com o lockfile do CI e usuário sem privilégios. `/health` sem banco; `/ready` com o banco, a revisão mais nova e o usuário da aplicação.
- Logs JSON por requisição, sem caminho bruto, query, cabeçalhos, cookies nem corpo. A telemetria do FastAPI fica desligada.

### Identidade (N1, N2, P1 a P8)

- Identidade própria: argon2id, MFA TOTP obrigatório para todos, com 10 códigos de recuperação, e sessões opacas no PostgreSQL. O cookie `senpai_sessao` é HttpOnly, Secure e SameSite=Strict, e o `Origin` é conferido nas alterações. O Keycloak foi avaliado e não adotado.
- Limites contra força bruta e enumeração; o IP só entra como HMAC. Senhas da lista local de vazadas são recusadas (U3).
- Segredos derivados da `SENPAI_CHAVE_SEGREDOS` por HKDF. E-mail por adaptador local, gravado numa pasta fora do repositório; o provedor real fica para a F12.

### Autorização (N3, Q1 a Q8, T1, T2, V8, V9)

- **Duas barreiras:**
  - no serviço, a matriz de permissões, conferida operação por operação por um teste gerado do OpenAPI;
  - no PostgreSQL, RLS por dojo, com o papel `senpai_app`, que não é dono das tabelas.
- Funções `SECURITY DEFINER` só onde o RLS impediria uma leitura necessária, cada uma com a própria checagem.
- Administrador da plataforma fora dos vínculos de dojo. Ele é concedido só pela linha de comando e não vê sessões, vídeos nem análises.
- Negações:
  - dojo alheio ou recurso invisível responde 404 `nao-encontrado`;
  - no próprio dojo, sem o papel, 403 `sem-permissao`;
  - toda negação gera `acesso.negado` na auditoria.
- O conteúdo do kendoca é privado por padrão. Professor e gestor só leem com o compartilhamento do kendoca, que é revogável e conferido a cada requisição.

### Mídia e análises (N4, N5, N7, R1 a R9, S1 a S10)

- **Envio de vídeo em três passos, no formato do S3:** declarar, enviar por URL temporária com HMAC e concluir.
- **Keypoints:** em NDJSON `pose.v1`, validados enquanto chegam, com os pesos aprovados.
- **Armazenamento:** objetos cifrados na aplicação (AES-256-GCM em blocos, com uma chave por objeto), numa pasta local. Compatível com S3 só na F08 ou F12.
- **Fila:** no próprio PostgreSQL (`SKIP LOCKED`), com idempotência obrigatória, até 3 tarefas abertas por pessoa, retentativas só para falhas passageiras e cancelamento. O progresso vai por WebSocket.
- **Regras:** rodam no servidor, sobre os keypoints guardados, sem a imagem e com o aviso `sem_imagem`. Uma revisão cria registro novo e nunca sobrescreve; reprocessar cria outra análise.

### Ensino e privacidade (N8, T3 a T10)

- Revisão de eventos, atividades, metas e pareceres, sem notas nem escalas inventadas.
- **Consentimentos:** por dojo, com a versão do termo. O de serviço é exigido para enviar vídeo e keypoints; o de treino é separado e só fica registrado. Também se exige a declaração de que terceiros filmados autorizaram o uso.
- **Menores:** a conta depende de um responsável adulto, com MFA, que decide os consentimentos, exporta e exclui. A tutela termina na maioridade.
- **Exportação e exclusão:** exportação em ZIP cifrado, com URL de 5 minutos, válido por 7 dias. Exclusão com reautenticação e 7 dias para desistir; depois, a função do banco apaga os dados e anonimiza a conta.
- Os termos são rascunho, sem validação jurídica. Nenhuma conformidade legal é declarada.

### Segurança e operação (U1 a U10, D1 a D4, V1 a V7, W1 a W8)

- **Job de segurança no CI:** `pip-audit`, `bandit` e `npm audit`, com as ferramentas num lockfile próprio, fora da imagem.
- **Limites e Swagger:** convites limitados por dojo e por pessoa; Swagger só em desenvolvimento.
- **Administração:** lista de dojos sem nomes nem e-mails; suspensão e reativação pela API, com motivo de lista fechada, e pela linha de comando. O menor sem responsável fica suspenso até a maioridade ou a reativação.
- **Carga:** medida como linha de base, sem metas, com uma ferramenta própria (`tools/carga`). As metas ficam para a F11.

## Consequências

- O AC-04 e o gate da F06 têm evidência por testes automatizados, pelo teste de autorização em massa e por demonstrações com dados sintéticos. As pendências estão no relatório de aceite.
- Toda operação nova da API precisa de uma linha na matriz de autorização, ou o teste falha. Mudar uma linha muda uma regra de acesso e exige aprovação.
- A identidade e a cifra são código de segurança próprio, com revisão manual registrada (F06-08a) e achados pendentes (S1 a S7).
- A perda da `SENPAI_CHAVE_SEGREDOS` torna ilegíveis vídeos, keypoints, exportações e segredos de MFA. A chave entra no backup, separada do backup dos objetos, e a rotação fica para a F12.
- A linha de base mostrou que a configuração atual do pool de conexões não aguenta 50 conexões simultâneas (achado C1 do relatório de aceite, com proposta própria). A capacidade real e as metas ficam para a F11.

## Adendo (2026-12-16, #131): correção do achado C1

Decisões X1 a X6, aprovadas pelo responsável depois do aceite da F06 ([F06-backend-apis.md](../F06-backend-apis.md)):
- **Sessão:** a sessão completa é lida sem lock. O último uso é gravado no máximo a cada 60 s, sem esperar outra requisição, e uma revogação vale a partir da requisição seguinte. A pré-sessão do MFA mantém o lock.
- **Limite de admissão:** no máximo `SENPAI_API_CONEXOES_DB` requisições (padrão 20) usam o banco ao mesmo tempo, com pool do mesmo tamanho e espera assíncrona. Depois de 10 s, a resposta é 503 `servidor-ocupado`, com `Retry-After`. Um pool esgotado também responde 503.
- **Consequência:** a API não trava mais sob carga. Acima da capacidade, ela fica lenta e depois responde 503, que o cliente pode repetir. Uma rota nova com lock longo de linha volta a serializar as requisições, e por isso precisa de revisão.

## Adendo (2026-12-22, MFA-1): MFA opcional só em ambiente local

Aprovado pelo responsável em 2026-12-21, para os testes gerais da F07:
- **Variável:** `SENPAI_MFA_OBRIGATORIO`, 0 ou 1, padrão 1. Com 0, a conta sem MFA ativado entra direto: o login abre a sessão completa, responde a etapa `concluido` e audita `identidade.login_sem_mfa`. A conta com MFA ativo continua verificando o código.
- **Trava:** com 0, a API não sobe se `SENPAI_APP_URL` ou alguma origem de `SENPAI_API_ORIGENS` não for localhost, 127.0.0.1 ou ::1. O 0 vai só no ambiente do processo, nunca no `.env`.
- **Consequência:** a decisão de MFA obrigatório para todos continua valendo em qualquer ambiente publicado. A administração do MFA por usuário (ativar, desativar, reiniciar) é outra proposta (#164).

## Adendo (2026-12-23, MFA-2): reinício do MFA por usuário

Aprovado pelo responsável em 2026-12-23 (#164):
- **D1, sem dispensa por usuário:** nenhuma conta fica dispensada do MFA, em nenhum ambiente. "Desativar" é reiniciar: no próximo login a pessoa configura o MFA de novo. Só no ambiente local com `SENPAI_MFA_OBRIGATORIO=0` (MFA-1) a conta reiniciada entra sem configurá-lo.
- **D2, só o administrador da plataforma reinicia o MFA de outra conta:** o gestor de dojo não, porque não tem como confirmar a identidade da pessoa e a conta vale para a plataforma toda. Pela API, o administrador não reinicia o próprio MFA pela rota de administração nem o de outro administrador; isso fica com a linha de comando, como a suspensão.
- **Regra comum:** só conta com MFA ativo (`409 mfa-nao-configurado`). Apaga o segredo, a ativação e o último passo TOTP, dá como usados os códigos de recuperação que restavam, encerra todas as sessões da conta e manda um aviso por e-mail. Auditoria só com IDs: `identidade.mfa_reiniciado` (a própria pessoa) e `plataforma.mfa_reiniciado` (administrador; `ator_id` nulo pela linha de comando).
- **Rotas:** `POST /api/v1/me/mfa/reiniciar`, com a senha e um código do aplicativo ou de recuperação, e o mesmo limite de tentativas da exclusão de conta; `POST /api/v1/admin/usuarios/{usuario_id}/mfa/reiniciar`; e `python -m senpai_backend admin reiniciar-mfa --email <e-mail>`, que precisa da chave dos segredos e da pasta de e-mails para o aviso.
- **Consequência:** um administrador comprometido poderia reiniciar o MFA de terceiros; a mitigação é o MFA do próprio administrador, a auditoria e o aviso por e-mail. Sem migração.

## Adendo (2026-12-27, #281): lista de contas

Aprovado pelo responsável em 2026-12-27, como etapa 2 do menu:

| # | Decisão |
| --- | --- |
| CT1 | O administrador vê, de todas as contas: nome, e-mail, situação, dojos e papéis, graduação, data de criação, se o MFA está ativo e se é administrador |
| CT2 | O gestor vê, só do próprio dojo: nome, e-mail, papéis, graduação e data de entrada, uma linha por pessoa. A situação da conta continua só com o administrador |
| CT3 | O menor aparece com a marca. O e-mail dele fica mascarado para o administrador e não aparece para o gestor |
| CT4 | Nunca aparecem: data de nascimento, outros dojos da pessoa (para o gestor), vídeos, análises e consentimentos |
| CT5 | O administrador busca por nome ou e-mail e filtra por situação, dojo e "sem dojo", em páginas de 50. O gestor busca por nome |
| CT6 | Na lista, o administrador usa as ações que já existem (suspender, reativar e reiniciar o MFA). Para o gestor, é só leitura |
| CT7 | Cada consulta fica na auditoria, com quem e quando, sem o texto buscado nem os nomes vistos |
| CT8 | Fora: criar, editar ou apagar contas, exportar a lista e conceder o papel de administrador pela tela |

- **Rotas:** `GET /api/v1/admin/contas` e `GET /api/v1/dojos/{dojo_id}/contas`. Auditoria: `plataforma.contas_consultadas` e `dojo.contas_consultadas`.
- **Sem migração, por escolha do responsável:** o RLS mostra só os vínculos do dojo declarado, também ao administrador. A lista declara um dojo por vez, depois de conferir o administrador. O custo cresce com o número de dojos; se pesar, a alternativa é uma função `SECURITY DEFINER`, como a `app.dojos_da_plataforma`, com migração própria.
- **Busca do menor:** só o e-mail inteiro o encontra, porque uma parte revelaria aos poucos o que a máscara esconde.
- **Contas excluídas** ficam fora da lista: já estão anonimizadas.
- **Consequência:** o gestor passa a ver o e-mail dos membros adultos. Os termos, ainda rascunho, precisam dizer isso antes de publicar.

## Adendo (2026-12-27, #281, etapa 3): auditoria da plataforma

Aprovado pelo responsável em 2026-12-27, como etapa 3 do menu:

| # | Decisão |
| --- | --- |
| AU1 | Uma tela só, "Auditoria", em "Administração", com os registros de todos os dojos e os sem dojo |
| AU2 | Só o administrador. O gestor perde a tela e o acesso pela API na etapa 3b; muda a decisão T4 da F06 |
| AU3 | Cada linha mostra horário, ação, quem fez, dojo e alvo, com o nome quando o alvo é uma conta |
| AU4 | Nunca aparecem: e-mail, conteúdo, texto buscado e IP (que nem é gravado) |
| AU5 | Filtros por período, grupo de ações, ação, dojo ou "sem dojo" e pessoa, em páginas de 50 |
| AU6 | O filtro de pessoa vem de um link em "Contas": o que ela fez e o que foi feito diretamente na conta dela |
| AU7 | Cada consulta também fica na auditoria, sem os filtros usados |
| AU8 | Só leitura: sem exportar, editar, apagar nem definir prazo de guarda |
| AU9 | O endereço antigo, dentro do dojo, leva o administrador à tela nova já filtrada; os demais veem "sem acesso" |

- **Rota:** `GET /api/v1/admin/auditoria`. Auditoria da consulta: `plataforma.auditoria_consultada`.
- **Com migração** (`a6d1f8c37e25`): a política de leitura mostra só as linhas do dojo declarado, e as linhas sem dojo não aparecem para ninguém. A função `app.auditoria_da_plataforma` (SECURITY DEFINER) lê todas e recusa, no próprio banco, quem não é administrador. A política e a imutabilidade da tabela não mudam.
- **Grupos de ações:** ficam em `administracao/trilha.py`, pelo trecho antes do ponto. Um teste falha se uma ação nova ficar sem grupo.
- **Etapa 3b:** a rota `GET /api/v1/dojos/{dojo_id}/auditoria` saiu da API (AV1), e com ela o acesso do gestor. As ações do dojo continuam sendo gravadas; `auditoria.consultada` fica só nos registros antigos. As decisões da tela (AV1 a AV7) estão em [F07-frontend.md](../F07-frontend.md).
- **Pessoa:** uma ação sobre algo que é da pessoa, como um vídeo, só aparece no filtro dela se foi ela quem fez.

## Adendo (2026-12-27, #281, etapa 4): perfis e permissões configuráveis

Aprovado pelo responsável em 2026-12-27. As etapas 4b (Sensei e Gestor) e 4c (perfis novos) têm servidor e telas em entregas separadas.

| # | Decisão |
| --- | --- |
| PC1 | Podem ser desligadas, conforme o perfil de origem: convidar, ver membros, criar atividades, ver análises, revisar golpes, escrever metas e pareceres, gerir membros, renomear o dojo e ver o e-mail dos adultos |
| PC2 | Só restringir: as regras do servidor são o teto |
| PC3 | Só o administrador configura, e os perfis valem para todos os dojos |
| PC4 | Nunca configuráveis: conteúdo sem compartilhamento, dados de menores, MFA, auditoria e quem é administrador |
| PC5 | Incluir um perfil: nome, perfil de origem (Sensei ou Gestor) e permissões ligadas |
| PC6 | Alterar: nome e permissões, com efeito na ação seguinte. O perfil de origem não muda |
| PC7 | Excluir: só sem ninguém usando nem convite pendente. Sai das listas e fica no banco, para a auditoria fazer sentido |
| PC8 | Kendoca, Sensei, Gestor, Responsável e Administrador não se excluem nem se renomeiam. Só Sensei e Gestor podem ter permissões desligadas |
| PC9 | Gestor e administrador atribuem perfis. Ninguém atribui um perfil com mais permissões que o seu, nem aumenta as próprias |
| PC10 | Todo dojo mantém ao menos um gestor completo; perfil derivado não conta |
| PC11 | Quem tem dois perfis soma as permissões |
| PC12 | Toda mudança pede confirmação na tela e vai para a auditoria |

**Etapa 4b-1 (servidor):**

- **Rotas:** `GET /api/v1/admin/perfis` e `PUT /api/v1/admin/perfis/{perfil_id}/permissoes/{permissao}`. Auditoria: `plataforma.permissao_ligada` e `plataforma.permissao_desligada`, com a permissão no tipo do alvo e o perfil no ID.
- **Migração** (`d3a9f6b27c14`): `app.perfil_acesso` e `app.perfil_permissao`, com o Sensei e o Gestor e tudo ligado. O RLS deixa todos lerem e só o administrador alterar. O downgrade recusa enquanto houver permissão desligada.
- **Dependências:** revisar golpes e escrever metas e pareceres exigem ver análises; gerir membros e ver o e-mail exigem ver membros. A permissão que perde a exigência continua ligada, mas não vale.
- **Ver análises** abrange tudo o que o kendoca compartilha: sessões, análises, histórico, vídeos, poses, revisões, metas e pareceres. Desligada, o compartilhamento fica guardado e volta a valer se ela for religada; o titular pode revogá-lo a qualquer momento. Um compartilhamento novo com quem não vê análises é recusado (`destinatario-invalido`).
- **Ver o e-mail:** desligada, a lista de contas do dojo vem sem endereço, e a de convites, com o endereço mascarado, menos nos convites que o próprio gestor fez.
- **O que não depende das permissões:** sair do dojo, revogar o próprio convite e cancelar uma atividade já criada (a própria ou, para o gestor, qualquer uma do dojo). O administrador da plataforma também não depende delas.
- **PC9 nesta etapa:** ninguém recupera, dando a si mesmo outro papel, uma permissão desligada nos papéis que já tem. O gestor continua atribuindo o papel de Sensei a outras pessoas, como antes, mesmo que o Sensei tenha uma permissão que o Gestor perdeu. A comparação entre quem atribui e o perfil atribuído entra com os perfis derivados, na 4c-1.
- **Perfil da conta:** cada vínculo em `GET /api/v1/me` traz `permissoes`, para o site saber o que mostrar. A regra continua no servidor.

**Etapa 4c-1 (perfis novos, servidor), decisões aprovadas pelo responsável em 2026-12-27:**

| # | Decisão |
| --- | --- |
| PD1 | O papel continua. O vínculo e o convite também guardam o perfil; vazio quer dizer o original, Sensei ou Gestor |
| PD2 | Cada perfil é independente: desligar algo no Sensei não muda os derivados dele. O teto é o papel de origem |
| PD3 | Nome de 1 a 60 caracteres, diferente do de outro perfil ativo e de Kendoca, Professor, Responsável e Administrador |
| PD4 | Só se exclui sem vínculo ativo nem convite pendente. O perfil sai das listas, fica no banco e libera o nome. O banco impede que alguém o receba durante a exclusão |
| PD5 | O administrador e o Gestor original atribuem qualquer perfil. O gestor derivado não atribui um perfil com uma permissão de gestor que ele não tem. O sensei continua convidando só kendocas |
| PD6 | O gestor derivado também não troca nem encerra o vínculo de quem tem uma permissão de gestor que ele não tem |
| PD7 | Ninguém aumenta as próprias permissões |
| PD8 | Só o Gestor original conta como gestor do dojo: o último não troca de perfil, não sai e não exclui a conta |
| PD9 | Trocar de perfil encerra o vínculo e cria outro. Os compartilhamentos continuam |
| PD10 | O convite guarda o perfil escolhido, e o e-mail mostra o nome dele |

- **Rotas:** `POST /admin/perfis`, `PATCH` e `DELETE /admin/perfis/{perfil_id}`, só do administrador, e `GET /dojos/{dojo_id}/perfis`, com os perfis que a pessoa pode atribuir no dojo. O convite e a troca de vínculo aceitam `perfil_id`; sem ele, vale o original.
- **Onde o perfil aparece:** em `GET /me`, nos convites, nas contas, nos membros (só para o gestor e o administrador) e na exportação dos dados. A lista do administrador traz quantas pessoas e quantos convites pendentes cada perfil tem.
- **Auditoria:** `plataforma.perfil_criado`, `plataforma.perfil_renomeado`, `plataforma.perfil_excluido` e `vinculo.perfil_alterado`. A tela mostra o nome atual do perfil; o nome anterior a uma troca de nome não fica guardado.
- **Migração** (`f1c8a47d3e90`): `perfil_id` no vínculo e no convite, com chave que leva o papel junto; as funções `app.arquivar_perfil` e `app.uso_dos_perfis`; e versões novas de `app.unico_gestor` e `app.auditoria_da_plataforma`. Nenhuma linha existente muda. O downgrade recusa enquanto houver um perfil criado, mesmo excluído, porque sem ele a pessoa ganharia o acesso todo do papel.
- **Convites pendentes (PN9, etapa 4c-2):** o gestor derivado também não revoga nem substitui o convite pendente que daria uma permissão de gestor que ele não tem. O convite que ele mesmo fez, sempre pode revogar.
- **Limite conhecido:** o convite pendente vale com o perfil que tinha ao ser enviado, mesmo que quem convidou perca permissões depois. Para impedir, revogue o convite.

## Adendo (2026-12-31, MFA-3): validade do MFA por navegador

Aprovado pelo responsável em 2026-12-31 (#316). O código era pedido em todo login, e a sessão termina depois de 60 minutos sem uso.

| # | Decisão |
|---|---|
| MV1 | O código vale 24 horas no navegador em que foi conferido. Nesse prazo, um novo login pede só e-mail e senha. O limite de 60 minutos sem uso continua |
| MV2 | A tela do código tem a opção "Não pedir o código neste navegador", já marcada |
| MV3 | "Administração" → "Configurações", só para o administrador, com o prazo de 0 (pedir sempre) a 168 horas |
| MV4 | O prazo novo vale na hora, também para o que já foi confirmado |
| MV5 | Mudar o prazo exige a senha e o código, e fica na auditoria |
| MV6 | Redefinir a senha, reiniciar o MFA ou suspender a conta encerra a validade antes do prazo |
| MV7 | Excluir a conta, reiniciar o MFA e registrar um celular confiável continuam exigindo o código |

- **Cookie:** `senpai_navegador`, HttpOnly, Secure, SameSite=Strict e só em `/api/v1/auth`. O banco guarda o SHA-256 dele. O cookie dura 168 horas; quem decide se ainda vale é o servidor, com o prazo daquele momento.
- **Contagem:** começa quando o código é conferido. Um login só com a senha não a renova, e sair do sistema não a encerra.
- **Fora da validade:** o código de recuperação não confirma o navegador. O app do celular não usa este mecanismo; ele tem o celular confiável (#287).
- **MV6, também:** o pedido de exclusão da conta e a suspensão pelo responsável do menor encerram a validade, como já faziam com as sessões e os celulares.
- **Rotas:** `GET` e `PUT /api/v1/admin/configuracoes`. No login, `concluido` passa a valer também para o navegador confirmado, e `validade_mfa_h` diz à tela o prazo a mostrar.
- **Auditoria:** `identidade.login_navegador_confirmado` e `plataforma.validade_mfa_alterada`, com o prazo novo no tipo do alvo.
- **Migração** (`e7c1a94b2d60`): tabelas `navegador_confirmado` e `ajuste_identidade`, o fator `navegador` na sessão e uma versão nova de `app.excluir_titular`. O downgrade apaga as confirmações e o prazo.
- **Consequência:** o MFA continua obrigatório para todos. Dentro do prazo, quem tem a senha e o navegador da pessoa entra sem o código; por isso o teto de 7 dias e a opção de desmarcar.

## Adendo (2026-12-31, F09-3b): trechos de vídeos de usuários na curadoria

Aprovado pelo responsável em 2026-12-31 (LT1 a LT11, em [F09-laboratorio-ia.md](../F09-laboratorio-ia.md)). **Ainda não implementado:** entra nas partes 3b-2 e 3b-3, com propostas próprias. Até lá, o administrador continua sem ver nenhuma sessão, vídeo ou análise.

- **Exceção:** o administrador poderá ver o trecho de um golpe em dúvida, só dos vídeos que o dono liberou para treino com o termo novo. O trecho vem sem nome, e-mail ou dojo, e cada abertura fica na auditoria.
- **O que não muda:** o resto do vídeo, as outras sessões e as análises continuam fechados para ele. Vídeo de menor nunca entra.
- **Fim do acesso:** revogar o consentimento, descartar o vídeo ou excluir a conta tira o trecho da fila na hora.
- **Só no sistema local,** até a validação jurídica dos termos.
