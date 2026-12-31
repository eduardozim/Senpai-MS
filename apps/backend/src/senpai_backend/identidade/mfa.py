"""Reinício do MFA de uma conta (MFA-2, #164; adendo MFA-2 do ADR 0010).

Regra comum à própria pessoa (`POST /me/mfa/reiniciar`), ao administrador da plataforma
(`POST /admin/usuarios/{id}/mfa/reiniciar`) e à linha de comando (`admin reiniciar-mfa`):

- só conta com MFA ativo (`mfa-nao-configurado` se não);
- apaga o segredo, a ativação e o último passo TOTP, e dá como usados os códigos de recuperação que restavam (o
  `senpai_app` não apaga linhas, só as marca);
- encerra todas as sessões da conta, remove os celulares confiáveis (#287) e a validade do código nos navegadores
  (#316);
- a pessoa recebe um aviso por e-mail. No próximo login ela configura o MFA de novo; não há dispensa por usuário (D1).

A auditoria fica com quem chama, porque a ação e o ator mudam.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from senpai_backend.identidade import celulares, navegador
from senpai_backend.identidade.email import Mensagem
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import CodigoRecuperacao, Credencial, SessaoUsuario

ASSUNTO = "SenpAI: o MFA da sua conta foi reiniciado"


def reiniciar(db: Session, usuario: Usuario, agora: datetime) -> None:
    credencial = db.get(Credencial, usuario.id, with_for_update=True)
    if credencial is None or credencial.mfa_ativado_em is None:
        raise ErroIdentidade("mfa-nao-configurado")
    credencial.mfa_segredo_cifrado = None
    credencial.mfa_ativado_em = None
    credencial.mfa_ultimo_passo = None
    db.execute(
        update(CodigoRecuperacao)
        .where(CodigoRecuperacao.usuario_id == usuario.id, CodigoRecuperacao.usado_em.is_(None))
        .values(usado_em=agora)
    )
    celulares.remover_todos(db, usuario.id, agora)
    navegador.encerrar_todos(db, usuario.id, agora)
    db.execute(
        update(SessaoUsuario)
        .where(SessaoUsuario.usuario_id == usuario.id, SessaoUsuario.revogada_em.is_(None))
        .values(revogada_em=agora)
    )


def aviso(usuario: Usuario, app_url: str) -> Mensagem:
    return Mensagem(
        para=usuario.email,
        assunto=ASSUNTO,
        corpo=(
            "O MFA (verificação em duas etapas) da sua conta no SenpAI foi reiniciado e as sessões abertas foram "
            "encerradas. Os códigos de recuperação antigos e os celulares que entravam com a digital não valem mais.\n\n"
            f"No próximo login em {app_url}/entrar, você vai configurar o MFA de novo.\n\n"
            "Se você não pediu isso, redefina a sua senha agora, pela opção “Esqueci a senha” da tela de entrada.\n"
        ),
    )
