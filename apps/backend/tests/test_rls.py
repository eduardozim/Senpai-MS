"""RLS e permissões do `senpai_app` no PostgreSQL (F06-04, #110; decisões N3, Q2 a Q4).

Os dados são gravados com o dono; as consultas, com o papel de teste da aplicação, membro do `senpai_app`. Cada
teste usa um banco novo, clonado do modelo migrado.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import pytest
from conftest import como_app
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from senpai_backend.models.dominio import LEGACY_DOJO_ID

pytestmark = pytest.mark.postgres

TABELAS_VISIVEIS = ("dojo", "vinculo_dojo", "sessao_analise", "auditoria", "convite")


def _resumo(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


@dataclass
class Base:
    dono: Engine
    app: Engine
    a: uuid.UUID
    b: uuid.UUID
    u1: uuid.UUID
    u2: uuid.UUID

    @contextmanager
    def como(self, usuario: uuid.UUID | None = None, dojo: uuid.UUID | None = None) -> Iterator[Connection]:
        """Uma transação do `senpai_app` com o contexto declarado, como a API faz; desfeita no fim."""
        with self.app.connect() as conn, conn.begin() as transacao:
            conn.execute(
                text("SELECT set_config('senpai.usuario_id', :u, true), set_config('senpai.dojo_id', :d, true)"),
                {"u": "" if usuario is None else str(usuario), "d": "" if dojo is None else str(dojo)},
            )
            yield conn
            transacao.rollback()

    def contagens(self, conn: Connection) -> dict[str, int]:
        return {t: conn.execute(text(f"SELECT count(*) FROM app.{t}")).scalar_one() for t in TABELAS_VISIVEIS}


def _um(conn: Connection, sql: str, **params: object) -> uuid.UUID:
    valor = conn.execute(text(sql), params).scalar_one()
    assert isinstance(valor, uuid.UUID)
    return valor


@pytest.fixture
def base(legado_engine: Engine, papel_app: tuple[str, str]) -> Iterator[Base]:
    with legado_engine.begin() as conn:
        a = _um(conn, "INSERT INTO app.dojo (nome, tipo) VALUES ('A', 'real') RETURNING id")
        b = _um(conn, "INSERT INTO app.dojo (nome, tipo) VALUES ('B', 'real') RETURNING id")
        usuario = (
            "INSERT INTO app.usuario (email, nome, data_nascimento, situacao) "
            "VALUES (:e, 'Pessoa', '1990-01-01', 'ativa') RETURNING id"
        )
        u1 = _um(conn, usuario, e="u1@example.invalid")
        u2 = _um(conn, usuario, e="u2@example.invalid")
        vinculo = "INSERT INTO app.vinculo_dojo (usuario_id, dojo_id, papel, situacao) VALUES (:u, :d, :p, 'ativo')"
        conn.execute(text(vinculo), {"u": u1, "d": a, "p": "kendoca"})
        conn.execute(text(vinculo), {"u": u2, "d": b, "p": "gestor"})
        for dojo in (a, b, LEGACY_DOJO_ID):
            conn.execute(text("INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'luta')"), {"d": dojo})
            conn.execute(
                text(
                    "INSERT INTO app.convite (dojo_id, email, papel, token_sha256, criado_por, expira_em) "
                    "VALUES (:d, 'x@example.invalid', 'kendoca', :h, :u, now() + interval '1 day')"
                ),
                {"d": dojo, "h": _resumo(str(dojo)), "u": u1},
            )
        for dojo in (a, b, None):
            conn.execute(text("INSERT INTO app.auditoria (dojo_id, acao) VALUES (:d, 'teste')"), {"d": dojo})
    app = create_engine(como_app(legado_engine.url, papel_app))
    try:
        yield Base(legado_engine, app, a, b, u1, u2)
    finally:
        app.dispose()


def _recusa(
    conn: Connection, sql: str, trecho: str, erro: type[DBAPIError] = ProgrammingError, **params: object
) -> None:
    with pytest.raises(erro, match=trecho), conn.begin_nested():
        conn.execute(text(sql), params)


def test_sem_contexto_nada_aparece(base: Base) -> None:
    with base.como() as conn:
        assert base.contagens(conn) == dict.fromkeys(TABELAS_VISIVEIS, 0)


def test_contexto_do_dojo_mostra_so_o_dojo(base: Base) -> None:
    with base.como(dojo=base.a) as conn:
        assert base.contagens(conn) == dict.fromkeys(TABELAS_VISIVEIS, 1)
        ids = {r for (r,) in conn.execute(text("SELECT dojo_id FROM app.sessao_analise"))}
        assert ids == {base.a}
        assert conn.execute(text("SELECT id FROM app.dojo")).scalar_one() == base.a


def test_usuario_ve_os_proprios_vinculos_e_dojos(base: Base) -> None:
    with base.como(usuario=base.u1) as conn:
        assert conn.execute(text("SELECT dojo_id FROM app.vinculo_dojo")).scalar_one() == base.a
        assert conn.execute(text("SELECT id FROM app.dojo")).scalar_one() == base.a
        # Os próprios vínculos não abrem o conteúdo do dojo.
        assert conn.execute(text("SELECT count(*) FROM app.sessao_analise")).scalar_one() == 0
    # Vínculo encerrado não mostra o dojo.
    with base.dono.begin() as conn:
        conn.execute(
            text("UPDATE app.vinculo_dojo SET situacao = 'encerrado', encerrado_em = now() WHERE dojo_id = :a"),
            {"a": base.a},
        )
    with base.como(usuario=base.u1) as conn:
        assert conn.execute(text("SELECT count(*) FROM app.dojo")).scalar_one() == 0


def test_gravar_em_outro_dojo_falha(base: Base) -> None:
    rls = "row-level security"
    with base.como(usuario=base.u1, dojo=base.a) as conn:
        conn.execute(text("INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'treino')"), {"d": base.a})
        _recusa(conn, "INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'treino')", rls, d=base.b)
        _recusa(conn, "UPDATE app.sessao_analise SET dojo_id = :d", rls, d=base.b)
        assert (
            conn.execute(
                text("UPDATE app.sessao_analise SET tipo = 'treino' WHERE dojo_id = :d"), {"d": base.b}
            ).rowcount
            == 0
        )
        _recusa(conn, "INSERT INTO app.auditoria (dojo_id, acao) VALUES (:d, 'x')", rls, d=base.b)
        conn.execute(text("INSERT INTO app.auditoria (dojo_id, acao) VALUES (NULL, 'x')"))
        _recusa(
            conn,
            "INSERT INTO app.vinculo_dojo (usuario_id, dojo_id, papel, situacao) VALUES (:u, :d, 'professor', 'ativo')",
            rls,
            u=base.u1,
            d=base.b,
        )
        # A auditoria aceita a linha sem dojo, mas não a mostra.
        assert conn.execute(text("SELECT count(*) FROM app.auditoria WHERE dojo_id IS NULL")).scalar_one() == 0


def test_dojo_do_legado_fica_fechado(base: Base) -> None:
    with base.como(dojo=LEGACY_DOJO_ID) as conn:
        assert base.contagens(conn) == dict.fromkeys(TABELAS_VISIVEIS, 0)
        _recusa(
            conn,
            "INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES (:d, 'luta')",
            "row-level security",
            d=LEGACY_DOJO_ID,
        )
        assert conn.execute(text("SELECT app.dojo_atual()")).scalar_one() is None
        assert (
            conn.execute(text("SELECT app.dojo_do_convite(:h)"), {"h": _resumo(str(LEGACY_DOJO_ID))}).scalar() is None
        )


def test_dojo_do_convite(base: Base) -> None:
    with base.como() as conn:
        assert conn.execute(text("SELECT app.dojo_do_convite(:h)"), {"h": _resumo(str(base.a))}).scalar() == base.a
        assert conn.execute(text("SELECT app.dojo_do_convite(:h)"), {"h": _resumo("outro")}).scalar() is None
        # A função não abre o convite: sem o dojo declarado, ele continua invisível.
        assert conn.execute(text("SELECT count(*) FROM app.convite")).scalar_one() == 0


def test_dojos_do_menor(base: Base) -> None:
    """Só o responsável confirmado, com o vínculo vigente, vê os dojos do menor (F06-07c1, #118; T7)."""
    with base.dono.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO app.responsavel (menor_id, email, responsavel_id, confirmado_em) "
                "VALUES (:m, 'u2@example.invalid', :r, now())"
            ),
            {"m": base.u1, "r": base.u2},
        )
    sql = text("SELECT app.dojos_do_menor(:m)")
    with base.como(usuario=base.u2) as conn:
        assert conn.execute(sql, {"m": base.u1}).scalars().all() == [base.a]
        assert conn.execute(sql, {"m": base.u2}).scalars().all() == []
        # A função não abre os vínculos: sem o dojo declarado, os do menor continuam invisíveis.
        vinculos = text("SELECT count(*) FROM app.vinculo_dojo WHERE usuario_id = :m")
        assert conn.execute(vinculos, {"m": base.u1}).scalar_one() == 0
    with base.como(usuario=base.u1) as conn:
        assert conn.execute(sql, {"m": base.u1}).scalars().all() == []
    with base.dono.begin() as conn:
        conn.execute(text("UPDATE app.responsavel SET encerrado_em = now()"))
    with base.como(usuario=base.u2) as conn:
        assert conn.execute(sql, {"m": base.u1}).scalars().all() == []


