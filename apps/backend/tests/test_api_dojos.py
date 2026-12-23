"""API de dojos, convites e vínculos contra o PostgreSQL (F06-04, #110; decisões Q1 e Q5 a Q8).

Dois dojos, A e B, cada um com gestor, professor e kendoca, mais o administrador da plataforma e uma conta sem
vínculo. A API conecta com o papel de teste da aplicação, sujeito ao RLS. Cada teste usa um banco novo.
"""

from __future__ import annotations

import email
import email.policy
import os
import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, get_args

import httpx
import pyotp
import pytest
from conftest import como_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import cli
from senpai_backend.api.app import create_app
from senpai_backend.api.config import Configuracao
from senpai_backend.api.rotas.dojos import Graduacao
from senpai_backend.dojos import plataforma
from senpai_backend.dojos.servico import Dojos
from senpai_backend.identidade.chaves import Chaves
from senpai_backend.identidade.config import ConfigIdentidade
from senpai_backend.midia.config import ConfigMidia
from senpai_backend.models.dominio import GRADES, LEGACY_DOJO_ID, VinculoDojo

pytestmark = pytest.mark.postgres

ORIGEM = "https://app.test"
SENHA = "uma senha longa o bastante"
V1 = "/api/v1"


@dataclass
class Relogio:
    agora: datetime = field(default_factory=lambda: datetime.now(UTC).replace(microsecond=0))

    def __call__(self) -> datetime:
        return self.agora


@dataclass
class Pessoa:
    client: TestClient
    id: uuid.UUID
    email: str

    def get(self, caminho: str) -> httpx.Response:
        return self.client.get(V1 + caminho)

    def post(self, caminho: str, corpo: dict[str, Any] | None = None) -> httpx.Response:
        return self.client.post(V1 + caminho, json=corpo)

    def patch(self, caminho: str, corpo: dict[str, Any]) -> httpx.Response:
        return self.client.patch(V1 + caminho, json=corpo)

    def delete(self, caminho: str) -> httpx.Response:
        return self.client.delete(V1 + caminho)


def _codigo(resposta: httpx.Response) -> str:
    assert resposta.headers["content-type"] == "application/problem+json", resposta.text
    codigo: str = resposta.json()["codigo"]
    return codigo


class Mundo:
    def __init__(
        self, engine: Engine, papel: tuple[str, str], pasta: Path, midia: ConfigMidia | None = None
    ) -> None:
        """`midia` liga sessões, vídeos e keypoints (F06-05, #112)."""
        self.engine = engine
        self.relogio = Relogio()
        self.emails = pasta / "emails"
        config = Configuracao(
            database_url=como_app(engine.url, papel),
            identidade=ConfigIdentidade(chaves=Chaves(os.urandom(32)), email_dir=self.emails),
            origens=(ORIGEM,),
            midia=midia,
        )
        self.app: FastAPI = create_app(config, self.relogio)

    def cliente(self) -> TestClient:
        return TestClient(self.app, base_url="https://testserver", headers={"Origin": ORIGEM})

    def sql(self, comando: str, **params: object) -> list[tuple[Any, ...]]:
        with self.engine.begin() as conn:
            resultado = conn.execute(text(comando), params)
            return [tuple(linha) for linha in resultado] if resultado.returns_rows else []

    def ultimo_email(self, para: str) -> email.message.EmailMessage:
        for arquivo in sorted(self.emails.glob("*.eml"), reverse=True):
            mensagem = email.message_from_bytes(arquivo.read_bytes(), policy=email.policy.default)
            assert isinstance(mensagem, email.message.EmailMessage)
            if mensagem["To"] == para:
                return mensagem
        raise AssertionError("nenhum e-mail para o destinatário")

    def token(self, para: str) -> str:
        achado = re.search(r"token=([A-Za-z0-9_-]+)", self.ultimo_email(para).get_content())
        assert achado is not None
        return achado.group(1)

    def pessoa(self, apelido: str, *, admin: bool = False) -> Pessoa:
        """Conta completa: cadastro, confirmação, login e MFA ativado."""
        endereco = f"{apelido}@example.org"
        c = self.cliente()
        corpo = {"email": endereco, "nome": apelido.title(), "senha": SENHA, "data_nascimento": "1990-01-01"}
        assert c.post(f"{V1}/auth/cadastro", json=corpo).status_code == 202
        assert c.post(f"{V1}/auth/email/confirmar", json={"token": self.token(endereco)}).status_code == 200
        assert c.post(f"{V1}/auth/login", json={"email": endereco, "senha": SENHA}).status_code == 200
        segredo = c.post(f"{V1}/auth/mfa/configurar").json()["segredo"]
        r = c.post(f"{V1}/auth/mfa/ativar", json={"codigo": pyotp.TOTP(segredo).at(self.relogio.agora)})
        assert r.status_code == 200, r.text
        pessoa = Pessoa(c, uuid.UUID(c.get(f"{V1}/me").json()["id"]), endereco)
        if admin:
            self.sql("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)", u=pessoa.id)
        return pessoa

    def convidar(self, quem: Pessoa, dojo: str, convidado: Pessoa, papel: str) -> dict[str, Any]:
        r = quem.post(f"/dojos/{dojo}/convites", {"email": convidado.email, "papel": papel})
        assert r.status_code == 202, r.text
        r = convidado.post("/convites/aceitar", {"token": self.token(convidado.email)})
        assert r.status_code == 200, r.text
        vinculo: dict[str, Any] = r.json()
        return vinculo


