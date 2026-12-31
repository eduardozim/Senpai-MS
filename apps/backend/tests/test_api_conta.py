"""Exportação dos dados e exclusão da conta pela API (F06-07c2, #118; decisões T8 e T10, P1 a P5).

O cenário das análises (F06-06): dois dojos, A e B, um segundo kendoca em A e os perfis do legado registrados. A luta
é a cena sintética do ai-engine, analisada pelo trabalhador no próprio teste. As contas criadas pelo cenário não guardam
o segredo do MFA: a reautenticação usa códigos de recuperação gravados pelo teste. Contas, vídeos e dados são sintéticos.
"""

from __future__ import annotations

import hashlib
import io
import json
import uuid
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pyotp
import pytest
import test_api_analises
from poses_sinteticas import quadro
from test_api_analises import _pedir, _pose, _trabalhador
from test_api_compartilhamento import VIDEO, _conceder, _luta, _revisar
from test_api_dojos import SENHA, V1, Mundo, Pessoa, _codigo
from test_api_midia import Midia, _declarar, _poses, _sessao
from test_api_privacidade import _menor_com_responsavel, _nova_janela
from test_api_transmissoes import _pasta, _url, transmitir

from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.armazenamento.cifra import ObjetoCorrompido
from senpai_backend.identidade import tokens
from senpai_backend.midia import limpeza
from senpai_backend.privacidade import trabalho

pytestmark = pytest.mark.postgres

# As mesmas fixtures das análises.
mundo = test_api_analises.mundo
cen = test_api_analises.cen

PRAZO = timedelta(days=7)


def _codigos(m: Mundo, pessoa: Pessoa, quantidade: int = 4) -> list[str]:
    """Códigos de recuperação válidos para a conta (o cenário não guarda o segredo do MFA)."""
    chaves = m.app.state.config.identidade.chaves
    codigos = tokens.novos_codigos(quantidade)
    for codigo in codigos:
        m.sql(
            "INSERT INTO app.codigo_recuperacao (usuario_id, codigo_hmac) VALUES (:u, :h)",
            u=pessoa.id,
            h=chaves.hmac(tokens.normalizar_codigo(codigo)),
        )
    return codigos


def _login(pessoa: Pessoa) -> httpx.Response:
    return pessoa.client.post(f"{V1}/auth/login", json={"email": pessoa.email, "senha": SENHA})


def _entrar(pessoa: Pessoa, codigo: str) -> None:
    assert _login(pessoa).status_code == 200
    r = pessoa.client.post(f"{V1}/auth/mfa/verificar", json={"codigo": codigo})
    assert r.status_code == 200, r.text


def _excluir(pessoa: Pessoa, codigo: str, caminho: str = "/me/exclusao", senha: str = SENHA) -> httpx.Response:
    return pessoa.post(caminho, {"senha": senha, "codigo": codigo})


def _situacao(m: Mundo, pessoa: Pessoa) -> str:
    valor: str = m.sql("SELECT situacao FROM app.usuario WHERE id = :u", u=pessoa.id)[0][0]
    return valor


def _baixar(pessoa: Pessoa, caminho: str) -> zipfile.ZipFile:
    r = pessoa.get(caminho)
    assert r.status_code == 200, r.text
    assert r.json()["metodo"] == "GET"
    arquivo = pessoa.client.get(r.json()["url"])
    assert arquivo.status_code == 200
    assert arquivo.headers["content-type"] == "application/zip"
    assert arquivo.headers["content-disposition"] == 'attachment; filename="senpai-exportacao.zip"'
    return zipfile.ZipFile(io.BytesIO(arquivo.content))


def _dados(zf: zipfile.ZipFile, nome: str) -> Any:
    return json.loads(zf.read(f"dados/{nome}.json"))


def _contar(m: Mundo, tabela: str, condicao: str, **params: object) -> int:
    valor: int = m.sql(f"SELECT count(*) FROM app.{tabela} WHERE {condicao}", **params)[0][0]
    return valor


