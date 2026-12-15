"""API HTTP do SenpAI (F06, #103). Rotas em `/api/v1`; o esqueleto é da F06-02 (#106).

- `app.py`: `create_app()`, usado pelo uvicorn com `--factory`.
- `config.py`: configuração lida das variáveis de ambiente.
- `erros.py`: erros no formato RFC 9457 (`application/problem+json`), com `codigo` estável.
- `logs.py`: uma linha JSON por requisição, sem caminho bruto, query string, cabeçalhos, cookies ou corpo.
- `rotas/`: os roteadores por domínio.
"""