@dataclass
class Dojo:
    id: str
    gestor: Pessoa
    professor: Pessoa
    kendoca: Pessoa
    vinculos: dict[str, str]  # papel -> id do vínculo


@dataclass
class Cenario:
    mundo: Mundo
    admin: Pessoa
    a: Dojo
    b: Dojo
    fora: Pessoa


def _dojo(mundo: Mundo, admin: Pessoa, nome: str) -> Dojo:
    gestor = mundo.pessoa(f"gestor{nome}")
    r = admin.post("/dojos", {"nome": f"Dojo {nome}", "gestor_email": gestor.email})
    assert r.status_code == 201, r.text
    dojo_id = r.json()["id"]
    v_gestor = gestor.post("/convites/aceitar", {"token": mundo.token(gestor.email)}).json()
    professor, kendoca = mundo.pessoa(f"professor{nome}"), mundo.pessoa(f"kendoca{nome}")
    v_prof = mundo.convidar(gestor, dojo_id, professor, "professor")
    v_kend = mundo.convidar(gestor, dojo_id, kendoca, "kendoca")
    vinculos = {"gestor": v_gestor["id"], "professor": v_prof["id"], "kendoca": v_kend["id"]}
    return Dojo(dojo_id, gestor, professor, kendoca, vinculos)


@pytest.fixture
def mundo(legado_engine: Engine, papel_app: tuple[str, str], tmp_path: Path) -> Iterator[Mundo]:
    m = Mundo(legado_engine, papel_app, tmp_path)
    try:
        yield m
    finally:
        m.app.state.engine.dispose()


@pytest.fixture
def cen(mundo: Mundo) -> Cenario:
    admin = mundo.pessoa("admin", admin=True)
    return Cenario(mundo, admin, _dojo(mundo, admin, "a"), _dojo(mundo, admin, "b"), mundo.pessoa("fora"))


# --- Fluxo completo ---------------------------------------------------------------------------------------------


def test_fluxo_completo(mundo: Mundo, capsys: pytest.CaptureFixture[str]) -> None:
    admin = mundo.pessoa("admin", admin=True)
    gestor = mundo.pessoa("gestor")
    assert admin.get("/me").json()["administrador"] is True
    assert gestor.get("/me").json() | {"administrador": False, "vinculos": []} == gestor.get("/me").json()

    r = admin.post("/dojos", {"nome": "  Dojo Central  ", "gestor_email": " GESTOR@example.org"})
    assert r.status_code == 201
    dojo = r.json()
    assert dojo["nome"] == "Dojo Central" and dojo["meus_papeis"] == []
    convite = mundo.ultimo_email(gestor.email)
    assert "convite" in convite["Subject"] and "Dojo Central" in convite.get_content()
    token = mundo.token(gestor.email)

    r = gestor.post("/convites/aceitar", {"token": token})
    assert r.status_code == 200
    vinculo = r.json()
    assert (vinculo["dojo_id"], vinculo["dojo_nome"], vinculo["papel"]) == (dojo["id"], "Dojo Central", "gestor")
    [meu] = gestor.get("/me").json()["vinculos"]
    assert meu == vinculo

    assert gestor.get(f"/dojos/{dojo['id']}").json()["meus_papeis"] == ["gestor"]
    r = gestor.patch(f"/dojos/{dojo['id']}", {"nome": "Dojo Novo"})
    assert r.json()["nome"] == "Dojo Novo"
    assert admin.get(f"/dojos/{dojo['id']}").json()["nome"] == "Dojo Novo"

    # Só o hash do token vai para o banco; nada de token nem e-mail no log.
    assert mundo.sql("SELECT count(*) FROM app.convite WHERE token_sha256 = :t", t=token) == [(0,)]
    saida = capsys.readouterr()
    assert token not in saida.out + saida.err and gestor.email not in saida.out + saida.err
    acoes = [
        a for (a,) in mundo.sql("SELECT acao FROM app.auditoria WHERE dojo_id = :d ORDER BY em, acao", d=dojo["id"])
    ]
    assert sorted(acoes) == sorted(
        ["dojo.criado", "convite.criado", "convite.aceito", "vinculo.criado", "dojo.alterado"]
    )


def test_so_o_administrador_cria_dojo(cen: Cenario) -> None:
    for pessoa in (cen.a.gestor, cen.a.professor, cen.a.kendoca, cen.fora):
        r = pessoa.post("/dojos", {"nome": "Outro", "gestor_email": "x@example.org"})
        assert (r.status_code, _codigo(r)) == (403, "sem-permissao")
    assert _codigo(cen.admin.post("/dojos", {"nome": "X", "gestor_email": "sem-arroba"})) == "email-invalido"
    negados = cen.mundo.sql(
        "SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado' AND dojo_id IS NULL AND alvo_tipo = 'dojo'"
    )
    assert negados == [(4,)]


def test_dojo_do_legado_e_inexistente(cen: Cenario) -> None:
    for dojo in (LEGACY_DOJO_ID, uuid.uuid4()):
        assert _codigo(cen.admin.get(f"/dojos/{dojo}")) == "nao-encontrado"
        assert _codigo(cen.a.gestor.get(f"/dojos/{dojo}")) == "nao-encontrado"


# --- Isolamento entre os dois dojos (AC-04) ---------------------------------------------------------------------


