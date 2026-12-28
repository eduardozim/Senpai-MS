"""Perfis criados pelo administrador a partir de Sensei e Gestor (#281, etapa 4c; decisões PD1 a PD10).

O cenário é o das análises, com dados sintéticos. As permissões dos originais ficam em `test_permissoes.py`.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
import test_api_analises
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_api_compartilhamento import _conceder, _luta, _revisar
from test_api_conta import _baixar, _dados, _trabalhador
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia

from senpai_backend.dojos.permissoes import DO_PAPEL, nome_reservado, normalizar_nome
from senpai_backend.models.acesso import GESTOR_ID, SENSEI_ID

mundo = test_api_analises.mundo
cen = test_api_analises.cen

SEM = "sem-permissao"
INDISPONIVEL = "nome-de-perfil-indisponivel"


def _pedir(quem: Pessoa, nome: str, papel: str, *ligadas: str) -> httpx.Response:
    return quem.post("/admin/perfis", {"nome": nome, "papel_base": papel, "permissoes": list(ligadas)})


def _criar(cen: Midia, nome: str, papel: str, *ligadas: str) -> str:
    r = _pedir(cen.admin, nome, papel, *ligadas)
    assert r.status_code == 201, r.text
    perfil: str = r.json()["id"]
    return perfil


def _convite(
    cen: Midia, quem: Pessoa, papel: str, perfil: str | None, para: str = "novo@example.org"
) -> httpx.Response:
    return quem.post(f"/dojos/{cen.a.id}/convites", {"email": para, "papel": papel, "perfil_id": perfil})


def _membro(cen: Midia, quem: str | Pessoa, papel: str, perfil: str | None) -> tuple[Pessoa, str]:
    """Pessoa (nova, se vier só o apelido) no dojo A, com o perfil, convidada pelo gestor original.

    O limite de cadastros por hora deixa criar uma por teste além do cenário; a segunda é `cen.fora`.
    """
    pessoa = cen.mundo.pessoa(quem) if isinstance(quem, str) else quem
    r = _convite(cen, cen.a.gestor, papel, perfil, pessoa.email)
    assert r.status_code == 202, r.text
    r = pessoa.post("/convites/aceitar", {"token": cen.mundo.token(pessoa.email)})
    assert r.status_code == 200, r.text
    assert (r.json()["perfil"] or {}).get("id") == perfil
    vinculo: str = r.json()["id"]
    return pessoa, vinculo


def _trocar(cen: Midia, quem: Pessoa, vinculo: str, papel: str, perfil: str | None = None) -> httpx.Response:
    return quem.patch(f"/dojos/{cen.a.id}/vinculos/{vinculo}", {"papel": papel, "perfil_id": perfil})


def _acoes(cen: Midia, prefixo: str) -> list[tuple[Any, ...]]:
    return cen.mundo.sql(
        "SELECT acao, alvo_tipo, alvo_id::text FROM app.auditoria WHERE acao LIKE :p ORDER BY acao, id", p=f"{prefixo}%"
    )


# --- Regra pura --------------------------------------------------------------------------------------------------


def test_nomes() -> None:
    assert normalizar_nome("  Sensei   auxiliar ") == "Sensei auxiliar"
    assert normalizar_nome("Secretária") == "Secretária"
    for nome in ("Kendoca", "PROFESSOR", "responsável", "Responsavel", "administrador"):
        assert nome_reservado(nome)
    assert not nome_reservado("Professor auxiliar")


# --- Administração -----------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_criar_renomear_e_excluir(cen: Midia) -> None:
    r = _pedir(cen.admin, "  Sensei   auxiliar ", "professor", "ver_membros")
    assert r.status_code == 201, r.text
    criado = r.json()
    assert (criado["nome"], criado["papel_base"], criado["sistema"]) == ("Sensei auxiliar", "professor", False)
    assert (criado["pessoas"], criado["convites"]) == (0, 0)
    assert {p["permissao"]: p["ligada"] for p in criado["permissoes"]} == {
        p: p == "ver_membros" for p in DO_PAPEL["professor"]
    }
    lista = cen.admin.get("/admin/perfis").json()
    assert lista[2] == criado and [p["nome"] for p in lista] == ["Sensei", "Gestor", "Sensei auxiliar"]
    assert [(p["pessoas"], p["convites"]) for p in lista[:2]] == [(2, 0), (2, 0)]  # um de cada por dojo, em A e B

    # Mexer no Sensei não muda o derivado, e vice-versa (PD2).
    caminho = f"{V1}/admin/perfis/{SENSEI_ID}/permissoes/ver_membros"
    assert cen.admin.client.put(caminho, json={"ligada": False}).status_code == 200
    assert cen.admin.get("/admin/perfis").json()[2] == criado

    perfil = f"/admin/perfis/{criado['id']}"
    for _ in range(2):  # repetir o nome não audita de novo
        assert cen.admin.patch(perfil, {"nome": "Auxiliar"}).json()["nome"] == "Auxiliar"
    assert cen.admin.patch(perfil, {"nome": "AUXILIAR"}).json()["nome"] == "AUXILIAR"  # o próprio nome não conflita
    assert cen.admin.delete(perfil).status_code == 204
    assert [p["nome"] for p in cen.admin.get("/admin/perfis").json()] == ["Sensei", "Gestor"]
    for r in (
        cen.admin.delete(perfil),
        cen.admin.patch(perfil, {"nome": "x"}),
        cen.admin.client.put(f"{V1}{perfil}/permissoes/convidar", json={"ligada": True}),
    ):
        assert _codigo(r) == "nao-encontrado"
    # Continua no banco, e o nome fica livre (PD4).
    assert cen.mundo.sql("SELECT nome FROM app.perfil_acesso WHERE arquivado_em IS NOT NULL") == [("AUXILIAR",)]
    _criar(cen, "auxiliar", "gestor")

    acoes = [
        a for a, tipo, alvo in _acoes(cen, "plataforma.perfil") if alvo == criado["id"] and tipo == "perfil_acesso"
    ]
    assert acoes == [
        "plataforma.perfil_criado",
        "plataforma.perfil_excluido",
        "plataforma.perfil_renomeado",
        "plataforma.perfil_renomeado",
    ]
    # A tela da auditoria mostra o nome, inclusive o do perfil excluído e o da permissão.
    nomes = {
        (r["acao"], r["alvo_nome"])
        for r in cen.admin.get("/admin/auditoria").json()
        if r["acao"].startswith(("plataforma.perfil", "plataforma.permissao"))
    }
    assert ("plataforma.perfil_excluido", "AUXILIAR") in nomes
    assert ("plataforma.permissao_desligada", "Sensei") in nomes


@pytest.mark.postgres
def test_administrar_recusado(cen: Midia) -> None:
    perfil = _criar(cen, "Auxiliar", "professor")
    for pessoa in (cen.a.gestor, cen.a.professor, cen.a.kendoca, cen.fora):
        assert _codigo(_pedir(pessoa, "x", "gestor")) == SEM
        assert _codigo(pessoa.patch(f"/admin/perfis/{perfil}", {"nome": "x"})) == SEM
        assert _codigo(pessoa.delete(f"/admin/perfis/{perfil}")) == SEM
    for nome in ("sensei", "GESTOR", "auxiliar", "Kendoca", "professor", "Responsável", "administrador"):
        assert _codigo(_pedir(cen.admin, nome, "gestor")) == INDISPONIVEL
    outro = _criar(cen, "Secretaria", "gestor")
    assert _codigo(cen.admin.patch(f"/admin/perfis/{outro}", {"nome": "Auxiliar"})) == INDISPONIVEL
    for nome in ("", "   ", "a" * 61, "a\nb", "a\u2028b"):
        assert _codigo(_pedir(cen.admin, nome, "gestor")) == "entrada-invalida"
    assert _codigo(_pedir(cen.admin, "x", "kendoca")) == "entrada-invalida"
    # O teto é o do papel de origem (PC2).
    assert _codigo(_pedir(cen.admin, "x", "professor", "gerir_membros")) == "permissao-de-outro-papel"
    for original in (SENSEI_ID, GESTOR_ID):
        assert _codigo(cen.admin.patch(f"/admin/perfis/{original}", {"nome": "x"})) == "perfil-original"
        assert _codigo(cen.admin.delete(f"/admin/perfis/{original}")) == "perfil-original"
    assert _codigo(cen.admin.delete(f"/admin/perfis/{uuid.uuid4()}")) == "nao-encontrado"
    assert [a for a, _, _ in _acoes(cen, "plataforma.perfil")] == ["plataforma.perfil_criado"] * 2


@pytest.mark.postgres
def test_excluir_so_sem_uso(cen: Midia) -> None:
    """PD4: convite pendente e vínculo seguram o perfil; vencido, revogado e encerrado, não."""
    perfil = _criar(cen, "Auxiliar", "professor")
    caminho, base = f"/admin/perfis/{perfil}", f"/dojos/{cen.a.id}"

    def uso() -> tuple[int, int]:
        [p] = [p for p in cen.admin.get("/admin/perfis").json() if p["id"] == perfil]
        return p["pessoas"], p["convites"]

    convite = _convite(cen, cen.a.gestor, "professor", perfil).json()["id"]
    assert uso() == (0, 1)
    assert _codigo(cen.admin.delete(caminho)) == "perfil-em-uso"
    assert cen.a.gestor.delete(f"{base}/convites/{convite}").status_code == 204
    pessoa, vinculo = _membro(cen, "auxiliar", "professor", perfil)
    assert uso() == (1, 0)
    assert _codigo(cen.admin.delete(caminho)) == "perfil-em-uso"
    assert pessoa.delete(f"{base}/vinculos/{vinculo}").status_code == 204
    assert uso() == (0, 0)
    assert cen.admin.delete(caminho).status_code == 204
    assert _codigo(_convite(cen, cen.a.gestor, "professor", perfil)) == "perfil-invalido"
    # O convite antigo continua na lista, com o nome do perfil excluído.
    assert {(c["perfil"] or {}).get("nome") for c in cen.a.gestor.get(f"{base}/convites").json()} >= {"Auxiliar"}


@pytest.mark.postgres
def test_exclusao_ao_mesmo_tempo_da_atribuicao(cen: Midia) -> None:
    """O banco decide: quem recebe o perfil espera a exclusão em andamento e é recusado (PD4)."""
    perfil = _criar(cen, "Auxiliar", "professor")
    alvo = cen.a.vinculos["professor"]
    engine = cen.mundo.engine
    with ThreadPoolExecutor(1) as fila, engine.connect() as conn:
        conn.execute(text("SELECT 1 FROM app.perfil_acesso WHERE id = :p FOR UPDATE"), {"p": perfil})
        conn.execute(text("UPDATE app.perfil_acesso SET arquivado_em = now() WHERE id = :p"), {"p": perfil})
        pedido = fila.submit(_trocar, cen, cen.a.gestor, alvo, "professor", perfil)
        with pytest.raises(TimeoutError):
            pedido.result(timeout=1)
        conn.commit()
        assert _codigo(pedido.result(timeout=30)) == "perfil-invalido"
    # A troca inteira foi desfeita: o vínculo anterior continua ativo.
    assert cen.mundo.sql("SELECT situacao FROM app.vinculo_dojo WHERE id = :v", v=alvo) == [("ativo",)]


@pytest.mark.postgres
def test_banco_recusa_perfil_errado(cen: Midia) -> None:
    perfil = _criar(cen, "Auxiliar", "professor")
    troca = "UPDATE app.vinculo_dojo SET perfil_id = :p WHERE id = :v"
    for valor in (perfil, str(GESTOR_ID), str(uuid.uuid4())):  # de outro papel, original e inexistente
        with pytest.raises(IntegrityError):
            cen.mundo.sql(troca, p=valor, v=cen.a.vinculos["gestor"])


# --- Atribuição --------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_atribuir_e_mostrar(cen: Midia) -> None:
    g, base = cen.a.gestor, f"/dojos/{cen.a.id}"
    perfil = _criar(cen, "Sensei auxiliar", "professor", "ver_membros")
    pessoa, vinculo = _membro(cen, "auxiliar", "professor", perfil)
    assert "com o perfil Sensei auxiliar" in cen.mundo.ultimo_email(pessoa.email).get_content().replace("\n", " ")
    resumo = {"id": perfil, "nome": "Sensei auxiliar", "papel_base": "professor"}
    [meu] = pessoa.get("/me").json()["vinculos"]
    assert (meu["papel"], meu["perfil"], meu["permissoes"]) == ("professor", resumo, ["ver_membros"])

    def do_membro(quem: Pessoa) -> Any:
        [m] = [m for m in quem.get(f"{base}/membros").json() if m["nome"] == "Auxiliar"]
        return m["perfil"]

    assert do_membro(g) == do_membro(cen.admin) == resumo
    assert do_membro(cen.a.professor) is None  # só a gestão vê o perfil dos outros
    [conta] = [c for c in g.get(f"{base}/contas").json() if c["usuario_id"] == str(pessoa.id)]
    assert conta["perfis"] == [resumo]
    [conta] = [c for c in cen.admin.get("/admin/contas").json() if c["id"] == str(pessoa.id)]
    assert conta["dojos"][0]["perfis"] == [resumo]

    # Renomear aparece logo; voltar ao original encerra e cria outro vínculo (PD9).
    assert cen.admin.patch(f"/admin/perfis/{perfil}", {"nome": "Assistente"}).status_code == 200
    assert do_membro(g)["nome"] == "Assistente"
    r = _trocar(cen, g, vinculo, "professor", str(SENSEI_ID))
    assert r.status_code == 200, r.text
    assert (r.json()["perfil"], r.json()["permissoes"]) == (None, sorted(DO_PAPEL["professor"]))
    assert r.json()["id"] != vinculo
    # O mesmo perfil de novo não muda nada.
    assert _trocar(cen, g, r.json()["id"], "professor").json() == r.json()
    assert _acoes(cen, "vinculo.perfil_alterado") == [("vinculo.perfil_alterado", "vinculo", r.json()["id"])]


@pytest.mark.postgres
def test_perfil_que_nao_serve(cen: Midia) -> None:
    de_gestor = _criar(cen, "Secretaria", "gestor", "convidar")
    g, vinculo = cen.a.gestor, cen.a.vinculos["professor"]
    for papel, perfil in (
        ("professor", de_gestor),
        ("kendoca", de_gestor),
        ("kendoca", str(SENSEI_ID)),
        ("professor", str(GESTOR_ID)),
        ("professor", str(uuid.uuid4())),
    ):
        assert _codigo(_convite(cen, g, papel, perfil)) == "perfil-invalido"
        assert _codigo(_trocar(cen, g, vinculo, papel, perfil)) == "perfil-invalido"
    # O sensei continua convidando só kendocas, com ou sem perfil.
    assert _codigo(_convite(cen, cen.a.professor, "gestor", de_gestor)) == SEM


@pytest.mark.postgres
def test_gestor_derivado_nao_passa_do_que_tem(cen: Midia) -> None:
    """PD5 a PD7: nem para outros, nem para si, nem mexendo no vínculo de quem tem mais."""
    base = f"/dojos/{cen.a.id}"
    secretaria = _criar(cen, "Secretaria", "gestor", "convidar", "ver_membros", "gerir_membros")
    igual = _criar(cen, "Recepção", "gestor", "ver_membros")
    maior = _criar(cen, "Coordenação", "gestor", "ver_membros", "ver_analises")
    leitor = _criar(cen, "Leitor", "professor", "ver_analises")
    auxiliar = _criar(cen, "Auxiliar", "professor", "ver_membros", "convidar")
    pessoa, proprio = _membro(cen, "secretaria", "gestor", secretaria)

    # Quem administra o dojo por inteiro vê todos; o derivado, só os que pode dar.
    todos = {"Sensei", "Gestor", "Secretaria", "Recepção", "Coordenação", "Leitor", "Auxiliar"}
    for quem in (cen.admin, cen.a.gestor):
        assert {p["nome"] for p in quem.get(f"{base}/perfis").json()} == todos
    assert [p["nome"] for p in pessoa.get(f"{base}/perfis").json()] == ["Auxiliar", "Recepção", "Secretaria"]
    assert _codigo(cen.a.professor.get(f"{base}/perfis")) == SEM

    for papel, perfil in (("gestor", None), ("gestor", maior), ("professor", None), ("professor", leitor)):
        assert _codigo(_convite(cen, pessoa, papel, perfil)) == SEM
        assert _codigo(_convite(cen, pessoa, papel, perfil, pessoa.email)) == SEM
        assert _codigo(_trocar(cen, pessoa, cen.a.vinculos["kendoca"], papel, perfil)) == SEM
        assert _codigo(_trocar(cen, pessoa, proprio, papel, perfil)) == SEM
    for i, (papel, perfil) in enumerate((("gestor", igual), ("professor", auxiliar), ("kendoca", None))):
        assert _convite(cen, pessoa, papel, perfil, f"p{i}@example.org").status_code == 202

    # Não rebaixa nem retira quem tem mais; de quem tem o mesmo ou menos, sim.
    for papel in ("professor", "gestor"):
        vinculo = cen.a.vinculos[papel]
        assert _codigo(_trocar(cen, pessoa, vinculo, "kendoca")) == SEM
        assert _codigo(pessoa.delete(f"{base}/vinculos/{vinculo}")) == SEM
    _, do_auxiliar = _membro(cen, cen.fora, "professor", auxiliar)
    assert pessoa.delete(f"{base}/vinculos/{do_auxiliar}").status_code == 204
    # A si mesma, pode reduzir.
    assert _trocar(cen, pessoa, proprio, "gestor", igual).status_code == 200


@pytest.mark.postgres
def test_convite_pendente_protegido(cen: Midia) -> None:
    """PN9: o gestor derivado não revoga nem substitui o convite que daria mais do que ele tem."""
    g, base = cen.a.gestor, f"/dojos/{cen.a.id}"
    secretaria = _criar(cen, "Secretaria", "gestor", "convidar")
    pessoa, _ = _membro(cen, "secretaria", "gestor", secretaria)
    completo = _convite(cen, g, "gestor", None).json()["id"]
    igual = _convite(cen, g, "gestor", secretaria, "igual@example.org").json()["id"]
    kendoca = _convite(cen, cen.a.professor, "kendoca", None, "aluno@example.org").json()["id"]

    def revogaveis(quem: Pessoa) -> set[str]:
        return {c["id"] for c in quem.get(f"{base}/convites").json() if c["pode_revogar"]}

    assert revogaveis(g) == revogaveis(cen.admin) == {completo, igual, kendoca}
    assert revogaveis(pessoa) == {igual, kendoca}
    assert _codigo(pessoa.delete(f"{base}/convites/{completo}")) == SEM
    assert _codigo(_convite(cen, pessoa, "gestor", secretaria)) == SEM
    assert _codigo(cen.a.professor.delete(f"{base}/convites/{igual}")) == SEM
    assert completo in revogaveis(g)  # continua pendente

    assert pessoa.delete(f"{base}/convites/{kendoca}").status_code == 204
    assert _convite(cen, pessoa, "gestor", secretaria, "igual@example.org").status_code == 202
    assert igual not in revogaveis(g)  # substituído
    # O próprio convite, sempre, mesmo que a pessoa tenha perdido permissões depois; e o vencido não prende ninguém.
    meu = _convite(cen, pessoa, "professor", _criar(cen, "Aux", "professor"), "meu@example.org").json()["id"]
    assert cen.admin.client.put(
        f"{V1}/admin/perfis/{secretaria}/permissoes/convidar", json={"ligada": False}
    ).is_success
    assert pessoa.delete(f"{base}/convites/{meu}").status_code == 204
    assert cen.admin.client.put(f"{V1}/admin/perfis/{secretaria}/permissoes/convidar", json={"ligada": True}).is_success
    cen.mundo.sql(
        "UPDATE app.convite SET criado_em = criado_em - interval '8 days', expira_em = expira_em - interval '8 days' "
        "WHERE id = :c",
        c=completo,
    )
    assert _convite(cen, pessoa, "gestor", secretaria).status_code == 202


@pytest.mark.postgres
def test_email_do_convite_diz_o_perfil_original(cen: Midia) -> None:
    for papel, nome in (("professor", "Sensei"), ("gestor", "Gestor"), ("kendoca", "Kendoca")):
        assert _convite(cen, cen.a.gestor, papel, None).status_code == 202
        assert f"com o perfil {nome}." in cen.mundo.ultimo_email("novo@example.org").get_content().replace("\n", " ")


@pytest.mark.postgres
def test_sensei_e_gestor_derivado_nao_vira_gestor_maior(cen: Midia) -> None:
    """Ver análises como sensei não autoriza a ver como gestor: o alcance é outro (PD7)."""
    parcial = _criar(cen, "Secretaria", "gestor", "convidar", "ver_membros", "gerir_membros")
    maior = _criar(cen, "Coordenação", "gestor", "ver_membros", "ver_analises")
    pessoa, proprio = _membro(cen, "secretaria", "gestor", parcial)
    r = _convite(cen, cen.a.gestor, "professor", None, pessoa.email)
    assert r.status_code == 202
    assert pessoa.post("/convites/aceitar", {"token": cen.mundo.token(pessoa.email)}).status_code == 200
    assert _codigo(_trocar(cen, pessoa, proprio, "gestor", maior)) == SEM
    assert _codigo(_convite(cen, pessoa, "professor", None)) == SEM


@pytest.mark.postgres
def test_so_o_gestor_original_conta_como_gestor(cen: Midia) -> None:
    """PD8: com um gestor derivado no dojo, o último original não sai, não troca de perfil nem exclui a conta."""
    g, base, vinculo = cen.a.gestor, f"/dojos/{cen.a.id}", cen.a.vinculos["gestor"]
    tudo = _criar(cen, "Quase gestor", "gestor", *DO_PAPEL["gestor"])
    pessoa, derivado = _membro(cen, "quase", "gestor", tudo)
    assert _codigo(g.delete(f"{base}/vinculos/{vinculo}")) == "ultimo-gestor"
    assert _codigo(_trocar(cen, cen.admin, vinculo, "gestor", tudo)) == "ultimo-gestor"
    for titular, esperado in ((g, True), (pessoa, False)):  # a conferência do pedido de exclusão da conta
        with cen.mundo.engine.begin() as conn:
            conn.execute(text("SELECT set_config('senpai.usuario_id', :u, true)"), {"u": str(titular.id)})
            assert conn.scalar(text("SELECT app.unico_gestor(:u)"), {"u": titular.id}) is esperado
    # O derivado sai quando quer; promovido ao original, libera o outro.
    assert _trocar(cen, g, derivado, "gestor").status_code == 200
    assert g.delete(f"{base}/vinculos/{vinculo}").status_code == 204


# --- Efeito ------------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_cada_permissao_do_derivado(cen: Midia) -> None:
    """O perfil sem permissão nenhuma perde tudo o que a etapa 4b controla; ligada, a função volta só para ele."""
    base = f"/dojos/{cen.a.id}"
    vazio_p, vazio_g = _criar(cen, "Sensei vazio", "professor"), _criar(cen, "Gestor vazio", "gestor")
    sensei, _ = _membro(cen, "senseiv", "professor", vazio_p)
    gestor, _ = _membro(cen, cen.fora, "gestor", vazio_g)
    vinculo = cen.a.vinculos["kendoca"]
    graduacao = f"{V1}{base}/membros/{cen.a.kendoca.id}/graduacao"

    def tentar(quem: Pessoa) -> dict[str, httpx.Response]:
        return {
            "ver_membros": quem.get(f"{base}/membros"),
            "convidar": _convite(cen, quem, "kendoca", None),
            "criar_atividades": quem.post(f"{base}/atividades", {"titulo": "Keiko"}),
            "ver_analises": quem.get(f"{base}/compartilhamentos/recebidos"),
        }

    for quem in (sensei, gestor):
        assert {p: _codigo(r) for p, r in tentar(quem).items()} == dict.fromkeys(tentar(quem), SEM)
    assert _codigo(gestor.patch(base, {"nome": "x"})) == SEM
    assert _codigo(gestor.delete(f"{base}/vinculos/{vinculo}")) == SEM
    assert _codigo(gestor.client.put(graduacao, json={"graduacao": "dan1"})) == SEM
    assert gestor.get(base).status_code == 200  # continua no dojo

    for perfil, quem in ((vazio_p, sensei), (vazio_g, gestor)):
        for permissao in tentar(quem):
            caminho = f"{V1}/admin/perfis/{perfil}/permissoes/{permissao}"
            assert cen.admin.client.put(caminho, json={"ligada": True}).status_code == 200
        assert all(r.is_success for r in tentar(quem).values())
    # Sem `ver_email`, as contas vêm sem o endereço.
    assert all(c["email"] is None for c in gestor.get(f"{base}/contas").json())


@pytest.mark.postgres
def test_analises_com_perfil_derivado(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    base = f"/dojos/{dojo}"
    luta = _luta(cen)
    evento = luta.eventos[0]["id"]
    leitor = _criar(cen, "Leitor", "professor", "ver_analises")
    revisor = _criar(cen, "Revisor", "professor", "ver_analises", "revisar_golpes")
    vazio = _criar(cen, "Vazio", "professor", "ver_membros")
    pessoa, vinculo = _membro(cen, "leitor", "professor", leitor)
    assert _conceder(k, dojo, pessoa, videos=True).status_code == 201
    assert pessoa.get(f"{base}/analises/{luta.analise}").status_code == 200
    assert _codigo(_revisar(pessoa, dojo, evento, decisao="confirma")) == SEM
    assert _codigo(pessoa.post(f"{base}/kendocas/{k.id}/metas", {"titulo": "x"})) == SEM

    # O compartilhamento sobrevive à troca de perfil (PD9).
    vinculo = _trocar(cen, cen.a.gestor, vinculo, "professor", revisor).json()["id"]
    assert _revisar(pessoa, dojo, evento, decisao="confirma").status_code == 201
    assert _trocar(cen, cen.a.gestor, vinculo, "professor", vazio).status_code == 200
    assert _codigo(pessoa.get(f"{base}/analises/{luta.analise}")) == SEM
    # Quem não pode ver análises não recebe compartilhamento; os outros senseis não são afetados.
    assert _codigo(_conceder(cen.kendoca2, dojo, pessoa)) == "destinatario-invalido"
    assert _conceder(k, dojo, cen.a.professor).status_code == 201


@pytest.mark.postgres
def test_perfil_vale_so_no_dojo_do_vinculo(cen: Midia) -> None:
    """A mesma pessoa, sensei completa em B e derivada em A."""
    vazio = _criar(cen, "Vazio", "professor")
    pessoa, _ = _membro(cen, "dupla", "professor", vazio)
    cen.mundo.convidar(cen.b.gestor, cen.b.id, pessoa, "professor")
    assert _codigo(pessoa.get(f"/dojos/{cen.a.id}/membros")) == SEM
    assert pessoa.get(f"/dojos/{cen.b.id}/membros").status_code == 200
    # O gestor de A não vê nem atribui nada em B.
    assert _codigo(cen.a.gestor.get(f"/dojos/{cen.b.id}/perfis")) == "nao-encontrado"


@pytest.mark.postgres
def test_exportacao_diz_o_nome_do_perfil(cen: Midia) -> None:
    perfil = _criar(cen, "Auxiliar", "professor", "ver_membros")
    pessoa, vinculo = _membro(cen, "auxiliar", "professor", perfil)
    assert _trocar(cen, cen.a.gestor, vinculo, "professor").status_code == 200
    exportacao = pessoa.post("/me/exportacao", {"incluir_midia": False}).json()["id"]
    assert _trabalhador(cen.mundo).executar_uma()
    zf = _baixar(pessoa, f"/me/exportacoes/{exportacao}/url")
    assert {(v["situacao"], v["perfil"]) for v in _dados(zf, "vinculos")} == {
        ("encerrado", "Auxiliar"),
        ("ativo", None),
    }