def _tarefa_da_conta(base: Base, tipo: str, situacao: str = "pendente") -> uuid.UUID:
    with base.dono.begin() as conn:
        return _um(
            conn,
            "INSERT INTO app.tarefa (solicitante_id, titular_id, tipo, situacao, chave_idempotencia, pedido_sha256, "
            "parametros, reservada_ate, tentativas) VALUES (:u, :u, :k, :s, :c, :h, '{}', :r, :n) RETURNING id",
            u=base.u1,
            k=tipo,
            s=situacao,
            c=f"{tipo}:{uuid.uuid4()}",
            h=_resumo(tipo),
            r=None if situacao == "pendente" else "2099-01-01",
            n=0 if situacao == "pendente" else 1,
        )


def test_tarefa_da_conta_e_funcoes_da_exclusao(base: Base) -> None:
    """A tarefa sem dojo aparece só ao titular e a quem pediu; as funções da exclusão exigem o pedido em execução
    (F06-07c2, #118; T8 e T10)."""
    tarefa = _tarefa_da_conta(base, "exportacao")
    contar = text("SELECT count(*) FROM app.tarefa")
    with base.como(usuario=base.u1) as conn:
        assert conn.execute(contar).scalar_one() == 1
        assert conn.execute(text("SELECT * FROM app.dojos_do_titular()")).scalars().all() == [base.a]
        assert conn.execute(text("SELECT app.unico_gestor(:u)"), {"u": base.u1}).scalar_one() is False
    with base.como(usuario=base.u2) as conn:
        assert conn.execute(contar).scalar_one() == 0
        assert conn.execute(text("SELECT app.unico_gestor(:u)"), {"u": base.u2}).scalar_one() is True
        _recusa(conn, "SELECT app.unico_gestor(:u)", "só o titular ou o responsável", u=base.u1)
    # Nem com o dojo do titular declarado.
    with base.como(usuario=base.u2, dojo=base.a) as conn:
        assert conn.execute(contar).scalar_one() == 0
        alterar = text("UPDATE app.tarefa SET progresso = 1 WHERE id = :t")
        assert conn.execute(alterar, {"t": tarefa}).rowcount == 0
    with base.como() as conn:
        assert conn.execute(text("SELECT * FROM app.dojos_do_titular()")).scalars().all() == []

    excluir = "SELECT app.excluir_titular(:u, now())"
    arquivos = "SELECT * FROM app.arquivos_do_titular(:u)"
    # Sem pedido em execução, nem com a conta em exclusão pendente, nada acontece.
    for sql in (excluir, arquivos):
        with base.como(usuario=base.u1) as conn:
            _recusa(conn, sql, "exclusão sem pedido em execução", u=base.u1)
    with base.dono.begin() as conn:
        conn.execute(text("UPDATE app.usuario SET situacao = 'exclusao_pendente' WHERE id = :u"), {"u": base.u1})
    _tarefa_da_conta(base, "exclusao", "executando")
    # Outra pessoa declarada não exclui o titular.
    with base.como(usuario=base.u2) as conn:
        _recusa(conn, excluir, "exclusão sem pedido em execução", u=base.u1)
    with base.como(usuario=base.u1) as conn:
        assert conn.execute(text(arquivos), {"u": base.u1}).scalars().all() == []
        conn.execute(text(excluir), {"u": base.u1})
        assert conn.execute(text("SELECT situacao FROM app.usuario WHERE id = :u"), {"u": base.u1}).scalar_one() == (
            "excluida"
        )