def _tentativas(b: Dojo, convite_b: str) -> list[tuple[str, str, dict[str, Any] | None]]:
    d = b.id
    return [
        ("get", f"/dojos/{d}", None),
        ("patch", f"/dojos/{d}", {"nome": "invadido"}),
        ("post", f"/dojos/{d}/convites", {"email": "x@example.org", "papel": "kendoca"}),
        ("get", f"/dojos/{d}/convites", None),
        ("delete", f"/dojos/{d}/convites/{convite_b}", None),
        ("get", f"/dojos/{d}/membros", None),
        ("patch", f"/dojos/{d}/vinculos/{b.vinculos['kendoca']}", {"papel": "professor"}),
        ("delete", f"/dojos/{d}/vinculos/{b.vinculos['kendoca']}", None),
    ]


def _chamar(pessoa: Pessoa, metodo: str, caminho: str, corpo: dict[str, Any] | None) -> httpx.Response:
    if metodo == "get":
        return pessoa.get(caminho)
    if metodo == "delete":
        return pessoa.delete(caminho)
    assert corpo is not None
    return pessoa.post(caminho, corpo) if metodo == "post" else pessoa.patch(caminho, corpo)


def test_ninguem_de_a_alcanca_b(cen: Cenario) -> None:
    r = cen.b.gestor.post(f"/dojos/{cen.b.id}/convites", {"email": "y@example.org", "papel": "kendoca"})
    convite_b = r.json()["id"]
    antes = cen.mundo.sql("SELECT count(*), max(nome) FROM app.dojo WHERE id = :d", d=cen.b.id)
    emails_antes = len(list(cen.mundo.emails.glob("*.eml")))
    for pessoa in (cen.a.gestor, cen.a.professor, cen.a.kendoca, cen.fora):
        for metodo, caminho, corpo in _tentativas(cen.b, convite_b):
            r = _chamar(pessoa, metodo, caminho, corpo)
            assert (r.status_code, _codigo(r)) == (404, "nao-encontrado"), (pessoa.email, metodo, caminho)
    # Nada mudou em B, e nenhum convite saiu.
    assert cen.mundo.sql("SELECT count(*), max(nome) FROM app.dojo WHERE id = :d", d=cen.b.id) == antes
    assert len(list(cen.mundo.emails.glob("*.eml"))) == emails_antes
    situacoes = cen.mundo.sql("SELECT DISTINCT situacao FROM app.vinculo_dojo WHERE dojo_id = :d", d=cen.b.id)
    assert situacoes == [("ativo",)]
    assert cen.mundo.sql("SELECT revogado_em FROM app.convite WHERE id = :c", c=convite_b) == [(None,)]
    # Cada tentativa ficou na auditoria, sem dojo (quem pede não é de B).
    negados = cen.mundo.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado' AND dojo_id IS NULL")
    assert negados == [(4 * 8,)]


def test_ids_de_b_pelo_caminho_de_a(cen: Cenario) -> None:
    """Um ID de B com o dojo A no caminho também não serve."""
    a, b = cen.a, cen.b
    r = b.gestor.post(f"/dojos/{b.id}/convites", {"email": "y@example.org", "papel": "kendoca"})
    convite_b = r.json()["id"]
    assert _codigo(a.gestor.delete(f"/dojos/{a.id}/convites/{convite_b}")) == "nao-encontrado"
    assert _codigo(a.gestor.patch(f"/dojos/{a.id}/vinculos/{b.vinculos['kendoca']}", {"papel": "gestor"})) == (
        "nao-encontrado"
    )
    assert _codigo(a.gestor.delete(f"/dojos/{a.id}/vinculos/{b.vinculos['kendoca']}")) == "nao-encontrado"
    negados = cen.mundo.sql(
        "SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado' AND dojo_id = :a", a=uuid.UUID(a.id)
    )
    assert negados == [(3,)]


# --- Matriz de permissões no próprio dojo -----------------------------------------------------------------------


def test_kendoca(cen: Cenario) -> None:
    k, d = cen.a.kendoca, cen.a.id
    assert k.get(f"/dojos/{d}").json()["meus_papeis"] == ["kendoca"]
    for r in (
        k.patch(f"/dojos/{d}", {"nome": "x"}),
        k.post(f"/dojos/{d}/convites", {"email": "x@example.org", "papel": "kendoca"}),
        k.get(f"/dojos/{d}/convites"),
        k.get(f"/dojos/{d}/membros"),
        k.patch(f"/dojos/{d}/vinculos/{cen.a.vinculos['professor']}", {"papel": "gestor"}),
        k.delete(f"/dojos/{d}/vinculos/{cen.a.vinculos['professor']}"),
    ):
        assert (r.status_code, _codigo(r)) == (403, "sem-permissao")
    negados = cen.mundo.sql(
        "SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado' AND dojo_id = :d", d=uuid.UUID(d)
    )
    assert negados == [(6,)]


