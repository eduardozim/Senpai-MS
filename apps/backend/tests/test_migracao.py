"""Migrações: upgrade, `alembic check`, downgrade e upgrade de novo, num banco temporário (I6)."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from senpai_backend.dojos.permissoes import DO_PAPEL
from senpai_backend.models import SCHEMAS

pytestmark = pytest.mark.postgres


def _schemas(engine: Engine) -> set[str]:
    return set(inspect(engine).get_schema_names()) & set(SCHEMAS)


def _version(engine: Engine) -> list[str]:
    with engine.connect() as conn:
        return [row[0] for row in conn.execute(text("SELECT version_num FROM alembic_version"))]


def test_upgrade_check_downgrade_upgrade(temp_engine: Engine, alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    assert _schemas(temp_engine) == {"app", "legado"}
    assert len(_version(temp_engine)) == 1

    # Modelos e migração descrevem o mesmo esquema: o autogenerate não encontra diferença.
    command.check(alembic_config)

    # Rollback do esquema: nada sobra nos schemas do SenpAI.
    command.downgrade(alembic_config, "base")
    temp_engine.dispose()
    assert _schemas(temp_engine) == set()
    assert _version(temp_engine) == []

    # E o upgrade funciona de novo depois do downgrade.
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    assert _schemas(temp_engine) == {"app", "legado"}
    command.check(alembic_config)


def test_rollback_guard_downgrade_keeps_data(temp_engine: Engine, alembic_config: Config) -> None:
    """A revisão da K1 (F05-05) sai e volta sem tocar nos dados; sem ela, o DELETE deixa de ser recusado."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        lote = conn.execute(
            text(
                "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, situacao) "
                "VALUES ('real', 'x', '{}'::jsonb, 'concluido') RETURNING id"
            )
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO legado.registro_legado (lote_id, dojo_id, arquivo, posicao, sha256, original, origem, "
                "licenca, bloqueado_treino, dado_pessoal) SELECT :l, id, 'data/a.json', '$', repeat('a', 64), "
                "'{}'::jsonb, 'legado', 'interna_legado', true, false FROM app.dojo"
            ),
            {"l": lote},
        )

    command.downgrade(alembic_config, "d47c711ce662")
    temp_engine.dispose()
    assert _version(temp_engine) == ["d47c711ce662"]
    with temp_engine.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM legado.registro_legado")).scalar_one() == 1
        triggers = conn.execute(
            text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'so_rollback_%' OR tgname LIKE 'recusa_truncate_%'")
        ).scalar_one()
        assert triggers == 1  # só o da auditoria, da revisão inicial

    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    with (
        pytest.raises(IntegrityError, match="só aceita DELETE no rollback do próprio lote"),
        temp_engine.begin() as conn,
    ):
        conn.execute(text("DELETE FROM legado.registro_legado"))
    command.downgrade(alembic_config, "base")


def test_suspension_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com suspensão registrada, o downgrade da F06-08b recusa; sem ela, sai e volta (F06-08b, #126; V3)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        usuario = conn.execute(
            text(
                "INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('x@example.invalid', 'x', '1990-01-01') RETURNING id"
            )
        ).scalar_one()
        conn.execute(text("INSERT INTO app.suspensao (usuario_id, motivo) VALUES (:u, 'seguranca')"), {"u": usuario})
    with pytest.raises(Exception, match="há suspensões registradas"):
        command.downgrade(alembic_config, "7c2e4a9b1d60")
    temp_engine.dispose()
    assert _version(temp_engine) == ["9d4b2f7a6c18"]

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.suspensao"))
    command.downgrade(alembic_config, "7c2e4a9b1d60")
    temp_engine.dispose()
    assert _version(temp_engine) == ["7c2e4a9b1d60"]
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")