def _celular(m: Mundo, pessoa: Pessoa) -> None:
    m.sql(
        "INSERT INTO app.celular_confiavel (usuario_id, nome, chave_publica, expira_em) "
        "VALUES (:u, 'Moto', decode(repeat('00', 91), 'hex'), now() + interval '10 years')",
        u=pessoa.id,
    )


def _navegador(m: Mundo, pessoa: Pessoa) -> None:
    m.sql(
        "INSERT INTO app.navegador_confirmado (usuario_id, token_sha256, confirmado_em) "
        "SELECT id, encode(sha256(convert_to(id::text, 'UTF8')), 'hex'), now() FROM app.usuario WHERE id = :u",
        u=pessoa.id,
    )


# --- Exportação --------------------------------------------------------------------------------------------------


def test_exportacao_propria(cen: Midia) -> None:
    m, k, p, dojo = cen.mundo, cen.a.kendoca, cen.a.professor, cen.a.id
    luta = _luta(cen)
    assert luta.video is not None
    pendente = _declarar(k, dojo, luta.sessao, b"\x00\x00\x00\x18ftypisom" + bytes(100))["video"]["id"]
    assert _conceder(k, dojo, p).status_code == 201
    assert _revisar(p, dojo, luta.eventos[0]["id"], decisao="confirma").status_code == 201
    assert p.post(f"/dojos/{dojo}/kendocas/{k.id}/metas", {"titulo": "Men mais rápido"}).status_code == 201
    corpo = {"tipo": "feedback", "texto": "Boa postura"}
    assert p.post(f"/dojos/{dojo}/kendocas/{k.id}/pareceres", corpo).status_code == 201

    _celular(m, k)

    # Pedido: uma exportação aberta por vez; ainda não há arquivo.
    r = k.post("/me/exportacao", {"incluir_midia": True})
    assert r.status_code == 202, r.text
    exportacao = r.json()
    assert (exportacao["situacao"], exportacao["disponivel"], exportacao["incluir_midia"]) == ("pendente", False, True)
    assert _codigo(k.post("/me/exportacao", {})) == "exportacao-em-andamento"
    assert _codigo(k.get(f"/me/exportacoes/{exportacao['id']}/url")) == "exportacao-indisponivel"
    # A tarefa da conta não ocupa a fila de análises do kendoca.
    sessao = _sessao(k, dojo)
    assert _pedir(k, dojo, sessao, {"pose_id": _pose(k, dojo, sessao)}, "depois").status_code == 202

    # O trabalhador pega a exportação (a mais antiga da fila é a análise; roda as duas).
    trabalhador = _trabalhador(m)
    assert trabalhador.executar_uma() and trabalhador.executar_uma()
    [pronta] = k.get("/me/exportacoes").json()
    assert (pronta["situacao"], pronta["disponivel"], pronta["erro"]) == ("concluida", True, None)
    assert pronta["expira_em"] is not None and pronta["tamanho_bytes"] > 0

    zf = _baixar(k, f"/me/exportacoes/{exportacao['id']}/url")
    nomes = set(zf.namelist())
    assert {f"dados/{t}.json" for t in trabalho.TABELAS} | {"manifesto.json"} <= nomes
    [celular] = _dados(zf, "celulares_confiaveis")
    assert celular["nome"] == "Moto" and "chave_publica" not in celular
    assert f"midia/videos/{luta.video}.mp4" in nomes and f"midia/poses/{luta.pose}.ndjson.gz" in nomes
    assert f"midia/videos/{pendente}.mp4" not in nomes  # sem arquivo: só a linha
    assert zf.read(f"midia/videos/{luta.video}.mp4") == VIDEO
    [perfil] = _dados(zf, "perfil")
    assert (perfil["id"], perfil["email"]) == (str(k.id), k.email)
    assert {s["id"] for s in _dados(zf, "sessoes")} == {luta.sessao, sessao}
    assert {v["id"] for v in _dados(zf, "videos")} == {luta.video, pendente}
    assert len(_dados(zf, "revisoes")) == 1 and len(_dados(zf, "metas")) == 1 and len(_dados(zf, "pareceres")) == 1
    assert [c["destinatario_id"] for c in _dados(zf, "compartilhamentos")] == [str(p.id)]
    assert [d["id"] for d in _dados(zf, "dojos")] == [dojo]
    assert len(_dados(zf, "avaliacoes")) >= 1 and len(_dados(zf, "consentimentos")) == 1
    manifesto = json.loads(zf.read("manifesto.json"))
    assert (manifesto["esquema"], manifesto["midia_incluida"], manifesto["midia_indisponivel"]) == (
        "exportacao.v1",
        3,
        [],
    )
    assert "storage_ref" not in json.dumps([_dados(zf, t) for t in trabalho.TABELAS])
    assert hashlib.sha256(zf.fp.getvalue()).hexdigest() == pronta["sha256"]  # type: ignore[union-attr]

    # Outra pessoa não vê nem baixa.
    assert cen.fora.get("/me/exportacoes").json() == []
    assert _codigo(cen.fora.get(f"/me/exportacoes/{exportacao['id']}/url")) == "nao-encontrado"
    assert _codigo(k.get(f"/me/exportacoes/{uuid.uuid4()}/url")) == "nao-encontrado"

    # Mídia que sumiu do disco: fica de fora e o manifesto diz qual.
    (cen.pasta / "dojos" / dojo / "poses" / luta.pose).unlink()
    m.relogio.agora += timedelta(seconds=1)
    segunda = k.post("/me/exportacao", {"incluir_midia": True}).json()
    assert trabalhador.executar_uma()
    manifesto = json.loads(_baixar(k, f"/me/exportacoes/{segunda['id']}/url").read("manifesto.json"))
    assert manifesto["midia_indisponivel"] == [f"midia/poses/{luta.pose}.ndjson.gz"]
    assert [e["id"] for e in k.get("/me/exportacoes").json()] == [segunda["id"], exportacao["id"]]

    # Vencido o prazo, não há link; a limpeza apaga o arquivo e guarda a data.
    m.relogio.agora += timedelta(days=7, seconds=1)
    _entrar(k, _codigos(m, k, 1)[0])  # a sessão também venceu
    assert _codigo(k.get(f"/me/exportacoes/{exportacao['id']}/url")) == "exportacao-indisponivel"
    assert not any(e["disponivel"] for e in k.get("/me/exportacoes").json())
    arquivos = sorted((cen.pasta / "contas" / str(k.id) / "exportacoes").iterdir())
    assert len(arquivos) == 2
    resultado = limpeza.limpar(m.engine, m.app.state.armazenamento, m.relogio.agora)
    assert resultado.exportacoes_apagadas == 2
    assert not any(a.exists() for a in arquivos)
    assert _contar(m, "exportacao", "apagada_em IS NOT NULL AND storage_ref IS NULL") == 2
    acoes = [a for (a,) in m.sql("SELECT acao FROM app.auditoria WHERE alvo_tipo = 'exportacao'")]
    assert sorted(set(acoes)) == [
        "exportacao.apagada",
        "privacidade.exportacao_baixada",
        "privacidade.exportacao_concluida",
        "privacidade.exportacao_solicitada",
    ]


