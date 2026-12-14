# apps/backend

Backend do SenpAI (pacote `senpai-backend`). Não contém regras de Kendo: elas ficam em `packages/kendo-rules`.

**Estado (F05-03, #90):** conexão com o PostgreSQL, modelos e a revisão inicial do esquema. A API (FastAPI) chega na F06.

- `src/senpai_backend/db.py`: lê e valida a `SENPAI_DATABASE_URL` (só `postgresql+psycopg://`), cria o engine e confere a versão do servidor. A senha nunca aparece em mensagens.
- `python -m senpai_backend verificar`: confere a configuração e a conexão.
- `src/senpai_backend/models/`: modelos SQLAlchemy dos schemas `app` (domínio) e `legado` (importação). São a fonte do autogenerate.
- `alembic.ini` e `src/senpai_backend/migrations/`: revisões em `versions/`; a lógica do ambiente fica em `migrations/runner.py`.
- Testes: `tests/test_db.py` não precisa de banco. Os da marca `postgres` precisam do PostgreSQL local: `test_postgres.py` só lê o banco configurado; `test_migracao.py` e `test_esquema.py` usam bancos temporários.

Como subir o banco e rodar os testes: [docs/SETUP.md](../../docs/SETUP.md), seções 3 e 13. Decisões: [docs/F05-banco-migracao.md](../../docs/F05-banco-migracao.md).