def test_dojos_da_plataforma(base: Base) -> None:
    """Só o administrador da plataforma lista os dojos reais, com contagens e sem o legado (F06-08b, #126; V1)."""
    with base.dono.begin() as conn:
        conn.execute(text("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)"), {"u": base.u2})
        conn.execute(text("UPDATE app.dojo SET criado_em = '2026-12-01' WHERE id = :d"), {"d": base.a})
        conn.execute(text("UPDATE app.dojo SET criado_em = '2026-12-02' WHERE id = :d"), {"d": base.b})
    sql = "SELECT * FROM app.dojos_da_plataforma(:antes, :antes_id, :limite, now())"
    todos = {"antes": None, "antes_id": None, "limite": 10}
    for usuario in (base.u1, None):
        with base.como(usuario=usuario, dojo=base.a) as conn:
            _recusa(conn, sql, "só o administrador da plataforma", **todos)
    with base.como(usuario=base.u2) as conn:
        linhas = conn.execute(text(sql), todos).mappings().all()
        assert [linha["id"] for linha in linhas] == [base.b, base.a]
        a = linhas[1]
        assert (a["gestores"], a["professores"], a["kendocas"], a["convites_pendentes"]) == (0, 0, 1, 1)
        assert set(a) == {"id", "nome", "criado_em", "gestores", "professores", "kendocas", "convites_pendentes"}
        # Página seguinte: pelo último da anterior; no mesmo instante, desempata pelo id.
        pagina = conn.execute(text(sql), todos | {"limite": 1}).mappings().all()
        assert [linha["id"] for linha in pagina] == [base.b]
        seguinte = {"antes": pagina[0]["criado_em"], "antes_id": pagina[0]["id"], "limite": 1}
        assert conn.execute(text(sql), seguinte).scalars().all() == [base.a]
    with base.dono.begin() as conn:
        conn.execute(
            text("UPDATE app.dojo SET criado_em = '2026-12-02' WHERE id IN (:a, :b)"), {"a": base.a, "b": base.b}
        )
    primeiro, segundo = sorted((base.a, base.b), reverse=True)
    with base.como(usuario=base.u2) as conn:
        mesmo = {"antes": "2026-12-02", "antes_id": primeiro, "limite": 10}
        assert conn.execute(text(sql), mesmo).scalars().all() == [segundo]


