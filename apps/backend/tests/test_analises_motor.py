"""Análise sobre os keypoints, sem imagem (F06-06, #114; S7 e ponto 1). Sem banco; lutas sintéticas do ai-engine."""

from __future__ import annotations

import json
from typing import Any

import pytest
import senpai_kendo_rules as kr
from analises_sinteticas import PERFIS_LEGADO, ndjson, quadros_luta
from senpai_ai_engine.pipeline import PipelineError
from senpai_ai_engine.pipeline import analyze_tracks as analisar_rastreado

from senpai_backend.analises import motor, perfis
from senpai_backend.analises.erros import FALHAS, STATUS, ErroAnalise


@pytest.fixture(scope="module")
def perfil() -> kr.ProfileVersion:
    return kr.ProfileVersion("normal", 1, perfis.ler_legado(PERFIS_LEGADO)["normal"], "teste", "teste", "2026-12-15")


@pytest.fixture(scope="module")
def quadros() -> list[Any]:
    return quadros_luta(1)


class Contador:
    def __init__(self) -> None:
        self.chamadas: list[int] = []

    def raise_if_cancelled(self, frames_read: int = 0) -> None:
        self.chamadas.append(frames_read)


def test_ler_quadros_em_trechos(quadros: list[Any]) -> None:
    dados = ndjson(quadros[:5])
    # Trechos que partem linhas ao meio, e a última linha sem quebra.
    pedacos = [dados[i : i + 7] for i in range(0, len(dados) - 1, 7)]
    lidos = motor.ler_quadros(pedacos)
    assert [q.frame_index for q in lidos] == [q.frame_index for q in quadros[:5]]
    assert motor.ler_quadros([dados.rstrip(b"\n")])[-1] == quadros[4]
    assert motor.ler_quadros([b"\n\n"]) == []


@pytest.mark.parametrize(
    "corpo",
    [b"{", b'{"schema_version": "pose.v2"}\n', b'{"schema_version": "pose.v1"}\n', b"[1]\n"],
)
def test_ler_quadros_recusa(corpo: bytes) -> None:
    with pytest.raises(ErroAnalise) as erro:
        motor.ler_quadros([corpo])
    assert erro.value.codigo == "keypoints-ilegiveis"


def test_leitura_e_fps(quadros: list[Any]) -> None:
    lido = motor.leitura(quadros, 29.97)
    assert lido.status == "COMPLETO" and lido.frame_step == 1 and lido.frames_kept == len(quadros)
    assert lido.fps == pytest.approx(1000 / 33.3) and lido.fps_source == "instantes" and lido.container_fps == 29.97
    assert not lido.variable_fps and lido.first_timestamp_ms == 0.0
    with pytest.raises(ErroAnalise, match="fps-indisponivel"):
        motor.leitura(quadros[:1], None)


def test_luta_igual_ao_motor_sem_imagem(quadros: list[Any], perfil: kr.ProfileVersion) -> None:
    controle = Contador()
    doc = motor.analisar_luta(quadros, perfil, fps_declarado=30.0, video_sha256="e" * 64, controle=controle)
    assert doc["flags"] == ["sem_imagem"] and doc["video"]["sha256"] == "e" * 64
    assert doc["read"]["container_fps"] == 30.0 and doc["profile"]["key"] == "normal"
    assert doc["counts"] == {"VALIDO": 1, "INVALIDO": 1, "INCONCLUSIVO": 0, "INDETERMINADO": 0}
    # Um controle por lote de 64 quadros.
    assert controle.chamadas == list(range(0, len(quadros), motor.LOTE))
    # Sem controle, o mesmo resultado.
    assert motor.analisar_luta(quadros, perfil, fps_declarado=None, video_sha256=None)["strikes"] == doc["strikes"]


def test_luta_recusa(quadros: list[Any], perfil: kr.ProfileVersion, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ErroAnalise, match="sem-quadros"):
        motor.analisar_luta([], perfil, fps_declarado=None, video_sha256=None)
    ruim = kr.ProfileVersion("normal", 1, {**perfil.config, "min_total_score": 2}, "x", "y", "2026-12-15")
    with pytest.raises(ErroAnalise, match="perfil-invalido"):
        motor.analisar_luta(quadros, ruim, fps_declarado=None, video_sha256=None)

    def falha(codigo: str) -> Any:
        def analisar(*_: Any, **__: Any) -> Any:
            raise PipelineError(codigo)

        return analisar

    for codigo, esperado in (("fps_indisponivel", "fps-indisponivel"), ("estimador_inconsistente", "erro-interno")):
        monkeypatch.setattr(motor, "analyze_tracks", falha(codigo))
        with pytest.raises(ErroAnalise, match=esperado):
            motor.analisar_luta(quadros, perfil, fps_declarado=None, video_sha256=None)
    monkeypatch.setattr(motor, "analyze_tracks", analisar_rastreado)


def _angulo(quadros: list[Any], numero: int, deslocamento: float = 0.0, inverter: bool = False) -> motor.Angulo:
    return motor.Angulo(
        quadros=quadros,
        video_id=f"video-{numero}",
        analise_id=f"analise-{numero}",
        numero=numero,
        fps_declarado=30.0,
        video_sha256="e" * 64,
        deslocamento_ms=deslocamento,
        inverter_lados=inverter,
    )


