"""Fotos de ficha para a leitura com IA (A3, Senpai_Mobile_Android#3; ADR 0013).

Envio em três passos, como os vídeos (R3): `declarar` devolve a URL de envio assinada; `PUT /api/v1/objetos/{token}`
grava o temporário cifrado conferindo tamanho, tipo e SHA-256; `concluir` confere de novo e move para
`contas/<usuario>/fotos/<foto>`. O arquivo só existe até o fim da leitura: o trabalhador o apaga em qualquer final
definitivo (`apagar`), e a limpeza apaga o que sobrar em 24 h. Uma foto serve para uma leitura.

Só o dono, adulto e com o consentimento `preparacao-ia` vigente. A auditoria guarda só IDs.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.armazenamento.cifra import ObjetoCorrompido
from senpai_backend.armazenamento.local import ArmazenamentoLocal, chave_foto, chave_temporaria, contexto_foto
from senpai_backend.armazenamento.urls import Permissao, Urls
from senpai_backend.midia.servico import CAMINHO_OBJETOS, VALIDADE_ENVIO, UrlTemporaria
from senpai_backend.models.dominio import PreparacaoFoto
from senpai_backend.preparacao.consentimento import falta_consentimento
from senpai_backend.preparacao.erros import ErroPreparacao
from senpai_backend.privacidade.pessoal import menor_de_idade


@dataclass(frozen=True)
class EnvioFoto:
    foto: PreparacaoFoto
    url: UrlTemporaria


def ler(armazenamento: ArmazenamentoLocal, foto: PreparacaoFoto) -> bytes:
    """Os bytes da foto enviada. `ObjetoCorrompido` ou `FileNotFoundError` se o arquivo não servir."""
    assert foto.storage_ref is not None
    objeto = armazenamento.abrir(foto.storage_ref, contexto_foto(foto.id))
    try:
        return b"".join(objeto.trechos())
    finally:
        objeto.fechar()


def apagar(db: Session, armazenamento: ArmazenamentoLocal, foto: PreparacaoFoto, agora: datetime) -> None:
    """Apaga o arquivo e marca a foto como apagada (na transação aberta)."""
    if foto.storage_ref is not None:
        armazenamento.remover(foto.storage_ref)
    if foto.situacao != "apagada":
        foto.situacao = "apagada"
        foto.storage_ref = None
        foto.enviada_em = foto.enviada_em or agora
        foto.apagada_em = agora
        auditoria.registrar(db, "preparacao.foto_apagada", ator_id=None, alvo_tipo="foto", alvo_id=foto.id)


class Fotos:
    def __init__(
        self,
        db: Session,
        usuario_id: uuid.UUID,
        idade_minima: int,
        armazenamento: ArmazenamentoLocal,
        urls: Urls,
        max_bytes: int,
        agora: Callable[[], datetime],
    ) -> None:
        self._db = db
        self._eu = usuario_id
        self._idade_minima = idade_minima
        self._armazenamento = armazenamento
        self._urls = urls
        self._max_bytes = max_bytes
        self._agora = agora

    def _auditar(self, acao: str, foto_id: uuid.UUID) -> None:
        auditoria.registrar(self._db, acao, ator_id=self._eu, alvo_tipo="foto", alvo_id=foto_id)

    def declarar(self, sha256: str, tamanho: int, tipo_midia: str) -> EnvioFoto:
        if menor_de_idade(self._db, self._eu, self._idade_minima, self._agora()):
            raise ErroPreparacao("consentimento-do-responsavel")
        falta = falta_consentimento(self._db, self._eu)
        if falta is not None:
            raise ErroPreparacao(falta)
        if tamanho > self._max_bytes:
            raise ErroPreparacao("objeto-grande")
        foto = PreparacaoFoto(
            id=uuid.uuid4(),
            usuario_id=self._eu,
            sha256=sha256,
            tamanho_bytes=tamanho,
            tipo_midia=tipo_midia,
            situacao="pendente",
            criada_em=self._agora(),
        )
        self._db.add(foto)
        self._db.flush()
        self._auditar("preparacao.foto_criada", foto.id)
        expira = self._agora() + VALIDADE_ENVIO
        permissao = Permissao(
            operacao="enviar",
            chave=chave_temporaria(foto.id),
            contexto=contexto_foto(foto.id).decode(),
            expira=int(expira.timestamp()),
            tipo_midia=tipo_midia,
            tamanho=tamanho,
            sha256=sha256,
        )
        return EnvioFoto(foto, UrlTemporaria(f"{CAMINHO_OBJETOS}/{self._urls.emitir(permissao)}", "PUT", expira))

    def concluir(self, foto_id: uuid.UUID) -> PreparacaoFoto:
        foto = self._db.get(PreparacaoFoto, foto_id)
        if foto is None or foto.usuario_id != self._eu:
            raise ErroPreparacao("nao-encontrado")
        if foto.situacao != "pendente":
            raise ErroPreparacao("foto-indisponivel")
        temporario = chave_temporaria(foto.id)
        if not self._armazenamento.existe(temporario):
            raise ErroPreparacao("foto-nao-enviada")
        resumo = hashlib.sha256()
        try:
            objeto = self._armazenamento.abrir(temporario, contexto_foto(foto.id))
            try:
                tamanho = objeto.tamanho
                for trecho in objeto.trechos():
                    resumo.update(trecho)
            finally:
                objeto.fechar()
        except ObjetoCorrompido:
            tamanho = -1
        if tamanho != foto.tamanho_bytes or resumo.hexdigest() != foto.sha256:
            self._armazenamento.remover(temporario)
            raise ErroPreparacao("objeto-divergente")
        final = chave_foto(self._eu, foto.id)
        self._armazenamento.mover(temporario, final)
        foto.storage_ref = final
        foto.situacao = "enviada"
        foto.enviada_em = self._agora()
        self._auditar("preparacao.foto_enviada", foto.id)
        return foto
