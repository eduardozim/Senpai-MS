"""Compartilhamento, leitura por professor e gestor, revisões e auditoria do dojo (F06-07a, #116; T1 a T4).

O cenário das análises (F06-06): dois dojos, A e B, um segundo kendoca em A e os perfis do legado registrados. As
lutas são as cenas sintéticas do ai-engine, analisadas pelo trabalhador no próprio teste.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
import pytest
import test_api_analises
from analises_sinteticas import ndjson, quadros_luta
from test_api_analises import _pedir, _pose, _trabalhador
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _declarar, _enviar, _sessao, mundo_sql_um

from senpai_backend.compartilhamento.servico import Compartilhamentos

pytestmark = pytest.mark.postgres

# As mesmas fixtures das análises.
mundo = test_api_analises.mundo
cen = test_api_analises.cen

VIDEO = b"\x00\x00\x00\x18ftypisom" + bytes(40_000)


@dataclass
class Luta:
    sessao: str
    video: str | None
    pose: str
    tarefa: str
    analise: str
    eventos: list[dict[str, Any]]


def _luta(cen: Midia, *, cena: int = 1, completa: bool = True, video: bool = True) -> Luta:
    """Uma luta analisada do kendoca de A, com vídeo ou sem."""
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    video_id = None
    if video:
        envio = _declarar(k, dojo, sessao, VIDEO, largura=320, altura=180)
        assert _enviar(k, envio["envio"]["url"], VIDEO).status_code == 204
        video_id = envio["video"]["id"]
        assert k.post(f"/dojos/{dojo}/videos/{video_id}/concluir").status_code == 200
    pose = _pose(k, dojo, sessao, ndjson(quadros_luta(cena, completa=completa)), video=video_id)
    r = _pedir(k, dojo, sessao, {"pose_id": pose}, f"luta-{sessao}")
    assert r.status_code == 202, r.text
    assert _trabalhador(cen.mundo).executar_uma()
    analise = k.get(f"/dojos/{dojo}/tarefas/{r.json()['id']}").json()["analise_id"]
    eventos = k.get(f"/dojos/{dojo}/analises/{analise}/eventos").json()
    return Luta(sessao, video_id, pose, r.json()["id"], analise, eventos)


def _conceder(titular: Pessoa, dojo: str, para: Pessoa | str, videos: bool = False) -> httpx.Response:
    email = para if isinstance(para, str) else para.email
    return titular.post(f"/dojos/{dojo}/compartilhamentos", {"destinatario_email": email, "videos": videos})


def _get(pessoa: Pessoa, caminho: str, **params: str) -> httpx.Response:
    return pessoa.client.get(V1 + caminho, params=params)


def _graduar(cen: Midia, pessoa: Pessoa, graduacao: str) -> httpx.Response:
    """A graduação é atribuída pelo gestor do dojo (#173; ADR 0014)."""
    caminho = f"{V1}/dojos/{cen.a.id}/membros/{pessoa.id}/graduacao"
    return cen.a.gestor.client.put(caminho, json={"graduacao": graduacao})


def _revisar(pessoa: Pessoa, dojo: str, evento: str, **corpo: Any) -> httpx.Response:
    return pessoa.post(f"/dojos/{dojo}/eventos/{evento}/revisoes", corpo)


# --- Fluxo completo ---------------------------------------------------------------------------------------------


def test_fluxo(cen: Midia) -> None:
    k, p, dojo, mundo = cen.a.kendoca, cen.a.professor, cen.a.id, cen.mundo
    base = f"/dojos/{dojo}"
    assert _graduar(cen, p, "dan3").status_code == 200
    luta = _luta(cen)
    ev1, ev2 = (e["id"] for e in luta.eventos)
    leituras = [
        f"{base}/sessoes/{luta.sessao}",
        f"{base}/analises/{luta.analise}",
        f"{base}/analises/{luta.analise}/eventos",
        f"{base}/eventos/{ev1}/revisoes",
    ]

    # Sem compartilhamento, o professor não lê nada do kendoca (T2).
    for caminho in leituras:
        assert _codigo(p.get(caminho)) == "sem-permissao", caminho
    for lista in ("sessoes", "historico"):
        assert _codigo(_get(p, f"{base}/{lista}", kendoca_id=str(k.id))) == "sem-permissao"
        assert _get(p, f"{base}/{lista}").json() == []  # as próprias: nenhuma

    r = _conceder(k, dojo, p)
    assert r.status_code == 201, r.text
    primeiro = r.json()
    assert primeiro["pessoa"] == {"id": str(p.id), "nome": "Professora", "graduacao": "dan3"}
    assert (primeiro["videos"], primeiro["revogado_em"]) == (False, None)

    for caminho in leituras:
        assert p.get(caminho).status_code == 200, caminho
    assert [s["id"] for s in _get(p, f"{base}/sessoes", kendoca_id=str(k.id)).json()] == [luta.sessao]
    assert [h["analise_id"] for h in _get(p, f"{base}/historico", kendoca_id=str(k.id)).json()] == [luta.analise]
    assert len(_get(k, f"{base}/historico", kendoca_id=str(k.id)).json()) == 1  # o próprio ID vale como sem ele
    assert _codigo(p.get(f"{base}/videos/{luta.video}/url")) == "sem-permissao"  # vídeo só com o escopo

    # Só leitura: não pede análise, não cancela, não descarta.
    assert _codigo(_pedir(p, dojo, luta.sessao, {"pose_id": luta.pose}, "do-professor")) == "sem-permissao"
    assert _codigo(p.post(f"{base}/tarefas/{luta.tarefa}/cancelar")) == "sem-permissao"
    assert _codigo(p.delete(f"{base}/videos/{luta.video}")) == "sem-permissao"

    [recebido] = p.get(f"{base}/compartilhamentos/recebidos").json()
    assert recebido["id"] == primeiro["id"] and recebido["pessoa"]["id"] == str(k.id)
    assert [c["id"] for c in k.get(f"{base}/compartilhamentos").json()] == [primeiro["id"]]

    # Mudar o escopo revoga o anterior e concede outro, agora com os vídeos.
    mundo.relogio.agora += timedelta(seconds=1)
    segundo = _conceder(k, dojo, p, videos=True).json()
    concedidos = k.get(f"{base}/compartilhamentos").json()
    assert [c["id"] for c in concedidos] == [segundo["id"], primeiro["id"]]
    assert concedidos[0]["revogado_em"] is None and concedidos[1]["revogado_em"] is not None
    url = p.get(f"{base}/videos/{luta.video}/url").json()
    assert p.client.get(url["url"]).content == VIDEO

    # Revisões (T3): linhas novas, com a graduação da época; a avaliação original fica como está.
    antes = k.get(f"{base}/analises/{luta.analise}/eventos").json()
    r = _revisar(p, dojo, ev1, decisao="confirma", notas="  boa postura  ")
    assert r.status_code == 201, r.text
    revisao = r.json()
    assert (revisao["evento_id"], revisao["analise_id"], revisao["revisor_id"]) == (ev1, luta.analise, str(p.id))
    assert (revisao["decisao"], revisao["veredito"], revisao["notas"]) == ("confirma", None, "boa postura")
    assert (revisao["revisor_nome"], revisao["graduacao_revisor"]) == ("Professora", "dan3")
    assert revisao["avaliacao_id"] == luta.eventos[0]["avaliacao"]["id"]
    assert _codigo(_revisar(p, dojo, ev2, decisao="discorda")) == "revisao-invalida"
    assert _codigo(_revisar(p, dojo, ev2, decisao="confirma", veredito="VALIDO")) == "revisao-invalida"
    assert _codigo(_revisar(p, dojo, ev2, decisao="confirma", notas="x" * 2001)) == "entrada-invalida"
    assert _codigo(_revisar(p, dojo, ev2, decisao="talvez")) == "entrada-invalida"
    mundo.relogio.agora += timedelta(seconds=1)
    assert _revisar(p, dojo, ev2, decisao="discorda", veredito="INCONCLUSIVO").status_code == 201
    assert _graduar(cen, p, "dan4").status_code == 200
    mundo.relogio.agora += timedelta(seconds=1)
    assert _revisar(p, dojo, ev2, decisao="falso_positivo").json()["graduacao_revisor"] == "dan4"

    do_golpe = k.get(f"{base}/eventos/{ev2}/revisoes").json()
    assert [(r["decisao"], r["veredito"], r["graduacao_revisor"]) for r in do_golpe] == [
        ("discorda", "INCONCLUSIVO", "dan3"),
        ("falso_positivo", None, "dan4"),
    ]
    assert p.get(f"{base}/eventos/{ev2}/revisoes").json() == do_golpe
    assert k.get(f"{base}/analises/{luta.analise}/eventos").json() == antes

    recebidas = k.get(f"{base}/revisoes/recebidas").json()
    assert [r["decisao"] for r in recebidas] == ["falso_positivo", "discorda", "confirma"]
    pagina = _get(k, f"{base}/revisoes/recebidas", antes=recebidas[0]["criada_em"], limite="1").json()
    assert [r["id"] for r in pagina] == [recebidas[1]["id"]]
    assert p.get(f"{base}/revisoes/recebidas").json() == []

    # A revogação vale na próxima requisição.
    assert k.delete(f"{base}/compartilhamentos/{segundo['id']}").status_code == 204
    for caminho in [*leituras, f"{base}/videos/{luta.video}/url"]:
        assert _codigo(p.get(caminho)) == "sem-permissao", caminho
    assert p.get(f"{base}/compartilhamentos/recebidos").json() == []
    assert _codigo(k.delete(f"{base}/compartilhamentos/{segundo['id']}")) == "compartilhamento-encerrado"

    acoes = _acoes(mundo, dojo)
    contagem = {a: acoes.count(a) for a in set(acoes)}
    assert contagem["compartilhamento.concedido"] == 2 and contagem["compartilhamento.revogado"] == 2
    # Leituras pelo compartilhamento: as 4 rotas, as 2 listas, a URL do vídeo e as revisões do segundo golpe.
    assert contagem["revisao.criada"] == 3 and contagem["compartilhamento.lido"] == 8
    assert "boa postura" not in str(mundo.sql("SELECT * FROM app.auditoria"))


# --- Recusas ----------------------------------------------------------------------------------------------------


def test_conceder_recusado(cen: Midia) -> None:
    k, p, g, dojo = cen.a.kendoca, cen.a.professor, cen.a.gestor, cen.a.id
    base = f"/dojos/{dojo}"
    # Só professor ou gestor ativo deste dojo; a resposta não diz se o e-mail tem conta.
    for para in (cen.kendoca2, k, cen.b.professor, "ninguem@example.org"):
        assert _codigo(_conceder(k, dojo, para)) == "destinatario-invalido"
    assert _codigo(_conceder(k, dojo, "não é e-mail")) == "email-invalido"
    # Só o kendoca concede; quem não é do dojo nem o enxerga.
    assert _codigo(_conceder(p, dojo, g)) == "sem-permissao"
    for fora in (cen.admin, cen.fora, cen.b.kendoca):
        assert _codigo(_conceder(fora, dojo, p)) == "nao-encontrado"

    ao_gestor = _conceder(k, dojo, g)
    assert ao_gestor.status_code == 201
    [recebido] = g.get(f"{base}/compartilhamentos/recebidos").json()
    assert recebido["pessoa"]["id"] == str(k.id)
    assert _codigo(k.get(f"{base}/compartilhamentos/recebidos")) == "sem-permissao"
    assert cen.kendoca2.get(f"{base}/compartilhamentos").json() == []

    # Só o titular revoga; ID desconhecido ou de outro dojo, 404.
    no_b = _conceder(cen.b.kendoca, cen.b.id, cen.b.professor).json()
    assert _codigo(g.delete(f"{base}/compartilhamentos/{ao_gestor.json()['id']}")) == "sem-permissao"
    assert _codigo(k.delete(f"{base}/compartilhamentos/{uuid.uuid4()}")) == "nao-encontrado"
    assert _codigo(k.delete(f"{base}/compartilhamentos/{no_b['id']}")) == "nao-encontrado"

    # Conta suspensa não recebe.
    cen.mundo.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=p.id)
    assert _codigo(_conceder(k, dojo, p)) == "destinatario-invalido"


