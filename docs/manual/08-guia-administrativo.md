# 8. Guia administrativo

Guia de quem opera o SenpAI nesta versão (F07-08c, #162; decisão HH9): o administrador da plataforma e quem mantém o ambiente local. Os comandos completos, as variáveis e os cuidados ficam no [docs/SETUP.md](../SETUP.md); aqui, cada tarefa remete à seção certa. O uso das telas por papel está no [capítulo 7](07-uso-do-sistema.md).

> **Nesta versão só existe o ambiente local** (Windows com Docker Desktop no WSL2). Ambientes publicados, domínios, TLS, provedor de e-mail e armazenamento compatível com S3 ficam para a F12. Nada aqui autoriza publicar ou provisionar recursos.

## 8.1 Regras que valem sempre

- **Aprovação:** toda mudança de código, configuração, banco, dados ou ambiente passa pelo responsável pelo produto ([AGENTS.md](../../AGENTS.md)). Apagar dados, volumes, contas ou modelos exige aprovação explícita.
- **Segredos:** ficam no `.env` local, fora do Git ([ADR 0007](../adr/0007-ambientes-e-segredos.md)). Nunca vão para logs, issues, PRs ou mensagens. A URL do banco com o usuário dono é montada no processo, só quando um comando precisa dela, e nunca é gravada em arquivo.
- **MFA:** é obrigatório em qualquer ambiente publicado. `SENPAI_MFA_OBRIGATORIO=0` só vale para testes locais, no ambiente do processo e nunca no `.env`. Com 0, a API só sobe com endereços locais ([ADR 0010](../adr/0010-backend-e-apis.md), adendo MFA-1).
- **Dados pessoais:** vídeos, keypoints e dados de menores não saem do ambiente e não são usados para treinar modelos sem autorização específica.

## 8.2 Componentes do ambiente local

| Serviço (Compose) | Contêiner | Porta (só em 127.0.0.1) | Papel |
| --- | --- | --- | --- |
| `postgres` | `senpai_db` | 5432 | banco, com o RLS por dojo |
| `api` | `senpai_api` | 8080 (variável `SENPAI_API_PORT`) | API, conectada como `senpai_app`, sujeita ao RLS |
| `worker` | `senpai_worker` | sem porta | fila de análises, exportações e exclusões |
| `web` | `senpai_web` | 8091 | sistema (build de produção) pelo nginx, com `/api` na mesma origem |
| `site` | `senpai_site` | 8090 | site institucional |

- **Perfis:** `core` (banco, API e trabalhador) e `web` (site e sistema). Detalhes em SETUP, seções 7, 14 e 17.
- **Servidor de desenvolvimento:** o sistema também roda pelo Vite, em `http://localhost:5173`, e o site em `http://localhost:5175` (SETUP, seções 15 e 16). **A análise de vídeo só funciona aí**, porque só ele serve o modelo de pose local. O build servido pelo nginx não leva o modelo, até a decisão da #5.

## 8.3 Subir, parar e conferir

1. **Subir:** `tools/dev/ligar.sh`, no Git Bash, na raiz do repositório. A primeira vez e as opções estão no [capítulo 4, seção 4.4](04-instalacao-e-testes.md#44-ligar-e-desligar-o-sistema). Os comandos do Compose, um por um, estão no SETUP, seções 16 e 17.
2. **Conferir:**
   - `GET /api/v1/ready` deve responder `{"status":"pronto"}`;
   - o sistema (`http://localhost:8091`) e o site (`http://localhost:8090`) devem responder 200;
   - `docker ps` deve mostrar os contêineres `healthy`.
3. **Parar:** `tools/dev/desligar.sh`, ou `docker compose ... stop` ou `down`, **sem** `-v`. O `-v` apaga os volumes do banco, dos e-mails e dos objetos, e só com aprovação.
4. **Depois de mudar o backend ou o frontend:** `tools/dev/ligar.sh --construir`, que reconstrói as imagens e sobe de novo.
5. **Depois de uma migração nova:** o `ligar.sh` aplica as migrações pendentes com o usuário dono antes de subir a API e o trabalhador. À mão: SETUP, seção 13, e as notas de cada etapa na seção 14.

## 8.4 Preparar um banco novo

Feito uma vez por banco (SETUP, seções 13 e 14):

1. subir só o `postgres`;
2. aplicar as migrações com o usuário dono (`alembic upgrade head`);
3. ligar o login do `senpai_app` com `python -m senpai_backend banco senha-app`, usando a `SENPAI_APP_DB_PASSWORD` do `.env`;
4. registrar os perfis de regras aprovados (`perfis registrar`, SETUP, seção 14), se o banco for analisar lutas;
5. subir a API e o trabalhador.

O job de E2E do CI faz os passos 1 a 3 e 5 num banco descartável a cada execução (SETUP, seção 9).

## 8.5 Administrador da plataforma

- **Conceder ou revogar o papel:** só pela linha de comando, com a URL do dono no ambiente do processo e o e-mail de uma conta ativa: `python -m senpai_backend admin conceder --email ...` e `admin revogar --email ...` (SETUP, seção 14, "Dojos e RLS"). Não há tela para isso.
- **Graduação** (#173, ADR 0014): o administrador atribui a de qualquer membro na página "Membros" do dojo, como o gestor. Para uma conta sem dojo, use `python -m senpai_backend admin graduacao --email ... --graduacao <código>` (SETUP, seção 14, "Dojos e RLS").
- **Na interface** ("Administração" → "Lista de dojos"):
  - **"Criar dojo":** nome e e-mail do primeiro gestor, com confirmação. O gestor recebe o convite por e-mail.
  - **Lista de dojos:** nome, data e contagens de gestores, professores, kendocas e convites pendentes, em páginas de 50. Não mostra nomes nem e-mails de pessoas.
- **Contas da plataforma** ("Administração" → "Contas"):
  - **O que mostra:** nome, e-mail, situação, dojos e papéis, graduação, data de criação e se a verificação em duas etapas está ativa. Não mostra as contas excluídas. O e-mail do menor aparece mascarado.
  - **Busca e filtros:** por nome ou e-mail, situação e dojo, inclusive "Sem dojo". A consulta só é feita com "Buscar" ou Enter, em páginas de 50. O filtro de dojo lista os 100 mais recentes.
  - **Auditoria:** cada consulta fica registrada. "Ver na auditoria", em cada conta, abre os registros daquela pessoa.
  - **Ações:** as mesmas de "Membros". Não aparecem na própria conta nem na de outro administrador.
- **Auditoria** ("Administração" → "Auditoria"), só para o administrador e só leitura:
  - **O que mostra:** horário, ação, quem fez, dojo e alvo, de todos os dojos e do que não tem dojo, do mais novo para o mais antigo, em páginas de 50. Não mostra e-mail, conteúdo nem IP.
  - **Filtros:** período, grupo de ações, ação e dojo, inclusive "Fora de um dojo". A consulta só é feita com "Filtrar".
  - **Uma pessoa:** abra "Contas" e use "Ver na auditoria". Aparece o que a conta fez e o que foi feito nela.
  - **Registro:** cada consulta também fica na auditoria.
- **Configurações** ("Administração" → "Configurações"): por quantas horas o código do MFA vale no mesmo navegador, de 0 (pedir sempre) a 168. Mudar pede a sua senha e um código, vale na hora para todas as contas e fica na auditoria ([ADR 0010](../adr/0010-backend-e-apis.md), adendo MFA-3).
- **Perfis de usuários** ("Administração" → "Perfis de usuários"): tabela com o que cada perfil pode fazer. Os interruptores desligam e religam permissões do Sensei e do Gestor.
  - **Alcance:** cada mudança vale para todos os dojos, já na ação seguinte de cada pessoa, e fica na auditoria.
  - **Confirmação:** antes de mudar, a tela diz o efeito e o que para ou volta junto. "Sem efeito" indica uma permissão ligada que depende de outra, desligada.
  - **Limite:** só se tira e devolve o que o perfil já tinha. Conteúdo não compartilhado, dados de menores, verificação em duas etapas, auditoria e quem é administrador não mudam por aqui.
  - **Quem perde a função:** deixa de vê-la no menu e, se abrir o endereço, vê que ela está desligada para o perfil.
- **Papel de alguém:** no dojo, muda em "Membros"; o de administrador, só pela linha de comando.
- **Suspender e reativar uma conta:**
  - **Na interface:** em "Administração" → "Contas", ou em "Membros", com o dojo da pessoa aberto, o administrador vê a situação da conta, "Suspender a conta" (motivo: segurança, uso indevido ou pedido do titular) e "Reativar a conta". A conta suspensa perde as sessões na hora, e o login dela responde "Esta conta está suspensa". Dados, compartilhamentos e tarefas ficam. Ninguém suspende a própria conta nem outro administrador.
  - **Pela linha de comando:** `admin suspender --email ... --motivo ...` e `admin reativar --email ...`, para uso sem a interface e para o menor que ficou sem responsável (SETUP, seção 14, "Administração da plataforma").
- **Data de nascimento errada:** `admin data-nascimento --email ... --data AAAA-MM-DD`.
- **Não existe nesta versão:** criar, editar, apagar ou exportar contas pela lista, e transferência de dojo.

## 8.6 E-mails

- Nesta versão, a API **não envia e-mail**: grava cada mensagem como `.eml` na pasta `SENPAI_EMAIL_DIR`, fora do repositório, ou no volume `senpai-emails`. As mensagens levam links com tokens válidos: trate a pasta como dado sensível.
- Os links usam o endereço de `SENPAI_APP_URL`. Para os links abrirem o sistema do nginx, use `http://localhost:8091`; para o servidor de desenvolvimento, `http://localhost:5173` (SETUP, seção 17).
- **Limite:** 10 pedidos de cadastro ou recuperação por endereço IP a cada 15 minutos. Atrás do nginx, a API vê o IP do nginx, então o limite vale para todos os acessos pelo sistema juntos.

## 8.7 Backup, chave e limpeza

- **Banco:** `tools/db/backup.sh` gera o `.dump` com o `.sha256`; `tools/db/restore.sh` restaura num banco novo (SETUP, seção 13, item 7). O backup tem dados pessoais sem criptografia: fica fora do Git.
- **Chave `SENPAI_CHAVE_SEGREDOS`:** sem ela, os segredos do MFA, os vídeos, os keypoints e as exportações ficam ilegíveis. Guarde-a junto com o backup do banco e separada do backup da pasta dos objetos. A rotação fica para a F12.
- **Objetos:** `python -m senpai_backend objetos limpar` expira os envios abandonados e apaga os temporários (SETUP, seção 14, "Vídeos e keypoints").
- **Contas de demonstração e de E2E** (`demo-f0*@example.invalid`) ficam no banco local. Apagá-las exige aprovação.

## 8.8 Testes e CI

- **Qualidade do frontend:** `npm run check` e `npm run build` na raiz (SETUP, seção 15).
- **Backend:** pytest, ruff e mypy pelo `.venv-baseline` (SETUP, seções 3 e 3a). A suíte do legado roda só por `tools/legacy/run_legacy_tests.py`.
- **E2E:**
  - Localmente: SETUP, seção 16, **com a API no MFA obrigatório**. Com `SENPAI_MFA_OBRIGATORIO=0`, o preparo para com o motivo.
  - Uma execução completa usa os 10 pedidos de cadastro da janela de 15 minutos, e o teste do 429 bloqueia a conta do preparo por 15 minutos.
- **CI:** cada PR roda os jobs da seção 9 do SETUP. O job `E2E (Compose e Playwright)` ainda não é obrigatório no merge (decisão HH7).

## 8.9 Problemas conhecidos

| Sintoma | Causa e o que fazer |
| --- | --- |
| A API não sobe com `SENPAI_MFA_OBRIGATORIO=0` | Algum endereço em `SENPAI_APP_URL` ou `SENPAI_API_ORIGENS` não é local. Com 0, todos precisam ser localhost, 127.0.0.1 ou ::1 |
| O login responde `origem-recusada` | A origem do sistema não está em `SENPAI_API_ORIGENS`. Suba a API de novo com ela no comando |
| `senpai_site` ou `senpai_web` não sobe: "not a directory" no `config.json` ou no `ambientes.json` | O Docker Desktop guardou a montagem de quando o arquivo não existia, por exemplo depois de trocar de branch. Visto em 2026-12-22; resolvido com o reinício do Docker Desktop. Os volumes ficam |
| `/ready` responde 503 `banco-usuario-dono` | A API está com a URL do dono. Ela precisa conectar como `senpai_app` (SETUP, seção 14) |
| As telas de análise dizem "análise indisponível" | É o esperado fora do servidor de desenvolvimento, ou sem o `.onnx` local (SETUP, seção 11) |
| Cadastro ou recuperação respondem 429 | Limite de 10 por IP a cada 15 minutos (seção 8.6). Espere a janela seguinte |
