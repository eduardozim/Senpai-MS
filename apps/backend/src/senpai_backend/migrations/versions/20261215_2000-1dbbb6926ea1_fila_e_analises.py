"""Fila de tarefas e ligação da análise com os keypoints (F06-06, #114; decisões S1 a S8).

- **Fila** (S1): tabela `tarefa`, com RLS por dojo como o resto do conteúdo. O `senpai_app` lê, grava e altera;
  não apaga.
- **Reserva** (S1 e S3): `app.reservar_tarefa(agora, segundos)` é `SECURITY DEFINER`, porque o trabalhador ainda não
  sabe o dojo. Antes de reservar, ela devolve à fila as tarefas com reserva vencida (ou as encerra, se o
  cancelamento foi pedido ou as tentativas acabaram). Depois reserva a próxima pendente com `SKIP LOCKED` e devolve
  só o ID, o dojo e o solicitante: o resto o trabalhador lê com o contexto do RLS declarado.
- **Análise** (S8): `analise.pose_id` aponta os keypoints analisados; uma pose pode ter várias análises (outro perfil,
  outra versão). A coluna `pose_ref.analise_id`, que nunca foi preenchida, sai. A revisão para se ela tiver valor.

O downgrade para se houver tarefas ou análises com `pose_id`: apagá-las antes exige aprovação.

Revision ID: 1dbbb6926ea1
Revises: 6a273a868f7c
Create Date: 2026-12-15 20:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1dbbb6926ea1"
down_revision: str | Sequence[str] | None = "6a273a868f7c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_DOJO_ATUAL = "(SELECT app.dojo_atual())"

_RESERVAR = """
CREATE FUNCTION app.reservar_tarefa(agora timestamptz, segundos integer)
RETURNS TABLE (tarefa_id uuid, tarefa_dojo_id uuid, tarefa_solicitante_id uuid)
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    -- Reserva vencida: o trabalhador caiu ou travou.
    UPDATE app.tarefa AS t
    SET situacao = 'cancelada', reservada_ate = NULL, concluida_em = agora
    WHERE t.situacao = 'executando' AND t.reservada_ate < agora AND t.cancelamento_pedido_em IS NOT NULL;

    UPDATE app.tarefa AS t
    SET situacao = 'falhou', erro = 'tentativas-esgotadas', reservada_ate = NULL, concluida_em = agora
    WHERE t.situacao = 'executando' AND t.reservada_ate < agora AND t.tentativas >= t.max_tentativas;

    UPDATE app.tarefa AS t
    SET situacao = 'pendente', reservada_ate = NULL, disponivel_em = agora
    WHERE t.situacao = 'executando' AND t.reservada_ate < agora;

    RETURN QUERY
    UPDATE app.tarefa AS t
    SET situacao = 'executando',
        tentativas = t.tentativas + 1,
        reservada_ate = agora + make_interval(secs => segundos),
        iniciada_em = coalesce(t.iniciada_em, agora)
    FROM (
        SELECT p.id FROM app.tarefa AS p
        WHERE p.situacao = 'pendente' AND p.disponivel_em <= agora
        ORDER BY p.disponivel_em, p.criada_em, p.id
        LIMIT 1
        FOR UPDATE SKIP LOCKED
    ) AS proxima
    WHERE t.id = proxima.id
    RETURNING t.id, t.dojo_id, t.solicitante_id;