def test_conflito_ao_conceder(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    """Dois pedidos ao mesmo tempo: o índice único segura o segundo, que responde 409."""
    k, p, dojo = cen.a.kendoca, cen.a.professor, cen.a.id
    assert _conceder(k, dojo, p).status_code == 201
    monkeypatch.setattr(Compartilhamentos, "_vigente_proprio", lambda self, dojo_id, destinatario_id: None)
    assert _codigo(_conceder(k, dojo, p)) == "compartilhamento-conflito"
    assert mundo_sql_um(cen.mundo, "SELECT count(*) FROM app.compartilhamento") == (1,)


def test_fim_do_vinculo_encerra_o_acesso(cen: Midia) -> None:
    """Sem revogar: o acesso acaba quando termina o vínculo do destinatário ou o do titular (T1)."""
    k, p, g, dojo = cen.a.kendoca, cen.a.professor, cen.a.gestor, cen.a.id
    luta = _luta(cen, video=False)
    analise = f"/dojos/{dojo}/analises/{luta.analise}"
    assert _conceder(k, dojo, p).status_code == 201 and _conceder(k, dojo, g).status_code == 201
    assert p.get(analise).status_code == 200 and g.get(analise).status_code == 200

    # O professor vira kendoca: continua no dojo, mas sem o papel que o compartilhamento exige.
    r = g.patch(f"/dojos/{dojo}/vinculos/{cen.a.vinculos['professor']}", {"papel": "kendoca"})
    assert r.status_code == 200, r.text
    assert _codigo(p.get(analise)) == "sem-permissao"

    # O kendoca deixa o dojo: o gestor perde a leitura, e o compartilhamento some dos recebidos.
    assert k.delete(f"/dojos/{dojo}/vinculos/{cen.a.vinculos['kendoca']}").status_code == 204
    assert _codigo(g.get(analise)) == "sem-permissao"
    assert g.get(f"/dojos/{dojo}/compartilhamentos/recebidos").json() == []


def test_revisao_recusada(cen: Midia) -> None:
    k, p, g, dojo, mundo = cen.a.kendoca, cen.a.professor, cen.a.gestor, cen.a.id, cen.mundo
    luta = _luta(cen, video=False)
    evento = luta.eventos[0]["id"]
    assert _codigo(_revisar(p, dojo, evento, decisao="confirma")) == "sem-permissao"  # sem compartilhamento
    assert _conceder(k, dojo, p).status_code == 201 and _conceder(k, dojo, g).status_code == 201

    # O gestor lê as revisões, mas só o professor revisa.
    assert _codigo(_revisar(g, dojo, evento, decisao="confirma")) == "sem-permissao"
    assert g.get(f"/dojos/{dojo}/eventos/{evento}/revisoes").json() == []
    # Golpe sem avaliação (tipo indeterminado), evento desconhecido e quem não é do dojo.
    indeterminada = _luta(cen, cena=0, completa=False, video=False)
    [sem_avaliacao] = [e["id"] for e in indeterminada.eventos if e["avaliacao"] is None]
    assert _codigo(_revisar(p, dojo, sem_avaliacao, decisao="confirma")) == "evento-sem-avaliacao"
    assert _codigo(_revisar(p, dojo, str(uuid.uuid4()), decisao="confirma")) == "nao-encontrado"
    for fora in (cen.admin, cen.fora, cen.b.professor):
        assert _codigo(_revisar(fora, dojo, evento, decisao="confirma")) == "nao-encontrado"
    # Outro kendoca não lê as revisões; ninguém revisa o próprio golpe, nem sendo também professor.
    assert _codigo(cen.kendoca2.get(f"/dojos/{dojo}/eventos/{evento}/revisoes")) == "sem-permissao"
    assert _codigo(_revisar(k, dojo, evento, decisao="confirma")) == "sem-permissao"
    mundo.convidar(g, dojo, k, "professor")
    assert _codigo(_revisar(k, dojo, evento, decisao="confirma")) == "sem-permissao"
    assert mundo_sql_um(mundo, "SELECT count(*) FROM app.revisao") == (0,)


def test_sessao_sem_autor(cen: Midia) -> None:
    """Sessão sem autor (`criada_por` nulo) não tem titular: ninguém a lê pelo compartilhamento."""
    k, p, dojo = cen.a.kendoca, cen.a.professor, cen.a.id
    (sessao,) = mundo_sql_um(
        cen.mundo, f"INSERT INTO app.sessao_analise (dojo_id, tipo) VALUES ('{dojo}', 'luta') RETURNING id"
    )
    assert _conceder(k, dojo, p).status_code == 201
    assert _codigo(p.get(f"/dojos/{dojo}/sessoes/{sessao}")) == "sem-permissao"
    assert _codigo(k.get(f"/dojos/{dojo}/sessoes/{sessao}")) == "sem-permissao"


# --- Auditoria do dojo (T4) -------------------------------------------------------------------------------------


def test_auditoria(cen: Midia) -> None:
    k, p, g, dojo, mundo = cen.a.kendoca, cen.a.professor, cen.a.gestor, cen.a.id, cen.mundo
    caminho = f"/dojos/{dojo}/auditoria"
    assert _conceder(k, dojo, p).status_code == 201

    r = g.get(caminho)
    assert r.status_code == 200
    trilha = r.json()
    assert set(trilha[0]) == {"id", "acao", "ator_id", "alvo_tipo", "alvo_id", "em"}
    assert [t["em"] for t in trilha] == sorted((t["em"] for t in trilha), reverse=True)
    assert trilha[0]["acao"] == "compartilhamento.concedido" and trilha[0]["ator_id"] == str(k.id)
    for pessoa in (k, p, g, cen.kendoca2):
        assert pessoa.email not in r.text
    assert "auditoria.consultada" in _acoes(mundo, dojo)

    # Filtro por ação e paginação pelo último item (instante e ID).
    convites = _get(g, caminho, acao="convite.criado").json()
    assert [c["acao"] for c in convites] == ["convite.criado"] * 4
    um = _get(g, caminho, acao="convite.criado", limite="2").json()
    dois = _get(g, caminho, acao="convite.criado", limite="2", antes=um[-1]["em"], antes_id=um[-1]["id"]).json()
    assert um + dois == convites
    assert _get(g, caminho, acao="convite.criado", antes=um[-1]["em"]).json() == dois
    # Período: `desde` inclusive, `ate` exclusive.
    periodo = _get(g, caminho, acao="convite.criado", desde=convites[2]["em"], ate=convites[0]["em"]).json()
    assert periodo == convites[1:3]

    # Gestor e administrador; professor e kendoca não; outro dojo nem existe.
    assert cen.admin.get(caminho).status_code == 200
    for pessoa in (p, k):
        assert _codigo(pessoa.get(caminho)) == "sem-permissao"
    assert _codigo(cen.b.gestor.get(caminho)) == "nao-encontrado"
    for params in ({"acao": "Outra Coisa"}, {"limite": "0"}, {"limite": "201"}):
        assert _codigo(_get(g, caminho, **params)) == "entrada-invalida"
