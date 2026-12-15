"""Dojos, convites, vínculos e papéis (F06-04, #110; decisões N3 e Q1 a Q8 em docs/F06-backend-apis.md).

Sem dependência do FastAPI: a API (`senpai_backend.api.rotas.dojos`) só traduz HTTP.

- `erros.py`: falhas com `codigo` estável e status HTTP sugerido.
- `contexto.py`: declara o usuário e o dojo da transação, que o RLS do PostgreSQL usa.
- `servico.py`: os casos de uso, com a matriz de permissões (primeira barreira).
- `plataforma.py`: administração pela linha de comando (administrador e senha do `senpai_app`).
"""