def test_preparacao_ia_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com foto ou tarefa de IA, o downgrade da A3 + A4 recusa; sem elas, sai e volta (Senpai_Mobile_Android#3)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        usuario = conn.execute(
            text(
                "INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('x@example.invalid', 'x', '1990-01-01') RETURNING id"
            )
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO app.tarefa (solicitante_id, titular_id, tipo, chave_idempotencia, pedido_sha256, "
                "parametros) VALUES (:u, :u, 'ia-ficha', 'c1', :h, '{}')"
            ),
            {"u": usuario, "h": "0" * 64},
        )
    with pytest.raises(Exception, match="há tarefas de IA ou fotos"):
        command.downgrade(alembic_config, "4e8a1c7d2b95")
    temp_engine.dispose()

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.tarefa"))
        conn.execute(
            text(
                "INSERT INTO app.preparacao_foto (usuario_id, sha256, tamanho_bytes, tipo_midia) "
                "VALUES (:u, :h, 10, 'image/png')"
            ),
            {"u": usuario, "h": "0" * 64},
        )
    with pytest.raises(Exception, match="há tarefas de IA ou fotos"):
        command.downgrade(alembic_config, "4e8a1c7d2b95")
    temp_engine.dispose()

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.preparacao_foto"))
    command.downgrade(alembic_config, "4e8a1c7d2b95")
    temp_engine.dispose()
    assert _version(temp_engine) == ["4e8a1c7d2b95"]
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")


def test_preparacao_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com backup ou consentimento pessoal, o downgrade da A2 recusa; sem eles, sai e volta (A2, Senpai_Mobile_Android#2)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        usuario = conn.execute(
            text(
                "INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('x@example.invalid', 'x', '1990-01-01') RETURNING id"
            )
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO app.consentimento (titular_id, finalidade, versao_termo, concedido_em) "
                "VALUES (:u, 'preparacao-ia', 'v1', now())"
            ),
            {"u": usuario},
        )
    with pytest.raises(Exception, match="há backups ou consentimentos pessoais"):
        command.downgrade(alembic_config, "9d4b2f7a6c18")
    temp_engine.dispose()
    assert _version(temp_engine) == ["4e8a1c7d2b95"]

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.consentimento"))
        conn.execute(
            text(
                "INSERT INTO app.preparacao_backup (usuario_id, versao, documento, tamanho_bytes, sha256, "
                "atualizado_em) VALUES (:u, 1, '{}', 2, :h, now())"
            ),
            {"u": usuario, "h": "0" * 64},
        )
    with pytest.raises(Exception, match="há backups ou consentimentos pessoais"):
        command.downgrade(alembic_config, "9d4b2f7a6c18")
    temp_engine.dispose()

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.preparacao_backup"))
    command.downgrade(alembic_config, "9d4b2f7a6c18")
    temp_engine.dispose()
    assert _version(temp_engine) == ["9d4b2f7a6c18"]
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")


def test_graduacao_conversao_e_downgrade(temp_engine: Engine, alembic_config: Config) -> None:
    """Textos livres reconhecíveis viram código; o resto fica nulo; o downgrade devolve o nome (#173; ADR 0014)."""
    command.upgrade(alembic_config, "8c2e5a1f9d34")
    casos = {
        "3º Dan": "dan3",
        " 10 DAN ": "dan10",
        "1o dan": "dan1",
        "2ª  Dan": "dan2",
        "6° kyu": "kyu6",
        "1 Kyu": "kyu1",
        "Sem Graduação": "sem",
        "dan4": "dan4",
        "11º dan": None,
        "7º kyu": None,
        "0 dan": None,
        "faixa preta": None,
        "": None,
    }
    with temp_engine.begin() as conn:
        for n, texto in enumerate(casos):
            conn.execute(
                text(
                    "INSERT INTO app.usuario (email, nome, data_nascimento, graduacao) "
                    "VALUES (:e, 'x', '1990-01-01', :g)"
                ),
                {"e": f"g{n}@example.invalid", "g": texto},
            )
    command.upgrade(alembic_config, "a24af0487aef")
    with temp_engine.begin() as conn:
        lidos = {email: g for email, g in conn.execute(text("SELECT email, graduacao FROM app.usuario"))}
        assert lidos == {f"g{n}@example.invalid": codigo for n, codigo in enumerate(casos.values())}
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.execute(text("UPDATE app.usuario SET graduacao = '3º Dan'"))

    command.downgrade(alembic_config, "8c2e5a1f9d34")
    temp_engine.dispose()
    with temp_engine.begin() as conn:
        nomes = {g for (g,) in conn.execute(text("SELECT graduacao FROM app.usuario"))}
    assert nomes == {"3º Dan", "10º Dan", "1º Dan", "2º Dan", "6º Kyu", "1º Kyu", "Sem graduação", "4º Dan", None}
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")