def test_auditoria_da_plataforma(base: Base) -> None:
    """Só o administrador lê a trilha toda, e só pela função: a política da tabela não muda (#281, etapa 3)."""
    with base.dono.begin() as conn:
        conn.execute(text("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)"), {"u": base.u2})
    sql = "SELECT dojo_id FROM app.auditoria_da_plataforma(NULL,NULL,NULL,NULL,NULL,false,NULL,NULL,NULL,100)"
    for usuario in (base.u1, None):
        with base.como(usuario=usuario, dojo=base.a) as conn:
            _recusa(conn, sql, "só o administrador da plataforma")
    with base.como(usuario=base.u2) as conn:
        assert {base.a, base.b, None} <= set(conn.execute(text(sql)).scalars())
        assert conn.execute(text("SELECT count(*) FROM app.auditoria")).scalar_one() == 0


def test_exclusao_do_responsavel_suspende_o_menor(base: Base) -> None:
    """Excluída a conta do responsável, o menor fica sem responsável: suspenso e sem sessões; as
    suspensões do titular somem com ele (F06-08b, #126; U8 e V7)."""
    with base.dono.begin() as conn:
        menor = _um(
            conn,
            "INSERT INTO app.usuario (email, nome, data_nascimento, situacao) "
            "VALUES ('menor@example.invalid', 'Menor', '2015-01-01', 'ativa') RETURNING id",
        )
        conn.execute(
            text(
                "INSERT INTO app.responsavel (menor_id, email, responsavel_id, confirmado_em) "
                "VALUES (:m, 'u1@example.invalid', :r, now())"
            ),
            {"m": menor, "r": base.u1},
        )
        conn.execute(
            text(
                "INSERT INTO app.sessao_usuario (usuario_id, token_sha256, estado, ultimo_uso_em, expira_em) "
                "VALUES (:m, :h, 'ativa', now(), now() + interval '1 day')"
            ),
            {"m": menor, "h": _resumo("sessao-do-menor")},
        )
        conn.execute(text("INSERT INTO app.suspensao (usuario_id, motivo) VALUES (:u, 'seguranca')"), {"u": base.u1})
        conn.execute(text("UPDATE app.usuario SET situacao = 'exclusao_pendente' WHERE id = :u"), {"u": base.u1})
    _tarefa_da_conta(base, "exclusao", "executando")
    with base.como(usuario=base.u1) as conn:
        conn.execute(text("SELECT app.excluir_titular(:u, now())"), {"u": base.u1})
        # A transação do `como` é desfeita no fim: confere-se dentro dela.
        situacao = text("SELECT situacao FROM app.usuario WHERE id = :u")
        assert conn.execute(situacao, {"u": menor}).scalar_one() == "suspensa_responsavel"
        abertas = text("SELECT count(*) FROM app.sessao_usuario WHERE usuario_id = :u AND revogada_em IS NULL")
        assert conn.execute(abertas, {"u": menor}).scalar_one() == 0
        # A auditoria da conta (sem dojo) não aparece ao `senpai_app`: quem a confere é o teste da API.
        assert conn.execute(text("SELECT count(*) FROM app.suspensao")).scalar_one() == 0
        encerrado = text("SELECT encerrado_em IS NOT NULL FROM app.responsavel WHERE menor_id = :u")
        assert conn.execute(encerrado, {"u": menor}).scalar_one() is True


_PESSOAL = (
    "INSERT INTO app.consentimento (dojo_id, titular_id, finalidade, versao_termo, concedido_em) "
    "VALUES (:d, :u, :f, 'v1', now()) RETURNING id"
)
_BACKUP = (
    "INSERT INTO app.preparacao_backup (usuario_id, versao, documento, tamanho_bytes, sha256, atualizado_em) "
    "VALUES (:u, 1, '{}', 10, :h, now())"
)