def test_professor(cen: Cenario) -> None:
    p, d = cen.a.professor, cen.a.id
    assert _codigo(p.patch(f"/dojos/{d}", {"nome": "x"})) == "sem-permissao"
    assert _codigo(p.post(f"/dojos/{d}/convites", {"email": "x@example.org", "papel": "professor"})) == "sem-permissao"
    assert _codigo(p.get(f"/dojos/{d}/convites")) == "sem-permissao"
    proprio = p.post(f"/dojos/{d}/convites", {"email": "aluno@example.org", "papel": "kendoca"})
    assert proprio.status_code == 202 and proprio.json()["status"] == "convite-enviado"
    do_gestor = cen.a.gestor.post(f"/dojos/{d}/convites", {"email": "outro@example.org", "papel": "kendoca"}).json()
    assert _codigo(p.delete(f"/dojos/{d}/convites/{do_gestor['id']}")) == "sem-permissao"
    assert p.delete(f"/dojos/{d}/convites/{proprio.json()['id']}").status_code == 204

    membros = p.get(f"/dojos/{d}/membros").json()
    assert {(m["nome"], m["papel"]) for m in membros} == {
        ("Gestora", "gestor"),
        ("Professora", "professor"),
        ("Kendocaa", "kendoca"),
    }
    assert all(m["vinculo_id"] is None and m["usuario_id"] is None and m["desde"] is None for m in membros)
    assert all(m["conta_situacao"] is None for m in membros)


def test_gestor_e_administrador(cen: Cenario) -> None:
    d = cen.a.id
    for pessoa, papeis in ((cen.a.gestor, ["gestor"]), (cen.admin, [])):
        assert pessoa.get(f"/dojos/{d}").json()["meus_papeis"] == papeis
        membros = pessoa.get(f"/dojos/{d}/membros").json()
        assert len(membros) == 3 and all(m["vinculo_id"] and m["usuario_id"] and m["desde"] for m in membros)
        assert "email" not in membros[0]
        # A situação da conta só para o administrador da plataforma (F07-07d, GG1).
        situacao = "ativa" if pessoa is cen.admin else None
        assert all(m["conta_situacao"] == situacao for m in membros)
        convites = pessoa.get(f"/dojos/{d}/convites").json()
        assert {c["situacao"] for c in convites} == {"aceito"}
    r = cen.admin.post(f"/dojos/{d}/convites", {"email": "Novo@Example.org", "papel": "gestor"})
    assert r.status_code == 202
    [novo] = [c for c in cen.a.gestor.get(f"/dojos/{d}/convites").json() if c["situacao"] == "pendente"]
    assert (novo["email"], novo["papel"]) == ("novo@example.org", "gestor")
    assert cen.admin.patch(f"/dojos/{d}", {"nome": "Renomeado"}).json()["nome"] == "Renomeado"


def test_sem_sessao_ou_origem(cen: Cenario) -> None:
    anonimo = cen.mundo.cliente()
    assert _codigo(anonimo.get(f"{V1}/dojos/{cen.a.id}")) == "nao-autenticado"
    assert _codigo(anonimo.post(f"{V1}/convites/aceitar", json={"token": "x"})) == "nao-autenticado"
    del cen.a.gestor.client.headers["Origin"]
    assert _codigo(cen.a.gestor.patch(f"/dojos/{cen.a.id}", {"nome": "x"})) == "origem-recusada"


# --- Convites ---------------------------------------------------------------------------------------------------


def test_aceite_recusado(cen: Cenario) -> None:
    m, d = cen.mundo, cen.a.id
    outro = m.pessoa("outro")
    cen.a.gestor.post(f"/dojos/{d}/convites", {"email": "terceiro@example.org", "papel": "kendoca"})
    token = m.token("terceiro@example.org")
    r = outro.post("/convites/aceitar", {"token": token})
    assert (r.status_code, _codigo(r)) == (403, "convite-outro-email")
    assert _codigo(outro.post("/convites/aceitar", {"token": "desconhecido"})) == "convite-invalido"

    # Expirado: criado há 8 dias, vencido há 1.
    cen.a.gestor.post(f"/dojos/{d}/convites", {"email": outro.email, "papel": "kendoca"})
    token = m.token(outro.email)
    m.sql(
        "UPDATE app.convite SET criado_em = :c, expira_em = :e WHERE email = :m",
        c=m.relogio.agora - timedelta(days=8),
        e=m.relogio.agora - timedelta(days=1),
        m=outro.email,
    )
    assert _codigo(outro.post("/convites/aceitar", {"token": token})) == "convite-invalido"
    situacoes = {c["situacao"] for c in cen.a.gestor.get(f"/dojos/{d}/convites").json()}
    assert "expirado" in situacoes

    # Pré-sessão (sem MFA) não aceita.
    pre = m.cliente()
    pre.post(f"{V1}/auth/login", json={"email": outro.email, "senha": SENHA})
    assert _codigo(pre.post(f"{V1}/convites/aceitar", json={"token": token})) == "nao-autenticado"


