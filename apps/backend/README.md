# apps/backend

Backend do SenpAI (pacote `senpai-backend`). Não contém regras de Kendo: elas ficam em `packages/kendo-rules`.

**Estado (F05-02, #88):** só a conexão com o PostgreSQL e as migrações. O esquema chega na F05-03 e a API (FastAPI) na F06.

- `src/senpai_backend/db.py`: lê e valida a `SENPAI_DATABASE_URL` (só `postgresql+psycopg://`), cria o engine e confere a versão do servidor. A senha nunca aparece em mensagens.
- `python -m senpai_backend verificar`: confere a configuração e a conexão.
- `alembic.ini` e `src/senpai_backend/migrations/`: Alembic sem revisões; a lógica do ambiente fica em `migrations/runner.py`.
- Testes: `tests/test_db.py` não precisa de banco; `tests/test_postgres.py` (marca `postgres`) precisa do PostgreSQL local.

Como subir o banco e rodar os testes: [docs/SETUP.md](../../docs/SETUP.md), seções 3 e 13. Decisões: [docs/F05-banco-migracao.md](../../docs/F05-banco-migracao.md).
