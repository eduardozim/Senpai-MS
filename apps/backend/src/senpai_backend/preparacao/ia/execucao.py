"""Execução das tarefas de IA no trabalhador da fila (A3 + A4, Senpai_Mobile_Android#3; ADR 0013).

1. Confere de novo o consentimento (D5) e o cancelamento, antes de enviar qualquer coisa ao provedor.
2. Chama o provedor com o pedido guardado (sem nome, e-mail ou id) e valida a resposta no esquema e no catálogo.
3. Confere o cancelamento de novo e conclui a tarefa com o resultado, na mesma transação.

Falhas, como nas análises: provedor fora do ar (`ProvedorIndisponivel`), banco ou disco são passageiros e a tarefa
volta à fila; resposta inválida (`ia-resposta-invalida`), consentimento retirado e foto indisponível são definitivos.
Na leitura, a foto é apagada em todo final definitivo (concluída, falhou ou cancelada); num passageiro, fica para a
próxima tentativa, e a limpeza a apaga em até 24 h se nenhuma tentativa terminar.

Nada do pedido, da foto ou da resposta vai para o log ou para a auditoria.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.armazenamento.cifra import ObjetoCorrompido
from senpai_backend.armazenamento.local import ArmazenamentoLocal
from senpai_backend.models.dominio import PreparacaoFoto, Tarefa
from senpai_backend.preparacao import fotos
from senpai_backend.preparacao.consentimento import falta_consentimento
from senpai_backend.preparacao.ia.esquemas import (
    PedidoFicha,
    PedidoLeitura,
    RespostaInvalida,
    validar_ficha,
    validar_leitura,
)
from senpai_backend.preparacao.ia.provedor import ProvedorIndisponivel, ProvedorLlm

Conferir = Callable[[], None]
Concluir = Callable[[dict[str, Any]], None]


def _autorizado(db: Session, titular_id: uuid.UUID) -> None:
    falta = falta_consentimento(db, titular_id)
    if falta is not None:
        raise ErroAnalise(falta)


def _ficha(db: Session, provedor: ProvedorLlm, tarefa: Tarefa, conferir: Conferir) -> dict[str, Any]:
    assert tarefa.titular_id is not None
    pedido = PedidoFicha.model_validate(tarefa.parametros)
    _autorizado(db, tarefa.titular_id)
    conferir()
    try:
        ficha = validar_ficha(provedor.gerar_ficha(pedido), pedido.catalogo)
    except RespostaInvalida:
        raise ErroAnalise("ia-resposta-invalida") from None
    conferir()
    return ficha.model_dump(mode="json")


def _leitura(
    db: Session,
    armazenamento: ArmazenamentoLocal,
    provedor: ProvedorLlm,
    foto: PreparacaoFoto,
    pedido: PedidoLeitura,
    titular_id: uuid.UUID,
    conferir: Conferir,
) -> dict[str, Any]:
    _autorizado(db, titular_id)
    conferir()
    if foto.situacao != "enviada":
        raise ErroAnalise("foto-indisponivel")
    try:
        conteudo = fotos.ler(armazenamento, foto)
    except (ObjetoCorrompido, FileNotFoundError):
        raise ErroAnalise("foto-indisponivel") from None
    try:
        leitura = validar_leitura(provedor.ler_ficha(conteudo, foto.tipo_midia, pedido.catalogo), pedido.catalogo)
    except RespostaInvalida:
        raise ErroAnalise("ia-resposta-invalida") from None
    conferir()
    return leitura.model_dump(mode="json")


def executar(
    db: Session,
    armazenamento: ArmazenamentoLocal,
    provedor: ProvedorLlm | None,
    tarefa: Tarefa,
    conferir: Conferir,
    concluir: Concluir,
    agora: Callable[[], datetime],
) -> None:
    """Executa a tarefa e chama `concluir(resultado)` na transação aberta; levanta nas falhas e no cancelamento."""
    if provedor is None:
        raise ProvedorIndisponivel("IA desligada neste trabalhador")
    if tarefa.tipo == "ia-ficha":
        concluir(_ficha(db, provedor, tarefa, conferir))
        return
    assert tarefa.titular_id is not None
    titular_id = tarefa.titular_id
    pedido = PedidoLeitura.model_validate(tarefa.parametros)
    from senpai_backend.analises.fila import ReservaPerdida  # a fila importa este módulo

    # A foto existe enquanto a tarefa existir: só a exclusão do titular apaga a linha, junto com a tarefa.
    foto = db.get_one(PreparacaoFoto, pedido.foto_id)
    try:
        resultado = _leitura(db, armazenamento, provedor, foto, pedido, titular_id, conferir)
    except (SQLAlchemyError, OSError, ReservaPerdida):
        # Passageiro (inclui `ProvedorIndisponivel`), ou a tarefa já é de outro trabalhador: a foto fica.
        raise
    except Exception:
        # Definitivo ou cancelado: apaga a foto e grava isso antes de a falha desfazer a transação.
        db.rollback()
        fotos.apagar(db, armazenamento, db.get_one(PreparacaoFoto, pedido.foto_id), agora())
        db.commit()
        raise
    fotos.apagar(db, armazenamento, foto, agora())
    concluir(resultado)