def test_fusao_de_dois_angulos_iguais(quadros: list[Any], perfil: kr.ProfileVersion) -> None:
    """F08-05a (#219): a mesma luta em dois ângulos dá cada golpe uma vez só, com as duas câmeras."""
    controle = Contador()
    doc = motor.fundir_luta([_angulo(quadros, 1), _angulo(quadros, 2, 0.0, inverter=False)], perfil, controle=controle)
    assert doc["schema_version"] == "fused-match-analysis.v1" and doc["flags"] == ["sem_imagem"]
    um = motor.analisar_luta(quadros, perfil, fps_declarado=30.0, video_sha256=None)
    assert len(doc["strikes"]) == len(um["strikes"]) + len(um["undetermined"])
    assert all(len(s["absorbed"]) == 1 and s["num_cameras"] == 2 for s in doc["strikes"])
    assert [c["camera_id"] for c in doc["cameras"]] == ["video-1", "video-2"]
    assert [c["label"] for c in doc["cameras"]] == ["1", "2"]
    # O progresso soma os quadros dos dois ângulos.
    lotes = list(range(0, len(quadros), motor.LOTE))
    assert controle.chamadas == lotes + [len(quadros) + n for n in lotes]
    # Sem controle, o mesmo resultado; com o segundo ângulo deslocado, os golpes deixam de coincidir.
    assert motor.fundir_luta([_angulo(quadros, 1), _angulo(quadros, 2)], perfil)["strikes"] == doc["strikes"]
    deslocado = motor.fundir_luta([_angulo(quadros, 1), _angulo(quadros, 2, 5_000.0)], perfil)
    assert len(deslocado["strikes"]) > len(doc["strikes"])
    assert deslocado["cameras"][1]["offset_ms"] == 5_000.0


def test_fusao_recusa(quadros: list[Any], perfil: kr.ProfileVersion) -> None:
    ruim = kr.ProfileVersion("normal", 1, {**perfil.config, "min_total_score": 2}, "x", "y", "2026-12-15")
    with pytest.raises(ErroAnalise, match="perfil-invalido"):
        motor.fundir_luta([_angulo(quadros, 1), _angulo(quadros, 2)], ruim)
    # Perfil aprovado sem quórum de fusão (só permissivo, normal e rigido têm).
    outro = kr.ProfileVersion("outro", 1, perfil.config, "x", "y", "2026-12-15")
    with pytest.raises(ErroAnalise, match="perfil-invalido"):
        motor.fundir_luta([_angulo(quadros, 1), _angulo(quadros, 2)], outro)
    with pytest.raises(ErroAnalise, match="sem-quadros"):
        motor.fundir_luta([_angulo(quadros, 1), _angulo([], 2)], perfil)


def test_treino(quadros: list[Any]) -> None:
    controle = Contador()
    trechos = [(0.0, 4000.0, "kihon"), (4000.0, 9000.0, "suburi")]
    doc = motor.analisar_treino(
        quadros, fps_declarado=None, video_sha256=None, modalidade=None, trechos_ms=trechos, controle=controle
    )
    assert doc["schema_version"] == "training-analysis.v1" and doc["flags"] == ["sem_imagem"]
    assert [s["modality_key"] for s in doc["segments"]] == ["kihon", "suburi"]
    assert controle.chamadas[0] == 0
    doc = motor.analisar_treino(quadros, fps_declarado=30.0, video_sha256=None, modalidade="kihon", trechos_ms=None)
    assert doc["modality"] == {"key": "kihon", "source": "MANUAL"}


def test_treino_recusa(quadros: list[Any], monkeypatch: pytest.MonkeyPatch) -> None:
    kwargs: dict[str, Any] = {"fps_declarado": None, "video_sha256": None, "modalidade": None, "trechos_ms": None}
    with pytest.raises(ErroAnalise, match="sem-quadros"):
        motor.analisar_treino([], **kwargs)
    with pytest.raises(ErroAnalise, match="trechos-invalidos"):
        motor.analisar_treino(quadros, **{**kwargs, "trechos_ms": [(99_000.0, 99_500.0, "kihon")]})
    vazios = [type(q)(q.source_id, q.frame_index, q.timestamp_ms, q.width, q.height, q.model, ()) for q in quadros[:20]]
    with pytest.raises(ErroAnalise, match="sem-praticantes"):
        motor.analisar_treino(vazios, **kwargs)

    def falha(*_: Any, **__: Any) -> Any:
        raise PipelineError("sem_praticantes")

    monkeypatch.setattr(motor, "track_training", falha)
    with pytest.raises(ErroAnalise, match="sem-praticantes"):
        motor.analisar_treino(quadros, **kwargs)


def test_codigos() -> None:
    assert not set(STATUS) & set(FALHAS)
    assert ErroAnalise("fila-cheia").status == 429 and ErroAnalise("tempo-esgotado").status == 422
    with pytest.raises(ValueError, match="desconhecido"):
        ErroAnalise("outro")
    assert json.dumps(FALHAS, ensure_ascii=False)
