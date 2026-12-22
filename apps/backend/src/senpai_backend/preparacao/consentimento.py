"""Conferência do consentimento da IA (A3 + A4, Senpai_Mobile_Android#3; ADR 0013).

Vale o consentimento pessoal `preparacao-ia` vigente **na versão atual do termo**. A API confere ao criar a foto e a
tarefa; o trabalhador confere de novo antes de chamar o provedor (D5): revogar vale na hora.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from senpai_backend.privacidade import termos
from senpai_backend.privacidade.pessoal import vigente_pessoal

FINALIDADE = "preparacao-ia"


def falta_consentimento(db: Session, titular_id: uuid.UUID) -> str | None:
    """`consentimento-ausente`, `termo-desatualizado` ou nulo, se está autorizado."""
    consentimento = vigente_pessoal(db, titular_id, FINALIDADE)
    if consentimento is None:
        return "consentimento-ausente"
    if consentimento.versao_termo != termos.vigente(FINALIDADE, "titular").versao:
        return "termo-desatualizado"
    return None