def test_limite_de_convites(cen: Cenario) -> None:
    """F06-08a (#124; U4): 20 por hora por pessoa em cada dojo e 50 pendentes por dojo."""
    m, g, d = cen.mundo, cen.a.gestor, cen.a.id

    def convidar(pessoa: Pessoa, dojo: str, endereco: str, papel: str = "kendoca") -> httpx.Response:
        return pessoa.post(f"/dojos/{dojo}/convites", {"email": endereco, "papel": papel})

    # O gestor já convidou o professor e o kendoca nesta hora.
    for i in range(18):
        assert convidar(g, d, f"lote{i}@example.org").status_code == 202
    r = convidar(g, d, "lote18@example.org")
    assert (r.status_code, _codigo(r)) == (429, "limite-convites")
    assert 0 < int(r.headers["Retry-After"]) <= 3601  # relógio parado: o primeiro convite é de agora
    # Substituir um pendente também conta na hora; a conta é por pessoa e por dojo.
    assert _codigo(convidar(g, d, "lote0@example.org")) == "limite-convites"
    assert convidar(cen.a.professor, d, "aluno@example.org").status_code == 202
    assert convidar(cen.b.gestor, cen.b.id, "aluno@example.org").status_code == 202
    limite = "SELECT count(*) FROM app.auditoria WHERE dojo_id = :d AND acao = 'convite.limite'"
    assert m.sql(limite, d=d) == [(2,)]

    # Fora da janela de uma hora vale o limite de 50 pendentes no dojo (19 aqui, mais 31).
    m.sql(
        "UPDATE app.convite SET criado_em = criado_em - interval '2 hours', "
        "expira_em = expira_em - interval '2 hours' WHERE dojo_id = :d",
        d=d,
    )
    for i in range(31):
        m.sql(
            "INSERT INTO app.convite (id, dojo_id, email, papel, token_sha256, criado_por, criado_em, expira_em) "
            "VALUES (gen_random_uuid(), :d, :e, 'kendoca', md5(random()::text) || md5(random()::text), :g, :c, :x)",
            d=d,
            e=f"antigo{i}@example.org",
            g=g.id,
            c=m.relogio.agora - timedelta(hours=2),
            x=m.relogio.agora + timedelta(days=5),
        )
    r = convidar(g, d, "novo@example.org")
    assert (r.status_code, _codigo(r)) == (429, "limite-convites")
    assert "Retry-After" not in r.headers
    # O convite que substitui um pendente (mesmo e-mail e papel) não conta; outro papel conta.
    assert convidar(g, d, "lote0@example.org").status_code == 202
    assert _codigo(convidar(g, d, "lote0@example.org", "professor")) == "limite-convites"
    # Um pendente que vence abre a vaga.
    m.sql(
        "UPDATE app.convite SET criado_em = :c, expira_em = :x WHERE email = 'antigo0@example.org'",
        c=m.relogio.agora - timedelta(days=8),
        x=m.relogio.agora - timedelta(days=1),
    )
    assert convidar(g, d, "novo@example.org").status_code == 202
    assert m.sql(limite, d=d) == [(4,)]


def test_aceite_usado_e_revogado(cen: Cenario) -> None:
    m, d, g = cen.mundo, cen.a.id, cen.a.gestor
    novo = m.pessoa("novo")
    g.post(f"/dojos/{d}/convites", {"email": novo.email, "papel": "professor"})
    primeiro = m.token(novo.email)
    # Um convite novo para o mesmo e-mail e papel substitui o pendente.
    convite = g.post(f"/dojos/{d}/convites", {"email": novo.email, "papel": "professor"}).json()
    segundo = m.token(novo.email)
    assert _codigo(novo.post("/convites/aceitar", {"token": primeiro})) == "convite-invalido"
    assert g.delete(f"/dojos/{d}/convites/{convite['id']}").status_code == 204
    assert _codigo(g.delete(f"/dojos/{d}/convites/{convite['id']}")) == "convite-encerrado"
    assert _codigo(novo.post("/convites/aceitar", {"token": segundo})) == "convite-invalido"
    assert {c["situacao"] for c in g.get(f"/dojos/{d}/convites").json()} == {"aceito", "revogado"}
    assert _codigo(g.delete(f"/dojos/{d}/convites/{uuid.uuid4()}")) == "nao-encontrado"

    vinculo = m.convidar(g, d, novo, "professor")
    token_usado = m.token(novo.email)
    assert _codigo(novo.post("/convites/aceitar", {"token": token_usado})) == "convite-invalido"
    [aceito] = [
        c
        for c in g.get(f"/dojos/{d}/convites").json()
        if c["situacao"] == "aceito" and c["papel"] == "professor" and c["email"] == novo.email
    ]
    assert _codigo(g.delete(f"/dojos/{d}/convites/{aceito['id']}")) == "convite-encerrado"
    assert vinculo["papel"] == "professor"


def test_um_dojo_por_kendoca_e_varios_por_professor(cen: Cenario) -> None:
    m = cen.mundo
    # Kendoca de A convidado como kendoca em B.
    cen.b.gestor.post(f"/dojos/{cen.b.id}/convites", {"email": cen.a.kendoca.email, "papel": "kendoca"})
    r = cen.a.kendoca.post("/convites/aceitar", {"token": m.token(cen.a.kendoca.email)})
    assert (r.status_code, _codigo(r)) == (409, "kendoca-ja-vinculado")
    # O mesmo papel duas vezes no mesmo dojo.
    cen.a.gestor.post(f"/dojos/{cen.a.id}/convites", {"email": cen.a.professor.email, "papel": "professor"})
    r = cen.a.professor.post("/convites/aceitar", {"token": m.token(cen.a.professor.email)})
    assert (r.status_code, _codigo(r)) == (409, "ja-vinculado")
    # Professor em dois dojos; kendoca também professor em outro.
    m.convidar(cen.b.gestor, cen.b.id, cen.a.professor, "professor")
    m.convidar(cen.b.gestor, cen.b.id, cen.a.kendoca, "professor")
    assert len(cen.a.professor.get("/me").json()["vinculos"]) == 2
    assert {v["papel"] for v in cen.a.kendoca.get("/me").json()["vinculos"]} == {"kendoca", "professor"}


# --- Vínculos ---------------------------------------------------------------------------------------------------