def test_keypoints_exigem_consentimento(cen: Midia) -> None:
    """P4: sem o consentimento de serviço vigente, os keypoints também são recusados."""
    k2, dojo = cen.kendoca2, cen.a.id
    sessao = _sessao(k2, dojo)
    corpo = test_api_analises.LUTA
    assert _codigo(_poses(k2, dojo, sessao, corpo)) == "consentimento-ausente"
    assert cen.mundo.sql("SELECT count(*) FROM app.pose_ref") == [(0,)]


def test_montagem_do_zip() -> None:
    """Partes do ZIP sem banco: renovação a cada lote, mídia ilegível no meio e tipo que o JSON não conhece."""
    conteudo = trabalho.Conteudo()
    conteudo.midia.append(trabalho.Midia("midia/videos/x.mp4", "k", b"c"))
    controles: list[int] = []
    saida = io.BytesIO()

    def muitos(_midia: trabalho.Midia) -> Iterator[bytes]:
        yield from (b"x" for _ in range(trabalho.TRECHOS_POR_CONTROLE * 2 + 1))

    gerada = datetime(2026, 12, 16, tzinfo=UTC)
    trabalho.gravar_zip(saida.write, conteudo, uuid.uuid4(), gerada, muitos, controles.append)
    assert controles == [0, 0, 0]
    assert zipfile.ZipFile(saida).read("midia/videos/x.mp4") == b"x" * (trabalho.TRECHOS_POR_CONTROLE * 2 + 1)

    def corrompe(_midia: trabalho.Midia) -> Iterator[bytes]:
        yield b"x"
        raise ObjetoCorrompido

    with pytest.raises(ErroAnalise) as erro:
        trabalho.gravar_zip(io.BytesIO().write, conteudo, uuid.uuid4(), gerada, corrompe, controles.append)
    assert erro.value.codigo == "midia-ilegivel"
    with pytest.raises(TypeError):
        trabalho._json({"x": object()})


