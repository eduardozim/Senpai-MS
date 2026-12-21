"""Backup na nuvem do documento `senpai.treino` do app SenpAI Mobile (A2, Senpai_Mobile_Android#2; ADR 0012).

Um documento por usuário, inteiro. `versao` sobe a cada gravação e serve de `ETag`: o primeiro envio vai com
`If-None-Match: *` e os seguintes com `If-Match: "<versao>"`. A troca é um `UPDATE ... WHERE versao = :v`, então dois
aparelhos que gravam ao mesmo tempo não se sobrescrevem: um recebe `versao-divergente`. O servidor só confere o
formato e a versão do esquema; o app valida o resto ao importar. O conteúdo não vai para logs nem para a auditoria.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.models.dominio import PreparacaoBackup
from senpai_backend.preparacao.erros import ErroPreparacao
from senpai_backend.privacidade.pessoal import menor_de_idade

FORMATO = "senpai.treino"
ESQUEMAS = (1,)


@dataclass(frozen=True)
class Versao:
    versao: int
    atualizado_em: datetime
    tamanho_bytes: int


def validar(documento: object) -> dict[str, Any]:
    if not isinstance(documento, dict):
        raise ErroPreparacao("documento-invalido")
    esquema = documento.get("schemaVersion")
    if documento.get("formato") != FORMATO or isinstance(esquema, bool) or esquema not in ESQUEMAS:
        raise ErroPreparacao("documento-invalido")
    return documento


def _resumo(documento: dict[str, Any]) -> str:
    canonico = json.dumps(documento, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


class Backups:
    def __init__(self, db: Session, usuario_id: uuid.UUID, idade_minima: int, agora: Callable[[], datetime]) -> None:
        self._db = db
        self._eu = usuario_id
        self._idade_minima = idade_minima
        self._agora = agora

    def atual(self) -> PreparacaoBackup:
        backup = self._db.scalars(select(PreparacaoBackup).where(PreparacaoBackup.usuario_id == self._eu)).one_or_none()
        if backup is None:
            raise ErroPreparacao("nao-encontrado")
        return backup

    def gravar(self, documento: dict[str, Any], tamanho: int, se_versao: int | None) -> Versao:
        """`se_versao` nulo: primeiro envio (`If-None-Match: *`)."""
        if menor_de_idade(self._db, self._eu, self._idade_minima, self._agora()):
            raise ErroPreparacao("consentimento-do-responsavel")
        agora, resumo = self._agora(), _resumo(documento)
        if se_versao is None:
            try:
                with self._db.begin_nested():
                    self._db.add(
                        PreparacaoBackup(
                            usuario_id=self._eu,
                            versao=1,
                            documento=documento,
                            tamanho_bytes=tamanho,
                            sha256=resumo,
                            atualizado_em=agora,
                        )
                    )
            except IntegrityError:
                # Já existe um backup: o app precisa baixar e mesclar antes.
                raise ErroPreparacao("versao-divergente") from None
            nova = 1
        else:
            gravada = self._db.execute(
                update(PreparacaoBackup)
                .where(PreparacaoBackup.usuario_id == self._eu, PreparacaoBackup.versao == se_versao)
                .values(
                    versao=PreparacaoBackup.versao + 1,
                    documento=documento,
                    tamanho_bytes=tamanho,
                    sha256=resumo,
                    atualizado_em=agora,
                )
                .returning(PreparacaoBackup.versao)
            ).scalar_one_or_none()
            if gravada is None:
                raise ErroPreparacao("versao-divergente")
            nova = gravada
        auditoria.registrar(
            self._db, "preparacao.backup_gravado", ator_id=self._eu, alvo_tipo="usuario", alvo_id=self._eu
        )
        return Versao(nova, agora, tamanho)