def test_analise_fundida_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com análise fundida ou tarefa de fusão, o downgrade da F08-05a recusa; sem elas, sai e volta (#219, #221)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        dojo = conn.execute(text("INSERT INTO app.dojo (nome, tipo) VALUES ('d', 'real') RETURNING id")).scalar_one()
        sessao = conn.execute(
            text("INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'luta') RETURNING id"), {"d": dojo}
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO app.analise (dojo_id, sessao_id, esquema, documento) "
                "VALUES (:d, :s, 'fused-match-analysis.v1', '{}')"
            ),
            {"d": dojo, "s": sessao},
        )
    with pytest.raises(Exception, match="há análises fundidas"):
        command.downgrade(alembic_config, "7f3a9c2e5b18")
    temp_engine.dispose()

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.analise"))
        usuario = conn.execute(
            text(
                "INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('x@example.invalid', 'x', '1990-01-01') RETURNING id"
            )
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO app.tarefa (dojo_id, solicitante_id, tipo, chave_idempotencia, pedido_sha256, "
                "parametros) VALUES (:d, :u, 'analise', 'c1', :h, '{\"fundida\": true}')"
            ),
            {"d": dojo, "u": usuario, "h": "0" * 64},
        )
    with pytest.raises(Exception, match="há análises fundidas"):
        command.downgrade(alembic_config, "7f3a9c2e5b18")
    temp_engine.dispose()

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.tarefa"))
    command.downgrade(alembic_config, "7f3a9c2e5b18")
    temp_engine.dispose()
    assert _version(temp_engine) == ["7f3a9c2e5b18"]
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")


def test_transmissao_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com transmissão ao vivo, o downgrade da F08-06a recusa; sem ela, sai e volta (#223)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        dojo = conn.execute(text("INSERT INTO app.dojo (nome, tipo) VALUES ('d', 'real') RETURNING id")).scalar_one()
        usuario = conn.execute(
            text(
                "INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('x@example.invalid', 'x', '1990-01-01') RETURNING id"
            )
        ).scalar_one()
        sessao = conn.execute(
            text("INSERT INTO app.sessao_analise (dojo_id, tipo, criada_por) VALUES (:d, 'luta', :u) RETURNING id"),
            {"d": dojo, "u": usuario},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO app.transmissao (dojo_id, sessao_id, criada_por, atualizada_em) VALUES (:d, :s, :u, now())"
            ),
            {"d": dojo, "s": sessao, "u": usuario},
        )
    with pytest.raises(Exception, match="há transmissões ao vivo"):
        command.downgrade(alembic_config, "9b4d2f6e8a31")
    temp_engine.dispose()

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.transmissao"))
    command.downgrade(alembic_config, "9b4d2f6e8a31")
    temp_engine.dispose()
    assert _version(temp_engine) == ["9b4d2f6e8a31"]
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")


