"""Falhas de sessões, vídeos e keypoints, com `codigo` estável (F06-05, #112).

Negações de acesso usam os códigos dos dojos (`nao-encontrado` e `sem-permissao`, Q8). O `motivo` e o `quadro`
dizem onde o envio de keypoints falhou; nunca levam o conteúdo enviado.
"""

from __future__ import annotations

# codigo -> status HTTP.
STATUS: dict[str, int] = {
    "armazenamento-nao-configurado": 503,
    "pose-nao-configurada": 503,
    "url-invalida": 403,
    "nao-encontrado": 404,
    "objeto-grande": 413,
    "tipo-midia-invalido": 415,
    "intervalo-invalido": 416,
    "objeto-divergente": 422,
    "video-nao-enviado": 409,
    "video-indisponivel": 409,
    "sessao-nao-e-luta": 409,
    "limite-videos": 409,
    # Transmissão ao vivo (F08-06a, #223).
    "limite-transmissoes": 409,
    "transmissao-encerrada": 409,
    "pose-invalida": 422,
    "pose-modelo-nao-aprovado": 422,
    # Fonte RTSP pelo gateway (F08-08b, #233).
    "gateway-indisponivel": 503,
    "endereco-recusado": 422,
    "fonte-ausente": 409,
    # Celular na conta (F08-08f, #256).
    "so-no-app": 403,
    "app-desligado": 503,
    "limite-cameras": 409,
    "camera-pausada": 409,
    "camera-em-uso": 409,
}


class ErroMidia(Exception):
    def __init__(
        self,
        codigo: str,
        *,
        quadro: int | None = None,
        motivo: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
        self.quadro = quadro
        self.motivo = motivo
        self.headers = headers
