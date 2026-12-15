# apps/backend

Backend do SenpAI (pacote `senpai-backend`). Não contém regras de Kendo: elas ficam em `packages/kendo-rules`.

**Estado (F05-05, #96):** conexão com o PostgreSQL, modelos, as revisões do esquema, o importador do legado, o rollback por lote, a conferência e as exportações. A API (FastAPI) chega na F06.

- `src/senpai_backend/db.py`: lê e valida a `SENPAI_DATABASE_URL` (só `postgresql+psycopg://`), cria o engine e confere a versão do servidor. A senha nunca aparece em mensagens.
- `python -m senpai_backend verificar`: confere a configuração e a conexão.
- `src/senpai_backend/models/`: modelos SQLAlchemy dos schemas `app` (domínio) e `legado` (importação). São a fonte do autogenerate.
- `alembic.ini` e `src/senpai_backend/migrations/`: revisões em `versions/`; a lógica do ambiente fica em `migrations/runner.py`.
- `src/senpai_backend/legado/`: importador do JSON do legado (decisões J1 a J7). `fontes.py` divide cada arquivo em registros e os remonta; `privacidade.py` marca dado pessoal; `conversao.py` e `tipadas.py` preenchem as tabelas tipadas; `importador.py` faz o staging, a transação e a reconciliação; `origem.py` confere o estado commitado; `relatorio.py` grava o relatório sem valores.
- `python -m senpai_backend importar-legado --origem <legado> --relatorio <pasta fora do repositório> [--dry-run]`: importa o legado num lote.
- `legado/rollback.py`, `legado/conferencia.py` e `legado/exportacao.py` (decisões K1 a K5): comandos `reverter-lote`, `conferir-legado` e `exportar-legado`. Backup e restauração ficam em `tools/db/` (K3).
- Testes: `tests/test_db.py` e `tests/test_legado_unidade.py` não precisam de banco. Os da marca `postgres` precisam do PostgreSQL local: `test_postgres.py` só lê o banco configurado; `test_migracao.py`, `test_esquema.py`, `test_legado_importacao.py`, `test_legado_rollback.py` e `test_legado_exportacao.py` usam bancos temporários. O legado de teste é sintético (`tests/legado_sintetico.py`); só o teste marcado `legacy`, fora do CI, lê o legado real, num dry-run.

Como subir o banco e rodar os testes: [docs/SETUP.md](../../docs/SETUP.md), seções 3 e 13. Decisões: [docs/F05-banco-migracao.md](../../docs/F05-banco-migracao.md).
