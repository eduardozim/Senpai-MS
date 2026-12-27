"""Auditoria da plataforma, só para o administrador (#281, etapa 3; decisões AU1 a AU8).

A leitura passa por `app.auditoria_da_plataforma`: o RLS só mostra as linhas do dojo declarado, e a maior parte das
linhas (acesso, contas, privacidade) não tem dojo. Só leitura, com nomes e sem e-mail.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, get_args

from sqlalchemy import text
from sqlalchemy.orm import Session

Grupo = Literal["acesso", "contas", "dojos", "analises", "privacidade", "laboratorio"]

# Grupo de cada ação, pelo trecho antes do ponto (AU5). Uma ação nova precisa entrar aqui: um teste confere.
PREFIXOS: dict[Grupo, tuple[str, ...]] = {
    "acesso": ("acesso", "identidade"),
    "contas": ("plataforma", "responsavel"),
    "dojos": ("atividade", "auditoria", "convite", "dojo", "membro", "meta", "parecer", "vinculo"),
    "analises": (
        "analise",
        "ia-ficha",
        "ia-leitura",
        "perfil",
        "pose",
        "preparacao",
        "revisao",
        "sessao",
        "transmissao",
        "video",
    ),
    "privacidade": ("compartilhamento", "consentimento", "exclusao", "exportacao", "privacidade"),
    "laboratorio": ("importacao_legado", "laboratorio", "reverter_lote_importacao"),
}
assert set(PREFIXOS) == set(get_args(Grupo))

_TRILHA = text(
    "SELECT * FROM app.auditoria_da_plataforma(:desde, :ate, :acao, CAST(:prefixos AS text[]), :dojo, :sem_dojo, "
    ":pessoa, :antes, :antes_id, :limite)"
)


@dataclass(frozen=True)
class Filtros:
    desde: datetime | None = None
    ate: datetime | None = None
    grupo: Grupo | None = None
    acao: str | None = None
    dojo_id: uuid.UUID | None = None
    sem_dojo: bool = False
    pessoa_id: uuid.UUID | None = None


@dataclass(frozen=True)
class Registro:
    """Na ordem das colunas da função."""

    id: uuid.UUID
    em: datetime
    acao: str
    ator_id: uuid.UUID | None
    ator_nome: str | None
    dojo_id: uuid.UUID | None
    dojo_nome: str | None
    alvo_tipo: str | None
    alvo_id: uuid.UUID | None
    alvo_nome: str | None


def listar(
    db: Session, filtros: Filtros, antes: datetime | None, antes_id: uuid.UUID | None, limite: int
) -> list[Registro]:
    """Do registro mais novo para o mais antigo. A função do banco recusa quem não é administrador."""
    linhas = db.execute(
        _TRILHA,
        {
            "desde": filtros.desde,
            "ate": filtros.ate,
            "acao": filtros.acao,
            "prefixos": None if filtros.grupo is None else list(PREFIXOS[filtros.grupo]),
            "dojo": filtros.dojo_id,
            "sem_dojo": filtros.sem_dojo,
            "pessoa": filtros.pessoa_id,
            "antes": antes,
            "antes_id": antes_id,
            "limite": limite,
        },
    )
    return [Registro(*linha) for linha in linhas]
