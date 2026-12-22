"""IA da preparação física do app SenpAI Mobile: tarefas, fotos e o provedor `falso` (A3 + A4,
Senpai_Mobile_Android#3; ADR 0013).

Usa o cenário das análises (dois dojos, kendocas, professor e gestor). Contas, pedidos e fotos são sintéticos.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import replace
from datetime import UTC, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pyotp
import pytest
import test_api_analises
from test_api_conta import PRAZO, _baixar, _codigos, _dados, _excluir
from test_api_dojos import SENHA, V1, Mundo, Pessoa, _codigo
from test_api_midia import Midia
from test_api_preparacao import MOVEL, _conceder, _menor
from test_api_privacidade import _nova_janela

from senpai_backend.analises import fila
from senpai_backend.armazenamento.local import chave_temporaria
from senpai_backend.midia import limpeza
from senpai_backend.preparacao.ia.esquemas import ItemCatalogo, PedidoFicha
from senpai_backend.preparacao.ia.falso import ProvedorFalso
from senpai_backend.preparacao.ia.provedor import ConfigIa, ProvedorIndisponivel, ProvedorLlm
from senpai_backend.preparacao.ia.provedor_anthropic import ErrosSdk, ProvedorAnthropic
from senpai_backend.privacidade import termos

pytestmark = pytest.mark.postgres

mundo = test_api_analises.mundo
cen = test_api_analises.cen

CATALOGO: list[dict[str, Any]] = [
    {"id": "cat-agachamento", "nome": "Agachamento", "categoria": "membrosInferiores", "medida": "repeticoes"},
    {
        "id": "cat-salto",
        "nome": "Salto na caixa",
        "sinonimos": ["box jump"],
        "categoria": "pliometria",
        "medida": "repeticoes",
        "unilateral": False,
    },
    {"id": "cat-prancha", "nome": "Prancha", "categoria": "core", "medida": "tempo"},
    {
        "id": "cat-panturrilha",
        "nome": "Panturrilha (cuidado com o Aquiles)",
        "categoria": "membrosInferiores",
        "medida": "repeticoes",
        "unilateral": True,
    },
    {"id": "cat-corrida", "nome": "Corrida", "categoria": "condicionamento", "medida": "distancia"},
    {"id": "cat-tornozelo", "nome": "Mobilidade de tornozelo", "categoria": "mobilidadePrevencao", "medida": "tempo"},
]
PERFIL: dict[str, Any] = {
    "graduacao": "2º dan",
    "dias_keiko": [2, 4],
    "dias_keiko_forte": [4],
    "dias_treino": [1, 3, 5],
    "duracao_sessao_min": 45,
    "equipamentos": ["halteres"],
    "regioes_sensiveis": ["aquiles"],
    "restricoes": None,
    "dias_ate_shiai": 12,
}
JPEG = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 4
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(200))
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + bytes(range(100))
FICHAS = "/me/preparacao/ia/fichas"
LEITURAS = "/me/preparacao/ia/leituras"
FOTOS = "/me/preparacao/fotos"


def _ficha(texto: str = "Quero explosão no fumikomi") -> dict[str, Any]:
    return {"versao": 1, "pedido": texto, "foco": "explosao", "perfil": PERFIL, "catalogo": CATALOGO}


def _ligar(m: Mundo, provedor: str | None = "falso") -> None:
    m.app.state.config = replace(m.app.state.config, llm_provedor=provedor)


def _trabalhador(m: Mundo, provedor: ProvedorLlm | None = None) -> fila.Trabalhador:
    return fila.Trabalhador(
        m.app.state.sessoes, m.app.state.armazenamento, m.relogio, ProvedorFalso() if provedor is None else provedor
    )


def _pedir(pessoa: Pessoa, caminho: str, corpo: dict[str, Any], chave: str | None) -> httpx.Response:
    headers = {} if chave is None else {"Idempotency-Key": chave}
    return pessoa.client.post(V1 + caminho, json=corpo, headers=headers)


def _fichas(pessoa: Pessoa, corpo: dict[str, Any] | None = None, chave: str | None = "c1") -> httpx.Response:
    return _pedir(pessoa, FICHAS, _ficha() if corpo is None else corpo, chave)


def _leitura(pessoa: Pessoa, foto_id: str, chave: str = "l1") -> httpx.Response:
    return _pedir(pessoa, LEITURAS, {"versao": 1, "foto_id": foto_id, "catalogo": CATALOGO}, chave)


def _declarar(pessoa: Pessoa, dados: bytes = JPEG, tipo: str = "image/jpeg") -> httpx.Response:
    corpo = {"sha256": hashlib.sha256(dados).hexdigest(), "tamanho_bytes": len(dados), "tipo_midia": tipo}
    return pessoa.post(FOTOS, corpo)


def _enviar(pessoa: Pessoa, url: str, dados: bytes, tipo: str = "image/jpeg") -> httpx.Response:
    return pessoa.client.put(url, content=dados, headers={"Content-Type": tipo})


def _foto_enviada(pessoa: Pessoa, dados: bytes = JPEG, tipo: str = "image/jpeg") -> str:
    r = _declarar(pessoa, dados, tipo)
    assert r.status_code == 201, r.text
    assert _enviar(pessoa, r.json()["envio"]["url"], dados, tipo).status_code == 204
    foto: str = r.json()["foto"]["id"]
    r = pessoa.post(f"{FOTOS}/{foto}/concluir")
    assert r.json() == {"id": foto, "situacao": "enviada"}, r.text
    return foto


def _tarefa(pessoa: Pessoa, tarefa_id: str) -> dict[str, Any]:
    r = pessoa.get(f"/me/tarefas/{tarefa_id}")
    assert r.status_code == 200, r.text
    dados: dict[str, Any] = r.json()
    return dados


def _foto(m: Mundo, foto_id: str) -> tuple[str, str | None]:
    [(situacao, arquivo)] = m.sql("SELECT situacao, storage_ref FROM app.preparacao_foto WHERE id = :f", f=foto_id)
    return situacao, arquivo


def _acoes(m: Mundo, alvo: str) -> list[str]:
    return [a for (a,) in m.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :a ORDER BY em, id", a=alvo)]


def _termo_novo(monkeypatch: pytest.MonkeyPatch) -> None:
    atual = termos.vigente("preparacao-ia", "titular")
    monkeypatch.setitem(termos._VIGENTES, ("preparacao-ia", "titular"), replace(atual, versao="v2"))


class _Fora:
    def gerar_ficha(self, pedido: PedidoFicha) -> object:
        raise ProvedorIndisponivel("fora do ar")

    def ler_ficha(self, foto: bytes, tipo_midia: str, catalogo: list[ItemCatalogo]) -> object:
        raise ProvedorIndisponivel("fora do ar")


class _Invalido:
    def gerar_ficha(self, pedido: PedidoFicha) -> object:
        return {}

    def ler_ficha(self, foto: bytes, tipo_midia: str, catalogo: list[ItemCatalogo]) -> object:
        return {"itens": "fora do esquema"}


class _Cancela(ProvedorFalso):
    """Pede o cancelamento enquanto "a IA responde": o trabalhador para antes de gravar."""

    def __init__(self, m: Mundo) -> None:
        self._m = m

    def _cancelar(self) -> None:
        self._m.sql("UPDATE app.tarefa SET cancelamento_pedido_em = now() WHERE situacao = 'executando'")

    def gerar_ficha(self, pedido: PedidoFicha) -> object:
        self._cancelar()
        return super().gerar_ficha(pedido)

    def ler_ficha(self, foto: bytes, tipo_midia: str, catalogo: list[ItemCatalogo]) -> object:
        self._cancelar()
        return super().ler_ficha(foto, tipo_midia, catalogo)


# --- IA desligada ------------------------------------------------------------------------------------------------


def test_ia_desligada(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    assert _conceder(k).status_code == 201
    assert m.app.state.config.llm_provedor is None
    r = _fichas(k)
    assert (r.status_code, _codigo(r)) == (503, "ia-indisponivel")
    # Sem a pasta dos objetos, as fotos também não.
    armazenamento, m.app.state.armazenamento = m.app.state.armazenamento, None
    assert _codigo(_declarar(k)) == "armazenamento-nao-configurado"
    m.app.state.armazenamento = armazenamento


# --- Gerar ficha -------------------------------------------------------------------------------------------------


def test_ficha_ponta_a_ponta(cen: Midia) -> None:
    m, k, outro = cen.mundo, cen.a.kendoca, cen.kendoca2
    _ligar(m)
    assert _codigo(_fichas(k)) == "consentimento-ausente"
    assert _conceder(k).status_code == 201

    assert _codigo(_fichas(k, chave=None)) == "chave-idempotencia-ausente"
    r = _fichas(k)
    assert r.status_code == 202, r.text
    tarefa = r.json()
    assert (tarefa["tipo"], tarefa["situacao"], tarefa["resultado"], tarefa["erro"]) == (
        "ia-ficha",
        "pendente",
        None,
        None,
    )
    # Repetir devolve a mesma; a mesma chave com outro pedido é conflito.
    r = _fichas(k)
    assert (r.status_code, r.json()["id"]) == (200, tarefa["id"])
    assert _codigo(_fichas(k, _ficha("Outro pedido"))) == "idempotencia-conflito"
    # Campo a mais no perfil (identificação) é recusado.
    assert _codigo(_fichas(k, {**_ficha(), "perfil": {**PERFIL, "nome": "Fulano"}}, "c9")) == "entrada-invalida"

    # Só a própria pessoa vê a tarefa.
    assert _codigo(outro.get(f"/me/tarefas/{tarefa['id']}")) == "nao-encontrado"
    assert _codigo(k.get(f"/me/tarefas/{uuid.uuid4()}")) == "nao-encontrado"

    assert _trabalhador(m).executar_uma()
    pronta = _tarefa(k, tarefa["id"])
    assert (pronta["situacao"], pronta["erro"]) == ("concluida", None)
    ficha = pronta["resultado"]
    assert ficha["nome"] == "Ficha de teste"
    # A panturrilha cita a região sensível (Aquiles) e fica de fora.
    assert [(i["exercicio_id"], i["objetivo"], i["alvo"]) for i in ficha["itens"]] == [
        ("cat-agachamento", "forca", 10),
        ("cat-salto", "velocidade", 10),
        ("cat-prancha", "forca", 30),
        ("cat-corrida", "resistencia", 20),
    ]
    assert ficha["avisos"] == ["Ficha de teste (provedor falso)."]
    assert _acoes(m, tarefa["id"]) == ["ia-ficha.solicitada", "ia-ficha.concluida"]
    assert _codigo(k.post(f"/me/tarefas/{tarefa['id']}/cancelar")) == "tarefa-encerrada"


def test_ficha_falhas(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    m, k = cen.mundo, cen.a.kendoca
    _ligar(m)
    consentimento = _conceder(k).json()["id"]

    # Resposta fora do esquema: falha definitiva.
    invalida = _fichas(k, _ficha("#falhar"), "c1").json()["id"]
    assert _trabalhador(m).executar_uma()
    assert (_tarefa(k, invalida)["situacao"], _tarefa(k, invalida)["erro"]) == ("falhou", "ia-resposta-invalida")
    assert _acoes(m, invalida)[-1] == "ia-ficha.falhou"

    # Provedor fora do ar (ou trabalhador sem provedor): passageiro, volta à fila.
    fora = _fichas(k, chave="c2").json()["id"]
    assert _trabalhador(m, _Fora()).executar_uma()
    assert m.sql("SELECT situacao, tentativas FROM app.tarefa WHERE id = :t", t=fora) == [("pendente", 1)]
    m.relogio.agora += timedelta(minutes=1)
    assert fila.Trabalhador(m.app.state.sessoes, m.app.state.armazenamento, m.relogio).executar_uma()
    assert m.sql("SELECT situacao, tentativas FROM app.tarefa WHERE id = :t", t=fora) == [("pendente", 2)]
    m.sql("UPDATE app.tarefa SET situacao = 'cancelada', concluida_em = now() WHERE id = :t", t=fora)

    # O termo mudou depois do pedido: o trabalhador não envia.
    antigo = _fichas(k, chave="c3").json()["id"]
    with monkeypatch.context() as mp:
        _termo_novo(mp)
        assert _codigo(_fichas(k, chave="c4")) == "termo-desatualizado"
        assert _trabalhador(m).executar_uma()
    assert _tarefa(k, antigo)["erro"] == "termo-desatualizado"

    # Retirou o consentimento entre o pedido e a execução: falha sem chamar o provedor.
    pedida = _fichas(k, chave="c5").json()["id"]
    assert k.delete(f"/me/consentimentos/{consentimento}").status_code == 204
    assert _trabalhador(m, _Invalido()).executar_uma()
    assert _tarefa(k, pedida)["erro"] == "consentimento-ausente"


def test_fila_cancelamento_e_idempotencia(cen: Midia) -> None:
    m, k, dojo = cen.mundo, cen.a.kendoca, cen.a.id
    _ligar(m)
    assert _conceder(k).status_code == 201
    ids = [_fichas(k, chave=c).json()["id"] for c in ("a", "b", "c")]
    r = _fichas(k, chave="d")
    assert (r.status_code, _codigo(r)) == (429, "fila-cheia")

    # Pendente: cancela na hora.
    r = k.post(f"/me/tarefas/{ids[0]}/cancelar")
    assert (r.status_code, r.json()["situacao"]) == (200, "cancelada")
    assert _codigo(k.post(f"/me/tarefas/{ids[0]}/cancelar")) == "tarefa-encerrada"
    # Em execução: fica o pedido, e pedir de novo não muda nada.
    m.sql(
        "UPDATE app.tarefa SET situacao = 'executando', reservada_ate = now() + interval '1 minute' WHERE id = :t",
        t=ids[1],
    )
    for _ in range(2):
        assert k.post(f"/me/tarefas/{ids[1]}/cancelar").json()["situacao"] == "executando"
    assert m.sql("SELECT cancelamento_pedido_em IS NOT NULL FROM app.tarefa WHERE id = :t", t=ids[1]) == [(True,)]
    assert _acoes(m, ids[1]) == ["ia-ficha.solicitada", "ia-ficha.cancelamento_pedido"]

    # A chave já usada numa análise de dojo (que o RLS esconde fora do dojo) é conflito.
    m.sql(
        "INSERT INTO app.tarefa (id, dojo_id, solicitante_id, tipo, situacao, chave_idempotencia, pedido_sha256, "
        "parametros, concluida_em) VALUES (:i, :d, :u, 'analise', 'cancelada', 'oculta', :h, '{}', now())",
        i=uuid.uuid4(),
        d=dojo,
        u=k.id,
        h="0" * 64,
    )
    assert _codigo(_fichas(k, chave="oculta")) == "idempotencia-conflito"


def test_cancelar_durante_a_execucao(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    _ligar(m)
    assert _conceder(k).status_code == 201
    ficha = _fichas(k).json()["id"]
    assert _trabalhador(m, _Cancela(m)).executar_uma()
    assert _tarefa(k, ficha)["situacao"] == "cancelada"
    # Na leitura, a foto é apagada também no cancelamento.
    foto = _foto_enviada(k)
    leitura = _leitura(k, foto).json()["id"]
    assert _trabalhador(m, _Cancela(m)).executar_uma()
    assert (_tarefa(k, leitura)["situacao"], _foto(m, foto)) == ("cancelada", ("apagada", None))


# --- Fotos e leitura ---------------------------------------------------------------------------------------------


def test_leitura_ponta_a_ponta(cen: Midia) -> None:
    m, k, outro = cen.mundo, cen.a.kendoca, cen.kendoca2
    armazenamento = m.app.state.armazenamento
    _ligar(m)
    assert _codigo(_declarar(k)) == "consentimento-ausente"
    assert _conceder(k).status_code == 201

    r = _declarar(k)
    assert r.status_code == 201, r.text
    declarada = r.json()
    foto = declarada["foto"]["id"]
    assert (declarada["foto"]["situacao"], declarada["envio"]["metodo"]) == ("pendente", "PUT")
    assert _codigo(k.post(f"{FOTOS}/{foto}/concluir")) == "foto-nao-enviada"
    assert _enviar(k, declarada["envio"]["url"], JPEG).status_code == 204
    assert _codigo(outro.post(f"{FOTOS}/{foto}/concluir")) == "nao-encontrado"
    assert k.post(f"{FOTOS}/{foto}/concluir").json()["situacao"] == "enviada"
    assert _codigo(k.post(f"{FOTOS}/{foto}/concluir")) == "foto-indisponivel"
    [(arquivo,)] = m.sql("SELECT storage_ref FROM app.preparacao_foto WHERE id = :f", f=foto)
    assert arquivo == f"contas/{k.id}/fotos/{foto}" and armazenamento.existe(arquivo)

    # A foto de outra pessoa não serve.
    assert _conceder(outro).status_code == 201
    assert _codigo(_leitura(outro, foto)) == "nao-encontrado"
    assert _codigo(_leitura(k, str(uuid.uuid4()), "l0")) == "nao-encontrado"

    r = _leitura(k, foto)
    assert r.status_code == 202, r.text
    tarefa = r.json()["id"]
    assert _trabalhador(m).executar_uma()
    pronta = _tarefa(k, tarefa)
    assert (pronta["tipo"], pronta["situacao"]) == ("ia-leitura", "concluida")
    leitura = pronta["resultado"]
    assert [(i["exercicio_id"], i["confianca"]) for i in leitura["itens"]] == [
        ("cat-agachamento", 0.5),
        ("cat-salto", 0.5),
        ("cat-prancha", 0.5),
    ]
    # A foto foi apagada e não serve para outra leitura.
    assert _foto(m, foto) == ("apagada", None)
    assert not armazenamento.existe(arquivo)
    assert _codigo(_leitura(k, foto, "l2")) == "foto-indisponivel"
    assert _acoes(m, foto) == [
        "preparacao.foto_criada",
        "preparacao.foto_enviada",
        "preparacao.foto_apagada",
    ]

    # PNG e WebP também; o arquivo precisa ser do tipo declarado.
    _foto_enviada(k, PNG, "image/png")
    _foto_enviada(k, WEBP, "image/webp")
    r = _declarar(k, PNG, "image/jpeg")
    assert _codigo(_enviar(k, r.json()["envio"]["url"], PNG)) == "tipo-midia-invalido"


def test_foto_recusada(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    assert _conceder(k).status_code == 201
    m.app.state.config = replace(m.app.state.config, foto_max_mb=1)
    grande = b"\xff\xd8\xff" + bytes(1024 * 1024)
    r = _declarar(k, grande)
    assert (r.status_code, _codigo(r)) == (413, "objeto-grande")

    # O temporário trocado pelo de outra foto não decifra: recusado e apagado.
    a, b = _declarar(k).json(), _declarar(k, PNG, "image/png").json()
    assert _enviar(k, b["envio"]["url"], PNG, "image/png").status_code == 204
    tmp = cen.pasta / "tmp"
    os.replace(tmp / uuid.UUID(b["foto"]["id"]).hex, tmp / uuid.UUID(a["foto"]["id"]).hex)
    assert _codigo(k.post(f"{FOTOS}/{a['foto']['id']}/concluir")) == "objeto-divergente"
    assert not (tmp / uuid.UUID(a["foto"]["id"]).hex).exists()

    # Menor de idade: nem foto, nem IA (o fluxo pelo responsável fica para a A2b).
    _ligar(m)
    _menor(m, k)
    assert _codigo(_declarar(k)) == "consentimento-do-responsavel"
    assert _codigo(_fichas(k)) == "consentimento-do-responsavel"


def test_leitura_falhas(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    armazenamento = m.app.state.armazenamento
    _ligar(m)
    assert _conceder(k).status_code == 201

    # Resposta fora do esquema: falha, e a foto é apagada.
    foto = _foto_enviada(k)
    tarefa = _leitura(k, foto, "l1").json()["id"]
    assert _trabalhador(m, _Invalido()).executar_uma()
    assert (_tarefa(k, tarefa)["erro"], _foto(m, foto)) == ("ia-resposta-invalida", ("apagada", None))

    # Provedor fora do ar: volta à fila, e a foto fica para a próxima tentativa.
    foto = _foto_enviada(k)
    tarefa = _leitura(k, foto, "l2").json()["id"]
    assert _trabalhador(m, _Fora()).executar_uma()
    assert _foto(m, foto)[0] == "enviada"
    m.sql("UPDATE app.tarefa SET situacao = 'cancelada', concluida_em = now() WHERE id = :t", t=tarefa)

    # O arquivo sumiu do disco: falha `foto-indisponivel`.
    foto = _foto_enviada(k)
    tarefa = _leitura(k, foto, "l3").json()["id"]
    armazenamento.remover(_foto(m, foto)[1])
    assert _trabalhador(m).executar_uma()
    assert (_tarefa(k, tarefa)["erro"], _foto(m, foto)) == ("foto-indisponivel", ("apagada", None))

    # A foto já tinha sido apagada (pela limpeza) antes da execução.
    foto = _foto_enviada(k)
    tarefa = _leitura(k, foto, "l4").json()["id"]
    m.sql(
        "UPDATE app.preparacao_foto SET situacao = 'apagada', storage_ref = NULL, apagada_em = now() WHERE id = :f",
        f=foto,
    )
    assert _trabalhador(m).executar_uma()
    assert _tarefa(k, tarefa)["erro"] == "foto-indisponivel"


# --- Limpeza e LGPD ----------------------------------------------------------------------------------------------


def test_limpeza(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    armazenamento = m.app.state.armazenamento
    _ligar(m)
    assert _conceder(k).status_code == 201
    pendente = _declarar(k).json()
    assert _enviar(k, pendente["envio"]["url"], JPEG).status_code == 204
    parada = _foto_enviada(k, PNG, "image/png")
    arquivo = _foto(m, parada)[1]
    ficha = _fichas(k).json()["id"]
    assert _trabalhador(m).executar_uma()
    temporario = chave_temporaria(uuid.UUID(pendente["foto"]["id"]))

    # Antes de 24 h, nada muda (e o temporário da foto pendente fica).
    resultado = limpeza.limpar(m.engine, armazenamento, m.relogio.agora + timedelta(hours=2))
    assert (resultado.fotos_apagadas, resultado.tarefas_ia_limpas, resultado.temporarios_apagados) == (0, 0, 0)
    assert armazenamento.existe(temporario)

    resultado = limpeza.limpar(m.engine, armazenamento, m.relogio.agora + timedelta(hours=25))
    assert (resultado.fotos_apagadas, resultado.tarefas_ia_limpas) == (2, 1)
    assert _foto(m, pendente["foto"]["id"]) == ("expirada", None)
    assert _foto(m, parada) == ("apagada", None)
    assert not armazenamento.existe(temporario) and not armazenamento.existe(arquivo)
    assert m.sql("SELECT resultado, parametros FROM app.tarefa WHERE id = :t", t=ficha) == [(None, {})]
    assert "preparacao.foto_expirada" in _acoes(m, pendente["foto"]["id"])
    assert limpeza.limpar(m.engine, armazenamento, m.relogio.agora + timedelta(hours=26)).tarefas_ia_limpas == 0


def test_exportacao_e_exclusao(cen: Midia) -> None:
    m, k, outro = cen.mundo, cen.a.kendoca, cen.kendoca2
    armazenamento = m.app.state.armazenamento
    _ligar(m)
    for pessoa in (k, outro):
        assert _conceder(pessoa).status_code == 201
    ficha = _fichas(k).json()["id"]
    assert _fichas(outro).status_code == 202
    trabalhador = _trabalhador(m)
    assert trabalhador.executar_uma() and trabalhador.executar_uma()
    foto = _foto_enviada(k)

    r = k.post("/me/exportacao", {})
    assert r.status_code == 202, r.text
    assert trabalhador.executar_uma()
    zf = _baixar(k, f"/me/exportacoes/{r.json()['id']}/url")
    [tarefa] = _dados(zf, "preparacao_tarefas_ia")
    assert (tarefa["id"], tarefa["tipo"], tarefa["resultado"]["nome"]) == (ficha, "ia-ficha", "Ficha de teste")
    [registro] = _dados(zf, "preparacao_fotos")
    assert (registro["id"], registro["situacao"]) == (foto, "enviada")
    assert "storage_ref" not in registro

    # A exclusão da conta apaga as tarefas, as fotos e o arquivo da foto; os do outro ficam.
    arquivo = _foto(m, foto)[1]
    assert _excluir(k, _codigos(m, k, 1)[0]).status_code == 202
    m.relogio.agora += PRAZO + timedelta(seconds=1)
    assert trabalhador.executar_uma()
    assert m.sql("SELECT count(*) FROM app.preparacao_foto WHERE usuario_id = :u", u=k.id) == [(0,)]
    assert m.sql("SELECT count(*) FROM app.tarefa WHERE tipo = 'ia-ficha' AND solicitante_id = :u", u=k.id) == [(0,)]
    assert m.sql("SELECT count(*) FROM app.tarefa WHERE tipo = 'ia-ficha' AND solicitante_id = :u", u=outro.id) == [
        (1,)
    ]
    assert not armazenamento.existe(arquivo)


# --- Pelo app ----------------------------------------------------------------------------------------------------


def test_leitura_pelo_app(cen: Midia) -> None:
    """O app usa Authorization: Bearer (A1), sem cookie e sem Origin, também na URL de envio."""
    m = cen.mundo
    _ligar(m)
    m.app.state.config = replace(m.app.state.config, cliente_mobile=True)
    c = m.cliente()
    del c.headers["Origin"]
    email = "app-ia@example.org"
    corpo = {"email": email, "nome": "App", "senha": SENHA, "data_nascimento": "1990-01-01"}
    _nova_janela(m)
    assert c.post(f"{V1}/auth/cadastro", json=corpo).status_code == 202
    assert c.post(f"{V1}/auth/email/confirmar", json={"token": m.token(email)}).status_code == 200
    r = c.post(f"{V1}/auth/login", json={"email": email, "senha": SENHA}, headers=MOVEL)
    pre = {**MOVEL, "Authorization": f"Bearer {r.json()['token']}"}
    segredo = c.post(f"{V1}/auth/mfa/configurar", headers=pre).json()["segredo"]
    r = c.post(f"{V1}/auth/mfa/ativar", json={"codigo": pyotp.TOTP(segredo).at(m.relogio.agora)}, headers=pre)
    app = {**MOVEL, "Authorization": f"Bearer {r.json()['token']}"}
    versao = termos.vigente("preparacao-ia", "titular").versao
    r = c.post(f"{V1}/me/consentimentos", json={"finalidade": "preparacao-ia", "versao_termo": versao}, headers=app)
    assert r.status_code == 201, r.text

    corpo_foto = {"sha256": hashlib.sha256(JPEG).hexdigest(), "tamanho_bytes": len(JPEG), "tipo_midia": "image/jpeg"}
    declarada = c.post(V1 + FOTOS, json=corpo_foto, headers=app).json()
    assert c.put(declarada["envio"]["url"], content=JPEG, headers={"Content-Type": "image/jpeg"}).status_code == 204
    foto = declarada["foto"]["id"]
    assert c.post(f"{V1}{FOTOS}/{foto}/concluir", headers=app).status_code == 200
    pedido = {"versao": 1, "foto_id": foto, "catalogo": CATALOGO}
    r = c.post(V1 + LEITURAS, json=pedido, headers={**app, "Idempotency-Key": str(uuid.uuid4())})
    assert r.status_code == 202, r.text
    assert _trabalhador(m).executar_uma()
    r = c.get(f"{V1}/me/tarefas/{r.json()['id']}", headers=app)
    assert (r.json()["situacao"], len(r.json()["resultado"]["itens"])) == ("concluida", 3)
    assert not c.cookies


# --- Provedor anthropic e teto global (A4b, Senpai_Mobile_Android#4) ----------------------------------------------


# O SDK (extra [ia]) fica fora do ambiente de testes; as classes de erro não entram em jogo aqui.
_ERROS_SDK = ErrosSdk(conexao=ConnectionError, status=LookupError)


class _ClienteClaude:
    """Substituto do cliente da Anthropic: anota a reserva da tarefa durante a chamada e responde o que o teste mandar."""

    def __init__(self, m: Mundo, texto: str, parada: str = "end_turn") -> None:
        self._m = m
        self._resposta = SimpleNamespace(
            content=[SimpleNamespace(type="text", text=texto)],
            stop_reason=parada,
            model="claude-opus-5-5",
            usage=SimpleNamespace(input_tokens=100, output_tokens=50),
        )
        self.reservas: list[timedelta] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._criar))

    def _criar(self, **kwargs: Any) -> SimpleNamespace:
        [(ate,)] = self._m.sql("SELECT reservada_ate FROM app.tarefa WHERE situacao = 'executando'")
        self.reservas.append(ate - self._m.relogio.agora)
        return self._resposta


def test_provedor_anthropic_pela_fila(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    _ligar(m, "anthropic")
    assert _conceder(k).status_code == 201
    ficha = {
        "nome": "Explosão",
        "explicacao": None,
        "avisos": [],
        "itens": [
            {
                "exercicio_id": "cat-salto",
                "objetivo": "velocidade",
                "series": 4,
                "alvo": 6,
                "faixa_min": None,
                "faixa_max": None,
                "carga_kg": None,
                "descanso_s": 120,
                "grupo": None,
            }
        ],
    }
    cliente = _ClienteClaude(m, json.dumps(ficha))
    pronta = _fichas(k, chave="a1").json()["id"]
    assert _trabalhador(m, ProvedorAnthropic(cliente, _ERROS_SDK, ConfigIa())).executar_uma()
    tarefa = _tarefa(k, pronta)
    assert (tarefa["situacao"], [i["exercicio_id"] for i in tarefa["resultado"]["itens"]]) == ("concluida", ["cat-salto"])
    # A chamada acontece com a reserva de IA (6 min), maior que o tempo limite da chamada (240 s).
    assert cliente.reservas == [fila.RESERVA_IA]

    # Recusa do modelo, mesmo depois do fallback: falha definitiva.
    recusada = _fichas(k, chave="a2").json()["id"]
    assert _trabalhador(m, ProvedorAnthropic(_ClienteClaude(m, "", "refusal"), _ERROS_SDK, ConfigIa())).executar_uma()
    assert (_tarefa(k, recusada)["situacao"], _tarefa(k, recusada)["erro"]) == ("falhou", "ia-resposta-invalida")


def test_teto_global_do_dia(cen: Midia) -> None:
    m, k, outro = cen.mundo, cen.a.kendoca, cen.kendoca2
    _ligar(m)
    assert _conceder(k).status_code == 201 and _conceder(outro).status_code == 201
    hoje = m.relogio.agora.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    [(antes,)] = m.sql("SELECT app.contar_tarefas_ia(:d)", d=hoje)
    m.app.state.config = replace(m.app.state.config, ia=ConfigIa(limite_global_dia=antes + 1))

    assert _fichas(k, chave="t1").status_code == 202
    # O teto soma todas as pessoas: a outra conta já não consegue; repetir o mesmo pedido ainda devolve a tarefa.
    r = _fichas(outro, chave="t2")
    assert (r.status_code, _codigo(r)) == (503, "ia-indisponivel")
    assert _fichas(k, chave="t1").status_code == 200
    # Só contam as tarefas criadas desde 0 h (UTC) de hoje: as de ontem não.
    m.sql("UPDATE app.tarefa SET criada_em = :d WHERE tipo IN ('ia-ficha', 'ia-leitura')", d=hoje - timedelta(seconds=1))
    assert _fichas(outro, chave="t3").status_code == 202
