"""Extração das poses do laboratório contra o PostgreSQL e uma pasta de objetos (F09-03, #299; LE1 e LE4 a LE10).

Poses e vídeos sintéticos: nenhuma pessoa real. A API conecta com o papel da aplicação, sujeito ao RLS.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
from poses_sinteticas import OUTROS_PESOS, PESOS, ndjson, ndjson_gzip, quadro
from sqlalchemy import Engine
from test_api_dojos import V1, Mundo, _codigo
from test_api_laboratorio import LAB, Lab

from senpai_backend.api.rotas.laboratorio import Execucao, NaoServe, Recusa, SituacaoExtracao
from senpai_backend.armazenamento.local import ArmazenamentoLocal, chave_extracao, contexto_extracao
from senpai_backend.laboratorio import extracoes, regras
from senpai_backend.midia import limpeza, poses
from senpai_backend.midia.config import ConfigMidia
from senpai_backend.models.laboratorio import (
    EXTRACTION_REFUSALS,
    EXTRACTION_RUNTIMES,
    EXTRACTION_STATES,
    UNSUITABLE_REASONS,
)


def test_contrato_e_banco_tem_os_mesmos_valores() -> None:
    assert get_args(NaoServe) == UNSUITABLE_REASONS
    assert get_args(SituacaoExtracao) == EXTRACTION_STATES
    assert get_args(Recusa) == EXTRACTION_REFUSALS
    assert get_args(Execucao) == EXTRACTION_RUNTIMES


@pytest.mark.parametrize("motivo", regras.MOTIVOS)
def test_so_a_referencia_nao_bloqueia_a_extracao(motivo: regras.Motivo) -> None:
    assert regras.pode_extrair([]) is True
    assert regras.pode_extrair([motivo]) is (motivo == "finalidade-referencia")
    assert regras.pode_extrair(["finalidade-referencia", motivo]) is (motivo == "finalidade-referencia")


# --- API ----------------------------------------------------------------------------------------------------------


@pytest.fixture
def mundo(legado_engine: Engine, papel_app: tuple[str, str], tmp_path: Path) -> Iterator[Mundo]:
    config = ConfigMidia(objetos_dir=tmp_path / "objetos", pesos=frozenset({PESOS}))
    m = Mundo(legado_engine, papel_app, tmp_path, midia=config)
    try:
        yield m
    finally:
        m.app.state.engine.dispose()


class LabPoses(Lab):
    def __init__(self, m: Mundo) -> None:
        super().__init__(m, m.pessoa("admin", admin=True))
        self.id_fonte = self.fonte()
        self.id_licenca = self.licenca(self.id_fonte)

    @property
    def objetos(self) -> ArmazenamentoLocal:
        armazenamento: ArmazenamentoLocal = self.m.app.state.armazenamento
        return armazenamento

    def novo(self, **mudancas: object) -> str:
        return str(self.video(self.id_fonte, self.id_licenca, **mudancas)["id"])

    def iniciar(self, video: str, duracao_ms: float | None = 60_000) -> httpx.Response:
        return self.admin.post(f"{LAB}/videos/{video}/extracao", {"duracao_ms": duracao_ms})

    def aberta(self, video: str) -> str:
        r = self.iniciar(video)
        assert r.status_code == 200, r.text
        return str(r.json()["id"])

    def enviar(self, extracao: str, numero: int, corpo: bytes, *, gzip: bool = True) -> httpx.Response:
        cabecalhos = {"Content-Type": "application/x-ndjson"} | ({"Content-Encoding": "gzip"} if gzip else {})
        return self.admin.client.put(
            f"{V1}{LAB}/extracoes/{extracao}/pedacos/{numero}", content=corpo, headers=cabecalhos
        )

    def acao(self, extracao: str, acao: str, corpo: dict[str, Any] | None = None) -> httpx.Response:
        return self.admin.post(f"{LAB}/extracoes/{extracao}/{acao}", corpo)

    def lido(self, video: str) -> dict[str, Any]:
        [achado] = [v for v in self.admin.get(f"{LAB}/videos").json() if v["id"] == video]
        corpo: dict[str, Any] = achado
        return corpo

    def arquivos(self) -> list[str]:
        raiz = self.objetos.raiz / "laboratorio"
        return sorted(a.relative_to(self.objetos.raiz).as_posix() for a in raiz.rglob("*") if a.is_file())

    def conteudo(self, extracao: str, numero: int) -> bytes:
        codigo = uuid.UUID(extracao)
        objeto = self.objetos.abrir(chave_extracao(codigo, numero), contexto_extracao(codigo))
        return b"".join(poses.descomprimir(objeto.trechos()))

    def acoes(self) -> list[str]:
        linhas = self.m.sql(
            "SELECT acao FROM app.auditoria WHERE acao LIKE 'laboratorio.%' AND "
            "(acao LIKE '%extracao%' OR acao LIKE '%poses%' OR acao LIKE '%serv%')"
        )
        return sorted(acao.removeprefix("laboratorio.") for (acao,) in linhas)


@pytest.fixture
def lab(mundo: Mundo) -> LabPoses:
    return LabPoses(mundo)


def _quadros(video: str, inicio: int, fim: int, **mudancas: Any) -> list[dict[str, Any]]:
    return [quadro(i, **({"source_id": video, "timestamp_ms": i * 100.0} | mudancas)) for i in range(inicio, fim)]


def _pessoas(n: int) -> list[dict[str, Any]]:
    [pessoa] = quadro(0)["persons"]
    return [pessoa | {"person_index": i} for i in range(n)]


@pytest.mark.postgres
def test_fluxo_completo_com_retomada(lab: LabPoses) -> None:
    video = lab.novo()
    assert lab.lido(video)["extracao"] is None and lab.lido(video)["pode_extrair"] is True
    extracao = lab.aberta(video)
    primeiro = _quadros(video, 0, 10)
    r = lab.enviar(extracao, 0, ndjson_gzip(primeiro))
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert (corpo["pedacos"], corpo["quadros"], corpo["ultimo_quadro"], corpo["fim_ms"]) == (1, 10, 9, 900)

    # Outro dia: abrir de novo devolve a mesma extração, com o ponto de onde continuar.
    retomada = lab.iniciar(video).json()
    assert (retomada["id"], retomada["pedacos"], retomada["ultimo_quadro"]) == (extracao, 1, 9)

    # O segundo pedaço vem sem gzip, depois de uma falha de 5 s, com duas pessoas em 4 quadros e ninguém em 1.
    segundo = _quadros(video, 59, 63, persons=_pessoas(2)) + _quadros(video, 63, 64, persons=[])
    r = lab.enviar(extracao, 1, ndjson(segundo), gzip=False)
    assert r.status_code == 200, r.text
    r = lab.acao(extracao, "concluir", {"pedacos": 2})
    assert r.status_code == 200, r.text
    fim = r.json()
    assert fim["situacao"] == "concluida" and fim["recusa"] is None and fim["encerrada_em"] is not None
    assert (fim["quadros"], fim["quadros_com_pessoa"], fim["quadros_com_duas"]) == (15, 14, 4)
    assert (fim["inicio_ms"], fim["fim_ms"], fim["maior_intervalo_ms"]) == (0, 6300, 5000)
    assert fim["fps"] == round(14 * 1000 / 6300, 3)
    assert (fim["modelo_sha256"], fim["execucao"], fim["duracao_ms"]) == (PESOS, "webgpu", 60_000)
    assert lab.lido(video)["extracao"] == fim

    # As poses voltam iguais, e nada fica em claro no disco.
    assert lab.conteudo(extracao, 0) == ndjson(primeiro)
    assert lab.conteudo(extracao, 1) == ndjson(segundo)
    assert lab.arquivos() == [f"laboratorio/poses/{extracao}/0000000{n}" for n in (0, 1)]
    for arquivo in lab.arquivos():
        assert b"keypoints" not in (lab.objetos.raiz / arquivo).read_bytes()

    assert _codigo(lab.iniciar(video)) == "extracao-concluida"
    for r in (
        lab.enviar(extracao, 2, ndjson_gzip(_quadros(video, 70, 71))),
        lab.acao(extracao, "concluir", {"pedacos": 2}),
        lab.acao(extracao, "cancelar"),
        lab.acao(extracao, "arquivo-ilegivel"),
    ):
        assert (r.status_code, _codigo(r)) == (409, "extracao-encerrada")
    assert lab.acoes() == ["extracao_concluida", "extracao_iniciada"]


@pytest.mark.postgres
def test_pedaco_repetido_divergente_e_fora_de_ordem(lab: LabPoses) -> None:
    video = lab.novo()
    extracao = lab.aberta(video)
    quadros = _quadros(video, 0, 5)
    assert _codigo(lab.enviar(extracao, 1, ndjson_gzip(quadros))) == "pedaco-fora-de-ordem"
    antes = lab.enviar(extracao, 0, ndjson_gzip(quadros)).json()
    # Repetido, mesmo com outra compressão: nada muda.
    for corpo, gzip in ((ndjson_gzip(quadros), True), (ndjson(quadros), False)):
        r = lab.enviar(extracao, 0, corpo, gzip=gzip)
        assert r.status_code == 200 and r.json() == antes
    r = lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 6)))
    assert (r.status_code, _codigo(r)) == (409, "pedaco-divergente")
    assert _codigo(lab.enviar(extracao, 2, ndjson_gzip(_quadros(video, 5, 6)))) == "pedaco-fora-de-ordem"
    # Faltou um pedaço: concluir recusa, e a extração continua aberta.
    assert _codigo(lab.acao(extracao, "concluir", {"pedacos": 2})) == "pedaco-fora-de-ordem"
    assert lab.lido(video)["extracao"] == antes
    assert lab.conteudo(extracao, 0) == ndjson(quadros)


@pytest.mark.postgres
def test_pedaco_invalido_nao_deixa_nada_e_pode_ser_reenviado(lab: LabPoses) -> None:
    video = lab.novo()
    extracao = lab.aberta(video)
    assert lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 5))).status_code == 200
    antes = lab.lido(video)["extracao"]
    modelo = quadro(0)["model"]
    casos: list[tuple[list[dict[str, Any]], str]] = [
        (_quadros(video, 4, 6), "ordem"),
        (_quadros(video, 5, 6, timestamp_ms=1.0), "tempo"),
        (_quadros(video, 5, 6, source_id="luta final.mp4"), "source_id"),
        (_quadros(video, 5, 6, model=modelo | {"runtime": "cpu"}), "modelo"),
        (_quadros(video, 5, 6, image={"width": 1, "height": 1}), "imagem"),
        ([], "vazio"),
    ]
    for quadros, motivo in casos:
        r = lab.enviar(extracao, 1, ndjson_gzip(quadros))
        assert (r.status_code, _codigo(r)) == (422, "pose-invalida"), motivo
        assert r.json()["erros"][0]["tipo"] == motivo
        assert "luta final" not in r.text
    assert lab.lido(video)["extracao"] == antes
    assert len(lab.arquivos()) == 1
    assert lab.enviar(extracao, 1, ndjson_gzip(_quadros(video, 5, 6))).json()["quadros"] == 6


@pytest.mark.postgres
def test_primeiro_pedaco_confere_origem_execucao_e_pesos(lab: LabPoses) -> None:
    video, outro = lab.novo(), lab.novo()
    extracao = lab.aberta(video)
    modelo = quadro(0)["model"]
    r = lab.enviar(extracao, 0, ndjson_gzip(_quadros(outro, 0, 1)))
    assert (_codigo(r), r.json()["erros"]) == ("pose-invalida", [{"local": ["quadro", "0"], "tipo": "source_id"}])
    r = lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 1, model=modelo | {"runtime": "cuda"})))
    assert (_codigo(r), r.json()["erros"][0]["tipo"]) == ("pose-invalida", "execucao")
    r = lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 1, pesos=OUTROS_PESOS)))
    assert (r.status_code, _codigo(r)) == (422, "pose-modelo-nao-aprovado")
    r = lab.admin.client.put(f"{V1}{LAB}/extracoes/{extracao}/pedacos/0", json={})
    assert (r.status_code, _codigo(r)) == (415, "tipo-midia-invalido")
    # Na CPU também vale.
    r = lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 1, model=modelo | {"runtime": "cpu"})))
    assert r.status_code == 200 and r.json()["execucao"] == "cpu" and r.json()["fps"] is None


@pytest.mark.postgres
def test_pedaco_grande_demais(lab: LabPoses, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(extracoes, "PEDACO_MAXIMO", 100)
    video = lab.novo()
    r = lab.enviar(lab.aberta(video), 0, ndjson_gzip(_quadros(video, 0, 5)))
    assert (r.status_code, _codigo(r)) == (413, "objeto-grande")
    assert lab.arquivos() == []


@pytest.mark.postgres
@pytest.mark.parametrize("perda", ["retirada", "vencida", "nao-serve"])
def test_licenca_conferida_em_cada_envio(lab: LabPoses, perda: str) -> None:
    """LE4: perder a licença no meio para a extração sem apagar nada; com a licença de volta, ela continua."""
    video = lab.novo()
    extracao = lab.aberta(video)
    assert lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 5))).status_code == 200
    if perda == "retirada":
        assert lab.admin.post(f"{LAB}/licencas/{lab.id_licenca}/retirar").status_code == 200
    elif perda == "vencida":
        lab.m.sql("UPDATE app.lab_licenca SET vale_de = vale_de - 9, vale_ate = vale_de - 1")
    else:
        r = lab.admin.client.put(f"{V1}{LAB}/videos/{video}/nao-serve", json={"motivo": "cortes"})
        assert r.status_code == 200
    segundo = ndjson_gzip(_quadros(video, 5, 6))
    for r in (
        lab.enviar(extracao, 1, segundo),
        lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 5))),
        lab.acao(extracao, "concluir", {"pedacos": 1}),
        lab.iniciar(video),
    ):
        assert (r.status_code, _codigo(r)) == (409, "extracao-bloqueada")
    lido = lab.lido(video)
    assert lido["pode_extrair"] is False
    assert (lido["extracao"]["situacao"], lido["extracao"]["pedacos"], len(lab.arquivos())) == ("aberta", 1, 1)

    if perda == "nao-serve":
        assert lab.admin.delete(f"{LAB}/videos/{video}/nao-serve").status_code == 200
    else:
        nova = lab.licenca(lab.id_fonte)
        assert lab.admin.post(f"{LAB}/licencas/{nova}/aplicar").status_code == 200
    assert lab.enviar(extracao, 1, segundo).json()["pedacos"] == 2


@pytest.mark.postgres
def test_sem_licenca_nao_inicia_e_a_referencia_inicia(lab: LabPoses) -> None:
    sem = str(lab.video(lab.id_fonte)["id"])
    assert _codigo(lab.iniciar(sem)) == "extracao-bloqueada"
    assert lab.lido(sem)["extracao"] is None
    referencia = lab.novo(finalidade="referencia")
    assert lab.iniciar(referencia, None).json()["duracao_ms"] is None
    lido = lab.lido(referencia)
    assert (lido["pode_treinar"], lido["pode_extrair"]) == (False, True)


@pytest.mark.postgres
def test_licenca_perdida_nao_impede_cancelar(lab: LabPoses) -> None:
    video = lab.novo()
    extracao = lab.aberta(video)
    assert lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 5))).status_code == 200
    assert lab.admin.post(f"{LAB}/licencas/{lab.id_licenca}/retirar").status_code == 200
    r = lab.acao(extracao, "cancelar")
    assert r.status_code == 200 and r.json()["situacao"] == "cancelada"
    assert lab.arquivos() == []


@pytest.mark.postgres
def test_recusas_so_por_fato(lab: LabPoses) -> None:
    """LE7. Depois de uma recusa, o vídeo pode ser tentado de novo, do começo."""
    video = lab.novo()
    vazia = lab.aberta(video)
    r = lab.acao(vazia, "concluir", {"pedacos": 0})
    assert r.status_code == 200 and (r.json()["situacao"], r.json()["recusa"]) == ("recusada", "sem-quadros")

    ninguem = lab.aberta(video)
    assert ninguem != vazia
    assert lab.enviar(ninguem, 0, ndjson_gzip(_quadros(video, 0, 5, persons=[]))).status_code == 200
    r = lab.acao(ninguem, "concluir", {"pedacos": 1})
    assert (r.json()["situacao"], r.json()["recusa"], r.json()["quadros"]) == ("recusada", "sem-pessoas", 5)
    assert lab.arquivos() == []

    ilegivel = lab.aberta(video)
    assert lab.enviar(ilegivel, 0, ndjson_gzip(_quadros(video, 0, 5))).status_code == 200
    r = lab.acao(ilegivel, "arquivo-ilegivel")
    assert (r.json()["situacao"], r.json()["recusa"]) == ("recusada", "arquivo-ilegivel")
    assert lab.arquivos() == []

    # Um só quadro com uma pessoa basta: o resto vira aviso, na tela.
    certa = lab.aberta(video)
    assert lab.enviar(certa, 0, ndjson_gzip(_quadros(video, 0, 1))).status_code == 200
    assert lab.acao(certa, "concluir", {"pedacos": 1}).json()["situacao"] == "concluida"
    # A lista mostra a que tem poses, e não uma recusa.
    assert lab.lido(video)["extracao"]["id"] == certa


@pytest.mark.postgres
@pytest.mark.parametrize("concluir", [False, True])
def test_retirar_o_video_apaga_as_poses(lab: LabPoses, concluir: bool) -> None:
    video, vizinho = lab.novo(), lab.novo()
    extracao, outra = lab.aberta(video), lab.aberta(vizinho)
    assert lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 5))).status_code == 200
    assert lab.enviar(outra, 0, ndjson_gzip(_quadros(vizinho, 0, 5))).status_code == 200
    if concluir:
        assert lab.acao(extracao, "concluir", {"pedacos": 1}).status_code == 200
    # Retirar a licença só bloqueia.
    assert lab.admin.post(f"{LAB}/licencas/{lab.id_licenca}/retirar").status_code == 200
    assert len(lab.arquivos()) == 2

    r = lab.admin.post(f"{LAB}/videos/{video}/retirar")
    assert r.status_code == 200, r.text
    assert r.json()["retirado_em"] is not None
    assert (r.json()["extracao"]["situacao"], r.json()["extracao"]["quadros"]) == ("apagada", 5)
    assert lab.arquivos() == [f"laboratorio/poses/{outra}/00000000"]
    assert lab.m.sql("SELECT estado IS NULL FROM app.lab_extracao WHERE id = :e", e=extracao) == [(True,)]
    assert _codigo(lab.enviar(extracao, 1, ndjson_gzip(_quadros(video, 5, 6)))) == "extracao-encerrada"
    assert _codigo(lab.iniciar(video)) == "video-retirado"
    assert "poses_apagadas" in lab.acoes()


@pytest.mark.postgres
def test_nao_serve_marca_e_desfaz(lab: LabPoses) -> None:
    video = lab.novo()
    caminho = f"{LAB}/videos/{video}/nao-serve"
    for motivo in ("cortes", "camera-lenta"):  # marcar de novo troca o motivo
        r = lab.admin.client.put(V1 + caminho, json={"motivo": motivo})
        assert r.status_code == 200 and r.json()["nao_serve"] == motivo and r.json()["nao_serve_em"] is not None
        assert (r.json()["motivos"], r.json()["pode_treinar"], r.json()["pode_extrair"]) == (
            ["nao-serve"],
            False,
            False,
        )
    assert lab.admin.client.put(V1 + caminho, json={"motivo": "feio"}).status_code == 422
    r = lab.admin.delete(caminho)
    assert r.status_code == 200 and (r.json()["nao_serve"], r.json()["motivos"]) == (None, [])
    r = lab.admin.delete(caminho)
    assert (r.status_code, _codigo(r)) == (409, "video-sem-marca")
    assert lab.acoes() == ["video_nao_serve", "video_nao_serve", "video_volta_a_servir"]


@pytest.mark.postgres
def test_procurar_pelo_hash(lab: LabPoses) -> None:
    um, dois = lab.video(lab.id_fonte), lab.video(lab.id_fonte)
    r = lab.admin.post(f"{LAB}/videos/procurar", {"sha256": [um["sha256"], "0" * 64, dois["sha256"]]})
    assert r.status_code == 200 and {v["id"] for v in r.json()} == {um["id"], dois["id"]}
    assert lab.admin.post(f"{LAB}/videos/procurar", {"sha256": ["0" * 64]}).json() == []
    for hashes in ([], ["x"], ["0" * 64] * 201):
        assert lab.admin.post(f"{LAB}/videos/procurar", {"sha256": hashes}).status_code == 422


@pytest.mark.postgres
def test_so_o_administrador(lab: LabPoses) -> None:
    video = lab.novo()
    extracao = lab.aberta(video)
    comum = lab.m.pessoa("comum")
    r = comum.client.put(
        f"{V1}{LAB}/extracoes/{extracao}/pedacos/0",
        content=ndjson(_quadros(video, 0, 1)),
        headers={"Content-Type": "application/x-ndjson"},
    )
    assert (r.status_code, _codigo(r)) == (403, "sem-permissao")
    assert _codigo(comum.post(f"{LAB}/videos/{video}/extracao", {})) == "sem-permissao"
    assert _codigo(comum.post(f"{LAB}/videos/procurar", {"sha256": ["0" * 64]})) == "sem-permissao"
    assert lab.arquivos() == []


@pytest.mark.postgres
def test_extracao_inexistente_e_entrada_invalida(lab: LabPoses) -> None:
    nenhuma = str(uuid.uuid4())
    assert lab.iniciar(nenhuma).status_code == 404
    assert lab.acao(nenhuma, "cancelar").status_code == 404
    video = lab.novo()
    for duracao in (0, -1, 24 * 60 * 60 * 1000 + 1):
        assert lab.iniciar(video, duracao).status_code == 422
    assert lab.enviar(lab.aberta(video), -1, b"").status_code == 422


@pytest.mark.postgres
def test_modelo_que_deixou_de_ser_aprovado(lab: LabPoses) -> None:
    video = lab.novo()
    extracao = lab.aberta(video)
    assert lab.enviar(extracao, 0, ndjson_gzip(_quadros(video, 0, 5))).status_code == 200
    config = lab.m.app.state.config
    for pesos, codigo in (
        (frozenset({OUTROS_PESOS}), "pose-modelo-nao-aprovado"),
        (frozenset(), "pose-nao-configurada"),
    ):
        midia = ConfigMidia(objetos_dir=config.midia.objetos_dir, pesos=pesos)
        lab.m.app.state.config = replace(config, midia=midia)  # a aplicação é só deste teste
        assert _codigo(lab.enviar(extracao, 1, ndjson_gzip(_quadros(video, 5, 6)))) == codigo
    assert _codigo(lab.iniciar(video)) == "pose-nao-configurada"


@pytest.mark.postgres
def test_sem_armazenamento(lab: LabPoses, monkeypatch: pytest.MonkeyPatch) -> None:
    com, sem = lab.novo(), lab.novo()
    lab.aberta(com)
    monkeypatch.setattr(lab.m.app.state, "armazenamento", None)
    assert _codigo(lab.iniciar(sem)) == "armazenamento-nao-configurado"
    # Com poses, a retirada não acontece pela metade; sem poses, o registro não depende da pasta.
    r = lab.admin.post(f"{LAB}/videos/{com}/retirar")
    assert (r.status_code, _codigo(r)) == (503, "armazenamento-nao-configurado")
    assert lab.lido(com)["retirado_em"] is None
    assert lab.admin.post(f"{LAB}/videos/{sem}/retirar").status_code == 200


@pytest.mark.postgres
def test_limpeza_apaga_so_o_que_sobrou(lab: LabPoses, monkeypatch: pytest.MonkeyPatch) -> None:
    video, vizinho = lab.novo(), lab.novo()
    cancelada, viva = lab.aberta(video), lab.aberta(vizinho)
    assert lab.enviar(cancelada, 0, ndjson_gzip(_quadros(video, 0, 5))).status_code == 200
    assert lab.enviar(viva, 0, ndjson_gzip(_quadros(vizinho, 0, 5))).status_code == 200
    with monkeypatch.context() as troca:
        troca.setattr(ArmazenamentoLocal, "remover_extracao", lambda *_: False)
        assert lab.acao(cancelada, "cancelar").status_code == 200
    assert len(lab.arquivos()) == 2
    assert limpeza.limpar(lab.m.engine, lab.objetos, lab.m.relogio.agora).extracoes_limpas == 1
    assert lab.arquivos() == [f"laboratorio/poses/{viva}/00000000"]
    assert limpeza.limpar(lab.m.engine, lab.objetos, lab.m.relogio.agora).extracoes_limpas == 0
