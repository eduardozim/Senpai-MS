"""Celular confiável: a digital do app como segundo fator (#287; proposta A6; ADR 0011, adendo).

O celular guarda uma chave EC P-256 que só a digital libera; o servidor guarda a pública. Para entrar, o app assina um
desafio de uso único; para registrar, um texto preso à sessão atual, o que prova que ele tem a chave.

- **Textos assinados:** UTF-8, linhas separadas por `\\n`, sem quebra no fim. A segunda linha separa os dois usos: a
  assinatura de um registro não serve para entrar. Mudar qualquer byte daqui quebra o app.
- **Base64:** o comum, com `=` e sem quebras de linha, e só na forma canônica. O desafio é base64url sem `=`.
- **Remoção:** quem revoga todas as sessões da conta também remove os celulares (`remover_todos`).
"""

from __future__ import annotations

import base64
import binascii
import uuid
from datetime import datetime, timedelta

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.identidade.email import Mensagem
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import CelularConfiavel

VERSAO = "senpai-celular-v1"
MAXIMO = 3
VALIDADE = timedelta(days=30)
VALIDADE_DESAFIO = timedelta(minutes=2)
# O registro só vale até este tempo depois do login com o código do autenticador.
JANELA_REGISTRO = timedelta(minutes=10)
ASSUNTO = "SenpAI: um celular passou a entrar com a digital"


def texto_entrar(celular_id: uuid.UUID, desafio: str) -> bytes:
    return f"{VERSAO}\nentrar\n{celular_id}\n{desafio}".encode()


def texto_registrar(resumo_token: str, chave_publica: str) -> bytes:
    """`resumo_token` é o SHA-256 do token da sessão; `chave_publica`, o texto que veio no corpo."""
    return f"{VERSAO}\nregistrar\n{resumo_token}\n{chave_publica}".encode()


def _base64(texto: str) -> bytes | None:
    try:
        dados = base64.b64decode(texto, validate=True)
    except (binascii.Error, ValueError):
        return None
    return dados if base64.b64encode(dados).decode("ascii") == texto else None


def ler_chave(texto: str) -> bytes | None:
    """A chave em SubjectPublicKeyInfo (DER), ou None se não for uma EC P-256 na forma canônica."""
    dados = _base64(texto)
    if dados is None:
        return None
    try:
        chave = serialization.load_der_public_key(dados)
    except (ValueError, UnsupportedAlgorithm):
        return None
    if not isinstance(chave, ec.EllipticCurvePublicKey) or not isinstance(chave.curve, ec.SECP256R1):
        return None
    canonica = chave.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return dados if dados == canonica else None


def conferir(chave_publica: bytes, assinatura: str, texto: bytes) -> bool:
    """ECDSA P-256 com SHA-256, assinatura em DER e base64."""
    dados = _base64(assinatura)
    if dados is None:
        return False
    chave = serialization.load_der_public_key(chave_publica)
    assert isinstance(chave, ec.EllipticCurvePublicKey)
    try:
        chave.verify(dados, texto, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def validos(db: Session, usuario_id: uuid.UUID, agora: datetime) -> list[CelularConfiavel]:
    return list(
        db.scalars(
            select(CelularConfiavel)
            .where(
                CelularConfiavel.usuario_id == usuario_id,
                CelularConfiavel.removido_em.is_(None),
                CelularConfiavel.expira_em > agora,
            )
            .order_by(CelularConfiavel.criado_em, CelularConfiavel.id)
        )
    )


def valido(
    db: Session, usuario_id: uuid.UUID, celular_id: uuid.UUID, agora: datetime, *, travar: bool = False
) -> CelularConfiavel | None:
    """O celular da própria conta, no prazo e não removido.

    Com `travar`, um celular que outra transação está removendo já conta como removido: esperar por ele, com a
    pré-sessão travada, daria impasse com quem remove e depois encerra as sessões.
    """
    consulta = select(CelularConfiavel).where(
        CelularConfiavel.id == celular_id,
        CelularConfiavel.usuario_id == usuario_id,
        CelularConfiavel.removido_em.is_(None),
        CelularConfiavel.expira_em > agora,
    )
    return db.scalars(consulta.with_for_update(skip_locked=True) if travar else consulta).one_or_none()


def remover_todos(db: Session, usuario_id: uuid.UUID, agora: datetime) -> None:
    """Redefinição da senha, reinício do MFA, suspensão e pedido de exclusão. As sessões, quem chama encerra."""
    removidos = db.execute(
        update(CelularConfiavel)
        .where(CelularConfiavel.usuario_id == usuario_id, CelularConfiavel.removido_em.is_(None))
        .values(removido_em=agora)
        .returning(CelularConfiavel.id)
    ).all()
    if removidos:
        auditoria.registrar(db, "identidade.celulares_removidos", ator_id=None, alvo_tipo="usuario", alvo_id=usuario_id)


def aviso(usuario: Usuario, celular: CelularConfiavel, app_url: str) -> Mensagem:
    return Mensagem(
        para=usuario.email,
        assunto=ASSUNTO,
        corpo=(
            f"O celular “{celular.nome}” foi registrado na sua conta no SenpAI. Por 30 dias, nele, a digital vale no "
            "lugar do código do autenticador. A senha continua sendo pedida.\n\n"
            "Para remover o celular, desligue a digital nas configurações do app ou, no site, abra Conta > Perfil e use "
            "“Remover” em Celulares confiáveis.\n\n"
            f"Se não foi você, redefina a sua senha agora em {app_url}/entrar, pela opção “Esqueci a senha”: isso "
            "remove todos os celulares e encerra as sessões abertas.\n"
        ),
    )
