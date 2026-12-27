"""Falta de imagem no meio da luta (#252; RC1 a RC3) e do treino (#272; TR1 a TR3). Sem banco; lutas sintéticas do ai-engine."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
import senpai_kendo_rules as kr
from analises_sinteticas import PERFIS_LEGADO, quadros_luta

from senpai_backend.analises import interrupcoes, motor, perfis
from senpai_backend.analises.erros import ErroAnalise

FPS_DA_CENA = 1000 / 33.3


@pytest.fixture(scope="module")
def perfil() -> kr.ProfileVersion:
    return kr.ProfileVersion("normal", 1, perfis.ler_legado(PERFIS_LEGADO)["normal"], "teste", "teste", "2026-12-15")


def _sem_o_trecho(quadros: list[Any], inicio: int, fim: int) -> list[Any]:
    """Os quadros de `inicio` a `fim` se perdem; os índices seguem sem falha, como na transmissão."""
    return [replace(q, frame_index=i) for i, q in enumerate(quadros[:inicio] + quadros[fim:])]


def _golpes(doc: dict[str, Any]) -> list[tuple[str, str, str, float]]:
    avaliacoes = [s["evaluation"] for s in doc["strikes"]]
    return [
        (a["attacker_id"], a["strike_type"], a["decision"]["status"], a["timestamps_ms"]["impact"]) for a in avaliacoes
    ]


def test_sem_interrupcao_nada_muda() -> None:
    regular = [i * 100.0 for i in range(50)]
    assert interrupcoes.encontrar([]) == interrupcoes.encontrar([0.0]) == interrupcoes.encontrar(regular) == ()
    # Exatamente 1 s ainda não é interrupção.
    assert interrupcoes.encontrar([0.0, 100.0, 200.0, 1200.0, 1300.0]) == ()
    assert interrupcoes.abrir_instantes(regular, ()) == regular


def test_ritmo_muito_baixo_nao_e_interrupcao() -> None:
    assert interrupcoes.encontrar([i * 1500.0 for i in range(20)]) == ()
    # No mesmo ritmo, a falta só conta acima de três vezes o intervalo normal.
    lento = [0.0, 1500.0, 3000.0, 4500.0]
    assert interrupcoes.encontrar([*lento, 9000.0, 10500.0]) == ()
    assert [i.vazios for i in interrupcoes.encontrar([*lento, 10500.0, 12000.0])] == [3]


def test_duas_interrupcoes_no_ritmo_dos_trechos_com_imagem() -> None:
    instantes = [0.0, 100.0, 200.0, 1400.0, 1500.0, 4500.0, 4600.0]
    achadas = interrupcoes.encontrar(instantes)
    assert [(i.posicao, i.inicio_ms, i.fim_ms, i.vazios) for i in achadas] == [
        (2, 200.0, 1400.0, 11),
        (4, 1500.0, 4500.0, 29),
    ]
    assert interrupcoes.abrir_instantes(instantes, achadas) == pytest.approx([i * 100.0 for i in range(47)])


def test_salto_absurdo_do_instante_nao_enche_a_memoria() -> None:
    assert interrupcoes.encontrar([0.0, 1.0, 2.0, 1e12]) == ()


@pytest.mark.parametrize("semente", [1, 3, 9])
def test_tempos_certos_depois_da_interrupcao(semente: int, perfil: kr.ProfileVersion) -> None:
    quadros = quadros_luta(semente)
    inteira = motor.analisar_luta(quadros, perfil, fps_declarado=None, video_sha256=None)
    meio = len(quadros) // 2
    cortados = _sem_o_trecho(quadros, meio - 22, meio + 23)
    antes, depois = quadros[meio - 23].timestamp_ms, quadros[meio + 23].timestamp_ms
    doc = motor.analisar_luta(cortados, perfil, fps_declarado=None, video_sha256=None)

    assert doc["fps"] == doc["read"]["fps"] == pytest.approx(FPS_DA_CENA)
    # Os golpes fora da falta saem iguais, no mesmo instante.
    esperados = [g for g in _golpes(inteira) if not antes < g[3] < depois]
    achados = _golpes(doc)
    assert esperados
    for golpe in esperados:
        assert any(golpe[:3] == a[:3] and a[3] == pytest.approx(golpe[3], abs=40) for a in achados), golpe
    # Só os quadros recebidos aparecem nas contagens, e nenhum índice passa do último.
    assert doc["read"]["frames_kept"] == doc["tracking"]["frames"] == len(cortados)
    for lado in ("aka", "shiro"):
        assert sum(doc["tracking"][lado].values()) == len(cortados)
    assert doc["bounds"]["match_end"]["frame"] <= cortados[-1].frame_index
    assert "fps_variavel" in doc["flags"]
    assert doc["interruptions"] == [{"start_ms": antes, "end_ms": quadros[meio + 23].timestamp_ms}]
    assert "interruptions" not in inteira


def test_progresso_conta_so_os_quadros_recebidos(perfil: kr.ProfileVersion) -> None:
    chamadas: list[int] = []

    class Contador:
        def raise_if_cancelled(self, frames_read: int = 0) -> None:
            chamadas.append(frames_read)

    cortados = _sem_o_trecho(quadros_luta(1), 100, 190)
    motor.analisar_luta(cortados, perfil, fps_declarado=None, video_sha256=None, controle=Contador())
    assert chamadas == list(range(0, len(cortados), motor.LOTE))


def test_fusao_alinhada_com_uma_camera_interrompida(perfil: kr.ProfileVersion) -> None:
    """O golpe depois da falta continua a ser o mesmo golpe nas duas câmeras."""
    quadros = quadros_luta(9)
    meio = len(quadros) // 2
    cortados = _sem_o_trecho(quadros, meio - 22, meio + 23)

    def angulo(q: list[Any], numero: int) -> motor.Angulo:
        return motor.Angulo(q, f"video-{numero}", f"analise-{numero}", numero, None, None, 0.0, False)

    doc = motor.fundir_luta([angulo(quadros, 1), angulo(cortados, 2)], perfil)
    assert [c["frames"] for c in doc["cameras"]] == [len(quadros), len(cortados)]
    assert "interruptions" not in doc["cameras"][0]
    assert len(doc["cameras"][1]["interruptions"]) == 1
    assert doc["cameras"][1]["fps"] == pytest.approx(FPS_DA_CENA)
    inteira = motor.fundir_luta([angulo(quadros, 1), angulo(quadros, 2)], perfil)
    assert len(doc["strikes"]) == len(inteira["strikes"])


# --- Treino (#272; TR1 a TR3) ------------------------------------------------------------------------------------


def _treino(quadros: list[Any], **extra: Any) -> dict[str, Any]:
    pedido: dict[str, Any] = {
        "fps_declarado": None,
        "video_sha256": None,
        "modalidade": "kihon",
        "trechos_ms": None,
    }
    return motor.analisar_treino(quadros, **(pedido | extra))


@pytest.mark.parametrize("semente", [1, 3, 9])
def test_treino_com_falta(semente: int) -> None:
    quadros = quadros_luta(semente)
    meio = len(quadros) // 2
    cortados = _sem_o_trecho(quadros, meio - 22, meio + 23)
    antes, depois = quadros[meio - 23].timestamp_ms, quadros[meio + 23].timestamp_ms
    inteiro, doc = _treino(quadros), _treino(cortados)
    assert "interruptions" not in inteiro
    assert doc["interruptions"] == [{"start_ms": antes, "end_ms": depois}]
    assert doc["fps"] == doc["read"]["fps"] == pytest.approx(FPS_DA_CENA)

    # Só os quadros recebidos aparecem, e os mesmos praticantes atravessam a falta.
    assert doc["read"]["frames_kept"] == doc["tracking"]["frames"] == len(cortados)
    assert len(doc["kenshis"]) == len(inteiro["kenshis"]) == 2
    duracao = len(cortados) / FPS_DA_CENA
    for kenshi in doc["kenshis"]:
        assert kenshi["presence_s"] == pytest.approx(kenshi["observed_frames"] / FPS_DA_CENA)
        assert kenshi["presence_s"] <= duracao + 0.01
    for kenshi in doc["tracking"]["kenshis"]:
        assert kenshi["last"]["frame"] <= cortados[-1].frame_index
        assert kenshi["last"]["timestamp_ms"] <= cortados[-1].timestamp_ms
    # As repetições fora da falta ficam nos mesmos instantes.
    instantes = [r["timestamp_ms"] for k in doc["kenshis"] for r in k["repetitions"]]
    esperados = [
        r["timestamp_ms"]
        for k in inteiro["kenshis"]
        for r in k["repetitions"]
        if not antes - 700 < r["timestamp_ms"] < depois + 700
    ]
    assert esperados
    for esperado in esperados:
        assert any(i == pytest.approx(esperado, abs=70) for i in instantes), esperado


def test_treino_com_trechos_informados_e_falta() -> None:
    quadros = quadros_luta(1)
    meio = len(quadros) // 2
    cortados = _sem_o_trecho(quadros, meio - 22, meio + 23)
    antes, depois, fim = quadros[meio - 23].timestamp_ms, quadros[meio + 23].timestamp_ms, quadros[-1].timestamp_ms
    trechos = [(0.0, antes + 1, "kihon"), (antes + 1, fim + 1, "suburi")]
    doc = _treino(cortados, modalidade=None, trechos_ms=trechos)
    primeiro, segundo = doc["segments"]
    # Cada trecho começa e termina em quadros recebidos, e a falta não conta em nenhum.
    assert primeiro["last"]["timestamp_ms"] == antes and segundo["start"]["timestamp_ms"] == depois
    assert sum(b["frames"] for b in doc["blocks"]) == len(cortados)
    # Um trecho todo dentro da falta não tem o que analisar.
    with pytest.raises(ErroAnalise, match="trechos-invalidos"):
        _treino(cortados, modalidade=None, trechos_ms=[(antes + 100, depois - 100, "kihon")])


def test_posicoes_com_duas_faltas() -> None:
    faltas = interrupcoes.encontrar([0.0, 100.0, 200.0, 1400.0, 1500.0, 4500.0, 4600.0])
    assert [interrupcoes.nova_posicao(p, faltas) for p in range(7)] == [0, 1, 2, 14, 15, 45, 46]
    assert interrupcoes.lados(faltas) == [(2, 14), (15, 45)]
    assert interrupcoes.lados(()) == []