def test_auditoria_da_plataforma_ida_e_volta(temp_engine: Engine, alembic_config: Config) -> None:
    """A função e o índice da auditoria saem e voltam sem tocar nos registros (#281, etapa 3)."""

    def estado() -> tuple[int, int, int]:
        with temp_engine.connect() as conn:
            linha = conn.execute(
                text(
                    "SELECT (SELECT count(*) FROM pg_proc WHERE proname = 'auditoria_da_plataforma'), "
                    "(SELECT count(*) FROM pg_indexes WHERE indexname = 'ix_auditoria_em'), "
                    "(SELECT count(*) FROM app.auditoria WHERE acao = 'teste.ida_e_volta')"
                )
            ).one()
        return (linha[0], linha[1], linha[2])

    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        conn.execute(text("INSERT INTO app.auditoria (acao) VALUES ('teste.ida_e_volta')"))
    assert estado() == (1, 1, 1)
    command.downgrade(alembic_config, "e3b7c5a90d42")
    temp_engine.dispose()
    assert estado() == (0, 0, 1)
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    assert estado() == (1, 1, 1)


def test_celular_confiavel_ida_e_volta(temp_engine: Engine, alembic_config: Config) -> None:
    """A tabela, as colunas da sessão e as linhas da exclusão saem e voltam; as sessões ficam (#287)."""

    def estado() -> tuple[bool, int, bool, int]:
        with temp_engine.connect() as conn:
            linha = conn.execute(
                text(
                    "SELECT to_regclass('app.celular_confiavel') IS NOT NULL, "
                    "(SELECT count(*) FROM information_schema.columns WHERE table_schema = 'app' "
                    " AND table_name = 'sessao_usuario' "
                    " AND column_name IN ('fator', 'celular_id', 'desafio', 'desafio_expira_em')), "
                    "(SELECT prosrc LIKE '%celular_confiavel%' FROM pg_proc WHERE proname = 'excluir_titular'), "
                    "(SELECT count(*) FROM app.sessao_usuario)"
                )
            ).one()
        return (linha[0], linha[1], linha[2], linha[3])

    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        conn.execute(
            text(
                "WITH u AS (INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('a@example.org', 'A', '1990-01-01') RETURNING id), "
                "c AS (INSERT INTO app.celular_confiavel (usuario_id, nome, chave_publica, expira_em) "
                "SELECT id, 'Moto', decode(repeat('00', 91), 'hex'), now() FROM u RETURNING id, usuario_id) "
                "INSERT INTO app.sessao_usuario (usuario_id, token_sha256, estado, ultimo_uso_em, "
                "expira_em, fator, celular_id) "
                "SELECT usuario_id, repeat('a', 64), 'ativa', now(), now(), 'celular', id FROM c"
            )
        )
    assert estado() == (True, 4, True, 1)
    command.downgrade(alembic_config, "a6d1f8c37e25")
    temp_engine.dispose()
    assert estado() == (False, 0, False, 1)
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    assert estado() == (True, 4, True, 1)


def test_perfis_de_acesso_ida_e_volta(temp_engine: Engine, alembic_config: Config) -> None:
    """Começa com tudo ligado, igual ao teto do código; com algo desligado, o downgrade recusa (#281, etapa 4b)."""

    def ligadas() -> dict[str, set[str]]:
        perfis: dict[str, set[str]] = {}
        with temp_engine.connect() as conn:
            for papel, permissao in conn.execute(
                text(
                    "SELECT p.papel_base, m.permissao FROM app.perfil_acesso p "
                    "JOIN app.perfil_permissao m ON m.perfil_id = p.id WHERE p.sistema AND m.ligada"
                )
            ):
                perfis.setdefault(papel, set()).add(permissao)
        return perfis

    def ligar(valor: bool) -> None:
        with temp_engine.begin() as conn:
            conn.execute(text("UPDATE app.perfil_permissao SET ligada = :v WHERE permissao = 'convidar'"), {"v": valor})

    completo = {papel: set(p) for papel, p in DO_PAPEL.items() if p}
    command.upgrade(alembic_config, "head")
    assert ligadas() == completo
    ligar(False)
    with pytest.raises(DBAPIError, match="permissões desligadas"):
        command.downgrade(alembic_config, "c4e8b2d95f17")
    temp_engine.dispose()
    ligar(True)
    command.downgrade(alembic_config, "c4e8b2d95f17")
    temp_engine.dispose()
    with temp_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('app.perfil_acesso')")).scalar_one() is None
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    assert ligadas() == completo


