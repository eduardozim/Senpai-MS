"""Permissões configuráveis dos perfis do dojo (#281, etapa 4b; decisões PC1 a PC12).

Com tudo ligado, quem confere é a matriz (`test_autorizacao.py`). Aqui, cada permissão desligada: o que para, o que
continua e o que volta ao religar. O cenário é o das análises, com dados sintéticos.
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
import test_api_analises
from test_api_compartilhamento import _conceder, _get, _luta, _revisar
from test_api_dojos import V1, Mundo, Pessoa, _codigo
from test_api_midia import Midia

from senpai_backend.dojos.permissoes import DO_PAPEL, EXIGE, valem
from senpai_backend.models.acesso import GESTOR_ID, PERMISSIONS, SENSEI_ID

mundo = test_api_analises.mundo
cen = test_api_analises.cen

SEM = "sem-permissao"


def _mudar(quem: Pessoa, perfil: uuid.UUID, permissao: str, ligada: bool) -> httpx.Response:
    return quem.client.put(f"{V1}/admin/perfis/{perfil}/permissoes/{permissao}", json={"ligada": ligada})


def _desligar(cen: Midia, perfil: uuid.UUID, *permissoes: str) -> None:
    for permissao in permissoes:
        assert _mudar(cen.admin, perfil, permissao, False).status_code == 200


def _ligar(cen: Midia, perfil: uuid.UUID, *permissoes: str) -> None:
    for permissao in permissoes:
        assert _mudar(cen.admin, perfil, permissao, True).status_code == 200


def _convite(cen: Midia, quem: Pessoa, papel: str, para: str = "novo@example.org") -> httpx.Response:
    return quem.post(f"/dojos/{cen.a.id}/convites", {"email": para, "papel": papel})


def _mudancas(mundo: Mundo) -> list[tuple[Any, ...]]:
    return mundo.sql(
        "SELECT acao, alvo_tipo, alvo_id, dojo_id FROM app.auditoria WHERE acao LIKE 'plataforma.permissao%' "
        "ORDER BY em, acao"
    )


# --- Regra pura --------------------------------------------------------------------------------------------------


def test_catalogo() -> None:
    assert frozenset().union(*DO_PAPEL.values()) == set(PERMISSIONS)
    assert DO_PAPEL["kendoca"] == frozenset()
    # A exigência é sempre do mesmo papel e não depende de outra.
    for permissao, exigida in EXIGE.items():
        assert exigida not in EXIGE
        assert all(exigida in do_papel for do_papel in DO_PAPEL.values() if permissao in do_papel)


def test_valem() -> None:
    for papel, todas in DO_PAPEL.items():
        assert valem(papel, frozenset(PERMISSIONS)) == todas  # nunca além do teto do papel
        assert valem(papel, frozenset()) == frozenset()
        for permissao, exigida in EXIGE.items():
            assert permissao not in valem(papel, todas - {exigida})


# --- Administração -----------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_administrar(cen: Midia) -> None:
    sensei, gestor = cen.admin.get("/admin/perfis").json()
    assert [(p["id"], p["nome"], p["papel_base"], p["sistema"]) for p in (sensei, gestor)] == [
        (str(SENSEI_ID), "Sensei", "professor", True),
        (str(GESTOR_ID), "Gestor", "gestor", True),
    ]
    for perfil in (sensei, gestor):
        assert {p["permissao"] for p in perfil["permissoes"]} == DO_PAPEL[perfil["papel_base"]]
        assert all(p["ligada"] and p["vale"] and p["alterada_em"] is None for p in perfil["permissoes"])

    r = _mudar(cen.admin, SENSEI_ID, "ver_analises", False)
    assert r.status_code == 200, r.text
    situacao = {p["permissao"]: p for p in r.json()["permissoes"]}
    assert not situacao["ver_analises"]["ligada"] and situacao["ver_analises"]["alterada_em"] is not None
    # Revisar continua ligada, mas não vale sem a permissão que ela exige.
    revisar = situacao["revisar_golpes"]
    assert (revisar["ligada"], revisar["vale"], revisar["exige"]) == (True, False, "ver_analises")
    assert cen.admin.get("/admin/perfis").json() == [r.json(), gestor]

    # Repetir não muda nada nem audita de novo.
    assert _mudar(cen.admin, SENSEI_ID, "ver_analises", False).json() == r.json()
    _ligar(cen, SENSEI_ID, "ver_analises")
    assert sorted(_mudancas(cen.mundo)) == [
        ("plataforma.permissao_desligada", "permissao_ver_analises", SENSEI_ID, None),
        ("plataforma.permissao_ligada", "permissao_ver_analises", SENSEI_ID, None),
    ]


@pytest.mark.postgres
def test_administrar_recusado(cen: Midia) -> None:
    for pessoa in (cen.a.gestor, cen.a.professor, cen.a.kendoca, cen.fora):
        assert _codigo(pessoa.get("/admin/perfis")) == SEM
        assert _codigo(_mudar(pessoa, SENSEI_ID, "convidar", False)) == SEM
    # Só o que o papel tem: nada amplia o Sensei (PC2).
    for permissao in ("gerir_membros", "ver_email", "renomear_dojo"):
        assert _codigo(_mudar(cen.admin, SENSEI_ID, permissao, True)) == "nao-encontrado"
    assert _codigo(_mudar(cen.admin, uuid.uuid4(), "convidar", False)) == "nao-encontrado"
    assert _codigo(_mudar(cen.admin, SENSEI_ID, "mfa", False)) == "entrada-invalida"
    assert _mudancas(cen.mundo) == []


# --- Dojo --------------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_convidar(cen: Midia) -> None:
    p, g, dojo = cen.a.professor, cen.a.gestor, cen.a.id
    do_sensei = _convite(cen, p, "kendoca", "um@example.org").json()["id"]
    do_gestor = _convite(cen, g, "professor", "dois@example.org").json()["id"]

    _desligar(cen, SENSEI_ID, "convidar")
    assert _codigo(_convite(cen, p, "kendoca")) == SEM
    assert _convite(cen, g, "professor", "tres@example.org").status_code == 202
    # O convite já enviado continua valendo, e quem o fez ainda pode revogá-lo.
    assert p.delete(f"/dojos/{dojo}/convites/{do_sensei}").status_code == 204

    _desligar(cen, GESTOR_ID, "convidar")
    assert _codigo(_convite(cen, g, "kendoca")) == SEM
    assert _codigo(g.get(f"/dojos/{dojo}/convites")) == SEM
    novo = _convite(cen, cen.admin, "kendoca", "quatro@example.org")
    assert novo.status_code == 202  # o administrador não depende das permissões
    assert _codigo(g.delete(f"/dojos/{dojo}/convites/{novo.json()['id']}")) == SEM
    assert g.delete(f"/dojos/{dojo}/convites/{do_gestor}").status_code == 204

    _ligar(cen, SENSEI_ID, "convidar")
    assert _convite(cen, p, "kendoca").status_code == 202


@pytest.mark.postgres
def test_dois_perfis_somam_cada_um_no_seu_alcance(cen: Midia) -> None:
    """PC11: o gestor que também é sensei continua convidando pelo papel de sensei, só kendocas."""
    g = cen.a.gestor
    cen.mundo.convidar(g, cen.a.id, g, "professor")
    _desligar(cen, GESTOR_ID, "convidar", "ver_membros")
    assert _convite(cen, g, "kendoca").status_code == 202
    assert _codigo(_convite(cen, g, "professor")) == SEM
    # A lista vem no formato do sensei, sem os IDs dos vínculos.
    assert all(m["vinculo_id"] is None for m in g.get(f"/dojos/{cen.a.id}/membros").json())
    permissoes = {v["papel"]: v["permissoes"] for v in g.get("/me").json()["vinculos"]}
    assert permissoes["professor"] == sorted(DO_PAPEL["professor"])
    assert permissoes["gestor"] == ["criar_atividades", "renomear_dojo", "ver_analises"]


@pytest.mark.postgres
def test_membros_e_contas(cen: Midia) -> None:
    p, g, base = cen.a.professor, cen.a.gestor, f"/dojos/{cen.a.id}"
    _desligar(cen, SENSEI_ID, "ver_membros")
    assert _codigo(p.get(f"{base}/membros")) == SEM
    assert g.get(f"{base}/membros").json()[0]["vinculo_id"] is not None

    _desligar(cen, GESTOR_ID, "gerir_membros")
    vinculo = cen.a.vinculos["professor"]
    graduacao = f"{V1}{base}/membros/{p.id}/graduacao"
    assert _codigo(g.patch(f"{base}/vinculos/{vinculo}", {"papel": "gestor"})) == SEM
    assert _codigo(g.delete(f"{base}/vinculos/{vinculo}")) == SEM
    assert _codigo(g.client.put(graduacao, json={"graduacao": "dan1"})) == SEM
    assert g.get(f"{base}/contas").status_code == 200
    assert cen.admin.client.put(graduacao, json={"graduacao": "dan1"}).status_code == 200
    # Sair do dojo por conta própria não depende do perfil.
    assert p.delete(f"{base}/vinculos/{vinculo}").status_code == 204

    _ligar(cen, GESTOR_ID, "gerir_membros")
    _desligar(cen, GESTOR_ID, "ver_membros")
    outro = cen.a.vinculos["kendoca"]
    for r in (g.get(f"{base}/membros"), g.get(f"{base}/contas"), g.delete(f"{base}/vinculos/{outro}")):
        assert _codigo(r) == SEM


@pytest.mark.postgres
def test_ver_email(cen: Midia) -> None:
    g, base = cen.a.gestor, f"/dojos/{cen.a.id}"
    assert _convite(cen, cen.a.professor, "kendoca", "aluno@example.org").status_code == 202
    assert _convite(cen, g, "kendoca", "outro@example.org").status_code == 202

    def vistos(quem: Pessoa) -> set[str]:
        return {c["email"] for c in quem.get(f"{base}/convites").json() if c["situacao"] == "pendente"}

    assert vistos(g) == {"aluno@example.org", "outro@example.org"}
    assert cen.a.kendoca.email in {c["email"] for c in g.get(f"{base}/contas").json()}
    _desligar(cen, GESTOR_ID, "ver_email")
    contas = g.get(f"{base}/contas").json()
    assert len(contas) == 4 and all(c["email"] is None for c in contas)
    # O convite não vira outro caminho para o endereço: só aparece inteiro o que a pessoa mesma digitou.
    assert vistos(g) == {"a•••@example.org", "outro@example.org"}
    assert vistos(cen.admin) == {"aluno@example.org", "outro@example.org"}
    assert cen.a.kendoca.email in {c["email"] for c in cen.admin.get(f"{base}/contas").json()}


@pytest.mark.postgres
def test_renomear_dojo(cen: Midia) -> None:
    base = f"/dojos/{cen.a.id}"
    _desligar(cen, GESTOR_ID, "renomear_dojo")
    assert _codigo(cen.a.gestor.patch(base, {"nome": "Outro"})) == SEM
    assert cen.admin.patch(base, {"nome": "Outro"}).status_code == 200
    assert cen.a.gestor.get(base).json()["nome"] == "Outro"


@pytest.mark.postgres
def test_ninguem_aumenta_as_proprias(cen: Midia) -> None:
    """PC9: sem ver análises como gestor, a pessoa não se torna sensei para voltar a ver."""
    g, dojo = cen.a.gestor, cen.a.id
    segundo = cen.mundo.pessoa("gestor2a")
    proprio = cen.mundo.convidar(g, dojo, segundo, "gestor")["id"]
    _desligar(cen, GESTOR_ID, "ver_analises")
    assert _codigo(_convite(cen, segundo, "professor", segundo.email.upper())) == SEM
    assert _codigo(segundo.patch(f"/dojos/{dojo}/vinculos/{proprio}", {"papel": "professor"})) == SEM
    # Para outra pessoa, o gestor continua atribuindo o papel; e virar kendoca não dá permissão nenhuma.
    assert _convite(cen, segundo, "professor").status_code == 202
    assert segundo.patch(f"/dojos/{dojo}/vinculos/{proprio}", {"papel": "kendoca"}).status_code == 200


@pytest.mark.postgres
def test_gestor_completo_pode_ser_tambem_sensei(cen: Midia) -> None:
    """Com tudo ligado, a regra anterior continua: o gestor pode se tornar também sensei."""
    assert cen.mundo.convidar(cen.a.gestor, cen.a.id, cen.a.gestor, "professor")["papel"] == "professor"


# --- Ensino e análises ------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_atividades(cen: Midia) -> None:
    p, g, caminho = cen.a.professor, cen.a.gestor, f"/dojos/{cen.a.id}/atividades"
    antiga = p.post(caminho, {"titulo": "Keiko"}).json()["id"]
    outra = p.post(caminho, {"titulo": "Shiai"}).json()["id"]
    _desligar(cen, SENSEI_ID, "criar_atividades")
    assert _codigo(p.post(caminho, {"titulo": "x"})) == SEM
    assert g.post(caminho, {"titulo": "Shinsa"}).status_code == 201
    _desligar(cen, GESTOR_ID, "criar_atividades")
    assert _codigo(g.post(caminho, {"titulo": "x"})) == SEM
    # Todos continuam vendo, e o que já existe ainda pode ser cancelado.
    assert len(cen.a.kendoca.get(caminho).json()) == 3
    assert p.delete(f"{caminho}/{antiga}").status_code == 204
    assert g.delete(f"{caminho}/{outra}").status_code == 204


@pytest.mark.postgres
def test_analises(cen: Midia) -> None:
    k, p, g, dojo = cen.a.kendoca, cen.a.professor, cen.a.gestor, cen.a.id
    base = f"/dojos/{dojo}"
    luta = _luta(cen)
    evento = luta.eventos[0]["id"]
    for pessoa in (p, g):
        assert _conceder(k, dojo, pessoa, videos=True).status_code == 201
    meta = p.post(f"{base}/kendocas/{k.id}/metas", {"titulo": "Kamae"}).json()["id"]
    parecer = {"tipo": "feedback", "texto": "Bom ritmo"}

    def leituras(quem: Pessoa) -> list[httpx.Response]:
        return [
            quem.get(f"{base}/sessoes/{luta.sessao}"),
            quem.get(f"{base}/analises/{luta.analise}"),
            quem.get(f"{base}/analises/{luta.analise}/eventos"),
            quem.get(f"{base}/eventos/{evento}/revisoes"),
            quem.get(f"{base}/videos/{luta.video}/url"),
            quem.get(f"{base}/poses/{luta.pose}/url"),
            quem.get(f"{base}/compartilhamentos/recebidos"),
            *(_get(quem, f"{base}/{x}", kendoca_id=str(k.id)) for x in ("sessoes", "historico", "metas", "pareceres")),
        ]

    # Só revisar desligada: a leitura continua, e metas e pareceres também.
    _desligar(cen, SENSEI_ID, "revisar_golpes")
    assert _codigo(_revisar(p, dojo, evento, decisao="confirma")) == SEM
    assert all(r.status_code == 200 for r in leituras(p))
    assert p.post(f"{base}/kendocas/{k.id}/pareceres", parecer).status_code == 201
    _ligar(cen, SENSEI_ID, "revisar_golpes")
    assert _revisar(p, dojo, evento, decisao="confirma").status_code == 201

    _desligar(cen, SENSEI_ID, "escrever_metas")
    assert _codigo(p.post(f"{base}/kendocas/{k.id}/metas", {"titulo": "x"})) == SEM
    assert _codigo(p.post(f"{base}/kendocas/{k.id}/pareceres", parecer)) == SEM
    assert _codigo(p.patch(f"{base}/metas/{meta}", {"situacao": "concluida"})) == SEM
    _ligar(cen, SENSEI_ID, "escrever_metas")

    # Sem ver análises, nada do kendoca aparece, nem se escreve sobre ele; o gestor não é afetado.
    _desligar(cen, SENSEI_ID, "ver_analises")
    assert [_codigo(r) for r in leituras(p)] == [SEM] * 11
    assert _codigo(_revisar(p, dojo, evento, decisao="confirma")) == SEM
    assert _codigo(p.post(f"{base}/kendocas/{k.id}/pareceres", parecer)) == SEM
    assert all(r.status_code == 200 for r in leituras(g))
    # O titular continua lendo o que é dele, e um compartilhamento novo com esse sensei é recusado.
    assert all(r.status_code == 200 for r in leituras(k)[:6])
    assert _codigo(_conceder(cen.kendoca2, dojo, p)) == "destinatario-invalido"

    # O compartilhamento ficou guardado: religar devolve a leitura; revogado nesse meio-tempo, não.
    [do_gestor] = [c for c in k.get(f"{base}/compartilhamentos").json() if c["pessoa"]["id"] == str(g.id)]
    _desligar(cen, GESTOR_ID, "ver_analises")
    assert k.delete(f"{base}/compartilhamentos/{do_gestor['id']}").status_code in (200, 204)
    _ligar(cen, SENSEI_ID, "ver_analises")
    _ligar(cen, GESTOR_ID, "ver_analises")
    assert all(r.status_code == 200 for r in leituras(p))
    assert _codigo(leituras(g)[0]) == SEM
