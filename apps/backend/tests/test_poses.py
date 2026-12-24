"""Recebimento dos keypoints `pose.v1` em NDJSON, sem banco (F06-05, #112; decisão R7)."""

from __future__ import annotations

import gzip
import hashlib
import json
import zlib
from collections.abc import Iterable
from typing import Any

import pytest
from poses_sinteticas import OUTROS_PESOS, PESOS, ndjson, ndjson_gzip, quadro

from senpai_backend.midia import poses
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.midia.poses import Recebido, ValidadorPoses

APROVADOS = frozenset({PESOS})


def _receber(
    corpo: bytes,
    *,
    comprimido: bool = False,
    dimensoes: tuple[int, int] | None = None,
    limite: int = 10_000_000,
    passo: int = 7,
) -> tuple[Recebido, bytes]:
    saida = bytearray()
    trechos: Iterable[bytes] = (corpo[i : i + passo] for i in range(0, len(corpo), passo))
    recebido = poses.receber(
        trechos,
        comprimido=comprimido,
        saida=saida.extend,
        validador=ValidadorPoses(APROVADOS, dimensoes),
        limite=limite,
    )
    return recebido, bytes(saida)


def _erro(corpo: bytes, **kwargs: Any) -> ErroMidia:
    with pytest.raises(ErroMidia) as erro:
        _receber(corpo, **kwargs)
    return erro.value


def test_recebe_ndjson_e_comprime() -> None:
    quadros = [quadro(i) for i in range(5)]
    corpo = ndjson(quadros)
    recebido, guardado = _receber(corpo)
    assert recebido == Recebido(hashlib.sha256(corpo).hexdigest(), 5, PESOS)
    assert gzip.decompress(guardado) == corpo


def test_recebe_gzip_e_guarda_como_veio() -> None:
    corpo = ndjson([quadro(i) for i in range(3)])
    comprimido = gzip.compress(corpo)
    recebido, guardado = _receber(comprimido, comprimido=True, passo=5)
    assert (recebido.sha256, recebido.quadros) == (hashlib.sha256(corpo).hexdigest(), 3)
    assert guardado == comprimido


def test_descomprimir_o_guardado() -> None:
    """O trabalhador da F06-06 lê os keypoints guardados (gzip) de volta; gzip cortado ou com sobra é recusado."""
    corpo = ndjson([quadro(i) for i in range(3)])
    guardado = gzip.compress(corpo)
    assert b"".join(poses.descomprimir([guardado[:10], guardado[10:]])) == corpo
    for ruim in (guardado[:-4], guardado + b"x"):
        with pytest.raises(zlib.error):
            b"".join(poses.descomprimir([ruim]))


def test_aceita_linhas_vazias_crlf_e_ultima_linha_sem_quebra() -> None:
    linhas = [json.dumps(quadro(0)).encode(), b"", json.dumps(quadro(1)).encode()]
    recebido, _ = _receber(b"\r\n".join(linhas) + b"\r\n\n" + json.dumps(quadro(2)).encode())
    assert recebido.quadros == 3


def test_confere_dimensoes_do_video() -> None:
    corpo = ndjson([quadro(0, largura=1280, altura=720)])
    assert _receber(corpo, dimensoes=(1280, 720))[0].quadros == 1
    erro = _erro(corpo, dimensoes=(640, 480))
    assert (erro.codigo, erro.quadro, erro.motivo) == ("pose-invalida", 0, "dimensoes")


@pytest.mark.parametrize(
    ("segundo", "motivo"),
    [
        (quadro(1, source_id="camera-2"), "source_id"),
        (quadro(1, pesos=OUTROS_PESOS), "modelo"),
        (quadro(1, largura=1280), "imagem"),
        (quadro(0), "ordem"),
        (quadro(1, timestamp_ms=-1.0) | {"timestamp_ms": 0.0}, "tempo"),
        (quadro(1) | {"schema_version": "pose.v2"}, "esquema"),
        (quadro(1) | {"extra": True}, "esquema"),
    ],
)
def test_recusa_quadro_incoerente(segundo: dict[str, Any], motivo: str) -> None:
    primeiro = quadro(0, timestamp_ms=10.0)
    erro = _erro(ndjson([primeiro, segundo]))
    assert (erro.codigo, erro.status, erro.quadro, erro.motivo) == ("pose-invalida", 422, 1, motivo)


