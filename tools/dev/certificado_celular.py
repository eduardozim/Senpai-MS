"""Certificado da porta do app SenpAI Camera (F08-08i, #262; WF1 e WF5), chamado por `tools/dev/ligar.sh --celular`.

Uso: python -I tools/dev/certificado_celular.py <pasta> [<redes>]

Na primeira vez, cria na pasta o certificado e a chave deste computador; depois, reaproveita os dois, para o código não
mudar. O certificado é assinado por ele mesmo: o app confia nele porque a pessoa confere o código na primeira conexão, e
daí em diante só aceita esse certificado. A chave nunca é impressa.

Mostra o código (os 16 primeiros dígitos do SHA-256 do certificado) e, com as redes (como `192.168.1.0/24`), o IP deste
computador numa delas.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

CERTIFICADO = "certificado.pem"
CHAVE = "chave.pem"
VALIDADE = timedelta(days=5 * 365)


class CertificadoError(Exception):
    """A mensagem diz o que fazer; nunca leva o conteúdo da chave."""


def _criar(pasta: Path, agora: datetime) -> None:
    chave = ec.generate_private_key(ec.SECP256R1())
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SenpAI neste computador")])
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nome)
        .issuer_name(nome)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora - timedelta(days=1))
        .not_valid_after(agora + VALIDADE)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(chave, hashes.SHA256())
    )
    pasta.mkdir(parents=True, exist_ok=True)
    pem = chave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    # `O_EXCL`: nunca por cima de uma chave que já existe.
    with os.fdopen(os.open(pasta / CHAVE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as arquivo:
        arquivo.write(pem)
    (pasta / CERTIFICADO).write_bytes(certificado.public_bytes(serialization.Encoding.PEM))


def preparar(pasta: Path, agora: datetime) -> tuple[x509.Certificate, bool]:
    """O certificado da pasta e se ele acabou de ser criado."""
    arquivos = [pasta / CERTIFICADO, pasta / CHAVE]
    novo = not any(a.exists() for a in arquivos)
    if novo:
        _criar(pasta, agora)
    try:
        certificado = x509.load_pem_x509_certificate(arquivos[0].read_bytes())
        chave = serialization.load_pem_private_key(arquivos[1].read_bytes(), password=None)
    except (OSError, ValueError, TypeError):
        raise CertificadoError(f"o certificado em {pasta} está incompleto ou ilegível") from None
    if certificado.public_key() != chave.public_key():
        raise CertificadoError(f"o certificado e a chave em {pasta} não são do mesmo par")
    if certificado.not_valid_after_utc <= agora:
        raise CertificadoError(f"o certificado em {pasta} venceu")
    return certificado, novo


def codigo(certificado: x509.Certificate) -> str:
    """16 dígitos em grupos de 4: o que a pessoa compara. O app guarda o SHA-256 inteiro."""
    inicio = certificado.fingerprint(hashes.SHA256()).hex().upper()[:16]
    return " ".join(inicio[i : i + 4] for i in range(0, 16, 4))


def ip_nas_redes(redes: str, enderecos: list[str]) -> str | None:
    permitidas = [ipaddress.IPv4Network(r.strip()) for r in redes.split(",") if r.strip()]
    return next((e for e in enderecos if any(ipaddress.IPv4Address(e) in r for r in permitidas)), None)


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print("uso: certificado_celular.py <pasta> [<redes>]", file=sys.stderr)
        return 2
    try:
        certificado, novo = preparar(Path(sys.argv[1]), datetime.now(UTC))
    except CertificadoError as erro:
        print(f"certificado do celular: {erro}.", file=sys.stderr)
        print("Tire os dois arquivos da pasta para criar outro; o app vai pedir o código novo.", file=sys.stderr)
        return 1
    enderecos = [str(i[4][0]) for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    ip = ip_nas_redes(sys.argv[2], enderecos) if len(sys.argv) == 3 else None
    print(f"ip={ip or ''}")
    print(f"codigo={codigo(certificado)}")
    print(f"novo={int(novo)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