END
$$;
"""

_CHECKS_TAREFA = {
    "chave": "length(chave_idempotencia) BETWEEN 1 AND 200",
    "tentativas": "max_tentativas > 0 AND tentativas BETWEEN 0 AND max_tentativas",
    "progresso": "progresso >= 0 AND (total IS NULL OR progresso <= total)",
    "reserva": "(situacao = 'executando') = (reservada_ate IS NOT NULL)",
    "resultado": "(situacao = 'concluida') = (analise_id IS NOT NULL)",
    "erro": "(situacao = 'falhou') = (erro IS NOT NULL)",
    "encerramento": "(situacao IN ('concluida', 'falhou', 'cancelada')) = (concluida_em IS NOT NULL)",
    "situacao": "situacao IN ('pendente', 'executando', 'concluida', 'falhou', 'cancelada')",
    "tipo": "tipo IN ('analise')",
    "pedido_sha256_hex": "pedido_sha256 ~ '^[0-9a-f]{64}$'",
}


def _parar(condicao: str, mensagem: str) -> None:
    op.execute(f"DO $$ BEGIN IF {condicao} THEN RAISE EXCEPTION '{mensagem} (F06-06, S8)'; END IF; END $$")


def upgrade() -> None:
    _parar(
        "EXISTS (SELECT 1 FROM app.pose_ref WHERE analise_id IS NOT NULL)",
        "app.pose_ref.analise_id tem valores: a revisão exige a coluna vazia",
    )

    op.create_table(
        "tarefa",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dojo_id", sa.Uuid(), nullable=False),
        sa.Column("solicitante_id", sa.Uuid(), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'pendente'"), nullable=False),
        sa.Column("chave_idempotencia", sa.Text(), nullable=False),
        sa.Column("pedido_sha256", sa.Text(), nullable=False),
        sa.Column("parametros", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tentativas", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("max_tentativas", sa.Integer(), server_default=sa.text("3"), nullable=False),
        sa.Column("disponivel_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("reservada_ate", sa.DateTime(timezone=True), nullable=True),
        sa.Column("progresso", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.Column("cancelamento_pedido_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("iniciada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("concluida_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("erro", sa.Text(), nullable=True),
        sa.Column("analise_id", sa.Uuid(), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        *(sa.CheckConstraint(condicao, name=op.f(f"ck_tarefa_{nome}")) for nome, condicao in _CHECKS_TAREFA.items()),
        sa.ForeignKeyConstraint(["analise_id"], ["app.analise.id"], name=op.f("fk_tarefa_analise_id")),
        sa.ForeignKeyConstraint(["dojo_id"], ["app.dojo.id"], name=op.f("fk_tarefa_dojo_id")),
        sa.ForeignKeyConstraint(["solicitante_id"], ["app.usuario.id"], name=op.f("fk_tarefa_solicitante_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tarefa")),
        sa.UniqueConstraint(
            "solicitante_id", "chave_idempotencia", name=op.f("uq_tarefa_solicitante_id_chave_idempotencia")
        ),
        schema=APP,
    )
    op.create_index(op.f("ix_tarefa_dojo_id"), "tarefa", ["dojo_id"], unique=False, schema=APP)
    op.create_index(op.f("ix_tarefa_solicitante_id"), "tarefa", ["solicitante_id"], unique=False, schema=APP)
    op.create_index(
        "ix_tarefa_fila",
        "tarefa",
        ["disponivel_em"],
        unique=False,
        schema=APP,
        postgresql_where=sa.text("situacao = 'pendente'"),
    )

    op.execute("ALTER TABLE app.tarefa ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tarefa_dojo ON app.tarefa USING (dojo_id = {_DOJO_ATUAL}) WITH CHECK (dojo_id = {_DOJO_ATUAL})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.tarefa TO {PAPEL_APP}")
    op.execute(_RESERVAR)
    op.execute("REVOKE ALL ON FUNCTION app.reservar_tarefa(timestamptz, integer) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION app.reservar_tarefa(timestamptz, integer) TO {PAPEL_APP}")

    op.add_column("analise", sa.Column("pose_id", sa.Uuid(), nullable=True), schema=APP)
    op.create_foreign_key(
        op.f("fk_analise_pose_id"), "analise", "pose_ref", ["pose_id"], ["id"], source_schema=APP, referent_schema=APP
    )
    op.create_index(op.f("ix_analise_pose_id"), "analise", ["pose_id"], unique=False, schema=APP)

    op.drop_index(op.f("ix_pose_ref_analise_id"), table_name="pose_ref", schema=APP)
    op.drop_constraint(op.f("fk_pose_ref_analise_id"), "pose_ref", schema=APP, type_="foreignkey")
    op.drop_column("pose_ref", "analise_id", schema=APP)


def downgrade() -> None:
    _parar(
        "EXISTS (SELECT 1 FROM app.tarefa) OR EXISTS (SELECT 1 FROM app.analise WHERE pose_id IS NOT NULL)",
        "há tarefas ou análises de keypoints: apague-as antes, com aprovação",
    )

    op.add_column("pose_ref", sa.Column("analise_id", sa.Uuid(), nullable=True), schema=APP)
    op.create_foreign_key(
        op.f("fk_pose_ref_analise_id"),
        "pose_ref",
        "analise",
        ["analise_id"],
        ["id"],
        source_schema=APP,
        referent_schema=APP,
    )
    op.create_index(op.f("ix_pose_ref_analise_id"), "pose_ref", ["analise_id"], unique=False, schema=APP)

    op.drop_index(op.f("ix_analise_pose_id"), table_name="analise", schema=APP)
    op.drop_constraint(op.f("fk_analise_pose_id"), "analise", schema=APP, type_="foreignkey")
    op.drop_column("analise", "pose_id", schema=APP)

    op.execute("DROP FUNCTION app.reservar_tarefa(timestamptz, integer)")
    op.execute("DROP POLICY tarefa_dojo ON app.tarefa")
    op.drop_index("ix_tarefa_fila", table_name="tarefa", schema=APP)
    op.drop_index(op.f("ix_tarefa_solicitante_id"), table_name="tarefa", schema=APP)
    op.drop_index(op.f("ix_tarefa_dojo_id"), table_name="tarefa", schema=APP)
    op.drop_table("tarefa", schema=APP)
