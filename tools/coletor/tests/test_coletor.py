"""O coletor com o YouTube e o servidor simulados (F09-2b-1, #299).

O servidor simulado confere cada pedido contra o `apps/backend/openapi.json`: se a API mudar, estes testes falham.
Canais, vídeos e chaves são inventados.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import pytest

PASTA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PASTA))

import cofre
import coletor
import regulamentos
import rodada
import youtube
from coletor import INTERVALO_FALHA_S, INTERVALO_S, Coletor, Trava
from rodada import Parar, Rodada
from servidor import BuscaEncerrada, ChaveRecusada, PedidoRecusado, SemServidor, Servidor
from youtube import ErroYouTube, SemConexao, SemResultado, YouTube, YouTubeRecusou

CHAVE = "k" * 43
CONTRATO = json.loads((PASTA.parents[1] / "apps" / "backend" / "openapi.json").read_text(encoding="utf-8"))
BUSCA = "00000000-0000-0000-0000-00000000000b"
CANAL = "00000000-0000-0000-0000-00000000000c"
SO_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI")


def _uc(n: int) -> str:
    return f"UC{n:022d}"


def _entrada(n: int, **mudancas: object) -> dict[str, Any]:
    base = {"id": f"video{n:06d}", "title": f"Titulo secreto {n}", "duration": 61.0}
    return base | {"channel_id": _uc(n), "channel": f"Canal secreto {n}"} | mudancas


class ApiFalsa:
    def __init__(self) -> None:
        self.pedidos: list[tuple[str, str, Any]] = []
        self.trabalho: dict[str, Any] | None = {
            "busca_id": BUSCA,
            "ajustes": {
                "consultas": ["kendo um", "kendo dois"],
                "resultados": 5,
                "videos_por_rodada": 3,
                "duracao_maxima_min": 20,
                "limite_gb": 10,
                "reserva_gb": 10,
            },
            "autorizados": [{"id": CANAL, "youtube_id": _uc(9)}],
            "a_identificar": [],
            "tem_conta": False,
        }
        self.recusas: dict[str, tuple[int, str]] = {}

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        assert pedido.headers["authorization"] == f"Bearer {CHAVE}"
        caminho = pedido.url.path
        corpo = json.loads(pedido.content) if pedido.content else None
        self._conferir(pedido.method, caminho, corpo)
        self.pedidos.append((pedido.method, caminho.rsplit("/", 1)[-1], corpo))
        for final, (status, codigo) in self.recusas.items():
            if caminho.endswith(final):
                return httpx.Response(status, json={"codigo": codigo})
        if caminho.endswith("/proxima"):
            return httpx.Response(200, json={"trabalho": self.trabalho})
        if caminho.endswith("/identificar"):
            return httpx.Response(204)
        if "/regulamentos/" in caminho:
            return httpx.Response(200, json={"mudou_em": None})
        return httpx.Response(200, json={"canais_novos": 1, "videos_novos": 2})

    @staticmethod
    def _conferir(metodo: str, caminho: str, corpo: object) -> None:
        for modelo, operacoes in CONTRATO["paths"].items():
            partes, reais = modelo.split("/"), caminho.split("/")
            if len(partes) == len(reais) and all(
                p.startswith("{") or p == r for p, r in zip(partes, reais, strict=True)
            ):
                operacao = operacoes[metodo.lower()]
                esquema = operacao["requestBody"]["content"]["application/json"]["schema"]
                jsonschema.validate(corpo, esquema | {"components": CONTRATO["components"]})
                return
        raise AssertionError(f"rota fora do contrato: {metodo} {caminho}")

    def servidor(self) -> Servidor:
        return Servidor(CHAVE, transporte=httpx.MockTransport(self))

    def corpos(self, final: str) -> list[Any]:
        return [corpo for _, caminho, corpo in self.pedidos if caminho == final]


class YouTubeFalso:
    """No lugar do `yt-dlp`: devolve as listas pedidas ou levanta o erro."""

    def __init__(self, resposta: Callable[[str], dict[str, Any]]) -> None:
        self.enderecos: list[str] = []
        self._resposta = resposta

    def __call__(self, endereco: str, opcoes: dict[str, Any]) -> dict[str, Any]:
        assert opcoes["skip_download"] and not opcoes["retries"] and not opcoes["extractor_retries"]
        assert "nocheckcertificate" not in opcoes and "cookiefile" not in opcoes
        self.enderecos.append(endereco)
        return self._resposta(endereco)


def _erro(tipo: str, texto: str = "", **campos: object) -> Exception:
    erro: Exception = type(tipo, (Exception,), {})(texto)
    for nome, valor in campos.items():
        setattr(erro, nome, valor)
    return erro


@pytest.fixture
def api() -> ApiFalsa:
    return ApiFalsa()


@pytest.fixture(autouse=True)
def _log(caplog: pytest.LogCaptureFixture) -> Iterator[None]:
    """Em todo teste, o log não pode ter chave, título, nome nem ID (LK7)."""
    caplog.set_level(logging.DEBUG)
    yield
    for segredo in (CHAVE, "secreto", "video0", "UC0", BUSCA, CANAL, "kendo um"):
        assert segredo not in caplog.text


def _rodada(api: ApiFalsa, yt: Callable[..., Any], tmp_path: Path, **mudancas: Any) -> Rodada:
    opcoes: dict[str, Any] = {"esperar": lambda _: None, "conferir": lambda _, __: None} | mudancas
    return Rodada(api.servidor(), YouTube(yt), tmp_path, **opcoes)


# --- Rodada -------------------------------------------------------------------------------------------------------


def test_rodada_completa(api: ApiFalsa, tmp_path: Path) -> None:
    def resposta(endereco: str) -> dict[str, Any]:
        if endereco.startswith("ytsearch5:"):
            return {"entries": [_entrada(1), None, _entrada(2, title="[Private video]", channel_id=None)]}
        # Na lista de um canal, os itens vêm sem o canal: ele está na própria lista.
        itens = [_entrada(n, channel_id=None, channel=None) for n in range(100, 350)]
        return {"channel_id": _uc(9), "channel": "Canal secreto 9", "entries": itens}

    yt = YouTubeFalso(resposta)
    assert api.trabalho is not None
    _rodada(api, yt, tmp_path).rodar(api.trabalho)
    canal = f"https://www.youtube.com/channel/{_uc(9)}/videos"
    assert yt.enderecos == ["ytsearch5:kendo um", "ytsearch5:kendo dois", canal]
    envios = [corpo["achados"] for corpo in api.corpos("achados")]
    # O canal inteiro, em blocos do tamanho que a API aceita (LK4).
    assert [len(e) for e in envios] == [1, 1, 200, 50]
    assert envios[0] == [
        {
            "youtube_id": "video000001",
            "titulo": "Titulo secreto 1",
            "duracao_s": 61,
            "canal_youtube_id": _uc(1),
            "canal_nome": "Canal secreto 1",
        }
    ]
    assert envios[2][0]["canal_youtube_id"] == _uc(9)
    assert api.corpos("encerrar") == [{"aviso": None}]


@pytest.mark.parametrize(
    ("erro", "aviso"),
    [
        (_erro("DownloadError", "ERROR: Sign in to confirm you're not a bot"), "youtube-recusou"),
        (_erro("DownloadError", "x", exc_info=(None, _erro("HTTPError", status=429), None)), "youtube-recusou"),
        (
            _erro("DownloadError", "x", exc_info=(None, _erro("ExtractorError", cause=TimeoutError()), None)),
            "sem-conexao",
        ),
        (_erro("DownloadError", "x", exc_info=(None, _erro("TransportError"), None)), "sem-conexao"),
    ],
)
def test_recusa_e_falta_de_internet_encerram_na_hora(
    api: ApiFalsa, tmp_path: Path, erro: Exception, aviso: str
) -> None:
    def resposta(_: str) -> dict[str, Any]:
        raise erro

    yt = YouTubeFalso(resposta)
    assert api.trabalho is not None
    _rodada(api, yt, tmp_path).rodar(api.trabalho)
    assert len(yt.enderecos) == 1  # sem insistir
    assert api.corpos("encerrar") == [{"aviso": aviso}]


def test_uma_consulta_com_falha_nao_derruba_as_outras(
    api: ApiFalsa, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def resposta(endereco: str) -> dict[str, Any]:
        if "um" in endereco:
            raise _erro("DownloadError", "Titulo secreto 7")
        if "channel" in endereco:
            raise _erro("DownloadError", "This channel does not have a videos tab")
        return {"entries": [_entrada(1)]}

    assert api.trabalho is not None
    _rodada(api, YouTubeFalso(resposta), tmp_path).rodar(api.trabalho)
    assert len(api.corpos("achados")) == 1
    assert api.corpos("encerrar") == [{"aviso": None}]
    assert "consultas: 3, com falha: 1" in caplog.text


def test_falha_em_tudo_ou_inesperada_vira_outro(api: ApiFalsa, tmp_path: Path) -> None:
    def resposta(_: str) -> dict[str, Any]:
        raise _erro("DownloadError", "mudou tudo")

    assert api.trabalho is not None
    api.trabalho["autorizados"] = []
    _rodada(api, YouTubeFalso(resposta), tmp_path).rodar(api.trabalho)
    # Uma resposta em formato inesperado também não deixa a busca aberta para sempre.
    _rodada(api, YouTubeFalso(lambda _: {"entries": ["secreto"]}), tmp_path).rodar(api.trabalho)
    assert api.corpos("encerrar") == [{"aviso": "outro"}] * 2


def test_cancelada_na_tela_para_sem_encerrar(api: ApiFalsa, tmp_path: Path) -> None:
    api.recusas["/achados"] = (409, "busca-encerrada")
    yt = YouTubeFalso(lambda _: {"entries": [_entrada(1)]})
    assert api.trabalho is not None
    _rodada(api, yt, tmp_path).rodar(api.trabalho)
    assert len(yt.enderecos) == 1 and api.corpos("encerrar") == []
    api.recusas = {"/encerrar": (409, "busca-encerrada")}
    _rodada(api, yt, tmp_path).rodar(api.trabalho)


def test_canais_colados(api: ApiFalsa, tmp_path: Path) -> None:
    def resposta(endereco: str) -> dict[str, Any]:
        if "sumiu" in endereco:
            raise _erro("DownloadError", "x", exc_info=(None, _erro("HTTPError", status=404), None))
        return {"channel_id": _uc(3), "channel": " Canal  secreto 3 ", "entries": []}

    assert api.trabalho is not None
    api.trabalho |= {"autorizados": [], "a_identificar": [{"id": CANAL, "apelido": a} for a in ("@sumiu", "@剣道")]}
    yt = YouTubeFalso(resposta)
    _rodada(api, yt, tmp_path).rodar(api.trabalho)
    assert yt.enderecos[1] == "https://www.youtube.com/@%E5%89%A3%E9%81%93/videos"
    assert api.corpos("identificar") == [{"youtube_id": _uc(3), "nome": "Canal secreto 3"}]
    # Rejeitado na tela enquanto a busca andava: segue para as consultas.
    api.recusas["/identificar"] = (409, "canal-ja-identificado")
    _rodada(api, yt, tmp_path).rodar(api.trabalho)
    assert api.corpos("encerrar") == [{"aviso": None}] * 2
    with pytest.raises(SemResultado):
        YouTube(YouTubeFalso(lambda _: {"entries": []})).identificar("@x")


def test_achado_fora_do_formato(api: ApiFalsa) -> None:
    entradas = [
        _entrada(1, title="x" * 400, channel="y" * 300, duration=0),
        _entrada(2, duration=None, channel=None, uploader="Canal"),
        _entrada(3, duration=30 * 24 * 3600),
        _entrada(4, id="curto"),
        _entrada(5, channel_id="@apelido"),
        _entrada(6, title="  "),
    ]
    achados = YouTube(YouTubeFalso(lambda _: {"entries": entradas})).procurar("x", 5)
    assert [(len(a["titulo"]), len(a["canal_nome"]), a["duracao_s"]) for a in achados] == [
        (300, 200, None),
        (16, 5, None),
        (16, 15, None),
    ]
    with api.servidor() as servidor:
        servidor.achados(BUSCA, achados)


def test_erros_reais_do_yt_dlp() -> None:
    utils = pytest.importorskip("yt_dlp.utils")
    rede = pytest.importorskip("yt_dlp.networking.exceptions")

    def embrulhar(causa: Exception) -> Exception:
        extrator = utils.ExtractorError("x", cause=causa)
        erro: Exception = utils.DownloadError("x", (type(extrator), extrator, None))
        return erro

    resposta = type("Resposta", (), {"status": 429, "reason": "x", "close": lambda _: None})()
    assert isinstance(youtube.classificar(embrulhar(rede.HTTPError(resposta))), YouTubeRecusou)
    assert isinstance(youtube.classificar(embrulhar(rede.TransportError("x"))), SemConexao)
    assert isinstance(youtube.classificar(embrulhar(ValueError("secreto"))), ErroYouTube)
    assert "secreto" not in str(youtube.classificar(embrulhar(ValueError("secreto"))))


# --- Servidor -----------------------------------------------------------------------------------------------------


def test_respostas_do_servidor(api: ApiFalsa) -> None:
    def com(status: int, conteudo: object) -> Servidor:
        return Servidor(CHAVE, transporte=httpx.MockTransport(lambda _: httpx.Response(status, json=conteudo)))

    def cair(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("secreto")

    casos: list[tuple[Servidor, type[Exception]]] = [
        (com(401, {"codigo": "chave-invalida"}), ChaveRecusada),
        (com(409, {"codigo": "busca-encerrada"}), BuscaEncerrada),
        (com(422, {"codigo": "entrada-invalida"}), PedidoRecusado),
        (com(404, "sem codigo"), PedidoRecusado),
        (com(503, {}), SemServidor),
        (Servidor(CHAVE, transporte=httpx.MockTransport(cair)), SemServidor),
    ]
    for servidor, tipo in casos:
        with pytest.raises(tipo) as erro:
            servidor.proxima()
        assert "secreto" not in str(erro.value)
    for fora in ("http://example.org", "https://192.0.2.1:8080", "http://127.0.0.1.example.org"):
        with pytest.raises(ValueError, match="deste computador"):
            Servidor(CHAVE, fora)


# --- Regulamentos -------------------------------------------------------------------------------------------------


def _site(conteudo: bytes = b"%PDF-1.7 ficticio", destino: str | None = None) -> httpx.MockTransport:
    def responder(pedido: httpx.Request) -> httpx.Response:
        if destino is not None and str(pedido.url) != destino:
            return httpx.Response(302, headers={"location": destino})
        return httpx.Response(200, content=conteudo)

    return httpx.MockTransport(responder)


def test_baixar_regulamento(monkeypatch: pytest.MonkeyPatch) -> None:
    endereco = regulamentos.FONTES["fik-regras-2021"]
    assert regulamentos.baixar(endereco, _site()).startswith(b"%PDF-")
    with pytest.raises(regulamentos.ErroRegulamento, match="não é um PDF"):
        regulamentos.baixar(endereco, _site(b"<html>"))
    with pytest.raises(regulamentos.ErroRegulamento, match="HTTPS"):
        regulamentos.baixar(endereco, _site(destino="http://kendo.example/x.pdf"))
    with pytest.raises(regulamentos.ErroRegulamento, match="HTTPStatusError"):
        regulamentos.baixar(endereco, httpx.MockTransport(lambda _: httpx.Response(404)))
    monkeypatch.setattr(regulamentos, "TAMANHO_MAXIMO", 5)
    with pytest.raises(regulamentos.ErroRegulamento, match="grande"):
        regulamentos.baixar(endereco, _site())


def test_conferir_regulamento_uma_vez_por_dia(tmp_path: Path) -> None:
    hora = [1_000_000.0]
    conteudo = [b"%PDF-a"]

    def conferir() -> tuple[str, int] | None:
        return regulamentos.conferir(tmp_path, "fik-regras-2021", lambda _: conteudo[0], lambda: hora[0])

    primeiro = conferir()
    assert primeiro is not None and primeiro[1] == 6
    assert conferir() is None
    hora[0] += regulamentos.INTERVALO_S
    assert conferir() == primeiro
    hora[0] += regulamentos.INTERVALO_S
    conteudo[0] = b"%PDF-bb"
    segundo = conferir()
    assert segundo is not None and segundo != primeiro
    assert len(list(tmp_path.glob("*.pdf"))) == 2  # a versão anterior fica


def test_regulamento_com_falha_nao_derruba_a_busca(
    api: ApiFalsa, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def conferir(_: Path, codigo: str) -> tuple[str, int]:
        if codigo == "fik-revisao-2023":
            raise regulamentos.ErroRegulamento("não é um PDF")
        return "a" * 64, 10

    assert api.trabalho is not None
    _rodada(api, YouTubeFalso(lambda _: {"entries": []}), tmp_path, conferir=conferir).rodar(api.trabalho)
    assert len(api.corpos("fik-regras-2021")) == len(api.corpos("fik-manual-2025")) == 1
    assert "fik-revisao-2023 não conferido: não é um PDF" in caplog.text
    assert api.corpos("encerrar") == [{"aviso": None}]


# --- Laço, chave e comandos ---------------------------------------------------------------------------------------


@pytest.fixture
def chave(monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    guardada: list[str | None] = [CHAVE]
    monkeypatch.setattr(cofre, "ler", lambda _: guardada[0])
    return guardada


def _coletor(api: ApiFalsa, tmp_path: Path, **mudancas: Any) -> Coletor:
    opcoes: dict[str, Any] = {
        "abrir": lambda _chave, _endereco: api.servidor(),
        "youtube": YouTube(YouTubeFalso(lambda _: {"entries": []})),
        "dormir": lambda _: None,
    }
    return Coletor(tmp_path, tmp_path / "videos", **(opcoes | mudancas))


def test_uma_vez(
    api: ApiFalsa,
    tmp_path: Path,
    chave: list[str | None],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(rodada.regulamentos, "FONTES", {})
    c = _coletor(api, tmp_path)
    assert c.uma_vez(agendada=True) == INTERVALO_S
    assert api.corpos("proxima") == [{"agendada": True}] and len(api.corpos("encerrar")) == 1
    api.trabalho = None
    assert c.uma_vez() == INTERVALO_S
    for status, codigo, aviso in (
        (401, "chave-invalida", "a chave não vale mais"),
        (503, "x", "o sistema não respondeu"),
        (422, "entrada-invalida", "o sistema recusou o pedido: entrada-invalida"),
    ):
        api.recusas["/proxima"] = (status, codigo)
        assert [c.uma_vez(), c.uma_vez()] == [INTERVALO_FALHA_S] * 2
        assert caplog.text.count(aviso) == 1  # não repete a cada volta
    chave[0] = None
    assert c.uma_vez() == INTERVALO_FALHA_S and "sem chave" in caplog.text


def test_desligar_no_meio_da_busca_deixa_a_busca_aberta(api: ApiFalsa, tmp_path: Path, chave: list[str | None]) -> None:
    c = _coletor(api, tmp_path, dormir=lambda _: c.pedido_de_parada.touch())
    c.servir()
    assert len(api.corpos("proxima")) == 1 and api.corpos("encerrar") == []
    with pytest.raises(Parar):
        c.esperar(0)


def test_agendada(api: ApiFalsa, tmp_path: Path, chave: list[str | None], monkeypatch: pytest.MonkeyPatch) -> None:
    """Sozinha, faz a busca; com o coletor ligado, só a pede. Sem a chave, avisa."""
    base = ["agendada", "--pasta", str(tmp_path), "--videos", str(tmp_path / "videos")]
    assert coletor.main(base) == coletor.SEM_CHAVE
    (tmp_path / cofre.ARQUIVO).touch()
    monkeypatch.setattr(coletor, "Servidor", lambda _chave, _endereco: api.servidor())
    trava = Trava(tmp_path)
    assert trava.pegar()
    assert coletor.main(base) == 0
    assert [c for _, c, _ in api.pedidos] == ["proxima"] and api.corpos("proxima") == [{"agendada": True}]
    api.recusas["/proxima"] = (401, "chave-invalida")
    assert coletor.main(base) == 1
    trava.soltar()

    monkeypatch.setattr(coletor, "_usar_certificados_do_windows", lambda: None)
    monkeypatch.setattr(coletor, "Coletor", lambda *_: _coletor(api, tmp_path))
    monkeypatch.setattr(rodada.regulamentos, "FONTES", {})
    api.recusas = {}
    assert coletor.main(base) == 0
    assert api.corpos("encerrar") == [{"aviso": None}]


def test_trava_deixa_uma_copia(tmp_path: Path) -> None:
    primeira, segunda = Trava(tmp_path / "nova"), Trava(tmp_path / "nova")
    assert primeira.pegar() and not segunda.pegar() and coletor.ligado(tmp_path / "nova")
    primeira.soltar()
    assert segunda.pegar()
    segunda.soltar()
    assert not coletor.ligado(tmp_path / "nova")


@SO_WINDOWS
def test_chave_protegida_pelo_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ["--pasta", str(tmp_path / "cofre")]
    assert coletor.main(["ligar", *base]) == coletor.SEM_CHAVE
    monkeypatch.setattr(coletor.getpass, "getpass", lambda _: "curta")
    assert coletor.main(["chave", *base]) == 1
    monkeypatch.setattr(coletor.getpass, "getpass", lambda _: f" {CHAVE}\n")
    assert coletor.main(["chave", *base]) == 0
    guardado = (tmp_path / "cofre" / cofre.ARQUIVO).read_bytes()
    assert CHAVE.encode() not in guardado and cofre.ler(tmp_path / "cofre") == CHAVE
    (tmp_path / "cofre" / cofre.ARQUIVO).write_bytes(guardado[:-1])
    with pytest.raises(cofre.ErroCofre):
        cofre.ler(tmp_path / "cofre")
    assert coletor.main(["situacao", *base]) == 0
    assert coletor.main(["esquecer", *base]) == coletor.main(["esquecer", *base]) == 0
    assert cofre.ler(tmp_path / "cofre") is None
    assert CHAVE not in "".join(capsys.readouterr())


@SO_WINDOWS
def test_ligar_e_parar_de_verdade(tmp_path: Path) -> None:
    """O programa em segundo plano, com uma chave fictícia e uma porta sem ninguém."""
    cofre.guardar(tmp_path, CHAVE)

    def rodar(comando: str) -> str:
        args = [sys.executable, "-X", "utf8", str(PASTA / "coletor.py"), comando, "--pasta", str(tmp_path)]
        args += ["--videos", str(tmp_path / "videos"), "--servidor", "http://127.0.0.1:9"]
        return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=90, check=False).stdout

    pytest.importorskip("truststore")
    try:
        assert "ligado, esperando" in rodar("ligar")
        assert "já estava ligado" in rodar("ligar")
        assert "Coletor: ligado" in rodar("situacao")
    finally:
        parada = rodar("parar")
    assert "Coletor: desligado." in parada and "já estava desligado" in rodar("parar")
    registro = (tmp_path / "coletor.log").read_text(encoding="utf-8")
    assert "coletor ligado" in registro and "desligado a pedido" in registro and CHAVE not in registro