def test_exportacao_pelo_responsavel(cen: Midia) -> None:
    m, a = cen.mundo, cen.a
    _nova_janela(m)
    responsavel = m.pessoa("responsavel")
    menor = _menor_com_responsavel(m, "menor", responsavel).pessoa
    m.convidar(a.gestor, a.id, menor, "kendoca")
    caminho = f"/responsaveis/menores/{menor.id}"

    r = responsavel.post(f"{caminho}/exportacao", {})
    assert r.status_code == 202, r.text
    exportacao = r.json()
    assert exportacao["incluir_midia"] is False
    assert _codigo(responsavel.post(f"{caminho}/exportacao", {})) == "exportacao-em-andamento"
    # O pedido do responsável não é do menor nem de outra pessoa.
    assert menor.get("/me/exportacoes").json() == []
    assert menor.post("/me/exportacao", {}).status_code == 202
    for pessoa in (cen.fora, a.kendoca):
        assert _codigo(pessoa.post(f"/responsaveis/menores/{menor.id}/exportacao", {})) == "nao-encontrado"
        assert _codigo(pessoa.get(f"/responsaveis/menores/{menor.id}/exportacoes")) == "nao-encontrado"

    trabalhador = _trabalhador(m)
    assert trabalhador.executar_uma() and trabalhador.executar_uma()
    [pronta] = responsavel.get(f"{caminho}/exportacoes").json()
    assert pronta["situacao"] == "concluida"
    zf = _baixar(responsavel, f"{caminho}/exportacoes/{exportacao['id']}/url")
    [perfil] = _dados(zf, "perfil")
    assert perfil["id"] == str(menor.id)
    [pedido] = _dados(zf, "responsavel")
    assert set(pedido) == {"id", "confirmado_em", "encerrado_em"}  # sem o e-mail do responsável
    assert [v["papel"] for v in _dados(zf, "vinculos")] == ["kendoca"]
    assert _codigo(responsavel.get(f"{caminho}/exportacoes/{uuid.uuid4()}/url")) == "nao-encontrado"


# --- Exclusão ----------------------------------------------------------------------------------------------------


