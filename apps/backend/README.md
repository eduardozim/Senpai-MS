# apps/backend

Backend do SenpAI (pacote `senpai-backend`). Não contém regras de Kendo: elas ficam em `packages/kendo-rules`.

**Estado (F06-03, #108):** conexão com o PostgreSQL, modelos, as revisões do esquema, o importador do legado, o rollback por lote, a conferência, as exportações, o esqueleto da API (FastAPI) e a identidade (cadastro, login com MFA, sessões, recuperação e perfil).

- `src/senpai_backend/db.py`: lê e valida a `SENPAI_DATABASE_URL` (só `postgresql+psycopg://`), cria o engine e confere a versão do servidor. A senha nunca aparece em mensagens.
- `python -m senpai_backend verificar`: confere a configuração e a conexão.
- `src/senpai_backend/models/`: modelos SQLAlchemy dos schemas `app` (domínio) e `legado` (importação). São a fonte do autogenerate.
- `alembic.ini` e `src/senpai_backend/migrations/`: revisões em `versions/`; a lógica do ambiente fica em `migrations/runner.py`.
- `src/senpai_backend/legado/`: importador do JSON do legado (decisões J1 a J7). `fontes.py` divide cada arquivo em registros e os remonta; `privacidade.py` marca dado pessoal; `conversao.py` e `tipadas.py` preenchem as tabelas tipadas; `importador.py` faz o staging, a transação e a reconciliação; `origem.py` confere o estado commitado; `relatorio.py` grava o relatório sem valores.
- `python -m senpai_backend importar-legado --origem <legado> --relatorio <pasta fora do repositório> [--dry-run]`: importa o legado num lote.
- `legado/rollback.py`, `legado/conferencia.py` e `legado/exportacao.py` (decisões K1 a K5): comandos `reverter-lote`, `conferir-legado` e `exportar-legado`. Backup e restauração ficam em `tools/db/` (K3).
- `src/senpai_backend/api/` (F06-02; decisões O1 a O4): `app.py` (`create_app()`, para o uvicorn com `--factory`), `config.py`, `erros.py` (RFC 9457 com `codigo` estável), `logs.py` (linha JSON por requisição, sem dados) e `rotas/sistema.py` (`/api/v1/health` e `/api/v1/ready`). `contrato.py` gera o `openapi.json` desta pasta: `python -m senpai_backend openapi [--conferir]`.
- `src/senpai_backend/identidade/` (F06-03; decisões P1 a P8): domínio da identidade, sem FastAPI: `senhas.py` (argon2id), `totp.py`, `chaves.py` (AES-GCM e HMAC por HKDF), `tokens.py`, `email.py` (e-mail local em pasta) e `servico.py` (casos de uso). As rotas ficam em `api/rotas/auth.py` e `api/rotas/perfil.py`; as tabelas, em `models/identidade.py`.
- Testes: `tests/test_db.py`, `tests/test_legado_unidade.py`, `tests/test_identidade_unidade.py` e os da API (`test_api_*.py` e `test_openapi.py`) não precisam de banco, exceto o teste `postgres` do `/ready` em `test_api_sistema.py` e o `test_api_identidade.py`, que roda cada fluxo num clone do banco migrado. Os da marca `postgres` precisam do PostgreSQL local: `test_postgres.py` só lê o banco configurado; `test_migracao.py`, `test_esquema.py`, `test_legado_importacao.py`, `test_legado_rollback.py` e `test_legado_exportacao.py` usam bancos temporários. O legado de teste é sintético (`tests/legado_sintetico.py`); só o teste marcado `legacy`, fora do CI, lê o legado real, num dry-run.

Como subir o banco, a API e rodar os testes: [docs/SETUP.md](../../docs/SETUP.md), seções 3, 13 e 14. Decisões: [docs/F05-banco-migracao.md](../../docs/F05-banco-migracao.md) e [docs/F06-backend-apis.md](../../docs/F06-backend-apis.md).