def test_trocar_papel(cen: Cenario) -> None:
    m, a, g = cen.mundo, cen.a, cen.a.gestor
    r = g.patch(f"/dojos/{a.id}/vinculos/{a.vinculos['kendoca']}", {"papel": "professor"})
    assert r.status_code == 200
    novo = r.json()
    assert novo["id"] != a.vinculos["kendoca"] and novo["papel"] == "professor"
    antigo = m.sql(
        "SELECT situacao, encerrado_em IS NOT NULL FROM app.vinculo_dojo WHERE id = :v", v=a.vinculos["kendoca"]
    )
    assert antigo == [("encerrado", True)]
    # O mesmo papel não muda nada.
    assert g.patch(f"/dojos/{a.id}/vinculos/{novo['id']}", {"papel": "professor"}).json() == novo
    # O vínculo antigo já não vale.
    assert _codigo(g.patch(f"/dojos/{a.id}/vinculos/{a.vinculos['kendoca']}", {"papel": "gestor"})) == "nao-encontrado"

    # Já é professor: não pode virar professor de novo por outro vínculo.
    m.convidar(g, a.id, a.kendoca, "kendoca")
    [kend] = [v for v in a.kendoca.get("/me").json()["vinculos"] if v["papel"] == "kendoca"]
    r = g.patch(f"/dojos/{a.id}/vinculos/{kend['id']}", {"papel": "professor"})
    assert (r.status_code, _codigo(r)) == (409, "ja-vinculado")

    # Kendoca ativo em B não vira kendoca em A.
    r = g.patch(f"/dojos/{a.id}/vinculos/{a.vinculos['professor']}", {"papel": "kendoca"})
    assert r.status_code == 200
    m.convidar(cen.b.gestor, cen.b.id, cen.fora, "kendoca")
    m.convidar(g, a.id, cen.fora, "professor")
    [prof_fora] = [v for v in cen.fora.get("/me").json()["vinculos"] if v["dojo_id"] == a.id]
    r = g.patch(f"/dojos/{a.id}/vinculos/{prof_fora['id']}", {"papel": "kendoca"})
    assert (r.status_code, _codigo(r)) == (409, "kendoca-ja-vinculado")
    acoes = m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'vinculo.papel_alterado'")
    assert acoes == [(2,)]


def test_ultimo_gestor(cen: Cenario) -> None:
    a, g = cen.a, cen.a.gestor
    proprio = a.vinculos["gestor"]
    assert _codigo(g.patch(f"/dojos/{a.id}/vinculos/{proprio}", {"papel": "professor"})) == "ultimo-gestor"
    assert _codigo(g.delete(f"/dojos/{a.id}/vinculos/{proprio}")) == "ultimo-gestor"
    assert _codigo(cen.admin.delete(f"/dojos/{a.id}/vinculos/{proprio}")) == "ultimo-gestor"
    # Com um segundo gestor, o primeiro pode sair.
    assert g.patch(f"/dojos/{a.id}/vinculos/{a.vinculos['professor']}", {"papel": "gestor"}).status_code == 200
    assert g.delete(f"/dojos/{a.id}/vinculos/{proprio}").status_code == 204
    assert _codigo(g.get(f"/dojos/{a.id}")) == "nao-encontrado"


def test_encerrar_vinculo(cen: Cenario) -> None:
    a = cen.a
    # O professor não encerra o vínculo de outra pessoa.
    assert _codigo(a.professor.delete(f"/dojos/{a.id}/vinculos/{a.vinculos['kendoca']}")) == "sem-permissao"
    # Cada pessoa encerra o próprio.
    assert a.kendoca.delete(f"/dojos/{a.id}/vinculos/{a.vinculos['kendoca']}").status_code == 204
    assert a.kendoca.get("/me").json()["vinculos"] == []
    assert _codigo(a.kendoca.get(f"/dojos/{a.id}")) == "nao-encontrado"
    # O gestor encerra o do professor; encerrado não se encerra de novo.
    assert a.gestor.delete(f"/dojos/{a.id}/vinculos/{a.vinculos['professor']}").status_code == 204
    assert _codigo(a.gestor.delete(f"/dojos/{a.id}/vinculos/{a.vinculos['professor']}")) == "nao-encontrado"
    # O vínculo fica no banco, encerrado.
    assert cen.mundo.sql(
        "SELECT situacao FROM app.vinculo_dojo WHERE id IN (:k, :p)", k=a.vinculos["kendoca"], p=a.vinculos["professor"]
    ) == [("encerrado",), ("encerrado",)]
    assert [m["papel"] for m in a.gestor.get(f"/dojos/{a.id}/membros").json()] == ["gestor"]


# --- Graduação (#173; ADR 0014) ---------------------------------------------------------------------------------


def _graduar(quem: Pessoa, dojo: str, alvo: uuid.UUID | str, corpo: dict[str, Any]) -> httpx.Response:
    return quem.client.put(f"{V1}/dojos/{dojo}/membros/{alvo}/graduacao", json=corpo)


def _alteracoes(mundo: Mundo) -> int:
    [(n,)] = mundo.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'membro.graduacao_alterada'")
    return int(n)


def test_lista_de_graduacoes() -> None:
    """A API e o banco usam a mesma lista, na ordem: sem graduação, 6º a 1º Kyu, 1º a 10º Dan."""
    assert get_args(Graduacao) == GRADES
    assert GRADES[:2] == ("sem", "kyu6") and GRADES[6:8] == ("kyu1", "dan1") and GRADES[-1] == "dan10"
    assert len(GRADES) == 17