def test_preparacao_pessoal(base: Base) -> None:
    """Consentimento pessoal e backup: só o próprio usuário, sem dojo; a exclusão do titular apaga (A2, Senpai_Mobile_Android#2)."""
    rls = "row-level security"
    contar = "SELECT (SELECT count(*) FROM app.consentimento), (SELECT count(*) FROM app.preparacao_backup)"
    with base.como(usuario=base.u1) as conn:
        _um(conn, _PESSOAL, d=None, u=base.u1, f="preparacao-ia")
        conn.execute(text(_BACKUP), {"u": base.u1, "h": _resumo("u1")})
        assert tuple(conn.execute(text(contar)).one()) == (1, 1)
        # Para outra pessoa, não grava.
        _recusa(conn, _PESSOAL, rls, d=None, u=base.u2, f="preparacao-ia")
        _recusa(conn, _BACKUP, rls, u=base.u2, h=_resumo("u2"))
        # As regras do banco: os de dojo exigem o dojo; um pessoal vigente por finalidade.
        _recusa(conn, _PESSOAL, "ck_consentimento_dojo", IntegrityError, d=None, u=base.u1, f="servico")
        _recusa(
            conn, _PESSOAL, "uq_consentimento_pessoal_vigente", IntegrityError, d=None, u=base.u1, f="preparacao-ia"
        )
    with base.como(usuario=base.u1, dojo=base.a) as conn:
        # O pessoal não leva dojo.
        _recusa(conn, _PESSOAL, "ck_consentimento_dojo", IntegrityError, d=base.a, u=base.u1, f="preparacao-ia")

    with base.dono.begin() as conn:
        _um(conn, _PESSOAL, d=None, u=base.u1, f="preparacao-ia")
        conn.execute(text(_BACKUP), {"u": base.u1, "h": _resumo("u1")})
    # Outra pessoa, ou ninguém declarado, não vê nem altera; nem com o dojo declarado.
    for usuario, dojo in ((base.u2, None), (None, None), (base.u2, base.a)):
        with base.como(usuario=usuario, dojo=dojo) as conn:
            assert tuple(conn.execute(text(contar)).one()) == (0, 0)
            assert conn.execute(text("UPDATE app.preparacao_backup SET versao = 9")).rowcount == 0

    # A exclusão do titular apaga o backup e o consentimento pessoal.
    with base.dono.begin() as conn:
        conn.execute(text("UPDATE app.usuario SET situacao = 'exclusao_pendente' WHERE id = :u"), {"u": base.u1})
    _tarefa_da_conta(base, "exclusao", "executando")
    with base.como(usuario=base.u1) as conn:
        assert tuple(conn.execute(text(contar)).one()) == (1, 1)
        conn.execute(text("SELECT app.excluir_titular(:u, now())"), {"u": base.u1})
        assert tuple(conn.execute(text(contar)).one()) == (0, 0)


_FOTO = (
    "INSERT INTO app.preparacao_foto (usuario_id, sha256, tamanho_bytes, tipo_midia) "
    "VALUES (:u, :h, 10, 'image/jpeg') RETURNING id"
)


def test_preparacao_ia(base: Base) -> None:
    """Fotos e tarefas de IA: só a própria pessoa; a exclusão do titular apaga (A3 + A4, Senpai_Mobile_Android#3)."""
    rls = "row-level security"
    contar = (
        "SELECT (SELECT count(*) FROM app.preparacao_foto), "
        "(SELECT count(*) FROM app.tarefa WHERE tipo IN ('ia-ficha', 'ia-leitura'))"
    )
    tarefa = (
        "INSERT INTO app.tarefa (solicitante_id, titular_id, tipo, chave_idempotencia, pedido_sha256, parametros) "
        "VALUES (:u, :u, 'ia-ficha', :c, :h, '{}') RETURNING id"
    )
    with base.como(usuario=base.u1) as conn:
        _um(conn, _FOTO, u=base.u1, h=_resumo("f1"))
        _um(conn, tarefa, u=base.u1, c="ia-1", h=_resumo("t1"))
        assert tuple(conn.execute(text(contar)).one()) == (1, 1)
        # Para outra pessoa, não grava.
        _recusa(conn, _FOTO, rls, u=base.u2, h=_resumo("f2"))
        _recusa(conn, tarefa, rls, u=base.u2, c="ia-2", h=_resumo("t2"))

    with base.dono.begin() as conn:
        _um(conn, _FOTO, u=base.u1, h=_resumo("f1"))
        _um(conn, tarefa, u=base.u1, c="ia-1", h=_resumo("t1"))
    # Outra pessoa, ou ninguém declarado, não vê nem altera; nem com o dojo declarado.
    for usuario, dojo in ((base.u2, None), (None, None), (base.u2, base.a)):
        with base.como(usuario=usuario, dojo=dojo) as conn:
            assert tuple(conn.execute(text(contar)).one()) == (0, 0)
            assert conn.execute(text("UPDATE app.preparacao_foto SET situacao = 'expirada'")).rowcount == 0
            # O teto global (A4b, #4) conta as tarefas de todos, mas a função só devolve o número.
            assert conn.execute(text("SELECT app.contar_tarefas_ia('-infinity')")).scalar_one() == 1
            assert conn.execute(text("SELECT app.contar_tarefas_ia('infinity')")).scalar_one() == 0

    # A exclusão do titular apaga as fotos e as tarefas de IA.
    with base.dono.begin() as conn:
        conn.execute(text("UPDATE app.usuario SET situacao = 'exclusao_pendente' WHERE id = :u"), {"u": base.u1})
    _tarefa_da_conta(base, "exclusao", "executando")
    with base.como(usuario=base.u1) as conn:
        assert tuple(conn.execute(text(contar)).one()) == (1, 1)
        conn.execute(text("SELECT app.excluir_titular(:u, now())"), {"u": base.u1})
        assert tuple(conn.execute(text(contar)).one()) == (0, 0)


