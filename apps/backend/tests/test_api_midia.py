"""Sessões, vídeos e keypoints pela API, contra o PostgreSQL (F06-05, #112; decisões R1 a R9).

Dois dojos, A e B, como nos testes da F06-04, mais um segundo kendoca no dojo A. A API conecta com o papel de teste
da aplicação, sujeito ao RLS; os objetos vão para uma pasta temporária. Vídeos e keypoints são sintéticos.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import como_app
from poses_sinteticas import OUTROS_PESOS, PESOS, mp4, ndjson, ndjson_gzip, quadro, webm
from sqlalchemy import Engine, create_engine, text
from test_api_dojos import V1, Cenario, Mundo, Pessoa, _codigo, _dojo

from senpai_backend import cli
from senpai_backend.armazenamento.local import ArmazenamentoLocal, chave_temporaria, contexto_video
from senpai_backend.midia import limpeza
from senpai_backend.midia.config import ConfigMidia
from senpai_backend.privacidade.termos import VERSAO

pytestmark = pytest.mark.postgres


@dataclass
class Midia(Cenario):
    pasta: Path
    kendoca2: Pessoa


@pytest.fixture
def mundo(legado_engine: Engine, papel_app: tuple[str, str], tmp_path: Path) -> Iterator[Mundo]:
    config = ConfigMidia(objetos_dir=tmp_path / "objetos", pesos=frozenset({PESOS}), video_max_bytes=1_000_000)
    m = Mundo(legado_engine, papel_app, tmp_path, midia=config)
    try:
        yield m
    finally:
        m.app.state.engine.dispose()


@pytest.fixture
def cen(mundo: Mundo, tmp_path: Path) -> Midia:
    admin = mundo.pessoa("admin", admin=True)
    a, b = _dojo(mundo, admin, "a"), _dojo(mundo, admin, "b")
    kendoca2 = mundo.pessoa("kendoca2a")
    mundo.convidar(a.gestor, a.id, kendoca2, "kendoca")
    return Midia(mundo, admin, a, b, mundo.pessoa("fora"), tmp_path / "objetos", kendoca2)


def _sessao(pessoa: Pessoa, dojo: str, tipo: str = "treino") -> str:
    r = pessoa.post(f"/dojos/{dojo}/sessoes", {"tipo": tipo})
    assert r.status_code == 201, r.text
    sessao: str = r.json()["id"]
    return sessao


def consentir(pessoa: Pessoa, dojo: str, finalidade: str = "servico") -> dict[str, Any]:
    """Consentimento próprio na versão vigente (F06-07c1, #118): 201 se novo, 200 se já havia."""
    r = pessoa.post(f"/dojos/{dojo}/consentimentos", {"finalidade": finalidade, "versao_termo": VERSAO})
    assert r.status_code in (200, 201), r.text
    corpo: dict[str, Any] = r.json()
    return corpo


def _declarar(pessoa: Pessoa, dojo: str, sessao: str, dados: bytes, tipo: str = "video/mp4", **extra: Any) -> Any:
    consentir(pessoa, dojo)
    corpo = {
        "sha256": hashlib.sha256(dados).hexdigest(),
        "tamanho_bytes": len(dados),
        "tipo_midia": tipo,
        "largura": 640,
        "altura": 480,
        "fps": 29.97,
        "declaracao_terceiros": VERSAO,
    } | extra
    r = pessoa.post(f"/dojos/{dojo}/sessoes/{sessao}/videos", corpo)
    assert r.status_code == 201, r.text
    return r.json()


def _enviar(pessoa: Pessoa, url: str, dados: bytes | Iterator[bytes], tipo: str = "video/mp4") -> httpx.Response:
    return pessoa.client.put(url, content=dados, headers={"Content-Type": tipo})


def _video_pronto(pessoa: Pessoa, dojo: str, sessao: str, dados: bytes) -> str:
    envio = _declarar(pessoa, dojo, sessao, dados)
    assert _enviar(pessoa, envio["envio"]["url"], dados).status_code == 204
    r = pessoa.post(f"/dojos/{dojo}/videos/{envio['video']['id']}/concluir")
    assert r.status_code == 200, r.text
    video: str = envio["video"]["id"]
    return video


def _poses(pessoa: Pessoa, dojo: str, sessao: str, corpo: bytes, **kwargs: Any) -> httpx.Response:
    headers = {"Content-Type": "application/x-ndjson"} | kwargs.pop("headers", {})
    params = kwargs.pop("params", None)
    return pessoa.client.post(
        f"{V1}/dojos/{dojo}/sessoes/{sessao}/poses", content=corpo, headers=headers, params=params
    )


def mundo_sql_um(mundo: Mundo, comando: str) -> tuple[Any, ...]:
    [linha] = mundo.sql(comando)
    return linha


def _arquivos(pasta: Path) -> list[Path]:
    return sorted(p for p in pasta.rglob("*") if p.is_file())


def _acoes(mundo: Mundo, dojo: str) -> list[str]:
    return [a for (a,) in mundo.sql("SELECT acao FROM app.auditoria WHERE dojo_id = :d ORDER BY em, acao", d=dojo)]


# --- Fluxo completo ---------------------------------------------------------------------------------------------


def test_fluxo_completo(cen: Midia, capsys: pytest.CaptureFixture[str]) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    capsys.readouterr()
    sessao = _sessao(k, dojo, "luta")
    dados = mp4()
    envio = _declarar(k, dojo, sessao, dados)
    video = envio["video"]
    assert (video["situacao"], video["tamanho_bytes"], video["fps"]) == ("pendente", len(dados), 29.97)
    # O vídeo guarda o consentimento de serviço e a versão da declaração sobre terceiros (F06-07c1, #118).
    [consentimento] = k.get(f"/dojos/{dojo}/consentimentos").json()
    assert (video["consentimento_id"], video["versao_declaracao_terceiros"]) == (consentimento["id"], VERSAO)
    assert envio["envio"]["metodo"] == "PUT" and envio["envio"]["url"].startswith(f"{V1}/objetos/")

    # Passo 2: envio em trechos, com o início do arquivo partido entre eles.
    pedacos = iter([dados[:3], dados[3:70_000], dados[70_000:]])
    assert _enviar(k, envio["envio"]["url"], pedacos).status_code == 204
    r = k.post(f"/dojos/{dojo}/videos/{video['id']}/concluir")
    assert r.status_code == 200 and r.json()["situacao"] == "disponivel" and r.json()["enviado_em"]

    # Só o arquivo cifrado fica no disco: nada do conteúdo em claro.
    [arquivo] = _arquivos(cen.pasta)
    assert arquivo.relative_to(cen.pasta).as_posix() == f"dojos/{dojo}/videos/{video['id']}"
    assert dados[100:164] not in arquivo.read_bytes()

    url = k.get(f"/dojos/{dojo}/videos/{video['id']}/url").json()
    assert url["metodo"] == "GET"
    r = k.client.get(url["url"])
    assert r.status_code == 200 and r.content == dados
    assert r.headers["content-type"] == "video/mp4" and r.headers["accept-ranges"] == "bytes"
    assert r.headers["cache-control"] == "no-store" and r.headers["referrer-policy"] == "no-referrer"
    r = k.client.get(url["url"], headers={"Range": "bytes=65530-65545"})
    assert r.status_code == 206 and r.content == dados[65530:65546]
    assert r.headers["content-range"] == f"bytes 65530-65545/{len(dados)}"
    r = k.client.get(url["url"], headers={"Range": "bytes=-10"})
    assert r.content == dados[-10:]
    r = k.client.get(url["url"], headers={"Range": f"bytes={len(dados)}-"})
    assert r.status_code == 416 and _codigo(r) == "intervalo-invalido"
    assert r.headers["content-range"] == f"bytes */{len(dados)}"

    # Keypoints com gzip, ligados ao vídeo.
    quadros = [quadro(i) for i in range(10)]
    r = _poses(
        k, dojo, sessao, ndjson_gzip(quadros), headers={"Content-Encoding": "gzip"}, params={"video_id": video["id"]}
    )
    assert r.status_code == 201, r.text
    pose = r.json()
    assert (pose["quadros"], pose["video_id"], pose["modelo_sha256"]) == (10, video["id"], PESOS)
    assert pose["sha256"] == hashlib.sha256(ndjson(quadros)).hexdigest()

    detalhe = k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()
    assert detalhe["tipo"] == "luta"
    assert [v["id"] for v in detalhe["videos"]] == [video["id"]]
    assert [p["id"] for p in detalhe["poses"]] == [pose["id"]]
    assert mundo_sql_um(cen.mundo, "SELECT origem, licenca, bloqueado_treino FROM app.video") == (
        "proprio",
        "propria",
        True,
    )

    # Descarte: o arquivo some, o registro fica com o hash.
    assert k.delete(f"/dojos/{dojo}/videos/{video['id']}").status_code == 204
    assert [p.name for p in _arquivos(cen.pasta)] == [pose["id"]]
    descartado = k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()["videos"][0]
    assert descartado["situacao"] == "descartado" and descartado["sha256"] == video["sha256"]
    assert _codigo(k.get(f"/dojos/{dojo}/videos/{video['id']}/url")) == "video-indisponivel"
    assert k.client.get(url["url"]).status_code == 404
    assert _codigo(k.delete(f"/dojos/{dojo}/videos/{video['id']}")) == "video-indisponivel"

    midia = [a for a in _acoes(cen.mundo, dojo) if a.startswith(("sessao.", "video.", "pose."))]
    assert midia == ["sessao.criada", "video.criado", "video.enviado", "pose.enviada", "video.descartado"]
    # Nenhum token, hash ou e-mail no log.
    saida = capsys.readouterr()
    log = saida.out + saida.err
    for segredo in (envio["envio"]["url"].rsplit("/", 1)[1], url["url"].rsplit("/", 1)[1], video["sha256"], k.email):
        assert segredo not in log
    assert f"{V1}/objetos/{{token}}" in log


def test_webm_sem_video_e_poses_sem_gzip(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo)
    dados = webm()
    envio = _declarar(k, dojo, sessao, dados, tipo="video/webm")
    assert _enviar(k, envio["envio"]["url"], dados, "video/webm").status_code == 204
    assert k.post(f"/dojos/{dojo}/videos/{envio['video']['id']}/concluir").status_code == 200
    r = _poses(k, dojo, sessao, ndjson([quadro(i, largura=1280, altura=720) for i in range(3)]))
    assert r.status_code == 201 and r.json()["video_id"] is None


# --- Permissões -------------------------------------------------------------------------------------------------


def test_permissoes(cen: Midia) -> None:
    a, k = cen.a, cen.a.kendoca
    sessao = _sessao(k, a.id)
    video = _video_pronto(k, a.id, sessao, mp4())
    rotas = [
        ("post", f"/dojos/{a.id}/sessoes", {"tipo": "treino"}),
        ("get", f"/dojos/{a.id}/sessoes/{sessao}", None),
        ("post", f"/dojos/{a.id}/sessoes/{sessao}/videos", None),
        ("post", f"/dojos/{a.id}/videos/{video}/concluir", None),
        ("get", f"/dojos/{a.id}/videos/{video}/url", None),
        ("delete", f"/dojos/{a.id}/videos/{video}", None),
    ]
    novo_video = {
        "sha256": "a" * 64,
        "tamanho_bytes": 10,
        "tipo_midia": "video/mp4",
        "largura": 1,
        "altura": 1,
        "fps": 1,
        "declaracao_terceiros": VERSAO,
    }
    esperado = {
        "professor A": (a.professor, "sem-permissao"),
        "gestor A": (a.gestor, "sem-permissao"),
        "outro kendoca de A": (cen.kendoca2, "sem-permissao"),
        "kendoca B": (cen.b.kendoca, "nao-encontrado"),
        "gestor B": (cen.b.gestor, "nao-encontrado"),
        "administrador": (cen.admin, "nao-encontrado"),
        "sem vínculo": (cen.fora, "nao-encontrado"),
    }
    for quem, (pessoa, codigo) in esperado.items():
        for metodo, caminho, corpo in rotas:
            if pessoa is cen.kendoca2 and caminho.endswith("/sessoes"):
                continue  # o outro kendoca pode criar a própria sessão
            if caminho.endswith("/videos") and corpo is None:
                corpo = novo_video
            if metodo == "get":
                r = pessoa.get(caminho)
            elif metodo == "delete":
                r = pessoa.delete(caminho)
            else:
                r = pessoa.post(caminho, corpo)
            assert _codigo(r) == codigo, (quem, metodo, caminho)
        r = _poses(pessoa, a.id, sessao, ndjson([quadro(0)]))
        assert _codigo(r) == codigo, (quem, "poses")
    # Nada mudou para o dono; as negações ficaram na auditoria.
    assert k.get(f"/dojos/{a.id}/videos/{video}/url").status_code == 200
    negados = cen.mundo.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado'")[0][0]
    assert negados >= len(esperado) * 7 - 1

    # Sessão, vídeo e keypoints do dojo A não existem para o dojo B, mesmo com o ID certo.
    b = cen.b.kendoca
    assert _codigo(b.get(f"/dojos/{cen.b.id}/sessoes/{sessao}")) == "nao-encontrado"
    assert _codigo(b.get(f"/dojos/{cen.b.id}/videos/{video}/url")) == "nao-encontrado"
    assert _codigo(b.delete(f"/dojos/{cen.b.id}/videos/{video}")) == "nao-encontrado"
    assert _codigo(b.post(f"/dojos/{cen.b.id}/videos/{video}/concluir")) == "nao-encontrado"
    assert _codigo(_poses(b, cen.b.id, sessao, ndjson([quadro(0)]))) == "nao-encontrado"
    outra = _sessao(b, cen.b.id)
    consentir(b, cen.b.id)  # keypoints exigem o consentimento de serviço (F06-07c2, P4)
    r = _poses(b, cen.b.id, outra, ndjson([quadro(0)]), params={"video_id": video})
    assert _codigo(r) == "nao-encontrado"


def test_rls_esconde_midia_sem_dojo_declarado(cen: Midia, papel_app: tuple[str, str]) -> None:
    k = cen.a.kendoca
    sessao = _sessao(k, cen.a.id)
    _video_pronto(k, cen.a.id, sessao, mp4())
    assert _poses(k, cen.a.id, sessao, ndjson([quadro(0)])).status_code == 201
    app = create_engine(como_app(cen.mundo.engine.url, papel_app))
    try:
        with app.connect() as conn:
            for tabela in ("sessao_analise", "video", "pose_ref"):
                assert conn.execute(text(f"SELECT count(*) FROM app.{tabela}")).scalar_one() == 0
            conn.execute(text("SELECT set_config('senpai.dojo_id', :d, false)"), {"d": cen.b.id})
            assert conn.execute(text("SELECT count(*) FROM app.video")).scalar_one() == 0
            conn.execute(text("SELECT set_config('senpai.dojo_id', :d, false)"), {"d": cen.a.id})
            assert conn.execute(text("SELECT count(*) FROM app.video")).scalar_one() == 1
    finally:
        app.dispose()


# --- URLs temporárias -------------------------------------------------------------------------------------------


def test_urls_temporarias(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo)
    dados = mp4()
    envio = _declarar(k, dojo, sessao, dados)
    enviar = envio["envio"]["url"]
    token = enviar.rsplit("/", 1)[1]
    adulterado = enviar[:-3] + ("AAA" if not enviar.endswith("AAA") else "BBB")
    assert _codigo(_enviar(k, adulterado, dados)) == "url-invalida"
    assert _codigo(k.client.get(enviar)) == "url-invalida"  # URL de envio não lê
    # Sem cookie, a URL vale sozinha; com o cookie de sessão, exige a origem aceita.
    anonimo = cen.mundo.cliente()
    assert anonimo.put(enviar, content=dados, headers={"Origin": "https://outra.test"}).status_code == 403
    assert _codigo(k.client.put(enviar, content=dados, headers={"Origin": "https://outra.test"})) == "origem-recusada"
    assert anonimo.put(enviar, content=dados).status_code == 204
    assert k.post(f"/dojos/{dojo}/videos/{envio['video']['id']}/concluir").status_code == 200

    ler = k.get(f"/dojos/{dojo}/videos/{envio['video']['id']}/url").json()["url"]
    assert anonimo.get(ler).status_code == 200
    assert _codigo(_enviar(k, ler, dados)) == "url-invalida"  # URL de leitura não envia
    cen.mundo.relogio.agora += timedelta(minutes=6)
    assert _codigo(anonimo.get(ler)) == "url-invalida"
    cen.mundo.relogio.agora += timedelta(minutes=10)
    assert _codigo(_enviar(k, enviar, dados)) == "url-invalida"
    assert token not in str(cen.mundo.sql("SELECT * FROM app.auditoria"))


def test_envio_recusado(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")  # mais de um vídeo: só a luta (F08-03)
    dados = mp4()
    url = _declarar(k, dojo, sessao, dados)["envio"]["url"]
    assert _codigo(_enviar(k, url, dados + b"x")) == "objeto-grande"
    assert _codigo(_enviar(k, url, iter([dados, b"x"]))) == "objeto-grande"
    assert _codigo(_enviar(k, url, dados[:-1])) == "objeto-divergente"
    assert _codigo(_enviar(k, url, dados[:-1] + b"?")) == "objeto-divergente"
    assert _codigo(_enviar(k, url, b"\x1a\x45\xdf\xa3" + bytes(8) + dados[12:])) == "tipo-midia-invalido"
    curto = mp4()[:8]
    url_curto = _declarar(k, dojo, sessao, curto)["envio"]["url"]
    assert _codigo(_enviar(k, url_curto, curto)) == "tipo-midia-invalido"
    assert _codigo(_enviar(k, url_curto, b"")) == "tipo-midia-invalido"
    assert _arquivos(cen.pasta) == []

    r = k.post(f"/dojos/{dojo}/sessoes/{sessao}/videos", {"sha256": "A" * 64, "tamanho_bytes": 1})
    assert r.status_code == 422 and _codigo(r) == "entrada-invalida"
    grande = {
        "sha256": "a" * 64,
        "tamanho_bytes": 1_000_001,
        "tipo_midia": "video/mp4",
        "largura": 1,
        "altura": 1,
        "declaracao_terceiros": VERSAO,
    }
    assert _codigo(k.post(f"/dojos/{dojo}/sessoes/{sessao}/videos", grande | {"fps": 30})) == "objeto-grande"
    assert _codigo(k.post(f"/dojos/{dojo}/sessoes/{sessao}/videos", grande)) == "entrada-invalida"  # sem fps
    pequeno = grande | {"fps": 30, "tamanho_bytes": 10}
    assert _codigo(k.post(f"/dojos/{dojo}/sessoes/{uuid.uuid4()}/videos", pequeno)) == "nao-encontrado"


def test_conclusao(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")  # mais de um vídeo: só a luta (F08-03)
    dados = mp4()
    envio = _declarar(k, dojo, sessao, dados)
    concluir = f"/dojos/{dojo}/videos/{envio['video']['id']}/concluir"
    assert _codigo(k.post(concluir)) == "video-nao-enviado"
    assert _codigo(k.get(f"/dojos/{dojo}/videos/{envio['video']['id']}/url")) == "video-indisponivel"

    # O temporário trocado por outro arquivo (de outro vídeo) não decifra: recusado e apagado.
    outro_dados = mp4()
    outro = _declarar(k, dojo, sessao, outro_dados)
    assert _enviar(k, outro["envio"]["url"], outro_dados).status_code == 204
    tmp = cen.pasta / "tmp"
    os.replace(tmp / uuid.UUID(outro["video"]["id"]).hex, tmp / uuid.UUID(envio["video"]["id"]).hex)
    assert _codigo(k.post(concluir)) == "objeto-divergente"
    assert not (tmp / uuid.UUID(envio["video"]["id"]).hex).exists()
    assert "video.recusado" in _acoes(cen.mundo, dojo)

    # Reenvio e conclusão; concluir de novo não muda nada.
    assert _enviar(k, envio["envio"]["url"], dados).status_code == 204
    assert k.post(concluir).status_code == 200
    assert _codigo(k.post(concluir)) == "video-indisponivel"


def test_conclusao_com_tamanho_divergente(cen: Midia) -> None:
    """Um temporário íntegro, mas diferente do declarado (gravado por fora da URL), também é recusado."""
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo)
    dados = mp4()
    envio = _declarar(k, dojo, sessao, dados)
    video_id = uuid.UUID(envio["video"]["id"])
    armazenamento: ArmazenamentoLocal = cen.mundo.app.state.armazenamento
    with armazenamento.gravar(chave_temporaria(video_id), contexto_video(video_id)) as cifrador:
        cifrador.escrever(dados[:-5])
    assert _codigo(k.post(f"/dojos/{dojo}/videos/{video_id}/concluir")) == "objeto-divergente"


# --- Keypoints --------------------------------------------------------------------------------------------------


def test_poses_recusadas(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo)
    consentir(k, dojo)
    r = _poses(k, dojo, sessao, ndjson([quadro(0), quadro(1, pesos=OUTROS_PESOS)]))
    assert _codigo(r) == "pose-invalida"
    assert r.json()["erros"] == [{"local": ["quadro", "1"], "tipo": "modelo"}]
    r = _poses(k, dojo, sessao, ndjson([quadro(0, pesos=OUTROS_PESOS)]))
    assert _codigo(r) == "pose-modelo-nao-aprovado"
    r = _poses(k, dojo, sessao, b"lixo", headers={"Content-Encoding": "gzip"})
    assert r.json()["erros"] == [{"local": ["quadro", "0"], "tipo": "gzip"}]
    assert _codigo(_poses(k, dojo, sessao, ndjson([quadro(0)]), headers={"Content-Type": "application/json"})) == (
        "tipo-midia-invalido"
    )
    assert _codigo(_poses(k, dojo, sessao, ndjson([quadro(0)]), headers={"Content-Encoding": "br"})) == (
        "tipo-midia-invalido"
    )
    assert _acoes(cen.mundo, dojo).count("pose.recusada") == 3
    assert cen.mundo.sql("SELECT count(*) FROM app.pose_ref") == [(0,)]
    assert _arquivos(cen.pasta) == []

    # Vídeo pendente, de outra sessão ou com outra resolução.
    dados = mp4()
    pendente = _declarar(k, dojo, sessao, dados)["video"]["id"]
    assert _codigo(_poses(k, dojo, sessao, ndjson([quadro(0)]), params={"video_id": pendente})) == "video-indisponivel"
    outra = _sessao(k, dojo)
    pronto = _video_pronto(k, dojo, outra, mp4())
    assert _codigo(_poses(k, dojo, sessao, ndjson([quadro(0)]), params={"video_id": pronto})) == "nao-encontrado"
    r = _poses(k, dojo, outra, ndjson([quadro(0, largura=1280, altura=720)]), params={"video_id": pronto})
    assert r.json()["erros"] == [{"local": ["quadro", "0"], "tipo": "dimensoes"}]


def test_poses_limite_do_corpo(legado_engine: Engine, papel_app: tuple[str, str], tmp_path: Path) -> None:
    config = ConfigMidia(objetos_dir=tmp_path / "o2", pesos=frozenset({PESOS}), pose_max_bytes=100)
    pequeno = Mundo(legado_engine, papel_app, tmp_path / "m2", midia=config)
    try:
        admin = pequeno.pessoa("admin", admin=True)
        a = _dojo(pequeno, admin, "a")
        sessao = _sessao(a.kendoca, a.id)
        consentir(a.kendoca, a.id)
        r = _poses(a.kendoca, a.id, sessao, ndjson([quadro(0)]))
        assert r.status_code == 413 and _codigo(r) == "objeto-grande"
    finally:
        pequeno.app.state.engine.dispose()


def test_sem_pesos_e_sem_armazenamento(legado_engine: Engine, papel_app: tuple[str, str], tmp_path: Path) -> None:
    sem_pesos = Mundo(legado_engine, papel_app, tmp_path / "a", midia=ConfigMidia(objetos_dir=tmp_path / "o"))
    sem_midia = Mundo(legado_engine, papel_app, tmp_path / "b")
    try:
        admin = sem_pesos.pessoa("admin", admin=True)
        a = _dojo(sem_pesos, admin, "a")
        sessao = _sessao(a.kendoca, a.id)
        r = _poses(a.kendoca, a.id, sessao, ndjson([quadro(0)]))
        assert r.status_code == 503 and _codigo(r) == "pose-nao-configurada"

        pessoa = sem_midia.pessoa("kendoca")
        r = pessoa.post(f"/dojos/{a.id}/sessoes", {"tipo": "treino"})
        assert r.status_code == 503 and _codigo(r) == "armazenamento-nao-configurado"
        assert _codigo(pessoa.client.get(f"{V1}/objetos/x.y")) == "armazenamento-nao-configurado"
    finally:
        sem_pesos.app.state.engine.dispose()
        sem_midia.app.state.engine.dispose()


# --- Prontidão e limpeza ----------------------------------------------------------------------------------------


def test_ready_confere_a_pasta(cen: Midia) -> None:
    cliente = cen.mundo.cliente()
    assert cliente.get(f"{V1}/ready").status_code == 200  # cria a pasta tmp, vazia
    (cen.pasta / "tmp").rmdir()
    (cen.pasta / "tmp").write_bytes(b"nao e pasta")
    r = cliente.get(f"{V1}/ready")
    assert r.status_code == 503 and _codigo(r) == "armazenamento-indisponivel"


def test_limpeza(cen: Midia, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")  # mais de um vídeo: só a luta (F08-03)
    velho_dados, novo_dados = mp4(), mp4()
    velho = _declarar(k, dojo, sessao, velho_dados)
    novo = _declarar(k, dojo, sessao, novo_dados)
    pronto = _video_pronto(k, dojo, sessao, mp4())
    for envio, dados in ((velho, velho_dados), (novo, novo_dados)):
        assert _enviar(k, envio["envio"]["url"], dados).status_code == 204
    cen.mundo.sql("UPDATE app.video SET criado_em = now() - interval '25 hours' WHERE id = :v", v=velho["video"]["id"])
    tmp = cen.pasta / "tmp"
    orfao = tmp / ("e" * 32)
    parcial = tmp / f".parcial-{'f' * 32}"
    for arquivo in (orfao, parcial):
        arquivo.write_bytes(b"resto")
    antigo = (cen.mundo.relogio.agora - timedelta(hours=2)).timestamp()
    for arquivo in (orfao, parcial, tmp / uuid.UUID(novo["video"]["id"]).hex):
        os.utime(arquivo, (antigo, antigo))

    monkeypatch.setenv("SENPAI_OBJETOS_DIR", str(cen.pasta))
    capsys.readouterr()
    assert cli.main(["objetos", "limpar"]) == 0
    assert "vídeos expirados: 1; temporários apagados: 2" in capsys.readouterr().out
    situacoes = dict(cen.mundo.sql("SELECT id::text, situacao FROM app.video"))
    assert situacoes == {velho["video"]["id"]: "expirado", novo["video"]["id"]: "pendente", pronto: "disponivel"}
    assert sorted(p.name for p in tmp.iterdir()) == [uuid.UUID(novo["video"]["id"]).hex]
    assert "video.expirado" in _acoes(cen.mundo, dojo)
    assert _codigo(k.post(f"/dojos/{dojo}/videos/{velho['video']['id']}/concluir")) == "video-indisponivel"
    assert cli.main(["objetos", "limpar"]) == 0
    assert "vídeos expirados: 0; temporários apagados: 0" in capsys.readouterr().out


def test_limpeza_falhas(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], postgres_url: str) -> None:
    monkeypatch.delenv("SENPAI_OBJETOS_DIR", raising=False)
    assert cli.main(["objetos", "limpar"]) == 2
    assert "SENPAI_OBJETOS_DIR" in capsys.readouterr().err
    monkeypatch.setenv("SENPAI_OBJETOS_DIR", "/objetos")
    monkeypatch.setenv("SENPAI_POSE_PESOS_SHA256", "nao-e-hash")
    assert cli.main(["objetos", "limpar"]) == 2
    monkeypatch.delenv("SENPAI_POSE_PESOS_SHA256")
    assert cli.main(["objetos", "limpar", "--horas-pendentes", "0"]) == 2

    def falhar(erro: Exception) -> Any:
        def limpar(*_args: object, **_kwargs: object) -> None:
            raise erro

        return limpar

    from sqlalchemy.exc import OperationalError

    monkeypatch.setattr(limpeza, "limpar", falhar(OSError("x")))
    assert cli.main(["objetos", "limpar"]) == 1
    assert "pasta dos objetos (OSError)" in capsys.readouterr().err
    monkeypatch.setattr(limpeza, "limpar", falhar(OperationalError("x", {}, Exception())))
    assert cli.main(["objetos", "limpar"]) == 1
    assert "erro do banco (OperationalError)" in capsys.readouterr().err