def test_exclusao_propria(cen: Midia) -> None:
    m, k, p, dojo = cen.mundo, cen.a.kendoca, cen.a.professor, cen.a.id
    luta = _luta(cen)
    assert _conceder(k, dojo, p).status_code == 201
    assert _revisar(p, dojo, luta.eventos[0]["id"], decisao="confirma").status_code == 201
    assert p.post(f"/dojos/{dojo}/kendocas/{k.id}/metas", {"titulo": "Kote"}).status_code == 201
    assert p.post(f"/dojos/{dojo}/kendocas/{k.id}/pareceres", {"tipo": "feedback", "texto": "Ok"}).status_code == 201
    assert k.post("/me/exportacao", {"incluir_midia": True}).status_code == 202
    trabalhador = _trabalhador(m)
    assert trabalhador.executar_uma()
    # Dados de outra pessoa do mesmo dojo, que não podem mudar.
    outra = _luta_de(cen, cen.kendoca2)
    antes = _retrato(m, cen.kendoca2)
    # Transmissões ao vivo (F08-06a, #223): uma concluída, que aponta a pose, e uma aberta, com um pedaço no disco.
    ao_vivo = _sessao(k, dojo)
    [pesos] = m.app.state.config.midia.pesos
    concluida = transmitir(cen, k, dojo, ao_vivo, [quadro(0, pesos=pesos)])
    with k.client.websocket_connect(_url(concluida, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json({"tipo": "fim"})
        assert conexao.receive_json()["tipo"] == "concluida"
    pedacos = _pasta(cen, dojo, transmitir(cen, k, dojo, ao_vivo, [quadro(0, pesos=pesos)]))
    assert list(pedacos.iterdir())
    arquivos_k = sorted(
        str(p_) for p_ in cen.pasta.rglob("*") if p_.is_file() and (luta.pose in p_.name or str(k.id) in str(p_))
    )
    assert arquivos_k  # keypoints e exportação no disco

    codigos = _codigos(m, k)
    # Senha ou código errados: recusado, contado e auditado.
    assert _codigo(_excluir(k, codigos[0], senha="outra senha qualquer")) == "reautenticacao-invalida"
    assert _codigo(_excluir(k, "ABCDE-FGHIJ")) == "reautenticacao-invalida"
    assert _codigo(_excluir(k, "123456")) == "reautenticacao-invalida"
    acoes = [a for (a,) in m.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :u", u=k.id)]
    assert acoes.count("identidade.reautenticacao_recusada") == 3

    # Pedido aceito: a conta fica bloqueada na hora, a sessão termina e o link de cancelamento vai por e-mail.
    r = _excluir(k, codigos[0])
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "exclusao-agendada"
    assert 'senpai_sessao=""' in r.headers["set-cookie"]
    assert _situacao(m, k) == "exclusao_pendente"
    assert _codigo(k.get("/me")) == "nao-autenticado"
    assert _codigo(_login(k)) == "exclusao-pendente"
    assert "/cancelar-exclusao?token=" in m.ultimo_email(k.email).get_content()
    token = m.token(k.email)

    # Cancelar devolve a conta; o link vale uma vez.
    assert cen.mundo.cliente().post(f"{V1}/auth/exclusao/cancelar", json={"token": token}).json() == {
        "status": "exclusao-cancelada"
    }
    assert _situacao(m, k) == "ativa"
    assert _codigo(cen.mundo.cliente().post(f"{V1}/auth/exclusao/cancelar", json={"token": token})) == "token-invalido"
    _entrar(k, codigos[1])

    # De novo; desta vez o prazo passa. Antes dele, o trabalhador não pega a tarefa.
    assert _excluir(k, codigos[2]).status_code == 202
    token = m.token(k.email)
    assert not trabalhador.executar_uma()
    m.relogio.agora += PRAZO + timedelta(seconds=1)
    assert trabalhador.executar_uma()
    assert _codigo(cen.mundo.cliente().post(f"{V1}/auth/exclusao/cancelar", json={"token": token})) == "token-invalido"

    # A linha do usuário fica anonimizada; os dados e os arquivos do titular somem.
    [(email, nome, graduacao, nascimento, situacao)] = m.sql(
        "SELECT email, nome, graduacao, data_nascimento::text, situacao FROM app.usuario WHERE id = :u", u=k.id
    )
    assert (email, nome, graduacao, nascimento, situacao) == (
        f"excluida-{k.id}@excluida.invalid",
        "Conta excluída",
        None,
        "1900-01-01",
        "excluida",
    )
    for tabela, condicao in (
        ("sessao_analise", "criada_por = :u"),
        ("consentimento", "titular_id = :u"),
        ("compartilhamento", "titular_id = :u OR destinatario_id = :u"),
        ("meta", "kendoca_id = :u"),
        ("parecer", "kendoca_id = :u"),
        ("exportacao", "titular_id = :u"),
        ("vinculo_dojo", "usuario_id = :u"),
        ("credencial", "usuario_id = :u"),
        ("codigo_recuperacao", "usuario_id = :u"),
        ("sessao_usuario", "usuario_id = :u"),
        ("token_uso_unico", "usuario_id = :u"),
        ("tarefa", "tipo <> 'exclusao' AND (solicitante_id = :u OR titular_id = :u)"),
    ):
        assert _contar(m, tabela, condicao, u=k.id) == 0, tabela
    assert _contar(m, "analise", "id = :a", a=luta.analise) == 0
    assert _contar(m, "video", "id = :v", v=luta.video) == 0
    assert _contar(m, "revisao", "true") == 0
    assert _contar(m, "transmissao", "criada_por = :u", u=k.id) == 0
    assert not pedacos.exists() or not list(pedacos.iterdir())
    assert not any(cen.pasta.joinpath(a).exists() for a in arquivos_k)
    assert _contar(m, "tarefa", "tipo = 'exclusao' AND situacao = 'concluida' AND titular_id = :u", u=k.id) == 1
    acoes = [a for (a,) in m.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :u", u=k.id)]
    for acao in ("identidade.exclusao_solicitada", "identidade.exclusao_cancelada", "privacidade.conta_excluida"):
        assert acao in acoes
    # A auditoria guarda os IDs; nada mais muda para as outras pessoas.
    assert _contar(m, "auditoria", "ator_id = :u", u=k.id) > 0
    assert _retrato(m, cen.kendoca2) == antes
    _entrar(cen.kendoca2, _codigos(m, cen.kendoca2, 1)[0])
    assert cen.kendoca2.get(f"/dojos/{dojo}/sessoes/{outra}").status_code == 200

    # O e-mail fica livre: o login falha como o de uma conta inexistente, e o cadastro aceita o endereço.
    assert _codigo(_login(k)) == "credenciais-invalidas"
    _nova_janela(m)
    corpo = {"email": k.email, "nome": "Nova", "senha": SENHA, "data_nascimento": "1990-01-01"}
    assert m.cliente().post(f"{V1}/auth/cadastro", json=corpo).status_code == 202
    assert m.sql("SELECT situacao FROM app.usuario WHERE email = :e", e=k.email) == [("pendente_email",)]


def _luta_de(cen: Midia, pessoa: Pessoa) -> str:
    """Sessão com keypoints de outra pessoa do dojo A."""
    sessao = _sessao(pessoa, cen.a.id)
    _pose(pessoa, cen.a.id, sessao)
    return sessao


def _retrato(m: Mundo, pessoa: Pessoa) -> list[Any]:
    return [
        m.sql("SELECT email, nome, situacao FROM app.usuario WHERE id = :u", u=pessoa.id),
        m.sql("SELECT id, situacao FROM app.vinculo_dojo WHERE usuario_id = :u ORDER BY id", u=pessoa.id),
        m.sql("SELECT id FROM app.sessao_analise WHERE criada_por = :u ORDER BY id", u=pessoa.id),
        m.sql("SELECT id FROM app.consentimento WHERE titular_id = :u ORDER BY id", u=pessoa.id),
        m.sql("SELECT count(*) FROM app.dojo"),
    ]


def test_conteudo_do_professor_fica(cen: Midia) -> None:
    """P1: metas, pareceres e revisões que o professor escreveu ficam, com o autor como "Conta excluída"."""
    m, k, p, dojo = cen.mundo, cen.a.kendoca, cen.a.professor, cen.a.id
    luta = _luta(cen)
    assert _conceder(k, dojo, p).status_code == 201
    assert _revisar(p, dojo, luta.eventos[0]["id"], decisao="confirma").status_code == 201
    meta = p.post(f"/dojos/{dojo}/kendocas/{k.id}/metas", {"titulo": "Do"}).json()
    assert p.post(f"/dojos/{dojo}/atividades", {"titulo": "Keiko"}).status_code == 201

    assert _excluir(p, _codigos(m, p)[0]).status_code == 202
    m.relogio.agora += PRAZO + timedelta(seconds=1)
    assert _trabalhador(m).executar_uma()
    _entrar(k, _codigos(m, k, 1)[0])
    [item] = k.get(f"/dojos/{dojo}/metas").json()
    assert (item["id"], item["professor_nome"]) == (meta["id"], "Conta excluída")
    assert _contar(m, "revisao", "revisor_id = :u", u=p.id) == 1
    assert _contar(m, "atividade", "criada_por = :u", u=p.id) == 1
    assert _situacao(m, p) == "excluida"


def test_ultimo_gestor_e_execucao(cen: Midia) -> None:
    """P2: o único gestor ativo não pede a exclusão; quem tem exclusão agendada não conta como gestor."""
    m, a = cen.mundo, cen.a
    g = a.gestor
    [codigo] = _codigos(m, g, 1)
    assert _codigo(_excluir(g, codigo)) == "ultimo-gestor"
    assert _situacao(m, g) == "ativa"

    # Com um segundo gestor, o primeiro pede; aí o segundo vira o único e não pode sair nem pedir.
    p = a.professor
    m.convidar(g, a.id, p, "gestor")
    [codigo] = _codigos(m, g, 1)
    assert _excluir(g, codigo).status_code == 202
    [vinculo] = m.sql(
        "SELECT id FROM app.vinculo_dojo WHERE usuario_id = :u AND papel = 'gestor' AND situacao = 'ativo'", u=p.id
    )
    assert _codigo(p.delete(f"/dojos/{a.id}/vinculos/{vinculo[0]}")) == "ultimo-gestor"
    [codigo] = _codigos(m, p, 1)
    assert _codigo(_excluir(p, codigo)) == "ultimo-gestor"

    # Tarefa já em execução: o link não cancela mais.
    token = m.token(g.email)
    m.sql(
        "UPDATE app.tarefa SET situacao = 'executando', reservada_ate = now() + interval '1 minute', tentativas = 1 "
        "WHERE tipo = 'exclusao' AND titular_id = :u",
        u=g.id,
    )
    r = m.cliente().post(f"{V1}/auth/exclusao/cancelar", json={"token": token})
    assert _codigo(r) == "exclusao-em-execucao"
    assert _situacao(m, g) == "exclusao_pendente"


def test_exclusao_sem_mfa_ativo(mundo: Mundo) -> None:
    """Sem o MFA ativado, nenhum código vale, nem o do segredo pendente, e nada vira erro interno (#204).

    A sessão completa sem MFA ativo só existe com `SENPAI_MFA_OBRIGATORIO=0` (MFA-1); aqui o banco simula o estado.
    """
    m = mundo
    p = m.pessoa("semmfa")
    m.sql("UPDATE app.credencial SET mfa_segredo_cifrado = NULL, mfa_ativado_em = NULL WHERE usuario_id = :u", u=p.id)
    for codigo in ("123456", "ABCDE-FGHIJ"):
        assert _codigo(_excluir(p, codigo)) == "reautenticacao-invalida"

    segredo = pyotp.random_base32()
    cifrado = m.app.state.config.identidade.chaves.cifrar(segredo.encode("ascii"), p.id.bytes)
    m.sql("UPDATE app.credencial SET mfa_segredo_cifrado = :s WHERE usuario_id = :u", s=cifrado, u=p.id)
    m.relogio.agora += timedelta(seconds=60)
    assert _codigo(_excluir(p, pyotp.TOTP(segredo).at(m.relogio.agora))) == "reautenticacao-invalida"

    assert _situacao(m, p) == "ativa"
    assert m.sql("SELECT count(*) FROM app.tarefa WHERE titular_id = :u", u=p.id) == [(0,)]
    assert p.get("/me").status_code == 200


def test_exclusao_pelo_responsavel(cen: Midia) -> None:
    m, a = cen.mundo, cen.a
    _nova_janela(m)
    responsavel = m.pessoa("responsavel")
    menor = _menor_com_responsavel(m, "menor", responsavel).pessoa
    m.convidar(a.gestor, a.id, menor, "kendoca")
    caminho = f"/responsaveis/menores/{menor.id}/exclusao"
    codigos = _codigos(m, responsavel)

    # Só o responsável; com a senha e o MFA dele.
    assert _codigo(_excluir(cen.fora, _codigos(m, cen.fora, 1)[0], caminho)) == "nao-encontrado"
    assert _codigo(_excluir(responsavel, codigos[0], caminho, senha="errada demais")) == "reautenticacao-invalida"
    r = _excluir(responsavel, codigos[0], caminho)
    assert r.status_code == 202, r.text
    assert "set-cookie" not in r.headers  # a sessão do responsável continua
    assert responsavel.get("/me").status_code == 200
    assert _situacao(m, menor) == "exclusao_pendente"
    assert _codigo(menor.get("/me")) == "nao-autenticado"
    assert "menor sob sua responsabilidade" in m.ultimo_email(responsavel.email).get_content()
    assert _codigo(_excluir(responsavel, codigos[1], caminho)) == "exclusao-em-andamento"

    # Um segundo menor do mesmo responsável: quando o responsável sai, fica sem responsável (F06-08b, #126; U8 e V7).
    menor2 = _menor_com_responsavel(m, "menora", responsavel).pessoa
    for pessoa in (responsavel, menor2):
        _celular(m, pessoa)
        _navegador(m, pessoa)
    assert _excluir(responsavel, codigos[2]).status_code == 202

    m.relogio.agora += PRAZO + timedelta(seconds=1)
    trabalhador = _trabalhador(m)
    assert trabalhador.executar_uma() and trabalhador.executar_uma()
    assert not trabalhador.executar_uma()
    situacoes = (_situacao(m, menor), _situacao(m, responsavel), _situacao(m, menor2))
    assert situacoes == ("excluida", "excluida", "suspensa_responsavel")
    assert _codigo(menor2.get("/me")) == "nao-autenticado"  # as sessões terminaram
    assert _codigo(_login(menor2)) == "conta-suspensa"
    assert _contar(m, "auditoria", "acao = 'privacidade.conta_suspensa' AND alvo_id = :u", u=menor2.id) == 1
    # Celular confiável (#287): apagado com o titular; removido, na conta suspensa.
    assert _contar(m, "celular_confiavel", "usuario_id = :u", u=responsavel.id) == 0
    assert _contar(m, "celular_confiavel", "usuario_id = :u AND removido_em IS NOT NULL", u=menor2.id) == 1
    # O mesmo com a validade do MFA nos navegadores (#316).
    assert _contar(m, "navegador_confirmado", "usuario_id = :u", u=responsavel.id) == 0
    assert _contar(m, "navegador_confirmado", "usuario_id = :u AND encerrado_em IS NOT NULL", u=menor2.id) == 1
    assert _contar(m, "responsavel", "menor_id = :u", u=menor.id) == 0
    [(email, token, encerrado)] = m.sql(
        "SELECT email, token_sha256, encerrado_em IS NOT NULL FROM app.responsavel WHERE menor_id = :u", u=menor2.id
    )
    assert (email, token, encerrado) == (f"excluida-{responsavel.id}@excluida.invalid", None, True)