def test_criar_dojo_so_com_o_id_declarado(base: Base) -> None:
    novo = uuid.uuid4()
    sql = "INSERT INTO app.dojo (id, nome, tipo, privado, somente_leitura) VALUES (:i, 'N', :t, true, :s)"
    with base.como(dojo=novo) as conn:
        _recusa(conn, sql, "row-level security", i=uuid.uuid4(), t="real", s=False)
        _recusa(conn, sql, "row-level security", i=novo, t="tecnico_legado", s=True)
        conn.execute(text(sql), {"i": novo, "t": "real", "s": False})
        assert conn.execute(text("SELECT id FROM app.dojo")).scalar_one() == novo
        _recusa(conn, "UPDATE app.dojo SET tipo = 'tecnico_legado', somente_leitura = true", "row-level security")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM legado.registro_legado",
        "UPDATE app.auditoria SET acao = 'x'",
        "DELETE FROM app.auditoria",
        "DELETE FROM app.dojo",
        "DELETE FROM app.vinculo_dojo",
        "DELETE FROM app.sessao_analise",
        "INSERT INTO app.administrador_plataforma (usuario_id) VALUES (gen_random_uuid())",
        (
            "INSERT INTO app.perfil_regra_versao (nome, versao, parametros, aprovador, aprovado_em) "
            "VALUES ('x', 99, '{}', 'x', '2026-12-15')"
        ),
        "CREATE TABLE app.intrusa (id int)",
        "ALTER TABLE app.dojo DISABLE ROW LEVEL SECURITY",
        "TRUNCATE app.sessao_analise",
        # F06-07a (#116): a revisão não se altera, e o compartilhamento se revoga, não se apaga.
        "UPDATE app.revisao SET notas = 'x'",
        "DELETE FROM app.compartilhamento",
        # F06-07b (#117): atividade e meta não se apagam; o parecer nem se altera.
        "DELETE FROM app.atividade",
        "DELETE FROM app.meta",
        "UPDATE app.parecer SET texto = 'x'",
        "DELETE FROM app.parecer",
        # F06-07c1 (#118): consentimento se revoga e o pedido de responsável se encerra; nenhum se apaga.
        "DELETE FROM app.consentimento",
        "DELETE FROM app.responsavel",
        # F06-07c2 (#118): a exportação vence e só a limpeza (dono) apaga o arquivo; a linha fica.
        "DELETE FROM app.exportacao",
        # F06-08b (#126): a suspensão se encerra; só a exclusão do titular (SECURITY DEFINER) a apaga.
        "DELETE FROM app.suspensao",
        # A2 (Senpai_Mobile_Android#2): o backup da preparação física só some com a exclusão do titular.
        "DELETE FROM app.preparacao_backup",
        "DELETE FROM app.preparacao_foto",
        # F09-02 (#278): o laboratório não apaga nada, e da licença e do vídeo só muda a situação.
        "DELETE FROM app.lab_video",
        "UPDATE app.lab_fonte SET tipo = 'propria'",
        "UPDATE app.lab_licenca SET permite_treino = true",
        "UPDATE app.lab_video SET sha256 = 'x'",
        # F09-03 (#299): a extração não se apaga nem muda de vídeo.
        "DELETE FROM app.lab_extracao",
        "UPDATE app.lab_extracao SET video_id = gen_random_uuid()",
        # F09 entrega 3 (#310): marcas, trilha e sugestões não se apagam; da sugestão só muda a substituição.
        "DELETE FROM app.lab_acompanhamento",
        "DELETE FROM app.lab_trilha",
        "DELETE FROM app.lab_sugestao",
        "UPDATE app.lab_sugestao SET tecnica = 'MEN'",
        # 3b-1 (#322): nenhuma resposta muda nem some.
        "UPDATE app.lab_resposta SET resposta = 'descartar'",
        "DELETE FROM app.lab_resposta",
        "UPDATE app.lab_assistido SET graduacao = 'dan8'",
        "DELETE FROM app.lab_assistido",
        "SELECT count(*) FROM legado.video_internet",
        # F09 entrega 2 (#299): a chave do coletor não se troca nem se apaga; o histórico das buscas fica.
        "UPDATE app.lab_coletor SET chave_sha256 = repeat('a', 64)",
        "UPDATE app.lab_coletor SET criada_por = gen_random_uuid()",
        "DELETE FROM app.lab_coletor",
        "DELETE FROM app.lab_busca",
        "UPDATE app.lab_candidato SET canal_id = gen_random_uuid()",
        # Etapa 4 da #281: a API não apaga perfis, não troca o papel de origem nem arquiva sem a função do banco.
        "INSERT INTO app.perfil_acesso (nome, papel_base, sistema) VALUES ('x', 'gestor', true)",
        "UPDATE app.perfil_acesso SET papel_base = 'gestor'",
        "UPDATE app.perfil_acesso SET arquivado_em = now()",
        "DELETE FROM app.perfil_acesso",
        "UPDATE app.perfil_permissao SET permissao = 'convidar'",
        "DELETE FROM app.perfil_permissao",
    ],
)
def test_senpai_app_nao_tem_essas_permissoes(base: Base, sql: str) -> None:
    with base.como(usuario=base.u1, dojo=base.a) as conn:
        _recusa(conn, sql, "permission denied|must be owner")


