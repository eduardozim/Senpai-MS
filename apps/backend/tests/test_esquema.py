"""Esquema da F05-03 (#90): tabelas, tipos, restrições, triggers, view e dojo técnico.

Num banco temporário (I6). Cada teste roda numa transação desfeita no fim; as violações esperadas ficam em savepoints.
Dados sintéticos: nenhum dado do legado.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from senpai_backend.db import create_db_engine
from senpai_backend.models.dominio import LEGACY_DOJO_ID, LEGACY_DOJO_NAME

pytestmark = pytest.mark.postgres

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
H1 = "a" * 64
H2 = "b" * 64

APP_TABLES = {
    "dojo",
    "usuario",
    "vinculo_dojo",
    "sessao_analise",
    "consentimento",
    "video",
    "perfil_regra_versao",
    "analise",
    "pose_ref",
    "features_ref",
    "evento",
    "avaliacao",
    "revisao",
    "auditoria",
    "convite",
    "tarefa",  # F06-06, #114
    "compartilhamento",  # F06-07a, #116
    "atividade",  # F06-07b, #117
    "meta",
    "parecer",
}
# Identidade (F06-03, #108): da conta, não de um dojo; ficam fora da regra do `dojo_id`.
IDENTITY_TABLES = {
    "credencial",
    "celular_confiavel",
    "navegador_confirmado",  # #316: onde o código do MFA já foi conferido, da conta
    "ajuste_identidade",  # #316: validade do MFA, da plataforma
    "codigo_recuperacao",
    "sessao_usuario",
    "token_uso_unico",
    "limite_tentativa",
    "administrador_plataforma",  # F06-04, #110: papel da plataforma, não de um dojo
    "responsavel",  # F06-07c1, #118: responsável pelo menor, da conta
    "exportacao",  # F06-07c2, #118: exportação dos dados, da conta
    "suspensao",  # F06-08b, #126: suspensão pela plataforma, da conta
    "preparacao_backup",  # A2, Senpai_Mobile_Android#2: backup da preparação física do app, da conta (RLS pelo dono)
    "preparacao_foto",  # A3, Senpai_Mobile_Android#3: foto de ficha para a leitura com IA, da conta (RLS pelo dono)
    "transmissao",  # F08-06a, #223: transmissão ao vivo dos pontos de uma câmera (RLS por dojo)
}
# Laboratório de IA (F09-02, #278; F09-03, #299): fora dos dojos, só para o administrador da plataforma (RLS).
LAB_TABLES = {"lab_fonte", "lab_licenca", "lab_video", "lab_extracao"}
# Busca de vídeos (F09 entrega 2, #299).
LAB_TABLES |= {"lab_canal", "lab_busca", "lab_candidato", "lab_coletor", "lab_conta", "lab_ajuste", "lab_regulamento"}
# Lutadores marcados e golpes sugeridos (F09 entrega 3, #310).
LAB_TABLES |= {"lab_acompanhamento", "lab_trilha", "lab_sugestao"}
# Fila de Curadoria (F09 entrega 3, 3b-1, #322).
LAB_TABLES |= {"lab_resposta", "lab_assistido"}
# Perfis de acesso (#281, etapa 4b): da plataforma, valem para todos os dojos.
ACCESS_TABLES = {"perfil_acesso", "perfil_permissao"}
APP_TABLES |= IDENTITY_TABLES | LAB_TABLES | ACCESS_TABLES
LEGADO_TABLES = {
    "lote_importacao",
    "registro_legado",
    "rejeicao_importacao",
    "revisao_golpe",
    "curadoria",
    "rotulo",
    "otimizacao_perfil",
    "video_internet",
}


@pytest.fixture(scope="module")
def migrated(temp_database: str) -> str:
    command.upgrade(Config(str(ALEMBIC_INI)), "head")
    return temp_database


@pytest.fixture(scope="module")
def engine(migrated: str) -> Iterator[Engine]:
    eng = create_db_engine()
    try:
        yield eng
    finally:
        eng.dispose()


@pytest.fixture
def conn(engine: Engine) -> Iterator[Connection]:
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


def _one(conn: Connection, sql: str, **params: Any) -> Any:
    return conn.execute(text(sql), params).scalar_one()


def _rejects(conn: Connection, sql: str, match: str, error: type[DBAPIError] = IntegrityError, **params: Any) -> None:
    with pytest.raises(error, match=match), conn.begin_nested():
        conn.execute(text(sql), params)


# --- Ajudantes de inserção ---------------------------------------------------------------------------------------


def _dojo(conn: Connection) -> uuid.UUID:
    return _one(conn, "INSERT INTO app.dojo (nome, tipo) VALUES ('Dojo de teste', 'real') RETURNING id")  # type: ignore[no-any-return]


def _usuario(conn: Connection, email: str = "teste@example.invalid") -> uuid.UUID:
    return _one(  # type: ignore[no-any-return]
        conn,
        "INSERT INTO app.usuario (email, nome, data_nascimento) VALUES (:e, 'Pessoa de teste', '1990-01-01') RETURNING id",
        e=email,
    )


def _sessao(conn: Connection, dojo: uuid.UUID) -> uuid.UUID:
    return _one(conn, "INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'luta') RETURNING id", d=dojo)  # type: ignore[no-any-return]


def _perfil(conn: Connection) -> uuid.UUID:
    return _one(  # type: ignore[no-any-return]
        conn,
        "INSERT INTO app.perfil_regra_versao (nome, versao, parametros, aprovador, aprovado_em) "
        "VALUES ('normal', 1, '{}', 'Responsável', '2026-12-14') RETURNING id",
    )


def _analise(conn: Connection, dojo: uuid.UUID) -> uuid.UUID:
    return _one(  # type: ignore[no-any-return]
        conn,
        "INSERT INTO app.analise (dojo_id, sessao_id, esquema, documento) "
        "VALUES (:d, :s, 'match-analysis.v1', '{}') RETURNING id",
        d=dojo,
        s=_sessao(conn, dojo),
    )


def _avaliacao(conn: Connection, dojo: uuid.UUID) -> uuid.UUID:
    evento = _one(
        conn,
        "INSERT INTO app.evento (dojo_id, analise_id, tipo) VALUES (:d, :a, 'golpe') RETURNING id",
        d=dojo,
        a=_analise(conn, dojo),
    )
    return _one(  # type: ignore[no-any-return]
        conn,
        "INSERT INTO app.avaliacao (dojo_id, evento_id, perfil_id, esquema, veredito, pilares) "
        "VALUES (:d, :e, :p, 'strike-evaluation.v2', 'INCONCLUSIVO', '{}') RETURNING id",
        d=dojo,
        e=evento,
        p=_perfil(conn),
    )


def _lote(conn: Connection, situacao: str = "concluido") -> uuid.UUID:
    return _one(  # type: ignore[no-any-return]
        conn,
        "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, situacao) "
        "VALUES ('real', 'abc1234', '{}', :s) RETURNING id",
        s=situacao,
    )


REGISTRO_SQL = (
    "INSERT INTO legado.registro_legado "
    "(lote_id, dojo_id, arquivo, posicao, sha256, original, origem, licenca, bloqueado_treino, dado_pessoal) "
    "VALUES (:lote, :dojo, :arquivo, :posicao, :sha, CAST(:original AS jsonb), :origem, :licenca, :bloq, false) "
    "RETURNING id"
)


def _registro(
    conn: Connection,
    lote: uuid.UUID,
    *,
    arquivo: str = "data/sintetico.json",
    posicao: str = "0",
    sha: str = H1,
    original: object = None,
    origem: str = "legado",
    licenca: str = "legado-v0.4.2.0",
    bloq: bool = True,
) -> uuid.UUID:
    return _one(  # type: ignore[no-any-return]
        conn,
        REGISTRO_SQL,
        lote=lote,
        dojo=LEGACY_DOJO_ID,
        arquivo=arquivo,
        posicao=posicao,
        sha=sha,
        original=json.dumps({} if original is None else original),
        origem=origem,
        licenca=licenca,
        bloq=bloq,
    )


# --- Estrutura ---------------------------------------------------------------------------------------------------


def test_tables_and_view(engine: Engine) -> None:
    insp = inspect(engine)
    assert set(insp.get_table_names(schema="app")) == APP_TABLES
    assert set(insp.get_table_names(schema="legado")) == LEGADO_TABLES
    assert insp.get_view_names(schema="legado") == ["configuracao_vigente"]
    assert insp.get_view_names(schema="app") == []


def test_dates_always_with_time_zone(conn: Connection) -> None:
    counts = dict(
        conn.execute(
            text(
                "SELECT data_type, count(*) FROM information_schema.columns "
                "WHERE table_schema IN ('app', 'legado') AND data_type LIKE 'timestamp%' GROUP BY data_type"
            )
        ).all()
    )
    assert set(counts) == {"timestamp with time zone"}
    assert counts["timestamp with time zone"] >= 30


PLATAFORMA = IDENTITY_TABLES | LAB_TABLES | ACCESS_TABLES | {"dojo", "usuario", "perfil_regra_versao"}


def test_tenant_column_is_required(engine: Engine) -> None:
    insp = inspect(engine)
    for table in sorted(APP_TABLES - PLATAFORMA):
        columns = {col["name"]: col for col in insp.get_columns(table, schema="app")}
        assert "dojo_id" in columns, table
        # Só a auditoria, a tarefa e o consentimento aceitam dojo nulo: operações administrativas fora de um dojo, as
        # tarefas da conta (exportação e exclusão, F06-07c2), que o check `ck_tarefa_dojo` amarra ao tipo, e os
        # consentimentos pessoais (A2, Senpai_Mobile_Android#2), que o check `ck_consentimento_dojo` amarra à finalidade.
        assert columns["dojo_id"]["nullable"] is (table in {"auditoria", "tarefa", "consentimento"}), table


def test_typed_legacy_tables_have_no_personal_columns(engine: Engine) -> None:
    insp = inspect(engine)
    personal = {"reviewer_dan_name", "display_name", "kenshi", "aka", "shiro", "notas", "notes", "motivo", "claim"}
    personal |= {"curator_notes", "observacoes", "video_name", "video_url", "titulo", "canal", "url", "nome"}
    for table in LEGADO_TABLES - {"lote_importacao", "registro_legado", "rejeicao_importacao"}:
        names = {col["name"] for col in insp.get_columns(table, schema="legado")}
        assert not names & personal, table


def test_legacy_dojo_is_seeded(conn: Connection) -> None:
    row = conn.execute(
        text("SELECT nome, tipo, privado, somente_leitura FROM app.dojo WHERE id = :i"), {"i": LEGACY_DOJO_ID}
    ).one()
    assert tuple(row) == (LEGACY_DOJO_NAME, "tecnico_legado", True, True)


# --- Domínio: restrições -----------------------------------------------------------------------------------------


def test_dojo_checks(conn: Connection) -> None:
    _rejects(conn, "INSERT INTO app.dojo (nome, tipo) VALUES ('x', 'outro')", "ck_dojo_tipo")
    _rejects(
        conn,
        "INSERT INTO app.dojo (nome, tipo, privado, somente_leitura) VALUES ('x', 'tecnico_legado', true, false)",
        "ck_dojo_tecnico_legado_fechado",
    )
    assert _dojo(conn)


def test_user_and_link_checks(conn: Connection) -> None:
    dojo, user = _dojo(conn), _usuario(conn)
    novo = "INSERT INTO app.usuario (email, nome, data_nascimento, situacao) VALUES (:e, 'y', '1990-01-01', :s)"
    _rejects(conn, novo, "uq_usuario_email", e="teste@example.invalid", s="ativa")
    _rejects(conn, novo, "ck_usuario_email_minusculo", e="Outra@example.invalid", s="ativa")
    _rejects(conn, novo, "ck_usuario_situacao", e="outra@example.invalid", s="bloqueada")
    _rejects(conn, "INSERT INTO app.usuario (email, nome) VALUES ('sem-data@example.invalid', 'y')", "data_nascimento")
    sql = "INSERT INTO app.vinculo_dojo (usuario_id, dojo_id, papel, situacao) VALUES (:u, :d, :p, :s)"
    _rejects(conn, sql, "ck_vinculo_dojo_papel", u=user, d=dojo, p="aluno", s="ativo")
    _rejects(conn, sql, "ck_vinculo_dojo_situacao", u=user, d=dojo, p="kendoca", s="suspenso")
    conn.execute(text(sql), {"u": user, "d": dojo, "p": "kendoca", "s": "ativo"})
    _rejects(
        conn,
        "INSERT INTO app.vinculo_dojo (usuario_id, dojo_id, papel, criado_em, encerrado_em) "
        "VALUES (:u, :d, 'professor', '2026-12-14', '2026-12-01')",
        "ck_vinculo_dojo_periodo",
        u=user,
        d=dojo,
    )
    # F06-04 (#110): administrador saiu dos papéis de vínculo (Q1); um dojo ativo por kendoca e um vínculo
    # vigente por papel (Q7).
    _rejects(conn, sql, "ck_vinculo_dojo_papel", u=user, d=dojo, p="administrador", s="ativo")
    _rejects(conn, sql, "uq_vinculo_dojo_papel_vigente", u=user, d=dojo, p="kendoca", s="pendente")
    _rejects(conn, sql, "uq_vinculo_dojo_kendoca_ativo", u=user, d=_dojo(conn), p="kendoca", s="ativo")
    conn.execute(text(sql), {"u": user, "d": dojo, "p": "professor", "s": "ativo"})
    conn.execute(text(sql), {"u": user, "d": _dojo(conn), "p": "professor", "s": "ativo"})
    conn.execute(text(sql), {"u": user, "d": dojo, "p": "kendoca", "s": "encerrado"})


def test_invite_checks(conn: Connection) -> None:
    dojo, user = _dojo(conn), _usuario(conn)
    sql = (
        "INSERT INTO app.convite (dojo_id, email, papel, token_sha256, criado_por, expira_em, aceito_em, aceito_por, "
        "revogado_em) VALUES (:d, :e, :p, :h, :u, now() + interval '7 days', :a, :ap, :r)"
    )
    ok = {"d": dojo, "e": "a@example.invalid", "p": "kendoca", "h": H1, "u": user, "a": None, "ap": None, "r": None}
    conn.execute(text(sql), ok)
    _rejects(conn, sql, "uq_convite_token_sha256", **ok)
    _rejects(conn, sql, "ck_convite_papel", **{**ok, "h": H2, "p": "administrador"})
    _rejects(conn, sql, "ck_convite_email_minusculo", **{**ok, "h": H2, "e": "A@example.invalid"})
    _rejects(conn, sql, "ck_convite_token_sha256_hex", **{**ok, "h": "x"})
    _rejects(conn, sql, "ck_convite_aceite_completo", **{**ok, "h": H2, "a": "2026-12-15"})
    _rejects(
        conn, sql, "ck_convite_aceito_ou_revogado", **{**ok, "h": H2, "a": "2026-12-15", "ap": user, "r": "2026-12-15"}
    )
    _rejects(
        conn,
        "INSERT INTO app.convite (dojo_id, email, papel, token_sha256, criado_por, criado_em, expira_em) "
        "VALUES (:d, 'b@example.invalid', 'gestor', :h, :u, now(), now())",
        "ck_convite_validade",
        d=dojo,
        h=H2,
        u=user,
    )


def test_tenant_and_foreign_keys(conn: Connection) -> None:
    _rejects(conn, "INSERT INTO app.sessao_analise (tipo) VALUES ('luta')", "dojo_id")
    _rejects(
        conn,
        "INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'luta')",
        "fk_sessao_analise_dojo_id",
        d=uuid.uuid4(),
    )
    _rejects(conn, "INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'kata')", "ck_sessao", d=_dojo(conn))


def test_video_checks(conn: Connection) -> None:
    dojo = _dojo(conn)
    sql = (
        "INSERT INTO app.video (dojo_id, sha256, tamanho_bytes, tipo_midia, situacao, largura, altura, fps, origem, "
        "licenca, bloqueado_treino, storage_ref, enviado_em, descartado_em) "
        "VALUES (:d, :h, :t, :m, :s, :w, 720, :fps, :o, 'x', :b, :ref, :env, :desc)"
    )
    quando = "2026-12-14T10:00:00-03:00"
    ok = {
        "d": dojo,
        "h": H1,
        "t": 1000,
        "m": "video/mp4",
        "s": "disponivel",
        "w": 1280,
        "fps": 29.97,
        "o": "proprio",
        "b": False,
        "ref": "dojos/x/videos/y",
        "env": quando,
        "desc": None,
    }
    _rejects(conn, sql, "ck_video_sha256_hex", **{**ok, "h": "ABC"})
    _rejects(conn, sql, "ck_video_dimensoes", **{**ok, "w": 0})
    _rejects(conn, sql, "ck_video_fps", **{**ok, "fps": 0})
    _rejects(conn, sql, "ck_video_origem", **{**ok, "o": "youtube"})
    _rejects(conn, sql, "ck_video_internet_bloqueado", **{**ok, "o": "internet", "b": False})
    # F06-05 (#112): o arquivo só existe com o vídeo disponível; o descarte tem data e não deixa arquivo.
    _rejects(conn, sql, "ck_video_tamanho", **{**ok, "t": 0})
    _rejects(conn, sql, "ck_video_tipo_midia", **{**ok, "m": "video/avi"})
    _rejects(conn, sql, "ck_video_situacao", **{**ok, "s": "perdido", "ref": None})
    _rejects(conn, sql, "ck_video_arquivo_disponivel", **{**ok, "ref": None})
    _rejects(conn, sql, "ck_video_arquivo_disponivel", **{**ok, "s": "pendente"})
    _rejects(conn, sql, "ck_video_enviado", **{**ok, "env": None})
    _rejects(conn, sql, "ck_video_descarte", **{**ok, "s": "descartado", "ref": None})
    _rejects(conn, sql, "ck_video_descarte", **{**ok, "s": "pendente", "ref": None, "desc": quando})
    # Arquivo e data de descarte juntos violam mais de um CHECK; qualquer um deles barra a linha.
    _rejects(conn, sql, "ck_video_(descartado_sem_arquivo|arquivo_disponivel|descarte)", **{**ok, "desc": quando})
    conn.execute(text(sql), ok)
    conn.execute(text(sql), {**ok, "s": "pendente", "ref": None, "env": None})
    conn.execute(text(sql), {**ok, "o": "internet", "b": True, "s": "descartado", "ref": None, "desc": quando})


def test_analysis_event_and_evaluation_checks(conn: Connection) -> None:
    dojo = _dojo(conn)
    sessao = _sessao(conn, dojo)
    sql = "INSERT INTO app.analise (dojo_id, sessao_id, esquema, documento) VALUES (:d, :s, :e, '{}') RETURNING id"
    _rejects(conn, sql, "ck_analise_esquema", d=dojo, s=sessao, e="strike-evaluation.v2")
    first = _one(conn, sql, d=dojo, s=sessao, e="training-analysis.v1")
    # Reprocessamento: nova análise que aponta para a anterior; nunca para si mesma.
    second = _one(
        conn,
        "INSERT INTO app.analise (dojo_id, sessao_id, esquema, documento, substitui_id) "
        "VALUES (:d, :s, 'match-analysis.v1', '{}', :prev) RETURNING id",
        d=dojo,
        s=sessao,
        prev=first,
    )
    _rejects(conn, "UPDATE app.analise SET substitui_id = id WHERE id = :i", "ck_analise_nao_substitui_a_si", i=second)
    _rejects(
        conn,
        "INSERT INTO app.evento (dojo_id, analise_id, tipo, quadro) VALUES (:d, :a, 'golpe', -1)",
        "ck_evento_quadro",
        d=dojo,
        a=first,
    )
    evento = _one(
        conn,
        "INSERT INTO app.evento (dojo_id, analise_id, tipo) VALUES (:d, :a, 'golpe') RETURNING id",
        d=dojo,
        a=first,
    )
    sql = (
        "INSERT INTO app.avaliacao (dojo_id, evento_id, perfil_id, esquema, veredito, pilares) "
        "VALUES (:d, :e, :p, :esq, :v, '{}')"
    )
    perfil = _perfil(conn)
    _rejects(conn, sql, "ck_avaliacao_veredito", d=dojo, e=evento, p=perfil, esq="strike-evaluation.v2", v="IPPON")
    _rejects(conn, sql, "ck_avaliacao_esquema", d=dojo, e=evento, p=perfil, esq="strike-evaluation.v1", v="VALIDO")
    for verdict in ("VALIDO", "INVALIDO", "INCONCLUSIVO"):
        conn.execute(text(sql), {"d": dojo, "e": evento, "p": perfil, "esq": "strike-evaluation.v2", "v": verdict})
    _rejects(
        conn,
        "INSERT INTO app.perfil_regra_versao (nome, versao, parametros, aprovador, aprovado_em) "
        "VALUES ('normal', 1, '{}', 'Outro', '2026-12-14')",
        "uq_perfil_regra_versao_nome_versao",
    )


def test_references_and_consent_checks(conn: Connection) -> None:
    dojo = _dojo(conn)
    analise = _analise(conn, dojo)
    sessao = _sessao(conn, dojo)
    video = _one(
        conn,
        "INSERT INTO app.video (dojo_id, sha256, tamanho_bytes, tipo_midia, largura, altura, fps, origem, licenca) "
        "VALUES (:d, :h, 10, 'video/webm', 640, 480, 30, 'proprio', 'x') RETURNING id",
        d=dojo,
        h=H1,
    )
    # Keypoints da sessão (F06-05, #112): o modelo tem SHA-256. Desde a F06-06 (#114), a análise aponta a pose.
    sql = (
        "INSERT INTO app.pose_ref (dojo_id, sessao_id, video_id, storage_ref, sha256, quadros, "
        "modelo_sha256) VALUES (:d, :s, :v, 'x', :h, :q, :m)"
    )
    ok = {"d": dojo, "s": sessao, "v": video, "h": H1, "q": 3, "m": H2}
    _rejects(conn, sql, "ck_pose_ref_quadros", **{**ok, "q": -1})
    _rejects(conn, sql, "ck_pose_ref_modelo_sha256_hex", **{**ok, "m": "ABC"})
    _rejects(conn, sql, "fk_pose_ref_sessao_id", **{**ok, "s": uuid.uuid4()})
    conn.execute(text(sql), ok)
    pose = _one(conn, sql + " RETURNING id", **{**ok, "v": None})
    conn.execute(text("UPDATE app.analise SET pose_id = :p WHERE id = :a"), {"p": pose, "a": analise})
    _rejects(conn, "UPDATE app.analise SET pose_id = :p WHERE id = :a", "fk_analise_pose_id", p=uuid.uuid4(), a=analise)
    sql = (
        "INSERT INTO app.features_ref (dojo_id, video_id, envelope, key_digest, storage_ref, sha256) "
        "VALUES (:d, :v, :env, 'k1', 'x', :h)"
    )
    _rejects(conn, sql, "ck_features_ref_envelope", d=dojo, v=video, env="feature-envelope.v2", h=H1)
    conn.execute(text(sql), {"d": dojo, "v": video, "env": "feature-envelope.v1", "h": H1})
    _rejects(conn, sql, "uq_features_ref_video_id_key_digest", d=dojo, v=video, env="feature-envelope.v1", h=H2)
    user = _usuario(conn)
    sql = (
        "INSERT INTO app.consentimento (dojo_id, titular_id, finalidade, versao_termo, concedido_em, revogado_em) "
        "VALUES (:d, :u, :f, 'v1', '2026-12-14T10:00:00-03:00', :r)"
    )
    _rejects(conn, sql, "ck_consentimento_finalidade|ck_consentimento_dojo", d=dojo, u=user, f="marketing", r=None)
    # A2 (Senpai_Mobile_Android#2): as finalidades de dojo exigem o dojo; as pessoais, não o aceitam.
    _rejects(conn, sql, "ck_consentimento_dojo", d=None, u=user, f="servico", r=None)
    _rejects(conn, sql, "ck_consentimento_dojo", d=dojo, u=user, f="preparacao-ia", r=None)
    _rejects(conn, sql, "ck_consentimento_periodo", d=dojo, u=user, f="treino", r="2026-12-13T10:00:00-03:00")
    conn.execute(text(sql), {"d": dojo, "u": user, "f": "servico", "r": None})


# --- Imutabilidade (I4) ------------------------------------------------------------------------------------------


def test_evaluation_is_immutable_and_review_is_new_row(conn: Connection) -> None:
    dojo = _dojo(conn)
    avaliacao = _avaliacao(conn, dojo)
    _rejects(
        conn,
        "UPDATE app.avaliacao SET veredito = 'VALIDO' WHERE id = :i",
        "app.avaliacao não aceita UPDATE",
        i=avaliacao,
    )
    revisao = _one(
        conn,
        "INSERT INTO app.revisao (dojo_id, avaliacao_id, revisor_id, decisao) VALUES (:d, :a, :u, 'confirma') "
        "RETURNING id",
        d=dojo,
        a=avaliacao,
        u=_usuario(conn),
    )
    assert _one(conn, "SELECT veredito FROM app.avaliacao WHERE id = :i", i=avaliacao) == "INCONCLUSIVO"
    # A revisão também não aceita UPDATE (F06-07a, #116; T3): corrigir é revisar de novo.
    _rejects(conn, "UPDATE app.revisao SET notas = 'x' WHERE id = :i", "app.revisao não aceita UPDATE", i=revisao)


def test_review_checks(conn: Connection) -> None:
    """Decisões, veredito só ao discordar e notas de 1 a 2000 caracteres (F06-07a, #116; T3)."""
    dojo = _dojo(conn)
    params = {"d": dojo, "a": _avaliacao(conn, dojo), "u": _usuario(conn)}
    sql = (
        "INSERT INTO app.revisao (dojo_id, avaliacao_id, revisor_id, decisao, veredito, notas) "
        "VALUES (:d, :a, :u, :c, :v, :n)"
    )
    _rejects(conn, sql, "ck_revisao_decisao", c="VALIDO", v=None, n=None, **params)
    _rejects(conn, sql, "ck_revisao_veredito_discorda", c="discorda", v=None, n=None, **params)
    _rejects(conn, sql, "ck_revisao_veredito_discorda", c="confirma", v="VALIDO", n=None, **params)
    _rejects(conn, sql, 'ck_revisao_veredito"', c="discorda", v="IPPON", n=None, **params)
    _rejects(conn, sql, "ck_revisao_notas", c="confirma", v=None, n="", **params)
    _rejects(conn, sql, "ck_revisao_notas", c="confirma", v=None, n="x" * 2001, **params)
    conn.execute(text(sql), {**params, "c": "discorda", "v": "INVALIDO", "n": "x" * 2000})
    conn.execute(text(sql), {**params, "c": "falso_positivo", "v": None, "n": None})


def test_teaching_checks(conn: Connection) -> None:
    """Atividade, meta e parecer: títulos, textos, situação e ligação (F06-07b, #117; T5)."""
    dojo, aluno, professor = _dojo(conn), _usuario(conn), _usuario(conn, "prof@example.invalid")
    atividade = "INSERT INTO app.atividade (dojo_id, criada_por, titulo, descricao) VALUES (:d, :u, :t, :x)"
    _rejects(conn, atividade, "ck_atividade_titulo", d=dojo, u=professor, t="", x=None)
    _rejects(conn, atividade, "ck_atividade_titulo", d=dojo, u=professor, t="x" * 201, x=None)
    _rejects(conn, atividade, "ck_atividade_descricao", d=dojo, u=professor, t="x", x="x" * 4001)
    conn.execute(text(atividade), {"d": dojo, "u": professor, "t": "x" * 200, "x": "x" * 4000})

    meta = (
        "INSERT INTO app.meta (dojo_id, kendoca_id, professor_id, titulo, situacao, encerrada_em) "
        "VALUES (:d, :k, :p, 'x', :s, :e)"
    )
    params = {"d": dojo, "k": aluno, "p": professor}
    _rejects(conn, meta, "ck_meta_autor", **(params | {"p": aluno}), s="aberta", e=None)
    _rejects(conn, meta, "ck_meta_situacao", **params, s="pausada", e="2099-01-01")
    _rejects(conn, meta, "ck_meta_encerramento", **params, s="concluida", e=None)
    _rejects(conn, meta, "ck_meta_encerramento", **params, s="aberta", e="2099-01-01")
    _rejects(conn, meta, "ck_meta_periodo", **params, s="cancelada", e="2000-01-01")
    conn.execute(text(meta), params | {"s": "aberta", "e": None})

    analise = _analise(conn, dojo)
    sessao = _one(conn, "SELECT sessao_id FROM app.analise WHERE id = :a", a=analise)
    parecer = (
        "INSERT INTO app.parecer (dojo_id, kendoca_id, autor_id, tipo, texto, sessao_id, analise_id) "
        "VALUES (:d, :k, :p, :t, :x, :s, :a)"
    )
    base = params | {"t": "feedback", "x": "bom", "s": None, "a": None}
    _rejects(conn, parecer, "ck_parecer_tipo", **(base | {"t": "nota"}))
    _rejects(conn, parecer, "ck_parecer_texto", **(base | {"x": ""}))
    _rejects(conn, parecer, "ck_parecer_texto", **(base | {"x": "x" * 4001}))
    _rejects(conn, parecer, "ck_parecer_autor", **(base | {"p": aluno}))
    _rejects(conn, parecer, "ck_parecer_ligacao", **(base | {"s": sessao, "a": analise}))
    conn.execute(text(parecer), base | {"s": sessao})
    novo = _one(conn, parecer + " RETURNING id", **(base | {"a": analise}))
    # O parecer não aceita UPDATE: corrigir é escrever outro.
    _rejects(conn, "UPDATE app.parecer SET texto = 'x' WHERE id = :i", "app.parecer não aceita UPDATE", i=novo)


def test_consent_and_guardian_checks(conn: Connection) -> None:
    """Versão do termo, um vigente por finalidade e o pedido de responsável (F06-07c1, #118; T6 e T7)."""
    dojo, menor, adulto = _dojo(conn), _usuario(conn), _usuario(conn, "adulto@example.invalid")
    sql = (
        "INSERT INTO app.consentimento (dojo_id, titular_id, finalidade, versao_termo, responsavel_id, concedido_em, "
        "revogado_em) VALUES (:d, :u, 'servico', :v, :r, now(), :x)"
    )
    ok = {"d": dojo, "u": menor, "v": "v1", "r": adulto, "x": None}
    _rejects(conn, sql, "ck_consentimento_versao_termo", **(ok | {"v": ""}))
    _rejects(conn, sql, "ck_consentimento_versao_termo", **(ok | {"v": "x" * 41}))
    _rejects(conn, sql, "ck_consentimento_responsavel", **(ok | {"r": menor}))
    conn.execute(text(sql), ok)
    _rejects(conn, sql, "uq_consentimento_vigente", **ok)
    conn.execute(text(sql), ok | {"x": "2099-01-01"})  # revogado: não conta

    estados = "UPDATE app.usuario SET situacao = :s WHERE id = :u"
    _rejects(conn, estados, "ck_usuario_situacao", s="pendente", u=menor)
    for situacao in ("pendente_responsavel", "suspensa_responsavel"):
        conn.execute(text(estados), {"s": situacao, "u": menor})

    pedido = (
        "INSERT INTO app.responsavel (menor_id, email, token_sha256, expira_em, responsavel_id, confirmado_em, "
        "encerrado_em) VALUES (:m, :e, :t, :x, :r, :c, :f)"
    )
    base = {"m": menor, "e": "resp@example.invalid", "t": H1, "x": "2099-01-01", "r": None, "c": None, "f": None}
    _rejects(conn, pedido, "ck_responsavel_email_minusculo", **(base | {"e": "Resp@example.invalid"}))
    _rejects(conn, pedido, "ck_responsavel_token_sha256_hex", **(base | {"t": "ABC"}))
    _rejects(conn, pedido, "ck_responsavel_token_completo", **(base | {"x": None}))
    _rejects(conn, pedido, "ck_responsavel_confirmacao_completa", **(base | {"r": adulto}))
    _rejects(conn, pedido, "ck_responsavel_outra_conta", **(base | {"r": menor, "c": "2026-12-16"}))
    _rejects(conn, pedido, "ck_responsavel_periodo", **(base | {"f": "2000-01-01"}))
    conn.execute(text(pedido), base)
    _rejects(conn, pedido, "uq_responsavel_vigente", **(base | {"t": H2}))
    _rejects(conn, pedido, "uq_responsavel_token_sha256", **(base | {"f": "2099-01-01"}))
    conn.execute(text(pedido), base | {"t": None, "x": None, "f": "2099-01-01"})  # encerrado: não conta


def test_account_task_and_export_checks(conn: Connection) -> None:
    """Tarefas da conta, exportação e as situações novas (F06-07c2, #118; T8 e T10)."""
    dojo, titular = _dojo(conn), _usuario(conn)
    tarefa = (
        "INSERT INTO app.tarefa (id, dojo_id, solicitante_id, titular_id, tipo, chave_idempotencia, pedido_sha256, "
        "parametros) VALUES (:i, :d, :u, :t, :k, :c, :h, '{}') RETURNING id"
    )
    base = {"i": uuid.uuid4(), "d": None, "u": titular, "t": titular, "k": "exportacao", "c": "c1", "h": H1}
    _rejects(conn, tarefa, "ck_tarefa_tipo", **(base | {"k": "outra"}))
    _rejects(conn, tarefa, "ck_tarefa_dojo", **(base | {"d": dojo}))
    _rejects(conn, tarefa, "ck_tarefa_titular", **(base | {"t": None}))
    _rejects(conn, tarefa, "ck_tarefa_dojo", **(base | {"k": "analise", "t": None}))
    _rejects(conn, tarefa, "ck_tarefa_titular", **(base | {"k": "analise", "d": dojo}))
    tarefa_id = conn.execute(text(tarefa), base).scalar_one()
    conn.execute(text(tarefa), base | {"i": uuid.uuid4(), "k": "exclusao", "c": "c2"})
    # Sem análise, a tarefa da conta conclui.
    conn.execute(
        text("UPDATE app.tarefa SET situacao = 'concluida', concluida_em = now() WHERE id = :i"), {"i": tarefa_id}
    )

    exportacao = (
        "INSERT INTO app.exportacao (titular_id, solicitante_id, tarefa_id, storage_ref, sha256, tamanho_bytes, "
        "concluida_em, expira_em, apagada_em) VALUES (:u, :u, :t, :r, :s, :n, :c, :x, :a)"
    )
    pronta = {"u": titular, "t": tarefa_id, "r": "contas/x", "s": H1, "n": 10, "c": "2026-12-16", "x": "2026-12-23"}
    pronta |= {"a": None}
    _rejects(conn, exportacao, "ck_exportacao_sha256_hex", **(pronta | {"s": "ABC"}))
    _rejects(conn, exportacao, "ck_exportacao_arquivo_completo", **(pronta | {"s": None}))
    _rejects(conn, exportacao, "ck_exportacao_arquivo_completo", **(pronta | {"x": "2026-12-01"}))
    _rejects(conn, exportacao, "ck_exportacao_apagada_sem_arquivo", **(pronta | {"a": "2026-12-24"}))
    conn.execute(text(exportacao), pronta)
    _rejects(conn, exportacao, "uq_exportacao_tarefa_id", **pronta)

    estados = "UPDATE app.usuario SET situacao = :s WHERE id = :u"
    for situacao in ("exclusao_pendente", "excluida"):
        conn.execute(text(estados), {"s": situacao, "u": titular})
    token = (
        "INSERT INTO app.token_uso_unico (usuario_id, finalidade, token_sha256, expira_em) VALUES (:u, :f, :h, now())"
    )
    _rejects(conn, token, "ck_token_uso_unico_finalidade", u=titular, f="outra", h=H2)
    conn.execute(text(token), {"u": titular, "f": "cancelar_exclusao", "h": H2})


def test_suspension_checks(conn: Connection) -> None:
    """Motivo, datas da reativação e uma só suspensão aberta por conta (F06-08b, #126; V3)."""
    usuario, admin = _usuario(conn), _usuario(conn, "admin@example.invalid")
    sql = (
        "INSERT INTO app.suspensao (usuario_id, motivo, suspensa_por, suspensa_em, reativada_por, reativada_em) "
        "VALUES (:u, :m, :a, '2026-12-16T10:00:00-03:00', :p, :r)"
    )
    aberta = {"u": usuario, "m": "seguranca", "a": admin, "p": None, "r": None}
    _rejects(conn, sql, "ck_suspensao_motivo", **(aberta | {"m": "outro"}))
    _rejects(conn, sql, "ck_suspensao_reativada_depois", **(aberta | {"r": "2026-12-15T10:00:00-03:00"}))
    _rejects(conn, sql, "ck_suspensao_reativacao_completa", **(aberta | {"p": admin}))
    _rejects(conn, sql, "fk_suspensao_usuario_id", **(aberta | {"u": uuid.uuid4()}))
    conn.execute(text(sql), aberta | {"a": None})  # pela CLI: sem ator
    _rejects(conn, sql, "uq_suspensao_aberta", **aberta)
    encerrada = aberta | {"p": admin, "r": "2026-12-17T10:00:00-03:00"}
    conn.execute(text(sql), encerrada)  # encerrada: não conta
    conn.execute(text(sql), encerrada)


def test_share_checks(conn: Connection) -> None:
    """Titular diferente do destinatário, período e um só compartilhamento vigente por par (F06-07a, #116; T1)."""
    dojo, titular, destinatario = _dojo(conn), _usuario(conn), _usuario(conn, "outra@example.invalid")
    sql = (
        "INSERT INTO app.compartilhamento (dojo_id, titular_id, destinatario_id, concedido_em, revogado_em) "
        "VALUES (:d, :t, :p, '2026-12-16T10:00:00-03:00', :r)"
    )
    _rejects(conn, sql, "ck_compartilhamento_destinatario", d=dojo, t=titular, p=titular, r=None)
    _rejects(conn, sql, "ck_compartilhamento_periodo", d=dojo, t=titular, p=destinatario, r="2026-12-15")
    conn.execute(text(sql), {"d": dojo, "t": titular, "p": destinatario, "r": "2026-12-17T10:00:00-03:00"})
    conn.execute(text(sql), {"d": dojo, "t": titular, "p": destinatario, "r": None})
    _rejects(conn, sql, "uq_compartilhamento_vigente", d=dojo, t=titular, p=destinatario, r=None)
    assert _one(conn, "SELECT videos FROM app.compartilhamento LIMIT 1") is False


def test_audit_is_append_only(conn: Connection) -> None:
    audit = _one(conn, "INSERT INTO app.auditoria (acao) VALUES ('importacao_legado') RETURNING id")
    _rejects(conn, "UPDATE app.auditoria SET acao = 'x' WHERE id = :i", "app.auditoria não aceita UPDATE", i=audit)
    _rejects(conn, "DELETE FROM app.auditoria WHERE id = :i", "app.auditoria não aceita DELETE", i=audit)
    _rejects(conn, "TRUNCATE app.auditoria", "app.auditoria não aceita TRUNCATE")
    assert _one(conn, "SELECT count(*) FROM app.auditoria") == 1


# --- Legado ------------------------------------------------------------------------------------------------------


def test_batch_checks(conn: Connection) -> None:
    sql = (
        "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, situacao) VALUES (:m, 'a', '{}', :s)"
    )
    _rejects(conn, sql, "ck_lote_importacao_modo", m="teste", s="concluido")
    _rejects(conn, sql, "ck_lote_importacao_situacao", m="real", s="pausado")
    _rejects(
        conn,
        "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, iniciado_em, concluido_em) "
        "VALUES ('real', 'a', '{}', '2026-12-14', '2026-12-13')",
        "ck_lote_importacao_periodo",
    )
    assert _one(conn, "SELECT situacao FROM legado.lote_importacao WHERE id = :i", i=_lote(conn, "em_andamento"))


def test_preparacao_ia_checks(conn: Connection) -> None:
    """Tarefas de IA e fotos de ficha (A3 + A4, Senpai_Mobile_Android#3; ADR 0013)."""
    titular = _usuario(conn)
    tarefa = (
        "INSERT INTO app.tarefa (solicitante_id, titular_id, tipo, situacao, chave_idempotencia, pedido_sha256, "
        "parametros, concluida_em, resultado) VALUES (:u, :u, :k, :s, :c, :h, '{}', :f, CAST(:r AS jsonb))"
    )
    base = {"u": titular, "k": "ia-ficha", "s": "concluida", "c": "c1", "h": H1, "f": "2026-12-22", "r": "{}"}
    # O resultado só nas tarefas de IA concluídas.
    _rejects(conn, tarefa, "ck_tarefa_resultado_ia", **(base | {"s": "pendente", "f": None}))
    _rejects(conn, tarefa, "ck_tarefa_resultado_ia", **(base | {"k": "exportacao"}))
    conn.execute(text(tarefa), base)
    conn.execute(text(tarefa), base | {"k": "ia-leitura", "c": "c2", "s": "pendente", "f": None, "r": None})

    foto = (
        "INSERT INTO app.preparacao_foto (usuario_id, sha256, tamanho_bytes, tipo_midia, situacao, storage_ref, "
        "enviada_em, apagada_em) VALUES (:u, :h, :n, :t, :s, :r, :e, :a)"
    )
    pendente = {"u": titular, "h": H1, "n": 10, "t": "image/jpeg", "s": "pendente", "r": None, "e": None, "a": None}
    enviada = pendente | {"s": "enviada", "r": "contas/x", "e": "2026-12-22"}
    _rejects(conn, foto, "ck_preparacao_foto_situacao", **(pendente | {"s": "outra", "a": "2026-12-22"}))
    _rejects(conn, foto, "ck_preparacao_foto_tipo_midia", **(pendente | {"t": "image/gif"}))
    _rejects(conn, foto, "ck_preparacao_foto_sha256_hex", **(pendente | {"h": "ABC"}))
    _rejects(conn, foto, "ck_preparacao_foto_tamanho", **(pendente | {"n": 0}))
    _rejects(conn, foto, "ck_preparacao_foto_arquivo", **(pendente | {"r": "contas/x"}))
    _rejects(conn, foto, "ck_preparacao_foto_arquivo", **(enviada | {"r": None}))
    _rejects(conn, foto, "ck_preparacao_foto_envio", **(pendente | {"a": "2026-12-22"}))
    _rejects(conn, foto, "ck_preparacao_foto_envio", **(enviada | {"e": None}))
    for linha in (pendente, enviada, enviada | {"s": "apagada", "r": None, "a": "2026-12-22"}):
        conn.execute(text(foto), linha)
    conn.execute(text(foto), pendente | {"s": "expirada", "a": "2026-12-23"})


def test_idempotent_key(conn: Connection) -> None:
    lote = _lote(conn)
    _registro(conn, lote)
    # Mesmo arquivo, posição e conteúdo: rejeitado, mesmo vindo de outro lote.
    with pytest.raises(IntegrityError, match="uq_registro_legado_arquivo_posicao_sha256"), conn.begin_nested():
        _registro(conn, _lote(conn))
    # Conteúdo diferente na mesma posição vira versão nova; o mesmo conteúdo em outra posição também entra (L1, L3).
    _registro(conn, lote, sha=H2)
    _registro(conn, lote, posicao="1")
    assert _one(conn, "SELECT count(*) FROM legado.registro_legado") == 3


def test_record_checks(conn: Connection) -> None:
    lote = _lote(conn)
    with pytest.raises(IntegrityError, match="ck_registro_legado_sha256_hex"), conn.begin_nested():
        _registro(conn, lote, sha="0" * 63)
    with pytest.raises(IntegrityError, match="ck_registro_legado_origem"), conn.begin_nested():
        _registro(conn, lote, origem="youtube")
    # Internet: licença desconhecida e bloqueado para treino (ADR 0003).
    with pytest.raises(IntegrityError, match="ck_registro_legado_internet_bloqueado"), conn.begin_nested():
        _registro(conn, lote, origem="internet", licenca="cc-by")
    with pytest.raises(IntegrityError, match="ck_registro_legado_internet_bloqueado"), conn.begin_nested():
        _registro(conn, lote, origem="internet", licenca="desconhecida", bloq=False)
    with pytest.raises(IntegrityError, match="fk_registro_legado_lote_id"), conn.begin_nested():
        _registro(conn, uuid.uuid4())
    registro = _registro(conn, lote, origem="internet", licenca="desconhecida")
    assert _one(conn, "SELECT retencao FROM legado.registro_legado WHERE id = :i", i=registro) == "pendente_politica"
    _rejects(
        conn,
        "INSERT INTO legado.rejeicao_importacao (lote_id, arquivo, posicao) VALUES (:l, 'data/x.json', '3')",
        "motivo",
        l=lote,
    )


def test_typed_tables_checks(conn: Connection) -> None:
    lote = _lote(conn)
    registro = _registro(conn, lote)
    _rejects(
        conn,
        "INSERT INTO legado.rotulo (registro_id, id_legado, valor_bool, valor_texto) VALUES (:r, 'x', true, 'sim')",
        "ck_rotulo_um_valor",
        r=registro,
    )
    _rejects(
        conn,
        "INSERT INTO legado.revisao_golpe (registro_id, id_legado, instante_video_ms) VALUES (:r, 'x', -1)",
        "ck_revisao_golpe_instante",
        r=registro,
    )
    _rejects(
        conn,
        "INSERT INTO legado.video_internet (registro_id, id_legado, duracao_s) VALUES (:r, 'x', -1)",
        "ck_video_internet_duracao",
        r=registro,
    )
    _rejects(
        conn,
        "INSERT INTO legado.curadoria (registro_id, id_legado) VALUES (:r, 'x')",
        "fk_curadoria_registro_id",
        r=uuid.uuid4(),
    )


def test_legacy_rows_are_immutable_and_deleted_only_by_batch_rollback(conn: Connection) -> None:
    lote = _lote(conn)
    registro = _registro(conn, lote)
    typed = {
        "revisao_golpe": "INSERT INTO legado.revisao_golpe (registro_id, id_legado) VALUES (:r, 'x')",
        "curadoria": "INSERT INTO legado.curadoria (registro_id, id_legado) VALUES (:r, 'x')",
        "rotulo": "INSERT INTO legado.rotulo (registro_id, id_legado, valor_bool) VALUES (:r, 'x', true)",
        "otimizacao_perfil": "INSERT INTO legado.otimizacao_perfil (registro_id, id_legado) VALUES (:r, 'x')",
        "video_internet": "INSERT INTO legado.video_internet (registro_id, id_legado) VALUES (:r, 'x')",
    }
    for table, sql in typed.items():
        conn.execute(text(sql), {"r": registro})
        _rejects(
            conn,
            f"UPDATE legado.{table} SET id_legado = 'y' WHERE registro_id = :r",
            f"legado.{table} não aceita UPDATE",
            r=registro,
        )
    _rejects(
        conn,
        "UPDATE legado.registro_legado SET dado_pessoal = true WHERE id = :r",
        "legado.registro_legado não aceita UPDATE",
        r=registro,
    )
    # K1 (F05-05): DELETE só no rollback do próprio lote; TRUNCATE nunca.
    delete = "DELETE FROM legado.registro_legado WHERE lote_id = :l"
    _rejects(conn, delete, "só aceita DELETE no rollback do próprio lote", l=lote)
    for table in typed:
        _rejects(conn, f"DELETE FROM legado.{table}", f"legado.{table} só aceita DELETE no rollback de um lote")
        _rejects(conn, f"TRUNCATE legado.{table} CASCADE", f"legado.{table} não aceita TRUNCATE")
    _rejects(conn, "TRUNCATE legado.registro_legado CASCADE", "legado.registro_legado não aceita TRUNCATE")
    with conn.begin_nested():
        conn.execute(text("SELECT set_config('senpai.reverter_lote', :o, true)"), {"o": str(_lote(conn))})
        _rejects(conn, delete, "só aceita DELETE no rollback do próprio lote", l=lote)
    # Rollback por lote: declarado o lote, apagar os registros leva junto as linhas tipadas.
    conn.execute(text("SELECT set_config('senpai.reverter_lote', :l, true)"), {"l": str(lote)})
    conn.execute(text(delete), {"l": lote})
    for table in typed:
        assert _one(conn, f"SELECT count(*) FROM legado.{table}") == 0


def test_current_configuration_view(conn: Connection) -> None:
    old, new, failed = _lote(conn), _lote(conn), _lote(conn, "falhou")
    conn.execute(
        text("UPDATE legado.lote_importacao SET iniciado_em = now() - interval '1 day' WHERE id = :i"), {"i": old}
    )
    _registro(conn, old, arquivo="config/settings.json", posicao="$", sha=H1, original={"versao": 1})
    _registro(conn, new, arquivo="config/settings.json", posicao="$", sha=H2, original={"versao": 2})
    _registro(conn, failed, arquivo="config/exercise_catalog.json", posicao="$", sha=H1)
    _registro(conn, new, arquivo="data/feedback_dataset.json", posicao="0", sha=H1)
    rows = conn.execute(text("SELECT arquivo, sha256, documento, lote_id FROM legado.configuracao_vigente")).all()
    # Só a versão mais nova de cada arquivo de config/, e só de lotes concluídos.
    assert [tuple(row) for row in rows] == [("config/settings.json", H2, {"versao": 2}, new)]