def test_graduacao_pelo_gestor_e_pelo_administrador(cen: Cenario) -> None:
    a, m = cen.a, cen.mundo
    # O gestor atribui a de qualquer membro, inclusive a própria; o administrador também.
    r = _graduar(a.gestor, a.id, a.kendoca.id, {"graduacao": "dan3"})
    assert r.status_code == 200 and r.json() == {"usuario_id": str(a.kendoca.id), "graduacao": "dan3"}
    assert _graduar(a.gestor, a.id, a.gestor.id, {"graduacao": "dan5"}).json()["graduacao"] == "dan5"
    assert _graduar(cen.admin, a.id, a.professor.id, {"graduacao": "kyu1"}).json()["graduacao"] == "kyu1"
    assert a.kendoca.get("/me").json()["graduacao"] == "dan3"
    membros = {(x["papel"], x["graduacao"]) for x in a.professor.get(f"/dojos/{a.id}/membros").json()}
    assert membros == {("gestor", "dan5"), ("professor", "kyu1"), ("kendoca", "dan3")}
    assert _alteracoes(m) == 3
    # Cada código da lista vale; nulo volta para não informada; o mesmo valor não gera auditoria.
    for codigo in GRADES:
        assert _graduar(a.gestor, a.id, a.kendoca.id, {"graduacao": codigo}).json()["graduacao"] == codigo
    assert _graduar(a.gestor, a.id, a.kendoca.id, {"graduacao": None}).json()["graduacao"] is None
    assert _graduar(a.gestor, a.id, a.kendoca.id, {"graduacao": None}).status_code == 200
    assert _alteracoes(m) == 3 + len(GRADES) + 1
    # A auditoria leva quem fez, o alvo e o dojo; nunca o valor.
    [linha] = m.sql(
        "SELECT ator_id, alvo_tipo, alvo_id, dojo_id::text FROM app.auditoria "
        "WHERE acao = 'membro.graduacao_alterada' AND alvo_id = :u",
        u=a.professor.id,
    )
    assert linha == (cen.admin.id, "usuario", a.professor.id, a.id)


def test_graduacao_recusada(cen: Cenario) -> None:
    a, b, m = cen.a, cen.b, cen.mundo
    kendoca = a.kendoca.id
    # Fora da lista, ou sem o campo.
    for invalido in ("dan11", "dan0", "kyu7", "kyu0", "3º dan", "DAN3", ""):
        assert _codigo(_graduar(a.gestor, a.id, kendoca, {"graduacao": invalido})) == "entrada-invalida", invalido
    assert _codigo(_graduar(a.gestor, a.id, kendoca, {})) == "entrada-invalida"
    # Professor e kendoca do próprio dojo: sem permissão, nem para si.
    for quem in (a.professor, a.kendoca):
        assert _codigo(_graduar(quem, a.id, kendoca, {"graduacao": "dan1"})) == "sem-permissao"
        assert _codigo(_graduar(quem, a.id, quem.id, {"graduacao": "dan1"})) == "sem-permissao"
    # Gestor de outro dojo e conta sem vínculo: o dojo não aparece.
    for quem in (b.gestor, cen.fora):
        assert _codigo(_graduar(quem, a.id, kendoca, {"graduacao": "dan1"})) == "nao-encontrado"
    # Quem não é membro ativo do dojo também não aparece: de outro dojo, sem vínculo, inexistente ou encerrado.
    for alvo in (b.kendoca.id, cen.fora.id, uuid.uuid4()):
        assert _codigo(_graduar(a.gestor, a.id, alvo, {"graduacao": "dan1"})) == "nao-encontrado"
    assert a.gestor.delete(f"/dojos/{a.id}/vinculos/{a.vinculos['kendoca']}").status_code == 204
    assert _codigo(_graduar(a.gestor, a.id, kendoca, {"graduacao": "dan1"})) == "nao-encontrado"
    # Ninguém mudou de graduação; as recusas ficam na auditoria.
    assert m.sql("SELECT count(*) FROM app.usuario WHERE graduacao IS NOT NULL") == [(0,)]
    assert _alteracoes(m) == 0
    [(negados,)] = m.sql(
        "SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado' AND alvo_tipo = 'usuario' AND dojo_id = :d",
        d=a.id,
    )
    assert negados == 4
    # O banco também recusa um valor fora da lista.
    with pytest.raises(IntegrityError):
        m.sql("UPDATE app.usuario SET graduacao = '3º dan' WHERE id = :u", u=kendoca)


# --- Linha de comando (Q1 e Q2) ---------------------------------------------------------------------------------


@pytest.fixture
def conta(mundo: Mundo) -> Pessoa:
    return mundo.pessoa("operador")


def test_cli_administrador(conta: Pessoa, mundo: Mundo, capsys: pytest.CaptureFixture[str]) -> None:
    def rodar(*args: str) -> tuple[int, str]:
        codigo = cli.main(["admin", *args])
        saida = capsys.readouterr()
        return codigo, saida.out + saida.err

    assert rodar("conceder", "--email", conta.email.upper()) == (0, "papel de administrador concedido\n")
    assert conta.get("/me").json()["administrador"] is True
    capsys.readouterr()  # o log da requisição
    assert rodar("conceder", "--email", conta.email)[1] == "a conta já era administradora; nada mudou\n"
    assert rodar("revogar", "--email", conta.email) == (0, "papel de administrador revogado\n")
    assert rodar("revogar", "--email", conta.email)[1] == "a conta não era administradora; nada mudou\n"
    assert rodar("conceder", "--email", "ninguem@example.org") == (1, "recusado: conta não encontrada\n")
    assert rodar("conceder", "--email", "sem-arroba")[0] == 1
    mundo.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=conta.id)
    codigo, saida = rodar("conceder", "--email", conta.email)
    assert codigo == 1 and "não está ativa" in saida and conta.email not in saida
    acoes = mundo.sql(
        "SELECT acao FROM app.auditoria WHERE acao LIKE 'plataforma.%' AND alvo_id = :u ORDER BY em", u=conta.id
    )
    assert acoes == [("plataforma.administrador_concedido",), ("plataforma.administrador_revogado",)]