def test_laboratorio_so_para_o_administrador(base: Base) -> None:
    """F09-02 (#278): sem ser administrador da plataforma, as fontes nem aparecem nem entram."""
    novo = "INSERT INTO app.lab_fonte (tipo, nome, criada_por) VALUES ('propria', 'x', :u)"
    with base.dono.begin() as conn:
        conn.execute(text("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)"), {"u": base.u1})
        conn.execute(text(novo), {"u": base.u1})
    with base.como(usuario=base.u1) as conn:
        conn.execute(text(novo), {"u": base.u1})
        assert conn.execute(text("SELECT count(*) FROM app.lab_fonte")).scalar_one() == 2
        assert conn.execute(text("SELECT app.video_no_legado('ficticio001')")).scalar_one() is False
    with base.como(usuario=base.u2, dojo=base.a) as conn:
        assert conn.execute(text("SELECT count(*) FROM app.lab_fonte")).scalar_one() == 0
        # Corrigir e apagar (#299, CA5): sem erro, mas sem alcançar nenhuma linha.
        assert conn.execute(text("UPDATE app.lab_fonte SET nome = 'y'")).rowcount == 0
        assert conn.execute(text("DELETE FROM app.lab_licenca")).rowcount == 0
        assert conn.execute(text("DELETE FROM app.lab_fonte")).rowcount == 0
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(text(novo), {"u": base.u2})


def test_extracao_so_para_o_administrador(base: Base) -> None:
    """F09-03 (#299): as poses de um vídeo do laboratório não aparecem nem entram para outra conta."""
    nova = "INSERT INTO app.lab_extracao (video_id, iniciada_por, atualizada_em) VALUES (:v, :u, now())"
    with base.dono.begin() as conn:
        conn.execute(text("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)"), {"u": base.u1})
        fonte = _um(
            conn,
            "INSERT INTO app.lab_fonte (tipo, nome, criada_por) VALUES ('propria', 'x', :u) RETURNING id",
            u=base.u1,
        )
        video = _um(
            conn,
            "INSERT INTO app.lab_video (fonte_id, sha256, tamanho_bytes, finalidade, criado_por) "
            "VALUES (:f, repeat('a', 64), 1, 'treino', :u) RETURNING id",
            f=fonte,
            u=base.u1,
        )
    with base.como(usuario=base.u1) as conn:
        conn.execute(text(nova), {"v": video, "u": base.u1})
        assert conn.execute(text("SELECT count(*) FROM app.lab_extracao")).scalar_one() == 1
    with base.dono.begin() as conn:
        conn.execute(text(nova), {"v": video, "u": base.u1})
    with base.como(usuario=base.u2, dojo=base.a) as conn:
        assert conn.execute(text("SELECT count(*) FROM app.lab_extracao")).scalar_one() == 0
        assert conn.execute(text("UPDATE app.lab_extracao SET bytes = 1")).rowcount == 0
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(text(nova), {"v": video, "u": base.u2})


