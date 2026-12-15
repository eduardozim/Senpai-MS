"""Identidade do SenpAI (F06-03, #108; decisões N1, N2, N8 e P1 a P8 em docs/F06-backend-apis.md).

Sem dependência do FastAPI: a API (`senpai_backend.api.rotas.auth` e `perfil`) só traduz HTTP.

- `erros.py`: falhas com `codigo` estável e status HTTP sugerido.
- `config.py`: configuração, lida das variáveis de ambiente pela API.
- `chaves.py`: subchaves (HKDF) da `SENPAI_CHAVE_SEGREDOS`, AES-GCM e HMAC.
- `senhas.py`: argon2id e política de senha.
- `totp.py`: MFA por TOTP (RFC 6238), sem reaproveitar o mesmo passo.
- `tokens.py`: tokens opacos e códigos de recuperação; o banco guarda só hashes.
- `email.py`: envio de e-mail; a implementação local grava `.eml` numa pasta fora do repositório.
- `servico.py`: os casos de uso (cadastro, confirmação, login, MFA, sessões, recuperação e perfil).
"""
