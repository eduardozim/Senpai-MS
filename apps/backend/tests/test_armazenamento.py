"""Armazenamento de objetos, formato cifrado e URLs temporárias, sem banco (F06-05, #112; R4 a R6)."""

from __future__ import annotations

import io
import os
import struct
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from senpai_backend.api.rotas.objetos import intervalo
from senpai_backend.armazenamento import cifra
from senpai_backend.armazenamento.cifra import BLOCO, Cifrador, Decifrador, ObjetoCorrompido
from senpai_backend.armazenamento.local import (
    ArmazenamentoLocal,
    ChaveInvalida,
    chave_pose,
    chave_temporaria,
    chave_video,
    contexto_video,
)
from senpai_backend.armazenamento.urls import Permissao, UrlInvalida, Urls
from senpai_backend.identidade.chaves import Chaves
from senpai_backend.midia import config as config_midia
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.midia.servico import assinatura_confere, receber_video

CHAVES = Chaves(os.urandom(32))
CTX = b"video:teste"


def _cifrar(dados: bytes, contexto: bytes = CTX, bloco: int = BLOCO, partes: int = 1) -> bytes:
    destino = io.BytesIO()
    cifrador = Cifrador(destino, CHAVES, contexto, bloco)
    passo = max(len(dados) // partes, 1)
    for i in range(0, len(dados), passo):
        cifrador.escrever(dados[i : i + passo])
    cifrador.finalizar()
    cifrador.finalizar()  # idempotente
    return destino.getvalue()


def _decifrar(blob: bytes, contexto: bytes = CTX, inicio: int = 0, fim: int | None = None) -> bytes:
    return b"".join(Decifrador(io.BytesIO(blob), len(blob), CHAVES, contexto).trechos(inicio, fim))


# --- Formato cifrado --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("tamanho", [0, 1, 99, 100, 101, 250, 1000])
def test_cifra_ida_e_volta(tamanho: int) -> None:
    dados = os.urandom(tamanho)
    blob = _cifrar(dados, bloco=100, partes=3)
    assert tamanho < 16 or dados[:16] not in blob  # trechos curtos aparecem por acaso
    decifrador = Decifrador(io.BytesIO(blob), len(blob), CHAVES, CTX)
    assert decifrador.tamanho == tamanho
    assert b"".join(decifrador.trechos()) == dados


def test_cifra_guarda_sha256_e_tamanho() -> None:
    import hashlib

    destino = io.BytesIO()
    cifrador = Cifrador(destino, CHAVES, CTX)
    cifrador.escrever(b"abc")
    cifrador.escrever(b"def")
    cifrador.finalizar()
    assert (cifrador.tamanho, cifrador.sha256) == (6, hashlib.sha256(b"abcdef").hexdigest())
    with pytest.raises(ValueError, match="finalizado"):
        cifrador.escrever(b"x")


def test_cifra_le_trechos() -> None:
    dados = bytes(range(256)) * 4
    blob = _cifrar(dados, bloco=100)
    for inicio, fim in [(0, 1), (99, 101), (150, 420), (1000, 1024), (1023, 5000), (0, None)]:
        assert _decifrar(blob, inicio=inicio, fim=fim) == dados[inicio:fim]
    assert _decifrar(blob, inicio=500, fim=500) == b""


def test_cifra_chave_por_objeto() -> None:
    assert _cifrar(b"mesmo conteudo") != _cifrar(b"mesmo conteudo")


def _corromper(blob: bytes, posicao: int) -> bytes:
    alterado = bytearray(blob)
    alterado[posicao] ^= 1
    return bytes(alterado)


def test_cifra_recusa_alteracoes() -> None:
    dados = os.urandom(350)
    blob = _cifrar(dados, bloco=100)
    cabecalho = len(blob) - (350 + 16 * 4)
    casos = {
        "outro contexto": (blob, b"video:outro"),
        "byte do bloco": (_corromper(blob, cabecalho + 5), CTX),
        "byte da chave": (_corromper(blob, cabecalho - 3), CTX),
        "cortado no bloco": (blob[: cabecalho + 116 * 3], CTX),
        "cortado no meio": (blob[:-7], CTX),
        "blocos trocados": (blob[:cabecalho] + blob[cabecalho + 116 : cabecalho + 232] + blob[cabecalho:], CTX),
    }
    for nome, (alterado, contexto) in casos.items():
        with pytest.raises(ObjetoCorrompido):
            _decifrar(alterado, contexto)
        assert nome


def test_cifra_recusa_cabecalho_invalido() -> None:
    blob = _cifrar(b"x")
    with pytest.raises(ObjetoCorrompido, match="cabeçalho"):
        _decifrar(b"XXXX" + blob[4:])
    with pytest.raises(ObjetoCorrompido, match="cabeçalho"):
        _decifrar(blob[:5])
    with pytest.raises(ObjetoCorrompido, match="versão"):
        _decifrar(blob[:4] + bytes([9]) + blob[5:])
    with pytest.raises(ObjetoCorrompido, match="versão"):
        _decifrar(blob[:5] + struct.pack(">I", 0) + blob[9:])
    with pytest.raises(ObjetoCorrompido, match="cabeçalho"):
        _decifrar(blob[:20])
    with pytest.raises(ObjetoCorrompido, match="tamanho"):
        vazio = _cifrar(b"")
        _decifrar(vazio[:-1])


def test_cifra_objeto_vazio_confere_final() -> None:
    blob = _cifrar(b"")
    assert _decifrar(blob) == b""
    with pytest.raises(ObjetoCorrompido):
        _decifrar(_corromper(blob, len(blob) - 1))


def test_cifra_tamanho_do_bloco_padrao() -> None:
    assert cifra.BLOCO == 64 * 1024


# --- Pasta local ------------------------------------------------------------------------------------------------


@pytest.fixture
def local(tmp_path: Path) -> ArmazenamentoLocal:
    return ArmazenamentoLocal(tmp_path / "objetos", CHAVES)


def _ids() -> tuple[uuid.UUID, uuid.UUID]:
    return uuid.uuid4(), uuid.uuid4()


def test_local_grava_le_move_e_remove(local: ArmazenamentoLocal) -> None:
    dojo, video = _ids()
    dados = os.urandom(200_000)
    temporario, final = chave_temporaria(video), chave_video(dojo, video)
    with local.gravar(temporario, contexto_video(video)) as cifrador:
        cifrador.escrever(dados)
    assert local.existe(temporario) and not local.existe(final)
    arquivo = local.raiz / "tmp" / video.hex
    assert dados[:64] not in arquivo.read_bytes()
    local.mover(temporario, final)
    assert not local.existe(temporario) and local.existe(final)
    objeto = local.abrir(final, contexto_video(video))
    assert objeto.tamanho == len(dados)
    assert b"".join(objeto.trechos(10, 70_000)) == dados[10:70_000]
    local.remover(final)
    local.remover(final)  # sem erro se já não existe
    assert not local.existe(final)
    assert [p.name for p in (local.raiz / "tmp").iterdir()] == []


def test_local_falha_na_gravacao_nao_deixa_arquivo(local: ArmazenamentoLocal) -> None:
    dojo, pose = _ids()
    with pytest.raises(RuntimeError), local.gravar(chave_pose(dojo, pose), b"pose:x") as cifrador:
        cifrador.escrever(b"parte")
        raise RuntimeError("falhou no meio")
    assert not local.existe(chave_pose(dojo, pose))
    assert list((local.raiz / "tmp").iterdir()) == []


def test_local_abrir_falhas(local: ArmazenamentoLocal) -> None:
    dojo, video = _ids()
    with pytest.raises(FileNotFoundError):
        local.abrir(chave_video(dojo, video), contexto_video(video))
    with local.gravar(chave_video(dojo, video), contexto_video(video)) as cifrador:
        cifrador.escrever(b"conteudo")
    with pytest.raises(ObjetoCorrompido):
        local.abrir(chave_video(dojo, video), contexto_video(uuid.uuid4()))
    objeto = local.abrir(chave_video(dojo, video), contexto_video(video))
    objeto.fechar()
    local.remover(chave_video(dojo, video))  # o arquivo foi fechado


@pytest.mark.parametrize(
    "chave",
    [
        "../fora",
        "dojos/x/videos/y",
        "tmp/../../etc",
        f"dojos/{uuid.uuid4()}/fotos/{uuid.uuid4()}",
        f"tmp/{uuid.uuid4()}",
        f"dojos/{uuid.uuid4()}/videos/{uuid.uuid4()}/extra",
        "tmp/nome-do-usuario.mp4",
    ],
)
def test_local_recusa_chave_fora_do_padrao(local: ArmazenamentoLocal, chave: str) -> None:
    with pytest.raises(ChaveInvalida):
        local.existe(chave)


def test_local_recusa_caminho_fora_da_raiz(tmp_path: Path) -> None:
    raiz = tmp_path / "objetos"
    (raiz / "tmp").mkdir(parents=True)
    fora = tmp_path / "fora"
    fora.mkdir()
    ligacao = raiz / "dojos"
    try:
        ligacao.symlink_to(fora, target_is_directory=True)
    except OSError:
        pytest.skip("sem permissão para criar link simbólico")
    with pytest.raises(ChaveInvalida, match="raiz"):
        ArmazenamentoLocal(raiz, CHAVES).existe(chave_video(uuid.uuid4(), uuid.uuid4()))


def test_local_sem_chave_so_lista_e_remove(tmp_path: Path) -> None:
    local = ArmazenamentoLocal(tmp_path, None)
    _, video = _ids()
    with pytest.raises(RuntimeError, match="sem chave"), local.gravar(chave_temporaria(video), b"x"):
        pass
    with pytest.raises(RuntimeError, match="sem chave"):
        local.abrir(chave_temporaria(video), b"x")
    assert local.temporarios(datetime.now(UTC)) == []
    local.remover(chave_temporaria(video))


def test_local_lista_temporarios_antigos(local: ArmazenamentoLocal) -> None:
    velho, novo = uuid.uuid4(), uuid.uuid4()
    for objeto in (velho, novo):
        with local.gravar(chave_temporaria(objeto), contexto_video(objeto)) as cifrador:
            cifrador.escrever(b"x")
    parcial = local.raiz / "tmp" / f".parcial-{uuid.uuid4().hex}"
    parcial.write_bytes(b"resto")
    (local.raiz / "tmp" / "estranho.txt").write_bytes(b"")
    (local.raiz / "tmp" / ("a" * 32)).mkdir()
    agora = datetime.now(UTC)
    antigo = (agora - timedelta(hours=2)).timestamp()
    for arquivo in (local.raiz / "tmp" / velho.hex, parcial):
        os.utime(arquivo, (antigo, antigo))
    chaves = local.temporarios(agora - timedelta(hours=1))
    assert chaves == sorted([chave_temporaria(velho), f"tmp/{parcial.name}"])


def test_local_conferir(local: ArmazenamentoLocal, tmp_path: Path) -> None:
    local.conferir()
    assert list((local.raiz / "tmp").iterdir()) == []
    arquivo = tmp_path / "arquivo"
    arquivo.write_bytes(b"")
    with pytest.raises(OSError):
        ArmazenamentoLocal(arquivo, CHAVES).conferir()


# --- URLs temporárias -------------------------------------------------------------------------------------------

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def _permissao(**mudancas: object) -> Permissao:
    base: dict[str, object] = {
        "operacao": "enviar",
        "chave": "tmp/" + "a" * 32,
        "contexto": "video:x",
        "expira": int((AGORA + timedelta(minutes=15)).timestamp()),
        "tipo_midia": "video/mp4",
        "tamanho": 10,
        "sha256": "b" * 64,
    }
    return Permissao(**(base | mudancas))  # type: ignore[arg-type]


def test_url_ida_e_volta() -> None:
    urls = Urls(CHAVES)
    permissao = _permissao()
    token = urls.emitir(permissao)
    assert urls.conferir(token, "enviar", AGORA) == permissao
    ler = _permissao(operacao="ler", tamanho=None, sha256=None)
    assert urls.conferir(urls.emitir(ler), "ler", AGORA) == ler


def test_url_recusa() -> None:
    urls = Urls(CHAVES)
    token = urls.emitir(_permissao())
    corpo, assinatura = token.split(".")
    outro = Urls(Chaves(os.urandom(32))).emitir(_permissao())
    adulterado = urls.emitir(_permissao(tamanho=10_000)).split(".")[0] + "." + assinatura
    casos = [
        token[:-2] + ("AA" if token[-2:] != "AA" else "BB"),
        adulterado,
        outro,
        corpo,
        token + ".x",
        "x" * 3000,
        "!!!." + assinatura,
        "a." + assinatura,
    ]
    for caso in casos:
        with pytest.raises(UrlInvalida):
            urls.conferir(caso, "enviar", AGORA)
    with pytest.raises(UrlInvalida):
        urls.conferir(token, "ler", AGORA)
    with pytest.raises(UrlInvalida):
        urls.conferir(token, "enviar", AGORA + timedelta(minutes=15))


def test_url_recusa_json_fora_do_formato() -> None:
    import base64
    import json

    class Assinador:
        def assinar_url(self, dados: bytes) -> bytes:
            return CHAVES.assinar_url(dados)

    urls = Urls(Assinador())
    for documento in ([1, 2], {"operacao": "ler"}, {"x": 1}):
        dados = json.dumps(documento).encode()
        corpo = base64.urlsafe_b64encode(dados).rstrip(b"=").decode()
        assinatura = base64.urlsafe_b64encode(CHAVES.assinar_url(dados)).rstrip(b"=").decode()
        with pytest.raises(UrlInvalida):
            urls.conferir(f"{corpo}.{assinatura}", "ler", AGORA)


# --- Configuração, intervalo e tipo de mídia --------------------------------------------------------------------


def test_config_midia() -> None:
    assert config_midia.carregar({}) is None
    pesos = "A" * 64 + ", " + "b" * 64
    config = config_midia.carregar(
        {"SENPAI_OBJETOS_DIR": "/objetos", "SENPAI_POSE_PESOS_SHA256": pesos, "SENPAI_VIDEO_MAX_BYTES": "1000"}
    )
    assert config is not None
    assert config.objetos_dir == Path("/objetos")
    assert config.pesos == {"a" * 64, "b" * 64}
    assert (config.video_max_bytes, config.pose_max_bytes) == (1000, config_midia.POSE_MAX_PADRAO)
    assert config_midia.carregar({"SENPAI_OBJETOS_DIR": "/o"}) == config_midia.ConfigMidia(Path("/o"))
    for variavel, valor, trecho in [
        ("SENPAI_POSE_PESOS_SHA256", "nao-e-hash", "SENPAI_POSE_PESOS_SHA256"),
        ("SENPAI_VIDEO_MAX_BYTES", "muito", "inteiro"),
        ("SENPAI_POSE_MAX_BYTES", "0", "entre"),
    ]:
        with pytest.raises(config_midia.ConfigMidiaError, match=trecho):
            config_midia.carregar({"SENPAI_OBJETOS_DIR": "/o", variavel: valor})


def test_intervalo() -> None:
    assert intervalo(None, 100) is None
    assert intervalo("bytes=0-9", 100) == (0, 10)
    assert intervalo("bytes=90-", 100) == (90, 100)
    assert intervalo("bytes=90-500", 100) == (90, 100)
    assert intervalo("bytes=-10", 100) == (90, 100)
    assert intervalo("bytes=-500", 100) == (0, 100)
    for ignorado in ("bytes=-", "items=0-1", "bytes=0-1,5-6", "bytes=9-1", "lixo"):
        assert intervalo(ignorado, 100) is None
    for fora in ("bytes=100-", "bytes=-0", "bytes=500-600"):
        with pytest.raises(ErroMidia) as erro:
            intervalo(fora, 100)
        assert erro.value.status == 416 and erro.value.headers == {"Content-Range": "bytes */100"}


def test_receber_video_em_trechos(local: ArmazenamentoLocal) -> None:
    import hashlib

    video = uuid.uuid4()
    dados = b"\x00\x00\x00\x18ftypisom" + os.urandom(1000)
    permissao = _permissao(
        chave=chave_temporaria(video),
        contexto=contexto_video(video).decode(),
        tamanho=len(dados),
        sha256=hashlib.sha256(dados).hexdigest(),
    )
    receber_video(local, permissao, [dados[:5], dados[5:9], dados[9:500], dados[500:]])
    objeto = local.abrir(chave_temporaria(video), contexto_video(video))
    assert b"".join(objeto.trechos()) == dados
    with pytest.raises(ErroMidia) as erro:
        receber_video(local, permissao, [b"RIFF", b"\x00" * 8, dados[12:]])
    assert erro.value.codigo == "tipo-midia-invalido"


def test_assinatura_do_tipo() -> None:
    assert assinatura_confere("video/mp4", b"\x00\x00\x00\x18ftypisom")
    assert not assinatura_confere("video/mp4", b"\x1a\x45\xdf\xa3" + b"\x00" * 8)
    assert assinatura_confere("video/webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 8)
    assert not assinatura_confere("video/webm", b"\x00\x00\x00\x18ftypisom")
    assert not assinatura_confere("video/avi", b"RIFF" + b"\x00" * 8)
