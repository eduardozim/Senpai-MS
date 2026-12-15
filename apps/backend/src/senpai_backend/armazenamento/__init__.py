"""Armazenamento de objetos: vídeos e keypoints (F06-05, #112; decisões N5, R5 e R6).

- `cifra.py`: formato cifrado de cada objeto, com AES-256-GCM em blocos e uma chave por objeto.
- `local.py`: implementação em pasta local, com chaves montadas só com UUIDs.
- `urls.py`: URLs temporárias assinadas com HMAC, servidas pelo backend.

O S3 (F08 ou F12) entra como outra implementação da mesma interface, sem mudar o navegador.
"""
