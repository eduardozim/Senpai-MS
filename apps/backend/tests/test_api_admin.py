"""Administração da plataforma pela API e pela linha de comando (F06-08b, #126; decisões U7, U8 e V1 a V7).

O cenário dos dojos (F06-04): dois dojos, A e B, cada um com gestor, professor e kendoca, mais o administrador da
plataforma e uma conta sem vínculo. Contas e dados são sintéticos.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import httpx
import pytest
import test_api_dojos
from test_api_dojos import SENHA, V1, Cenario, Mundo, Pessoa, _codigo

from senpai_backend import cli
from senpai_backend.models.dominio import LEGACY_DOJO_ID

pytestmark = pytest.mark.postgres

# As mesmas fixtures dos dojos.
mundo = test_api_dojos.mundo
cen = test_api_dojos.cen

CAMPOS = {"id", "nome", "criado_em", "gestores", "professores", "kendocas", "convites_pendentes"}


def _login(pessoa: Pessoa) -> httpx.Response:
    return pessoa.client.post(f"{V1}/auth/login", json={"email": pessoa.email, "senha": SENHA})


def _situacao(m: Mundo, pessoa: Pessoa) -> str:
    valor: str = m.sql("SELECT situacao FROM app.usuario WHERE id = :u", u=pessoa.id)[0][0]
    return valor


def _acoes(m: Mundo, alvo: uuid.UUID) -> list[tuple[str, uuid.UUID | None]]:
    linhas = m.sql(
        "SELECT acao, ator_id FROM app.auditoria WHERE alvo_id = :a AND acao LIKE 'plataforma.%' ORDER BY em, id",
        a=alvo,
    )
    return [(acao, ator) for acao, ator in linhas]


def _negados(m: Mundo, ator: Pessoa) -> int:
    valor: int = m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado' AND ator_id = :u", u=ator.id)[
        0
    ][0]
    return valor


def _dojos(pessoa: Pessoa, **params: Any) -> httpx.Response:
    return pessoa.client.get(f"{V1}/admin/dojos", params=params)


def _suspender(quem: Pessoa, alvo: uuid.UUID | str, motivo: str = "seguranca") -> httpx.Response:
    return quem.post(f"/admin/usuarios/{alvo}/suspender", {"motivo": motivo})


def _reativar(quem: Pessoa, alvo: uuid.UUID | str) -> httpx.Response:
    return quem.post(f"/admin/usuarios/{alvo}/reativar")


# --- Dojos da plataforma (V1) ------------------------------------------------------------------------------------


def test_lista_de_dojos(cen: Cenario) -> None:
    m, admin, a, b = cen.mundo, cen.admin, cen.a, cen.b
    r = _dojos(admin)
    assert r.status_code == 200, r.text
    dojos = {d["id"]: d for d in r.json()}
    assert set(dojos) == {a.id, b.id} and str(LEGACY_DOJO_ID) not in dojos
    assert all(set(d) == CAMPOS for d in dojos.values())
    contagens = ("gestores", "professores", "kendocas", "convites_pendentes")
    assert tuple(dojos[a.id][c] for c in contagens) == (1, 1, 1, 0)
    # Só metadados: nenhum nome nem e-mail de membro.
    assert all(p.email not in r.text for p in (a.gestor, a.professor, a.kendoca, b.gestor))

    # Convite pendente conta; o vínculo encerrado, não.
    assert (
        a.gestor.post(f"/dojos/{a.id}/convites", {"email": "novo@example.org", "papel": "kendoca"}).status_code == 202
    )
    assert a.gestor.delete(f"/dojos/{a.id}/vinculos/{a.vinculos['kendoca']}").status_code == 204
    [depois] = [d for d in _dojos(admin).json() if d["id"] == a.id]
    assert tuple(depois[c] for c in contagens) == (1, 1, 0, 1)

    # Paginação: do mais novo para o mais antigo, pelo último item da página anterior.
    [primeiro] = _dojos(admin, limite=1).json()
    seguinte = {"limite": 1, "antes": primeiro["criado_em"], "antes_id": primeiro["id"]}
    [segundo] = _dojos(admin, **seguinte).json()
    assert {primeiro["id"], segundo["id"]} == {a.id, b.id}
    assert _dojos(admin, limite=1, antes=segundo["criado_em"], antes_id=segundo["id"]).json() == []
    for limite in (0, 101):
        assert _codigo(_dojos(admin, limite=limite)) == "entrada-invalida"

    # Só o administrador da plataforma.
    for pessoa in (a.gestor, cen.fora):
        assert _codigo(_dojos(pessoa)) == "sem-permissao"
    assert _negados(m, a.gestor) == 1
    assert _codigo(m.cliente().get(f"{V1}/admin/dojos")) == "nao-autenticado"


# --- Suspensão e reativação pela API (V2 a V5) ------------------------------------------------------------------


def _situacao_membro(quem: Pessoa, dojo_id: str, usuario_id: uuid.UUID) -> str | None:
    [membro] = [m for m in quem.get(f"/dojos/{dojo_id}/membros").json() if m["usuario_id"] == str(usuario_id)]
    situacao: str | None = membro["conta_situacao"]
    return situacao


def test_suspender_e_reativar(cen: Cenario) -> None:
    m, admin, a = cen.mundo, cen.admin, cen.a
    k = a.kendoca
    assert _codigo(_suspender(admin, k.id, "outro")) == "entrada-invalida"
    assert _codigo(admin.post(f"/admin/usuarios/{k.id}/suspender", {})) == "entrada-invalida"
    assert _codigo(_suspender(admin, "nao-e-uuid")) == "entrada-invalida"

    r = _suspender(admin, k.id)
    assert r.status_code == 200, r.text
    assert r.json() == {"id": str(k.id), "situacao": "suspensa"}
    # As sessões terminaram e o login é recusado; vínculo e dados ficam (V5).
    assert _codigo(k.get("/me")) == "nao-autenticado"
    assert _codigo(_login(k)) == "conta-suspensa"
    assert m.sql("SELECT situacao FROM app.vinculo_dojo WHERE id = :v", v=a.vinculos["kendoca"]) == [("ativo",)]
    assert _codigo(_suspender(admin, k.id, "uso_indevido")) == "situacao-incompativel"
    # A lista de membros mostra a conta suspensa só ao administrador (F07-07d, GG1).
    assert _situacao_membro(admin, a.id, k.id) == "suspensa"
    assert _situacao_membro(a.gestor, a.id, k.id) is None
    [(motivo, por, reativada)] = m.sql(
        "SELECT motivo, suspensa_por, reativada_em FROM app.suspensao WHERE usuario_id = :u", u=k.id
    )
    assert (motivo, por, reativada) == ("seguranca", admin.id, None)

    r = _reativar(admin, k.id)
    assert r.status_code == 200, r.text
    assert r.json() == {"id": str(k.id), "situacao": "ativa"}
    assert _codigo(_reativar(admin, k.id)) == "situacao-incompativel"
    assert _situacao_membro(admin, a.id, k.id) == "ativa"
    [(por, reativada)] = m.sql("SELECT reativada_por, reativada_em FROM app.suspensao WHERE usuario_id = :u", u=k.id)
    assert por == admin.id and reativada is not None
    assert _login(k).status_code == 200
    assert _acoes(m, k.id) == [("plataforma.conta_suspensa", admin.id), ("plataforma.conta_reativada", admin.id)]

    # Uma segunda suspensão abre outra linha; a anterior continua encerrada.
    assert _suspender(admin, k.id, "pedido_do_titular").status_code == 200
    assert m.sql("SELECT count(*) FROM app.suspensao WHERE usuario_id = :u", u=k.id) == [(2,)]


def test_quem_suspende_e_quem_nao(cen: Cenario) -> None:
    m, admin, a, b = cen.mundo, cen.admin, cen.a, cen.b
    # Só o administrador; o gestor não suspende nem quem é do próprio dojo.
    for acao in (_suspender, _reativar):
        assert _codigo(acao(a.gestor, a.kendoca.id)) == "sem-permissao"
    assert _negados(m, a.gestor) == 2
    # Nem a si mesmo nem outro administrador, pela API (V4).
    m.sql("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)", u=b.gestor.id)
    assert _codigo(_suspender(admin, admin.id)) == "sem-permissao"
    assert _codigo(_suspender(admin, b.gestor.id)) == "sem-permissao"
    assert _situacao(m, b.gestor) == "ativa"
    assert _codigo(_suspender(admin, uuid.uuid4())) == "nao-encontrado"
    # Só `ativa` -> `suspensa` e `suspensa` -> `ativa`; a suspensão pelo responsável é dele.
    for situacao in ("exclusao_pendente", "pendente_responsavel", "suspensa_responsavel"):
        m.sql("UPDATE app.usuario SET situacao = :s WHERE id = :u", s=situacao, u=cen.fora.id)
        assert _codigo(_suspender(admin, cen.fora.id)) == "situacao-incompativel"
        assert _codigo(_reativar(admin, cen.fora.id)) == "situacao-incompativel"
    assert m.sql("SELECT count(*) FROM app.suspensao") == [(0,)]


# --- Linha de comando (V6 e V7) ---------------------------------------------------------------------------------


def test_cli_suspender_e_reativar(cen: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    m, admin, fora = cen.mundo, cen.admin, cen.fora

    def rodar(*args: str) -> tuple[int, str]:
        codigo = cli.main(["admin", *args])
        saida = capsys.readouterr()
        return codigo, saida.out + saida.err

    capsys.readouterr()
    # Pela linha de comando, também um administrador.
    assert rodar("suspender", "--email", admin.email.upper(), "--motivo", "seguranca") == (
        0,
        "conta suspensa; as sessões terminaram\n",
    )
    assert _codigo(admin.get("/me")) == "nao-autenticado"
    capsys.readouterr()  # o log da requisição
    assert m.sql("SELECT suspensa_por FROM app.suspensao WHERE usuario_id = :u", u=admin.id) == [(None,)]
    assert rodar("suspender", "--email", admin.email, "--motivo", "seguranca") == (
        1,
        "recusado: só uma conta ativa pode ser suspensa\n",
    )
    assert rodar("suspender", "--email", admin.email)[0] == 2
    assert rodar("reativar", "--email", admin.email) == (0, "conta reativada\n")
    assert _acoes(m, admin.id) == [("plataforma.conta_suspensa", None), ("plataforma.conta_reativada", None)]
    codigo, saida = rodar("reativar", "--email", admin.email)
    assert codigo == 1 and saida.startswith("recusado: só uma conta suspensa") and admin.email not in saida
    assert rodar("reativar", "--email", "ninguem@example.org") == (1, "recusado: conta não encontrada\n")
    assert rodar("suspender", "--email", "sem-arroba", "--motivo", "seguranca") == (1, "recusado: e-mail inválido\n")

    # O menor sem responsável (V7): com o responsável vigente, a decisão é dele; sem ele, a linha de comando reativa.
    m.sql("UPDATE app.usuario SET situacao = 'suspensa_responsavel' WHERE id = :u", u=fora.id)
    m.sql(
        "INSERT INTO app.responsavel (menor_id, email, responsavel_id, confirmado_em) VALUES (:m, :e, :r, now())",
        m=fora.id,
        e=cen.a.gestor.email,
        r=cen.a.gestor.id,
    )
    assert rodar("reativar", "--email", fora.email)[0] == 1
    m.sql("UPDATE app.responsavel SET encerrado_em = now() WHERE menor_id = :u", u=fora.id)
    assert rodar("reativar", "--email", fora.email) == (0, "conta reativada\n")
    assert _situacao(m, fora) == "ativa"

    # Conta suspensa sem linha em `suspensao` (suspensa antes da F06-08b): reativa do mesmo jeito.
    m.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=fora.id)
    assert rodar("reativar", "--email", fora.email) == (0, "conta reativada\n")
    assert m.sql("SELECT count(*) FROM app.suspensao WHERE usuario_id = :u", u=fora.id) == [(0,)]


def test_cli_suspensao_sem_banco(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    senha = "segredo-que-nao-pode-vazar"
    monkeypatch.setenv("SENPAI_DATABASE_URL", f"postgresql+psycopg://senpai:{senha}@127.0.0.1:1/senpai_db")
    assert cli.main(["admin", "suspender", "--email", "x@example.org", "--motivo", "seguranca"]) == 1
    assert cli.main(["admin", "reativar", "--email", "x@example.org"]) == 1
    saida = capsys.readouterr()
    assert saida.err.count("erro do banco (OperationalError)") == 2
    assert senha not in saida.out + saida.err


def test_maioridade_reativa_o_menor_sem_responsavel(cen: Cenario) -> None:
    """No login, quem já é maior sai de `suspensa_responsavel` mesmo sem vínculo com o responsável (V7)."""
    m, fora = cen.mundo, cen.fora
    hoje = m.relogio.agora.date()
    m.sql(
        "UPDATE app.usuario SET situacao = 'suspensa_responsavel', data_nascimento = :d WHERE id = :u",
        d=date(hoje.year - 15, 1, 1),
        u=fora.id,
    )
    assert _codigo(_login(fora)) == "conta-suspensa"
    assert _situacao(m, fora) == "suspensa_responsavel"
    m.sql("UPDATE app.usuario SET data_nascimento = '1990-01-01' WHERE id = :u", u=fora.id)
    assert _login(fora).status_code == 200
    assert _situacao(m, fora) == "ativa"
    acoes = m.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :u AND acao LIKE 'privacidade.%'", u=fora.id)
    assert acoes == [("privacidade.tutela_encerrada",)]
