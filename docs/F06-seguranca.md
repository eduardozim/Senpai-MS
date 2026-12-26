# F06: revisão de segurança do backend

- **Etapa:** F06-08a (#124), parte da F06 (#103).
- **Decisões:**
  - U1 a U10 aprovadas em 2026-12-16 ([F06-backend-apis.md](F06-backend-apis.md));
  - D1 a D4, sobre os achados das ferramentas, aprovadas no mesmo dia.
- **Escopo:** o código de `apps/backend` e dos pacotes que vão na imagem da API (`packages/kendo-rules`, `packages/schemas`, `services/video-engine` e `services/ai-engine`), as dependências Python e npm, e a configuração da API.
- **Fora do escopo:**
  - a infraestrutura de nuvem (F12);
  - o frontend (F07);
  - testes de intrusão por terceiros.

**Esta revisão não declara conformidade** com nenhuma norma. Ela registra o que foi conferido, como foi conferido e o que ficou pendente.

## 1. Ferramentas

| Ferramenta | Versão | Licença | Onde roda | Resultado em 2026-12-16 |
| --- | --- | --- | --- | --- |
| `pip-audit` | 2.10.1 | Apache-2.0 | CI (job `segurança`), sobre `requirements/ci-py311-linux.txt`; à mão, sobre o lockfile de referência | Antes do D1 e do D2: 15 ocorrências em 2 pacotes (seção 2). Depois: nenhuma no lockfile do CI |
| `bandit` | 1.9.4 | Apache-2.0 | CI, a partir da severidade média (`-ll`), sem as migrações | 0 de severidade alta; 9 médias e 35 baixas, todas falsos positivos (seção 3) |
| `npm audit` | o do Node 26.15.0 | — | CI, em `packages/browser-engine` | 0 vulnerabilidades |

As ferramentas Python vêm de um lockfile próprio, `requirements/seguranca-py311-linux.txt`, com hashes. Elas não entram na imagem da API, que instala o lockfile do CI inteiro.

As 20 dependências que vieram com elas usam licenças Apache-2.0, MIT, BSD-2-Clause ou PSF. Nenhum pacote que já existia mudou de versão por causa delas.

O `pip-audit` consulta uma base pública de vulnerabilidades. Ele envia só nomes e versões de pacotes (U2).

## 2. Dependências

| Pacote | Achados | Situação |
| --- | --- | --- |
| `starlette` 0.52.1 | PYSEC-2026-161, PYSEC-2026-248, PYSEC-2026-249, PYSEC-2026-2280, PYSEC-2026-2281 (veja a nota abaixo) | **Corrigido (D1):** 1.10.0. O código da API não usa `request.url`, formulários, `StaticFiles` nem `HTTPEndpoint`; mesmo assim, a biblioteca fica exposta à rede. O FastAPI 0.163.2 (`starlette>=0.46`) e o Streamlit 1.60 (`starlette<2`) aceitam a versão nova |
| `setuptools` 78.1.0 | PYSEC-2025-49, PYSEC-2026-3447 e GHSA-xmj3-9gf7-h52w: `PackageIndex`, sdist no macOS e instalação de egg no Windows | **Corrigido (D2):** 84.1.0. Ele só monta os pacotes no build; nenhum dos caminhos afetados é usado |
| `pillow` 12.3.0, `filelock` 4.2.4 e `protobuf` 4.25.9 | Vários CVEs | **Risco aceito (D3)**, só no ambiente de referência: vêm do legado e do PyTorch e não estão na imagem da API. Não foram trocados, para não mexer no oráculo do legado. O `filelock` também está no lockfile de segurança, que só roda no job do CI |
| `torch` e `torchvision` (+cu126) | Não auditados | Não estão no PyPI. Ficam só no ambiente de referência, fora da imagem (ADR 0006) |

Nota sobre os achados do Starlette:
- URL reconstruída a partir do `Host` e de um caminho sem `/`;
- formulário urlencoded sem limite;
- `StaticFiles` no Windows;
- `HTTPEndpoint` com métodos fora do padrão.

Com o Starlette 1.10.0, os testes mostram um aviso novo: o `TestClient` sobre o `httpx` foi descontinuado, e o recomendado é o `httpx2`. O aviso só afeta os testes. A troca fica como pendência, com proposta própria.

## 3. Análise estática (`bandit`)

| Regra | Quantidade | Avaliação |
| --- | --- | --- |
| B608 (SQL montado em texto) | 9 médias | Falso positivo: só constantes do código, como os nomes das tabelas do modelo e as subconsultas das funções da exclusão. Uma está no rollback do legado, marcada com `# nosec B608`. Oito estão nas migrações, que ficam fora da análise: são DDL rodado só pelo dono do banco, e o `# nosec` não cabe nas strings de várias linhas delas |
| B101 (`assert`) | 32 baixas | Os `assert` só estreitam tipos para o mypy. Nenhum faz controle de acesso. Com `python -O` eles somem e o erro aparece adiante, sem liberar nada. A imagem não usa `-O` |
| B404, B603 e B607 (`subprocess`) | 3 baixas | O `git` é chamado com lista fixa de argumentos e sem shell, só na importação do legado |

Nos outros quatro pacotes, o `bandit` achou 3 itens de severidade baixa e nenhum de severidade média ou alta.

## 4. Revisão manual

| Área | O que foi conferido | Resultado |
| --- | --- | --- |
| Senhas | argon2id com o perfil de pouca memória da RFC 9106 (64 MiB, t=3, p=4); de 12 a 128 caracteres depois do NFKC; diferente do e-mail; login sem conta gasta o mesmo tempo | Sem achado. **Novo (U3):** a lista de senhas vazadas (seção 5) |
| MFA | TOTP de 30 s e 6 dígitos, tolerância de um passo, passo já usado recusado, comparação em tempo constante; segredo cifrado com AES-GCM e o ID do usuário como dado associado; códigos de recuperação com HMAC | Sem achado |
| Tokens | Sessão, confirmação, recuperação, convite e cancelamento: 256 bits de `secrets`, e o banco guarda só o SHA-256 | Sem achado |
| Limites de tentativa | Login por IP (com HMAC) e por conta; MFA da pré-sessão; reautenticação da exclusão; cadastro e recuperação por IP | Sem achado. **Novo (U4):** limite de convites (seção 5) |
| Cookie e origem | Cookie `HttpOnly`, `Secure`, `SameSite=Strict` e `Path=/api`. Todo método que altera estado exige um `Origin` da lista quando há cookie; o WebSocket confere a origem e a sessão | Sem achado |
| Cifra dos objetos | Chave AES-256-GCM própria por objeto, embrulhada com o ID do objeto como contexto. Nonce igual ao índice do bloco (a chave não se repete). O hash do cabeçalho, o índice e a marca de final entram como dado associado: corte, troca de blocos e cabeçalho alterado não decifram | Sem achado. O nonce aleatório de 96 bits do embrulho, sob uma chave derivada só, aguenta bem mais objetos do que o previsto. A rotação da chave mestra fica para a F12 |
| URLs temporárias | HMAC-SHA256 com chave derivada própria; comparação em tempo constante; operação e validade conferidas; 15 min para envio e 5 min para leitura | Sem achado |
| SQL | Todo `text()` fora das migrações usa parâmetros; o resto é SQLAlchemy | Sem achado |
| RLS | As 18 tabelas de dojo têm RLS e política. As 10 sem RLS são da conta e da identidade e não pertencem a um dojo: usuário, credencial, sessões, tokens, limites, administradores, responsáveis, exportações e versões de perfil. Essas só são lidas pelo serviço, com o usuário declarado. A aplicação conecta como `senpai_app`, que não é dono das tabelas | Sem achado (observado no `senpai_db` em 2026-12-16) |
| Logs | Uma linha por requisição, com rota modelo, status e duração, sem corpo, e-mail, token nem IP. As demonstrações conferem os logs contra os segredos usados | Sem achado |
| Cabeçalhos | `X-Content-Type-Options: nosniff` e `Cache-Control: no-store` em toda resposta; `Referrer-Policy: no-referrer` nos objetos | **Achado S1** (seção 6) |
| Swagger | Baixava o Swagger UI de um CDN em qualquer ambiente | **Corrigido (U5):** só liga com `SENPAI_API_DOCS=1` |

## 5. Mudanças desta etapa

- **Senhas vazadas (U3):**
  - **Fonte:** lista em `apps/backend/src/senpai_backend/identidade/dados/senhas_vazadas.txt`, tirada do SecLists (MIT; aviso em `senhas_vazadas.LICENSE`), arquivo `xato-net-10-million-passwords-1000000.txt`, no commit `c1c46f9`.
  - **Filtro:** ficam só as de 12 a 128 caracteres depois do NFKC, porque as menores a política já recusa. Foram 46.146 senhas, em `casefold`, e a comparação também ignora maiúsculas.
  - **Geração:** `tools/seguranca/senhas_vazadas.py` confere o SHA-256 da fonte e gera a lista.
  - **Conferência no backend:** o SHA-256 da lista é conferido na primeira leitura. Se o arquivo for diferente, o cadastro falha, em vez de aceitar a senha sem conferir.
  - **Onde vale:** no cadastro e na recuperação de senha (a troca de senha com sessão ainda não existe). `SENPAI_SENHAS_VAZADAS=0` desliga.
- **Convites (U4):**
  - até 50 pendentes por dojo e até 20 por hora por pessoa, em cada dojo;
  - acima disso, 429 `limite-convites`, com `Retry-After` no limite por hora, e o registro `convite.limite` na auditoria;
  - o convite que substitui outro pendente para o mesmo e-mail e papel não conta entre os pendentes;
  - variáveis: `SENPAI_CONVITES_PENDENTES_MAX` e `SENPAI_CONVITES_POR_HORA`.
- **Swagger (U5):** desligado por padrão; o `openapi.json` continua servido.
- **CI (D4):** job `segurança (pip-audit, bandit e npm audit)`. Ele vira check obrigatório do `main` depois de 1 ou 2 PRs estáveis, com autorização para mudar a proteção da branch.

## 6. Achados pendentes (U10: cada um com proposta própria)

| # | Achado | Proposta |
| --- | --- | --- |
| S1 | As respostas da API não têm `Content-Security-Policy` nem `frame-ancestors` | `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` nas respostas JSON (o Swagger, só em desenvolvimento, fica de fora). Risco baixo: a API não serve HTML fora do Swagger |
| S2 | Sem HSTS | Depende do TLS, que fica na frente da API (F12) |
| S3 | O limite por hora é por pessoa **em cada dojo**: o RLS só mostra os convites do dojo declarado. Duas requisições simultâneas podem passar um convite do limite | Aceitar, ou contar na `limite_tentativa`, sem RLS e com a mesma janela em todos os dojos. Essa opção exige apagar a chave na exclusão da conta (migração) |
| S4 | O `TestClient` sobre o `httpx` foi descontinuado no Starlette 1.x (aviso nos testes) | Avaliar o `httpx2` como dependência de teste |
| S5 | "Try it out" do Swagger com o cookie `Secure` em `http://127.0.0.1` (U6) | Ainda não testado em navegador. Os navegadores tratam `127.0.0.1` como origem segura, mas isso é inferência. Para testar: subir com `SENPAI_API_DOCS=1`, entrar pelo Swagger no Chrome e no Firefox e ver se as rotas seguintes levam o cookie |
| S6 | `pillow`, `filelock` e `protobuf` vulneráveis no ambiente de referência | Risco aceito (D3); reavaliar quando o legado sair do ambiente de referência |
| S7 | `torch` e `torchvision` sem auditoria | Fora da imagem; reavaliar com a F09 |

## Logs dos serviços locais (#266, 2026-12-26)

Decisões LG1 a LG4, aprovadas pelo responsável. Antes, o log de acesso do nginx do sistema gravava o IP e o endereço inteiro, onde podem ir os tokens dos links de e-mail e das URLs temporárias; o uvicorn gravava o IP e o caminho de cada WebSocket, mesmo com `--no-access-log`; o gateway gravava IPs; e o site, o IP e o navegador.

| Serviço | O que fica no log |
| --- | --- |
| API | uma linha por requisição e por WebSocket, com o modelo da rota e o resultado, sem IP, caminho nem query |
| Trabalhador | o identificador da tarefa e a situação, sem dados da pessoa |
| Sistema, site e porta do celular (nginx) | sem log de acesso; só falhas graves |
| Gateway | avisos e erros; um erro pode levar o identificador da transmissão. `ligar.sh --log-gateway` volta ao detalhe, com IPs, para diagnóstico |

- **Conferido em 2026-12-26** no ambiente local, depois de recriar os contêineres: endereços com tokens falsos no sistema e no site, conta de demonstração e lutas ao vivo com queda. Nenhum IP, token ou identificador nos logs da API, do sistema, do site e do gateway.
- **Testes:** `apps/backend/tests/test_api_logs.py`, com um uvicorn de verdade e a configuração dos três nginx e do gateway.
- **Limite:** uma falha grave do nginx ainda pode levar o IP e o caminho do pedido.
