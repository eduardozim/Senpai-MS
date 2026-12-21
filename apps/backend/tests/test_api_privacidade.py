"""Termos, consentimentos, responsável pelo menor e correção da data de nascimento (F06-07c1, #118; T6, T7 e T9).

Usa o cenário dos testes de vídeos (dois dojos e um segundo kendoca em A). O cadastro aceita 10 contas por IP a cada
15 minutos e o cenário já cria 9: antes de cadastrar o menor e o responsável, o relógio avança 16 minutos. Contas,
vídeos e dados são sintéticos.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pyotp
import pytest
import test_api_midia
from fastapi.testclient import TestClient
from poses_sinteticas import mp4
from sqlalchemy.exc import OperationalError
from test_api_dojos import SENHA, V1, Mundo, Pessoa, _codigo
from test_api_midia import Midia, _sessao, consentir

from senpai_backend import cli
from senpai_backend.dojos import plataforma
from senpai_backend.privacidade import servico as servico_privacidade
from senpai_backend.privacidade.termos import VERSAO, VERSAO_PREPARACAO

pytestmark = pytest.mark.postgres

mundo = test_api_midia.mundo
cen = test_api_midia.cen


@dataclass
class Conta:
    pessoa: Pessoa
    segredo: str


def _video(pessoa: Pessoa, dojo: str, sessao: str, declaracao: str = VERSAO) -> Any:
    dados = mp4()
    corpo = {
        "sha256": "a" * 64,
        "tamanho_bytes": len(dados),
        "tipo_midia": "video/mp4",
        "largura": 640,
        "altura": 480,
        "fps": 30,
        "declaracao_terceiros": declaracao,
    }
    return pessoa.post(f"/dojos/{dojo}/sessoes/{sessao}/videos", corpo)


def _nova_janela(mundo: Mundo) -> None:
    """O cenário gastou 9 das 10 contas da janela do IP: o relógio passa para a seguinte."""
    mundo.relogio.agora += timedelta(minutes=16)


def _cadastro_menor(mundo: Mundo, apelido: str, responsavel_email: str | None) -> tuple[TestClient, Any]:
    c = mundo.cliente()
    hoje = mundo.relogio.agora.date()
    corpo = {
        "email": f"{apelido}@example.org",
        "nome": apelido.title(),
        "senha": SENHA,
        "data_nascimento": date(hoje.year - 15, 1, 1).isoformat(),
        "responsavel_email": responsavel_email,
    }
    return c, c.post(f"{V1}/auth/cadastro", json=corpo)


def _login(c: TestClient, email: str) -> Any:
    return c.post(f"{V1}/auth/login", json={"email": email, "senha": SENHA})


def _ativar_mfa(mundo: Mundo, c: TestClient, email: str) -> Conta:
    assert _login(c, email).status_code == 200
    segredo = c.post(f"{V1}/auth/mfa/configurar").json()["segredo"]
    r = c.post(f"{V1}/auth/mfa/ativar", json={"codigo": pyotp.TOTP(segredo).at(mundo.relogio.agora)})
    assert r.status_code == 200, r.text
    return Conta(Pessoa(c, uuid.UUID(c.get(f"{V1}/me").json()["id"]), email), segredo)


def _entrar(mundo: Mundo, conta: Conta) -> None:
    mundo.relogio.agora += timedelta(seconds=31)  # o mesmo código TOTP não vale duas vezes
    assert _login(conta.pessoa.client, conta.pessoa.email).status_code == 200
    codigo = pyotp.TOTP(conta.segredo).at(mundo.relogio.agora)
    r = conta.pessoa.client.post(f"{V1}/auth/mfa/verificar", json={"codigo": codigo})
    assert r.status_code == 200, r.text


def _menor_com_responsavel(mundo: Mundo, apelido: str, responsavel: Pessoa) -> Conta:
    c, r = _cadastro_menor(mundo, apelido, responsavel.email)
    assert r.status_code == 202, r.text
    email = f"{apelido}@example.org"
    assert c.post(f"{V1}/auth/email/confirmar", json={"token": mundo.token(email)}).status_code == 200
    r = responsavel.post("/responsaveis/confirmar", {"token": mundo.token(responsavel.email)})
    assert r.status_code == 200, r.text
    return _ativar_mfa(mundo, c, email)


def _situacao(mundo: Mundo, pessoa: Pessoa) -> str:
    valor: str = mundo.sql("SELECT situacao FROM app.usuario WHERE id = :u", u=pessoa.id)[0][0]
    return valor


def _acoes_do_alvo(mundo: Mundo, alvo: uuid.UUID) -> list[str]:
    return [a for (a,) in mundo.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :a ORDER BY em, id", a=alvo)]


def _conceder_pelo(responsavel: Pessoa, menor: Pessoa, dojo: str, finalidade: str, versao: str = VERSAO) -> Any:
    caminho = f"/responsaveis/menores/{menor.id}/dojos/{dojo}/consentimentos"
    return responsavel.post(caminho, {"finalidade": finalidade, "versao_termo": versao})


def _revogar_pelo(responsavel: Pessoa, menor: Pessoa, dojo: str, consentimento: str) -> Any:
    return responsavel.delete(f"/responsaveis/menores/{menor.id}/dojos/{dojo}/consentimentos/{consentimento}")


# --- Termos ----------------------------------------------------------------------------------------------------


def test_termos(mundo: Mundo) -> None:
    """Públicos, sem sessão; todos marcados como rascunho (N8)."""
    r = mundo.cliente().get(f"{V1}/termos")
    assert r.status_code == 200
    termos = r.json()
    assert {(t["chave"], t["publico"]) for t in termos} == {
        ("servico", "titular"),
        ("servico", "responsavel"),
        ("treino", "titular"),
        ("treino", "responsavel"),
        ("terceiros", "titular"),
        ("menor", "menor"),
        ("preparacao-ia", "titular"),  # pessoal, com versão própria (A2, Senpai_Mobile_Android#2)
    }
    assert all(t["rascunho"] and t["texto"].startswith("RASCUNHO") for t in termos)
    assert all(t["versao"] == (VERSAO_PREPARACAO if t["chave"] == "preparacao-ia" else VERSAO) for t in termos)


# --- Consentimentos do titular -----------------------------------------------------------------------------------


def test_consentimentos_do_titular(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    caminho = f"/dojos/{dojo}/consentimentos"
    assert k.get(caminho).json() == []
    assert _codigo(k.post(caminho, {"finalidade": "servico", "versao_termo": "antiga"})) == "termo-desatualizado"
    assert k.post(caminho, {"finalidade": "marketing", "versao_termo": VERSAO}).status_code == 422

    # Sem o consentimento de serviço, o vídeo é recusado; com ele, a declaração sobre terceiros também é exigida.
    sessao = _sessao(k, dojo)
    assert _codigo(_video(k, dojo, sessao)) == "consentimento-ausente"
    r = k.post(caminho, {"finalidade": "servico", "versao_termo": VERSAO})
    assert r.status_code == 201
    servico = r.json()
    assert (servico["finalidade"], servico["versao_termo"], servico["pelo_responsavel"]) == ("servico", VERSAO, False)
    assert servico["revogado_em"] is None
    again = k.post(caminho, {"finalidade": "servico", "versao_termo": VERSAO})
    assert again.status_code == 200 and again.json()["id"] == servico["id"]
    assert _codigo(_video(k, dojo, sessao, declaracao="antiga")) == "termo-desatualizado"
    r = _video(k, dojo, sessao)
    assert r.status_code == 201 and r.json()["video"]["consentimento_id"] == servico["id"]

    cen.mundo.relogio.agora += timedelta(seconds=1)  # a lista sai na ordem da concessão
    treino = consentir(k, dojo, "treino")
    assert [c["id"] for c in k.get(caminho).json()] == [servico["id"], treino["id"]]
    # O treino continua bloqueado: o consentimento só fica registrado.
    assert cen.mundo.sql("SELECT bool_and(bloqueado_treino) FROM app.video") == [(True,)]

    # Só o kendoca do dojo; os outros, pelas regras da Q8.
    for pessoa, codigo in ((cen.a.professor, "sem-permissao"), (cen.b.kendoca, "nao-encontrado")):
        assert _codigo(pessoa.post(caminho, {"finalidade": "servico", "versao_termo": VERSAO})) == codigo
        assert _codigo(pessoa.get(caminho)) == codigo
        assert _codigo(pessoa.delete(f"{caminho}/{servico['id']}")) == codigo

    # Revogar: só o próprio e só uma vez; o vídeo seguinte é recusado.
    do_outro = consentir(cen.kendoca2, dojo)
    assert _codigo(k.delete(f"{caminho}/{do_outro['id']}")) == "nao-encontrado"
    assert _codigo(k.delete(f"{caminho}/{uuid.uuid4()}")) == "nao-encontrado"
    assert k.delete(f"{caminho}/{servico['id']}").status_code == 204
    assert _codigo(k.delete(f"{caminho}/{servico['id']}")) == "consentimento-encerrado"
    assert _codigo(_video(k, dojo, sessao)) == "consentimento-ausente"
    novo = consentir(k, dojo)
    assert novo["id"] != servico["id"]
    acoes = [a for (a,) in cen.mundo.sql("SELECT acao FROM app.auditoria WHERE acao LIKE 'consentimento.%'")]
    assert sorted(acoes) == ["consentimento.concedido"] * 4 + ["consentimento.revogado"]


def test_conflito_ao_conceder(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    """Dois pedidos ao mesmo tempo: o índice único segura o segundo, que responde 409."""
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    monkeypatch.setattr(servico_privacidade, "vigente", lambda db, titular_id, dojo_id, finalidade: None)
    r = k.post(f"/dojos/{dojo}/consentimentos", {"finalidade": "servico", "versao_termo": VERSAO})
    assert _codigo(r) == "consentimento-conflito"
    assert cen.mundo.sql("SELECT count(*) FROM app.consentimento") == [(1,)]


# --- Menor de idade e responsável --------------------------------------------------------------------------------


def test_cadastro_e_confirmacao_do_responsavel(cen: Midia) -> None:
    m = cen.mundo
    _nova_janela(m)
    responsavel = m.pessoa("responsavel")
    email_menor = "menor@example.org"

    # O e-mail do responsável é obrigatório, válido e de outra pessoa.
    assert _codigo(_cadastro_menor(m, "menor", None)[1]) == "menor-requer-responsavel"
    assert _codigo(_cadastro_menor(m, "menor", "sem-arroba")[1]) == "email-invalido"
    assert _codigo(_cadastro_menor(m, "menor", email_menor.upper())[1]) == "responsavel-invalido"
    c, r = _cadastro_menor(m, "menor", responsavel.email.upper())
    assert r.status_code == 202
    assert m.sql("SELECT email, token_sha256 FROM app.responsavel") == [(responsavel.email, None)]
    assert _codigo(_login(c, email_menor)) == "email-nao-confirmado"

    # Confirmado o e-mail do menor, o responsável recebe o link; o menor espera.
    assert c.post(f"{V1}/auth/email/confirmar", json={"token": m.token(email_menor)}).status_code == 200
    token = m.token(responsavel.email)
    assert "/responsavel/confirmar?token=" in m.ultimo_email(responsavel.email).get_content()
    menor_id = m.sql("SELECT menor_id FROM app.responsavel")[0][0]
    assert m.sql("SELECT situacao FROM app.usuario WHERE id = :u", u=menor_id) == [("pendente_responsavel",)]
    assert _codigo(_login(c, email_menor)) == "aguardando-responsavel"
    assert m.token(responsavel.email) == token  # ainda válido: não reenvia

    # Vencido o link, o login com a senha certa reenvia outro; o antigo deixa de valer.
    m.sql("UPDATE app.responsavel SET expira_em = :e", e=m.relogio.agora - timedelta(minutes=1))
    assert _codigo(responsavel.post("/responsaveis/confirmar", {"token": token})) == "token-invalido"
    assert _codigo(_login(c, email_menor)) == "aguardando-responsavel"
    novo = m.token(responsavel.email)
    assert novo != token
    assert _codigo(responsavel.post("/responsaveis/confirmar", {"token": token})) == "token-invalido"

    # Só uma conta adulta do e-mail indicado confirma.
    assert _codigo(cen.fora.post("/responsaveis/confirmar", {"token": novo})) == "responsavel-outro-email"
    m.sql("UPDATE app.usuario SET data_nascimento = '2015-01-01' WHERE id = :u", u=responsavel.id)
    assert _codigo(responsavel.post("/responsaveis/confirmar", {"token": novo})) == "responsavel-menor"
    m.sql("UPDATE app.usuario SET data_nascimento = '1990-01-01' WHERE id = :u", u=responsavel.id)
    # Suspensa pela administração enquanto esperava, a conta continua suspensa depois da confirmação.
    m.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=menor_id)
    r = responsavel.post("/responsaveis/confirmar", {"token": novo})
    assert r.status_code == 200
    assert (r.json()["id"], r.json()["situacao"]) == (str(menor_id), "suspensa")
    m.sql("UPDATE app.usuario SET situacao = 'ativa' WHERE id = :u", u=menor_id)
    assert _codigo(responsavel.post("/responsaveis/confirmar", {"token": novo})) == "token-invalido"

    menor = _ativar_mfa(m, c, email_menor).pessoa
    assert [u["id"] for u in responsavel.get("/responsaveis/menores").json()] == [str(menor.id)]
    # Ações da mesma transação têm o mesmo horário: a comparação não depende da ordem entre elas.
    assert sorted(_acoes_do_alvo(m, menor.id)) == [
        "identidade.cadastro",
        "identidade.email_confirmado",
        "identidade.login_aceito",
        "identidade.mfa_ativado",
        "identidade.responsavel_convidado",
        "identidade.responsavel_convidado",
        "responsavel.confirmado",
    ]
    for segredo in (token, novo):
        assert not m.sql("SELECT 1 FROM app.auditoria WHERE acao LIKE :s", s=f"%{segredo}%")


def test_responsavel_gerencia_os_consentimentos(cen: Midia) -> None:
    m, a = cen.mundo, cen.a
    _nova_janela(m)
    responsavel = m.pessoa("responsavel")
    conta = _menor_com_responsavel(m, "menor", responsavel)
    menor = conta.pessoa
    m.convidar(a.gestor, a.id, menor, "kendoca")
    proprios = f"/dojos/{a.id}/consentimentos"

    # O menor não concede nem revoga; vê os consentimentos, e sem o de serviço não envia vídeo.
    assert _codigo(menor.post(proprios, {"finalidade": "servico", "versao_termo": VERSAO})) == (
        "consentimento-do-responsavel"
    )
    assert _codigo(menor.delete(f"{proprios}/{uuid.uuid4()}")) == "consentimento-do-responsavel"
    assert menor.get(proprios).json() == []
    sessao = _sessao(menor, a.id)
    assert _codigo(_video(menor, a.id, sessao)) == "consentimento-ausente"

    # O responsável vê o perfil, os vínculos ativos e os consentimentos.
    detalhe = responsavel.get(f"/responsaveis/menores/{menor.id}").json()
    assert (detalhe["nome"], detalhe["situacao"], detalhe["consentimentos"]) == ("Menor", "ativa", [])
    assert [(v["dojo_id"], v["dojo_nome"], v["papel"]) for v in detalhe["vinculos"]] == [(a.id, "Dojo a", "kendoca")]

    # Concede pelo menor: versão vigente, só nos dojos dele.
    assert _codigo(_conceder_pelo(responsavel, menor, a.id, "servico", "antiga")) == "termo-desatualizado"
    assert _codigo(_conceder_pelo(responsavel, menor, cen.b.id, "servico")) == "nao-encontrado"
    r = _conceder_pelo(responsavel, menor, a.id, "servico")
    assert r.status_code == 201 and r.json()["pelo_responsavel"] is True
    servico = r.json()
    assert _conceder_pelo(responsavel, menor, a.id, "servico").json()["id"] == servico["id"]
    assert [c["id"] for c in menor.get(proprios).json()] == [servico["id"]]
    assert _video(menor, a.id, sessao).status_code == 201
    treino = _conceder_pelo(responsavel, menor, a.id, "treino").json()

    # Revogar o treino não muda a conta; revogar o serviço a suspende e encerra as sessões do menor.
    assert _revogar_pelo(responsavel, menor, a.id, treino["id"]).status_code == 204
    assert _situacao(m, menor) == "ativa"
    assert _codigo(_revogar_pelo(responsavel, menor, cen.b.id, servico["id"])) == "nao-encontrado"
    assert _codigo(_revogar_pelo(responsavel, menor, a.id, str(uuid.uuid4()))) == "nao-encontrado"
    assert _revogar_pelo(responsavel, menor, a.id, servico["id"]).status_code == 204
    assert _codigo(_revogar_pelo(responsavel, menor, a.id, servico["id"])) == "consentimento-encerrado"
    assert _situacao(m, menor) == "suspensa_responsavel"
    assert _codigo(menor.get("/me")) == "nao-autenticado"
    assert _codigo(_login(menor.client, menor.email)) == "conta-suspensa"

    # O treino não reativa; o serviço, sim.
    assert _conceder_pelo(responsavel, menor, a.id, "treino").status_code == 201
    assert _situacao(m, menor) == "suspensa_responsavel"
    assert _conceder_pelo(responsavel, menor, a.id, "servico").status_code == 201
    assert _situacao(m, menor) == "ativa"
    _entrar(m, conta)
    assert menor.get("/me").status_code == 200

    # Suspensa pela administração, a conta não muda pelas ações do responsável.
    servico = next(c for c in menor.get(proprios).json() if c["finalidade"] == "servico" and not c["revogado_em"])
    m.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=menor.id)
    assert _revogar_pelo(responsavel, menor, a.id, servico["id"]).status_code == 204
    assert _conceder_pelo(responsavel, menor, a.id, "servico").status_code == 201
    assert _situacao(m, menor) == "suspensa"
    m.sql("UPDATE app.usuario SET situacao = 'ativa' WHERE id = :u", u=menor.id)

    # Outra pessoa não alcança o menor.
    assert cen.fora.get("/responsaveis/menores").json() == []
    assert _codigo(cen.fora.get(f"/responsaveis/menores/{menor.id}")) == "nao-encontrado"
    assert _codigo(_conceder_pelo(cen.fora, menor, a.id, "servico")) == "nao-encontrado"
    acoes = _acoes_do_alvo(m, menor.id)
    for acao in ("responsavel.confirmado", "responsavel.menor_lido", "privacidade.conta_suspensa"):
        assert acao in acoes
    assert acoes.count("privacidade.conta_reativada") == 1 and "acesso.negado" in acoes

    # Atingida a idade mínima, o responsável perde o acesso; no login seguinte a tutela termina e a conta sai da
    # suspensão do responsável.
    assert _revogar_pelo(responsavel, menor, a.id, menor.get(proprios).json()[-1]["id"]).status_code == 204
    assert _situacao(m, menor) == "suspensa_responsavel"
    m.sql("UPDATE app.usuario SET data_nascimento = '2000-01-01' WHERE id = :u", u=menor.id)
    assert responsavel.get("/responsaveis/menores").json() == []
    assert _codigo(responsavel.get(f"/responsaveis/menores/{menor.id}")) == "nao-encontrado"
    _entrar(m, conta)
    assert _situacao(m, menor) == "ativa"
    assert m.sql("SELECT count(*) FROM app.responsavel WHERE encerrado_em IS NOT NULL") == [(1,)]
    assert "privacidade.tutela_encerrada" in _acoes_do_alvo(m, menor.id)
    # Adulto, ele mesmo concede; o consentimento do responsável, se vigente, é trocado pelo dele.
    proprio = consentir(menor, a.id, "treino")
    assert proprio["pelo_responsavel"] is False
    vigentes = [c for c in menor.get(proprios).json() if c["finalidade"] == "treino" and not c["revogado_em"]]
    assert [c["id"] for c in vigentes] == [proprio["id"]]


# --- Correção da data de nascimento (T9) ------------------------------------------------------------------------


def test_cli_data_nascimento(cen: Midia, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    m, k = cen.mundo, cen.a.kendoca

    def rodar(*args: str) -> tuple[int, str]:
        codigo = cli.main(["admin", "data-nascimento", *args])
        saida = capsys.readouterr()
        return codigo, saida.out + saida.err

    capsys.readouterr()
    assert rodar("--email", k.email)[0] == 2
    monkeypatch.setenv("SENPAI_IDADE_MINIMA", "abc")
    codigo, saida = rodar("--email", k.email, "--data", "1991-02-03")
    assert codigo == 2 and "SENPAI_IDADE_MINIMA" in saida
    monkeypatch.delenv("SENPAI_IDADE_MINIMA")
    assert rodar("--email", k.email, "--data", "2999-01-01") == (1, "recusado: data de nascimento inválida\n")
    assert rodar("--email", "sem-arroba", "--data", "1991-02-03") == (1, "recusado: e-mail inválido\n")
    assert rodar("--email", "ninguem@example.org", "--data", "1991-02-03") == (1, "recusado: conta não encontrada\n")
    assert rodar("--email", k.email, "--data", "1990-01-01") == (0, "a data já era essa; nada mudou\n")
    hoje = m.relogio.agora.date()
    codigo, saida = rodar("--email", k.email, "--data", date(hoje.year - 10, 1, 1).isoformat())
    assert codigo == 1 and "menor de idade" in saida and k.email not in saida
    assert rodar("--email", k.email.upper(), "--data", "1991-02-03") == (0, "data de nascimento corrigida\n")
    assert k.get("/me").json()["data_nascimento"] == "1991-02-03"

    # Um menor com responsável: continuar menor mantém a tutela; passar a adulto a encerra.
    menor = cen.kendoca2
    m.sql("UPDATE app.usuario SET data_nascimento = :d WHERE id = :u", d=date(hoje.year - 15, 1, 1), u=menor.id)
    m.sql(
        # Criado um dia antes: o relógio do Windows e o do PostgreSQL (no WSL) podem diferir por milissegundos.
        "INSERT INTO app.responsavel (menor_id, email, responsavel_id, confirmado_em, criado_em) "
        "VALUES (:m, :e, :r, now() - interval '1 day', now() - interval '1 day')",
        m=menor.id,
        e=cen.fora.email,
        r=cen.fora.id,
    )
    assert rodar("--email", menor.email, "--data", date(hoje.year - 14, 1, 1).isoformat())[0] == 0
    assert m.sql("SELECT count(*) FROM app.responsavel WHERE encerrado_em IS NULL") == [(1,)]
    assert rodar("--email", menor.email, "--data", "2000-05-06") == (0, "data de nascimento corrigida\n")
    assert m.sql("SELECT count(*) FROM app.responsavel WHERE encerrado_em IS NULL") == [(0,)]
    assert _situacao(m, menor) == "ativa"
    acoes = _acoes_do_alvo(m, menor.id)
    assert (acoes.count("plataforma.data_nascimento_corrigida"), acoes.count("privacidade.tutela_encerrada")) == (2, 1)

    def falhar(*_args: object) -> plataforma.Correcao:
        raise OperationalError("SELECT 1", {}, Exception("x"))

    monkeypatch.setattr(plataforma, "corrigir_nascimento", falhar)
    assert rodar("--email", k.email, "--data", "1991-02-03") == (1, "falhou: erro do banco (OperationalError)\n")