def test_busca_so_para_o_administrador(base: Base) -> None:
    """F09 entrega 2 (#299): canais, chave e conta de download não aparecem nem entram para outra conta."""
    with base.dono.begin() as conn:
        conn.execute(text("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)"), {"u": base.u1})
        conn.execute(text("INSERT INTO app.lab_canal (apelido, nome) VALUES ('@x', 'x')"))
        conn.execute(text("INSERT INTO app.lab_conta (id, cookies, enviada_por) VALUES (1, 'x', :u)"), {"u": base.u1})
        conn.execute(
            text("INSERT INTO app.lab_coletor (chave_sha256, criada_por) VALUES (repeat('a', 64), :u)"), {"u": base.u1}
        )
    tabelas = ("lab_canal", "lab_conta", "lab_coletor")
    with base.como(usuario=base.u1) as conn:
        for tabela in tabelas:
            assert conn.execute(text(f"SELECT count(*) FROM app.{tabela}")).scalar_one() == 1
    with base.como(usuario=base.u2, dojo=base.a) as conn:
        for tabela in tabelas:
            assert conn.execute(text(f"SELECT count(*) FROM app.{tabela}")).scalar_one() == 0
        assert conn.execute(text("DELETE FROM app.lab_conta")).rowcount == 0
        # A função responde a quem já tem a chave, e só enquanto ela vale.
        achado = text("SELECT usuario_id FROM app.coletor_da_chave(repeat(:c, 64))")
        assert conn.execute(achado, {"c": "a"}).scalar_one() == base.u1
        assert conn.execute(achado, {"c": "b"}).one_or_none() is None
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(text("INSERT INTO app.lab_canal (apelido, nome) VALUES ('@y', 'y')"))


def test_permissoes_so_o_administrador_altera(base: Base) -> None:
    """Etapa 4b da #281: todos leem; o `UPDATE` de quem não é administrador não alcança nenhuma linha."""
    muda = text("UPDATE app.perfil_permissao SET ligada = false WHERE permissao = 'convidar'")
    with base.dono.begin() as conn:
        conn.execute(text("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)"), {"u": base.u1})
    with base.como(usuario=base.u2, dojo=base.a) as conn:
        assert conn.execute(text("SELECT count(*) FROM app.perfil_permissao WHERE ligada")).scalar_one() == 13
        assert conn.execute(muda).rowcount == 0
    with base.como(usuario=base.u1) as conn:
        assert conn.execute(muda).rowcount == 2


def test_perfis_so_o_administrador_cria_e_renomeia(base: Base) -> None:
    """Etapa 4c da #281: e nem ele renomeia os originais."""
    cria = text("INSERT INTO app.perfil_acesso (nome, papel_base) VALUES ('Auxiliar', 'professor') RETURNING id")
    renomeia = text("UPDATE app.perfil_acesso SET nome = nome || ' 2'")
    with base.dono.begin() as conn:
        conn.execute(text("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)"), {"u": base.u1})
    with base.como(usuario=base.u1) as conn:
        perfil = conn.execute(cria).scalar_one()
        assert conn.execute(renomeia).rowcount == 1
        assert conn.execute(text("SELECT count(*) FROM app.uso_dos_perfis(now())")).scalar_one() == 3
        assert conn.execute(text("SELECT app.arquivar_perfil(:p, now())"), {"p": perfil}).scalar_one() is None
    with base.como(usuario=base.u2, dojo=base.a) as conn:
        assert conn.execute(renomeia).rowcount == 0
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(cria)
    for sql in ("SELECT * FROM app.uso_dos_perfis(now())", "SELECT app.arquivar_perfil(gen_random_uuid(), now())"):
        with base.como(usuario=base.u2, dojo=base.a) as conn:
            _recusa(conn, sql, "só o administrador")


def test_senpai_app_le_o_que_precisa(base: Base) -> None:
    with base.como() as conn:
        assert conn.execute(text("SELECT count(*) FROM app.administrador_plataforma")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM alembic_version")).scalar_one() == 1
        conn.execute(text("DELETE FROM app.limite_tentativa"))
        papel = conn.execute(
            text(
                "SELECT rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb "
                "FROM pg_catalog.pg_roles WHERE rolname = 'senpai_app'"
            )
        ).scalar_one()
        assert papel is False


def test_toda_tabela_de_dojo_tem_rls(base: Base) -> None:
    """Guarda (Q4): uma tabela nova com `dojo_id` e sem RLS faz este teste falhar."""
    with base.dono.connect() as conn:
        linhas = conn.execute(
            text(
                "SELECT c.relname, c.relrowsecurity, "
                "(SELECT count(*) FROM pg_catalog.pg_policies p WHERE p.schemaname = 'app' AND p.tablename = c.relname) "
                "FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'app' AND c.relkind = 'r' AND (c.relname = 'dojo' OR EXISTS ("
                "SELECT 1 FROM pg_catalog.pg_attribute a WHERE a.attrelid = c.oid AND a.attname = 'dojo_id' "
                "AND NOT a.attisdropped))"
            )
        ).all()
    # `dojo` e as 18 tabelas com `dojo_id` (`tarefa` desde a F06-06, #114; `compartilhamento` desde a F06-07a, #116;
    # `atividade`, `meta` e `parecer` desde a F06-07b, #117; `transmissao` desde a F08-06a, #223)
    assert len(linhas) == 19
    for tabela, ligado, politicas in linhas:
        assert ligado and politicas >= 1, tabela