def test_perfis_criados_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com um perfil criado, mesmo excluído, o downgrade recusa; sem ele, sai e volta (#281, etapa 4c)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO app.perfil_acesso (nome, papel_base, arquivado_em) VALUES ('x', 'gestor', now())")
        )
    with pytest.raises(DBAPIError, match="perfis criados pelo administrador"):
        command.downgrade(alembic_config, "d3a9f6b27c14")
    temp_engine.dispose()
    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.perfil_acesso WHERE NOT sistema"))
    command.downgrade(alembic_config, "d3a9f6b27c14")
    temp_engine.dispose()
    with temp_engine.connect() as conn:
        for funcao in ("unico_gestor", "auditoria_da_plataforma"):
            corpo = conn.execute(text("SELECT prosrc FROM pg_proc WHERE proname = :f"), {"f": funcao}).scalar_one()
            assert "perfil" not in corpo
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()


def test_laboratorio_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com fontes no laboratório, o downgrade da F09-02 recusa; sem elas, sai e volta (#278)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        conn.execute(
            text(
                "WITH u AS (INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('x@example.invalid', 'x', '1990-01-01') RETURNING id) "
                "INSERT INTO app.lab_fonte (tipo, nome, criada_por) SELECT 'propria', 'x', id FROM u"
            )
        )
    with pytest.raises(Exception, match="há fontes no laboratório"):
        command.downgrade(alembic_config, "4c7a2e9d1b58")
    temp_engine.dispose()

    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.lab_fonte"))
    command.downgrade(alembic_config, "4c7a2e9d1b58")
    temp_engine.dispose()
    assert _version(temp_engine) == ["4c7a2e9d1b58"]
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")