def test_cli_graduacao(conta: Pessoa, mundo: Mundo, capsys: pytest.CaptureFixture[str]) -> None:
    """Para a conta sem dojo (#173; ADR 0014)."""

    def rodar(*args: str) -> tuple[int, str]:
        codigo = cli.main(["admin", "graduacao", "--email", *args])
        saida = capsys.readouterr()
        return codigo, saida.out + saida.err

    assert rodar(conta.email.upper(), "--graduacao", "dan2") == (0, "graduação atribuída\n")
    assert conta.get("/me").json()["graduacao"] == "dan2"
    capsys.readouterr()  # o log da requisição
    assert rodar(conta.email, "--graduacao", "dan2") == (0, "a graduação já era essa; nada mudou\n")
    assert rodar(conta.email, "--graduacao", "nao-informada") == (0, "graduação atribuída\n")
    assert conta.get("/me").json()["graduacao"] is None
    capsys.readouterr()
    assert rodar(conta.email) == (2, "erro de entrada: informe --graduacao\n")
    assert rodar("ninguem@example.org", "--graduacao", "sem") == (1, "recusado: conta não encontrada\n")
    with pytest.raises(SystemExit):
        rodar(conta.email, "--graduacao", "dan11")
    capsys.readouterr()
    with pytest.raises(plataforma.PlataformaError, match="fora da lista"):
        plataforma.atribuir_graduacao(mundo.engine, conta.email, "kyu7", datetime.now(UTC))
    acoes = mundo.sql(
        "SELECT acao FROM app.auditoria WHERE acao = 'plataforma.graduacao_alterada' AND alvo_id = :u", u=conta.id
    )
    assert len(acoes) == 2


def test_cli_senha_app(
    legado_engine: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Num papel descartável: a senha do `senpai_app` de verdade não muda nos testes."""
    papel = "senpai_teste_senha_" + uuid.uuid4().hex[:8]
    senha = "S" * 30
    with legado_engine.connect() as conn:
        conn.execute(text(f"CREATE ROLE {papel} NOLOGIN"))
        conn.commit()
    try:
        monkeypatch.setattr(plataforma, "PAPEL_APP", papel)
        monkeypatch.delenv(plataforma.SENHA_APP_ENV, raising=False)
        assert cli.main(["banco", "senha-app"]) == 2
        monkeypatch.setenv(plataforma.SENHA_APP_ENV, "curta")
        assert cli.main(["banco", "senha-app"]) == 2
        monkeypatch.setenv(plataforma.SENHA_APP_ENV, senha)
        assert cli.main(["banco", "senha-app"]) == 0
        saida = capsys.readouterr()
        assert senha not in saida.out + saida.err
        with legado_engine.connect() as conn:
            verificador = conn.execute(
                text("SELECT rolcanlogin, rolpassword FROM pg_catalog.pg_authid WHERE rolname = :p"), {"p": papel}
            ).one()
        assert verificador[0] is True and verificador[1].startswith("SCRAM-SHA-256$")
        entrada = create_engine(legado_engine.url.set(username=papel, password=senha))
        with entrada.connect() as conn:
            assert conn.execute(text("SELECT current_user")).scalar_one() == papel
        entrada.dispose()

        monkeypatch.setattr(plataforma, "PAPEL_APP", papel + "_inexistente")
        assert cli.main(["banco", "senha-app"]) == 1
        assert "aplique as migrações" in capsys.readouterr().err
    finally:
        with legado_engine.connect() as conn:
            conn.execute(text(f"DROP ROLE IF EXISTS {papel}"))
            conn.commit()


def test_cli_banco_inalcancavel(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    senha = "segredo-que-nao-pode-vazar"
    monkeypatch.setenv("SENPAI_DATABASE_URL", f"postgresql+psycopg://senpai:{senha}@127.0.0.1:1/senpai_db")
    monkeypatch.setenv(plataforma.SENHA_APP_ENV, "S" * 30)
    assert cli.main(["admin", "conceder", "--email", "x@example.org"]) == 1
    assert cli.main(["banco", "senha-app"]) == 1
    assert cli.main(["admin", "graduacao", "--email", "x@example.org", "--graduacao", "dan1"]) == 1
    saida = capsys.readouterr()
    assert saida.err.count("erro do banco (OperationalError)") == 3
    assert senha not in saida.out + saida.err and "S" * 30 not in saida.out + saida.err


def test_outra_violacao_nao_vira_409(legado_engine: Engine) -> None:
    """Só os índices de vínculo viram 409; outra violação sobe como erro interno."""
    with Session(legado_engine) as db:
        servico = Dojos.__new__(Dojos)
        servico._db = db
        orfao = VinculoDojo(usuario_id=uuid.uuid4(), dojo_id=LEGACY_DOJO_ID, papel="gestor", situacao="ativo")
        with pytest.raises(IntegrityError, match="fk_vinculo_dojo_usuario_id"):
            servico._inserir(orfao)
