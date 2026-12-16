"""Rollback de um lote da importação do legado (F05-05, #96; decisões K1 e K2).

Numa transação:
1. trava a importação (a mesma trava do importador) e o lote;
2. aceita só lote `real` e `concluido`;
3. declara o lote na transação (`senpai.reverter_lote`, exigido pelo trigger da K1) e apaga os registros dele,
   e as linhas tipadas vão junto (CASCADE);
4. confere que nada do lote sobrou, marca o lote como `revertido` e grava a auditoria.

As rejeições e o próprio lote ficam, como histórico. Nada nos arquivos do legado é tocado. No dry-run, tudo é desfeito
no fim.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine, text

from senpai_backend.legado import relatorio
from senpai_backend.legado.importador import LOCK_KEY
from senpai_backend.models.dominio import LEGACY_DOJO_ID
from senpai_backend.models.legado import TYPED_TABLES

AUDIT_ACTION = "reverter_lote_importacao"
ROLLBACK_SETTING = "senpai.reverter_lote"


class LoteRecusado(ValueError):
    """O lote não existe ou não pode ser revertido. A mensagem nunca contém valores do legado."""


class RollbackError(RuntimeError):
    """O rollback falhou na conferência e foi desfeito."""


@dataclass
class ResultadoRollback:
    lote_id: str
    modo: str
    registros: int
    tipadas: dict[str, int] = field(default_factory=dict)
    rejeicoes_mantidas: int = 0


def _count_batch(conn: Connection, lote_id: str) -> tuple[int, dict[str, int]]:
    registros = conn.execute(
        text("SELECT count(*) FROM legado.registro_legado WHERE lote_id = :l"), {"l": lote_id}
    ).scalar_one()
    tipadas = {
        model.__tablename__: conn.execute(
            text(
                f"SELECT count(*) FROM legado.{model.__tablename__} AS t "  # nosec B608: nome das tabelas do modelo
                "JOIN legado.registro_legado AS r ON r.id = t.registro_id WHERE r.lote_id = :l"
            ),
            {"l": lote_id},
        ).scalar_one()
        for model in TYPED_TABLES
    }
    return int(registros), {k: int(v) for k, v in tipadas.items()}


def reverter(engine: Engine, lote: str, dry_run: bool) -> ResultadoRollback:
    try:
        lote_id = str(uuid.UUID(lote))
    except ValueError:
        raise LoteRecusado("o lote precisa ser um UUID") from None
    modo = "dry-run" if dry_run else "real"

    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_KEY})
            row = conn.execute(
                text("SELECT modo, situacao FROM legado.lote_importacao WHERE id = :l FOR UPDATE"), {"l": lote_id}
            ).one_or_none()
            if row is None:
                raise LoteRecusado("lote inexistente")
            if row.modo != "real" or row.situacao != "concluido":
                raise LoteRecusado(
                    f"só um lote real e concluído pode ser revertido (este é {row.modo}, {row.situacao})"
                )

            registros, tipadas = _count_batch(conn, lote_id)
            rejeicoes = conn.execute(
                text("SELECT count(*) FROM legado.rejeicao_importacao WHERE lote_id = :l"), {"l": lote_id}
            ).scalar_one()

            conn.execute(text("SELECT set_config(:s, :l, true)"), {"s": ROLLBACK_SETTING, "l": lote_id})
            apagados = conn.execute(
                text("DELETE FROM legado.registro_legado WHERE lote_id = :l"), {"l": lote_id}
            ).rowcount
            if apagados != registros or _count_batch(conn, lote_id) != (0, dict.fromkeys(tipadas, 0)):
                raise RollbackError("conferência: o lote não foi apagado por inteiro")
            conn.execute(text("SELECT set_config(:s, '', true)"), {"s": ROLLBACK_SETTING})

            conn.execute(
                text("UPDATE legado.lote_importacao SET situacao = 'revertido', concluido_em = now() WHERE id = :l"),
                {"l": lote_id},
            )
            conn.execute(
                text(
                    "INSERT INTO app.auditoria (dojo_id, acao, alvo_tipo, alvo_id) "
                    "VALUES (:dojo, :acao, 'lote_importacao', :lote)"
                ),
                {"dojo": LEGACY_DOJO_ID, "acao": AUDIT_ACTION, "lote": lote_id},
            )
            if dry_run:
                transaction.rollback()
            else:
                transaction.commit()
        except Exception:
            transaction.rollback()
            raise

    return ResultadoRollback(lote_id, modo, registros, tipadas, int(rejeicoes))


def como_dict(resultado: ResultadoRollback, gerado_em: datetime) -> dict[str, Any]:
    return {
        "relatorio": "senpai.rollback-lote.v1",
        "gerado_em": gerado_em.isoformat(),
        "lote_id": resultado.lote_id,
        "modo": resultado.modo,
        "gravado": resultado.modo == "real",
        "registros_apagados": resultado.registros,
        "tipadas_apagadas": resultado.tipadas,
        "rejeicoes_mantidas": resultado.rejeicoes_mantidas,
    }


def como_markdown(dados: dict[str, Any]) -> str:
    linhas = [
        "# Rollback de lote do legado",
        "",
        f"- **Lote:** `{dados['lote_id']}` ({dados['modo']}; {'gravado' if dados['gravado'] else 'desfeito no fim'})",
        f"- **Gerado em:** {dados['gerado_em']}",
        f"- **Registros apagados:** {dados['registros_apagados']}",
        f"- **Rejeições mantidas:** {dados['rejeicoes_mantidas']}",
        "",
        "| Tabela tipada | Linhas apagadas |",
        "|---|---|",
    ]
    linhas += [f"| `{tabela}` | {n} |" for tabela, n in dados["tipadas_apagadas"].items()]
    return "\n".join(linhas) + "\n"


def escrever(resultado: ResultadoRollback, pasta: Path, agora: datetime | None = None) -> tuple[Path, Path]:
    gerado_em = agora or datetime.now(UTC)
    dados = como_dict(resultado, gerado_em)
    return relatorio.gravar(pasta, "rollback_lote", dados, como_markdown(dados), gerado_em)