def test_extracao_do_laboratorio_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com extrações ou vídeos marcados, o downgrade da F09-03 recusa; sem eles, sai e volta com o vídeo (#299)."""

    def executar(*comandos: str) -> None:
        with temp_engine.begin() as conn:
            for comando in comandos:
                conn.execute(text(comando))

    def recusa() -> None:
        with pytest.raises(DBAPIError, match="há extrações ou vídeos marcados"):
            command.downgrade(alembic_config, "f1c8a47d3e90")
        temp_engine.dispose()

    command.upgrade(alembic_config, "head")
    executar(
        "INSERT INTO app.usuario (email, nome, data_nascimento) VALUES ('x@example.invalid', 'x', '1990-01-01')",
        "INSERT INTO app.lab_fonte (tipo, nome, criada_por) SELECT 'propria', 'x', id FROM app.usuario",
        "INSERT INTO app.lab_video (fonte_id, sha256, tamanho_bytes, finalidade, criado_por) "
        "SELECT id, repeat('a', 64), 1, 'treino', criada_por FROM app.lab_fonte",
        "INSERT INTO app.lab_extracao (video_id, iniciada_por, atualizada_em) "
        "SELECT id, criado_por, now() FROM app.lab_video",
    )
    recusa()
    executar(
        "DELETE FROM app.lab_extracao",
        "UPDATE app.lab_video SET nao_serve_motivo = 'outro', nao_serve_em = now(), nao_serve_por = criado_por",
    )
    recusa()
    executar("UPDATE app.lab_video SET nao_serve_motivo = NULL, nao_serve_em = NULL, nao_serve_por = NULL")
    command.downgrade(alembic_config, "f1c8a47d3e90")
    temp_engine.dispose()
    with temp_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('app.lab_extracao')")).scalar_one() is None
        assert conn.execute(text("SELECT count(*) FROM app.lab_video")).scalar_one() == 1
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    assert _version(temp_engine) == ["b6d2f9c4a718"]


def test_corrigir_fonte_sai_e_volta_sem_mudar_dados(temp_engine: Engine, alembic_config: Config) -> None:
    """A revisão só dá permissões: o downgrade as tira, e a fonte fica (#299, CA1 e CA2)."""
    pode = text(
        "SELECT has_column_privilege('senpai_app', 'app.lab_fonte', 'nome', 'UPDATE'), "
        "has_column_privilege('senpai_app', 'app.lab_fonte', 'tipo', 'UPDATE'), "
        "has_table_privilege('senpai_app', 'app.lab_fonte', 'DELETE'), "
        "has_table_privilege('senpai_app', 'app.lab_licenca', 'DELETE'), "
        "has_table_privilege('senpai_app', 'app.lab_video', 'DELETE'), "
        "(SELECT count(*) FROM app.lab_fonte WHERE nome = 'corrigir')"
    )
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        conn.execute(
            text(
                "WITH u AS (INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('corrigir@example.invalid', 'x', '1990-01-01') RETURNING id) "
                "INSERT INTO app.lab_fonte (tipo, nome, criada_por) SELECT 'propria', 'corrigir', id FROM u"
            )
        )
        assert tuple(conn.execute(pode).one()) == (True, False, True, True, False, 1)
    command.downgrade(alembic_config, "a7d4e1c95b36")
    temp_engine.dispose()
    with temp_engine.connect() as conn:
        assert tuple(conn.execute(pode).one()) == (False, False, False, False, False, 1)
    command.upgrade(alembic_config, "head")


def test_busca_do_laboratorio_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com canais, o downgrade da busca recusa; sem eles, sai e volta (F09 entrega 2, #299)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        conn.execute(text("INSERT INTO app.lab_canal (apelido, nome) VALUES ('@ficticio', '@ficticio')"))
    with pytest.raises(DBAPIError, match="há canais no laboratório"):
        command.downgrade(alembic_config, "b2f6d8a41e73")
    temp_engine.dispose()
    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.lab_canal"))
    command.downgrade(alembic_config, "b2f6d8a41e73")
    temp_engine.dispose()
    with temp_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('app.lab_busca')")).scalar_one() is None
        assert conn.execute(text("SELECT to_regprocedure('app.coletor_da_chave(text)')")).scalar_one() is None
    command.upgrade(alembic_config, "head")


def test_lutadores_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com lutadores marcados, o downgrade recusa; sem eles, sai e volta, e a extração fica (F09 entrega 3, #310)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        extracoes = conn.execute(text("SELECT count(*) FROM app.lab_extracao")).scalar_one()
        conn.execute(
            text(
                "WITH u AS (INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('lutadores@example.invalid', 'x', '1990-01-01') RETURNING id), "
                "f AS (INSERT INTO app.lab_fonte (tipo, nome, criada_por) SELECT 'propria', 'x', id FROM u "
                "RETURNING id, criada_por), "
                "v AS (INSERT INTO app.lab_video (fonte_id, sha256, tamanho_bytes, finalidade, criado_por) "
                "SELECT id, repeat('c', 64), 1, 'treino', criada_por FROM f RETURNING id, criado_por), "
                "e AS (INSERT INTO app.lab_extracao (video_id, iniciada_por, atualizada_em) "
                "SELECT id, criado_por, now() FROM v RETURNING id) "
                "INSERT INTO app.lab_acompanhamento (extracao_id, trechos, atualizado_em) SELECT id, '[]', now() FROM e"
            )
        )
    with pytest.raises(DBAPIError, match="há lutadores marcados"):
        command.downgrade(alembic_config, "c5a9e2f47b16")
    temp_engine.dispose()
    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.lab_acompanhamento"))
    command.downgrade(alembic_config, "c5a9e2f47b16")
    temp_engine.dispose()
    with temp_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('app.lab_sugestao')")).scalar_one() is None
        assert conn.execute(text("SELECT count(*) FROM app.lab_extracao")).scalar_one() == extracoes + 1
    command.upgrade(alembic_config, "head")


def test_curadoria_downgrade_guard(temp_engine: Engine, alembic_config: Config) -> None:
    """Com respostas, o downgrade recusa; sem elas, sai e volta (3b-1, #322). O evento apagado leva a resposta (LT9)."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        conn.execute(
            text(
                "WITH u AS (INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('curadoria@example.invalid', 'x', '1990-01-01') RETURNING id), "
                "d AS (INSERT INTO app.dojo (nome, tipo) VALUES ('Curadoria', 'real') RETURNING id), "
                "s AS (INSERT INTO app.sessao_analise (dojo_id, tipo) SELECT id, 'luta' FROM d RETURNING id, dojo_id), "
                "a AS (INSERT INTO app.analise (dojo_id, sessao_id, esquema, documento) "
                "SELECT dojo_id, id, 'match-analysis.v1', '{}' FROM s RETURNING id, dojo_id), "
                "e AS (INSERT INTO app.evento (dojo_id, analise_id, tipo, dados) "
                "SELECT dojo_id, id, 'golpe', '{}' FROM a RETURNING id) "
                "INSERT INTO app.lab_resposta (evento_id, impacto_ms, resposta, revisor_id) "
                "SELECT e.id, 1, 'descartar', u.id FROM e, u"
            )
        )
    with pytest.raises(DBAPIError, match="há respostas da curadoria"):
        command.downgrade(alembic_config, "e7c1a94b2d60")
    temp_engine.dispose()
    with pytest.raises(DBAPIError), temp_engine.begin() as conn:
        conn.execute(text("UPDATE app.lab_resposta SET resposta = 'nao-golpe'"))
    with temp_engine.begin() as conn:
        conn.execute(text("DELETE FROM app.evento WHERE id IN (SELECT evento_id FROM app.lab_resposta)"))
        assert conn.execute(text("SELECT count(*) FROM app.lab_resposta")).scalar_one() == 0
    command.downgrade(alembic_config, "e7c1a94b2d60")
    temp_engine.dispose()
    with temp_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('app.lab_resposta')")).scalar_one() is None
        assert conn.execute(text("SELECT to_regclass('app.lab_sugestao')")).scalar_one() is not None
    command.upgrade(alembic_config, "head")


def test_validade_do_mfa_ida_e_volta(temp_engine: Engine, alembic_config: Config) -> None:
    """Começa em 24 horas; o downgrade tira as tabelas e as linhas da exclusão, e a sessão fica (#316)."""

    def estado() -> tuple[bool, bool, int]:
        with temp_engine.connect() as conn:
            linha = conn.execute(
                text(
                    "SELECT to_regclass('app.navegador_confirmado') IS NOT NULL "
                    "AND to_regclass('app.ajuste_identidade') IS NOT NULL, "
                    "(SELECT prosrc LIKE '%navegador_confirmado%' FROM pg_proc WHERE proname = 'excluir_titular'), "
                    "(SELECT count(*) FROM app.sessao_usuario WHERE token_sha256 = repeat('b', 64))"
                )
            ).one()
        return (linha[0], linha[1], linha[2])

    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        assert conn.execute(text("SELECT id, validade_mfa_h, alterado_em FROM app.ajuste_identidade")).all() == [
            (1, 24, None)
        ]
        conn.execute(
            text(
                "WITH u AS (INSERT INTO app.usuario (email, nome, data_nascimento) "
                "VALUES ('navegador@example.invalid', 'x', '1990-01-01') RETURNING id) "
                "INSERT INTO app.sessao_usuario (usuario_id, token_sha256, estado, ultimo_uso_em, expira_em, fator) "
                "SELECT id, repeat('b', 64), 'ativa', now(), now(), 'navegador' FROM u"
            )
        )
    assert estado() == (True, True, 1)
    command.downgrade(alembic_config, "d8b3f6a05c27")
    temp_engine.dispose()
    assert estado() == (False, False, 1)
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    assert estado() == (True, True, 1)