def test_recusa_modelo_nao_aprovado() -> None:
    erro = _erro(ndjson([quadro(0, pesos=OUTROS_PESOS)]))
    assert (erro.codigo, erro.quadro, erro.motivo) == ("pose-modelo-nao-aprovado", 0, "modelo")


@pytest.mark.parametrize(
    ("linha", "motivo"),
    [
        (b"{nao e json", "json"),
        (b"[1, 2]", "esquema"),
        (b"\xff\xfe", "json"),
        (json.dumps(quadro(0)).replace('"conf": 0.9', '"conf": NaN', 1).encode(), "json"),
        (json.dumps(quadro(0)).replace('"x": 0.4', '"x": 1e400', 1).encode(), "esquema"),
    ],
)
def test_recusa_linha_invalida(linha: bytes, motivo: str) -> None:
    erro = _erro(linha + b"\n")
    assert (erro.codigo, erro.quadro, erro.motivo) == ("pose-invalida", 0, motivo)


def test_recusa_corpo_vazio() -> None:
    for corpo in (b"", b"\n\n"):
        assert _erro(corpo).motivo == "vazio"


def test_limites(monkeypatch: pytest.MonkeyPatch) -> None:
    corpo = ndjson([quadro(i) for i in range(3)])
    assert _erro(corpo, limite=len(corpo) - 1).codigo == "objeto-grande"
    assert _receber(corpo, limite=len(corpo))[0].quadros == 3
    monkeypatch.setattr(poses, "LINHA_MAXIMA", 100)
    assert _erro(corpo).motivo == "linha-longa"
    monkeypatch.setattr(poses, "LINHA_MAXIMA", 1024 * 1024)
    monkeypatch.setattr(poses, "DESCOMPRIMIDO_MAXIMO", len(corpo) - 1)
    assert _erro(gzip.compress(corpo), comprimido=True).codigo == "objeto-grande"


def test_gzip_grande_descomprime_aos_poucos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(poses, "_SAIDA", 64)
    corpo = ndjson([quadro(i) for i in range(4)])
    assert _receber(gzip.compress(corpo), comprimido=True, passo=10_000)[0].quadros == 4


def test_recusa_gzip_invalido() -> None:
    corpo = ndjson([quadro(0)])
    comprimido = gzip.compress(corpo)
    casos = [
        b"nao e gzip",
        comprimido[:-10],  # cortado
        comprimido + comprimido,  # dois membros
        comprimido + b"lixo",
    ]
    for caso in casos:
        erro = _erro(caso, comprimido=True, passo=len(caso))  # tudo num trecho só
        assert (erro.codigo, erro.motivo) == ("pose-invalida", "gzip")
    # Os dados depois do fim chegam num trecho separado.
    with pytest.raises(ErroMidia) as erro_separado:
        poses.receber(
            [comprimido, b"x"],
            comprimido=True,
            saida=lambda _d: None,
            validador=ValidadorPoses(APROVADOS, None),
            limite=10_000,
        )
    assert erro_separado.value.motivo == "gzip"


def test_gzip_vazio_e_zlib_cru() -> None:
    assert _erro(gzip.compress(b""), comprimido=True).motivo == "vazio"
    assert _erro(zlib.compress(ndjson([quadro(0)])), comprimido=True).motivo == "gzip"


def test_corpo_gzip_de_teste() -> None:
    assert gzip.decompress(ndjson_gzip([quadro(0)])) == ndjson([quadro(0)])


def test_retomar_depois_do_estado() -> None:
    """Transmissão ao vivo (F08-06a, #223): o estado guardado deixa a validação continuar, sem os keypoints."""
    primeiro = poses.ValidadorPoses(frozenset({PESOS}), None)
    assert primeiro.estado() is None
    for i in range(3):
        primeiro.linha(json.dumps(quadro(i)).encode())
    estado = primeiro.estado()
    assert estado is not None and "persons" not in estado["primeiro"]
    assert estado["anterior"] == {"frame_index": 2, "timestamp_ms": 2 * 33.3}
    segundo = poses.ValidadorPoses.retomar(frozenset({PESOS}), None, estado, primeiro.quadros)
    with pytest.raises(ErroMidia) as repetido:
        segundo.linha(json.dumps(quadro(2)).encode())
    assert (repetido.value.motivo, repetido.value.quadro) == ("ordem", 3)
    assert segundo.linha(json.dumps(quadro(3)).encode()) is not None
    assert segundo.fim() == PESOS and segundo.quadros == 4
    assert poses.ValidadorPoses.retomar(frozenset({PESOS}), None, None, 0).linha(b" ") is None
