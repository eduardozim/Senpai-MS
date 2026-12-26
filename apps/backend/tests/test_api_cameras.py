"""Celular na conta como câmera da luta ao vivo (F08-08f, #256; decisões P1 a P3 e CC1 a CC3)."""

from __future__ import annotations

import dataclasses
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import test_api_midia
from gateway_falso import GatewayFalso, ligar
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _sessao, consentir
from test_api_transmissoes import _trocar, abrir

from senpai_backend.midia import cameras, gateway
from senpai_backend.midia.erros import ErroMidia

mundo = test_api_midia.mundo
cen = test_api_midia.cen

APP = {"X-Senpai-Cliente": "senpai-mobile"}
AGORA = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
CEL = "11111111-1111-4111-8111-111111111111"


# --- Registro em memória -----------------------------------------------------------------------------------------


def _camera(usuario: uuid.UUID, nome: str = "Cel", **extra: Any) -> cameras.Camera:
    base = cameras.Camera(
        uuid.uuid4(), usuario, uuid.uuid4(), nome, "pronta", "rtsp://segredo", AGORA + cameras.VALIDADE
    )
    return dataclasses.replace(base, **extra)


def test_registro_vence_limita_e_nao_mostra_o_endereco() -> None:
    registro, eu, outro = cameras.Cameras(), uuid.uuid4(), uuid.uuid4()
    minhas = [_camera(eu, nome) for nome in ("d", "B", "a", "C")]
    for camera in minhas:
        registro.anunciar(camera, AGORA)
    assert "segredo" not in repr(minhas[0])
    assert [c.nome for c in registro.da_conta(eu, AGORA)] == ["a", "B", "C", "d"]
    with pytest.raises(ErroMidia, match="limite-cameras"):
        registro.anunciar(_camera(eu), AGORA)
    registro.anunciar(dataclasses.replace(minhas[0], nome="z"), AGORA)  # renovar não conta como outra
    # O mesmo id noutra conta é outra câmera.
    registro.anunciar(_camera(outro, id=minhas[0].id), AGORA)
    registro.desligar(outro, minhas[1].id)
    assert len(registro.da_conta(eu, AGORA)) == 4 and len(registro.da_conta(outro, AGORA)) == 1
    registro.desligar(eu, minhas[0].id)
    assert len(registro.da_conta(eu, AGORA)) == 3
    # Vence em 45 s, e o lugar fica livre.
    assert registro.da_conta(eu, AGORA + cameras.VALIDADE) == []


def test_registro_uma_transmissao_por_camera() -> None:
    registro, eu, cel = cameras.Cameras(), uuid.uuid4(), uuid.uuid4()
    um, dois, tres = (cameras.Uso(uuid.uuid4(), uuid.uuid4(), eu, cel, "rtsp://segredo") for _ in range(3))
    assert "segredo" not in repr(um)
    registro.usar(um, None)
    registro.usar(um, None)  # a mesma transmissão pode pôr de novo
    with pytest.raises(ErroMidia, match="camera-em-uso"):
        registro.usar(dois, None)
    registro.usar(dois, um)  # quem chamou conferiu que `um` já não vive
    assert registro.uso_da_transmissao(um.transmissao_id) is None and registro.uso(eu, cel) == dois
    with pytest.raises(ErroMidia, match="camera-em-uso"):
        registro.usar(tres, um)  # outra transmissão a pegou no meio
    registro.soltar(dois.transmissao_id)
    registro.soltar(dois.transmissao_id)
    assert registro.uso(eu, cel) is None and registro.uso(uuid.uuid4(), cel) is None


# --- Rotas (PostgreSQL) ------------------------------------------------------------------------------------------


def _anunciar(pessoa: Pessoa, camera: str = CEL, **corpo: Any) -> Any:
    base = {"nome": "Moto do Edu", "estado": "pronta", "ip": "192.168.50.10", "porta": 8554}
    return pessoa.client.put(f"{V1}/me/cameras/{camera}", json=base | corpo, headers=APP)


def _lista(pessoa: Pessoa) -> list[dict[str, Any]]:
    r = pessoa.get("/me/cameras")
    assert r.status_code == 200, r.text
    lista: list[dict[str, Any]] = r.json()
    return lista


def _usar(pessoa: Pessoa, dojo: str, transmissao: str, camera: str = CEL) -> Any:
    return pessoa.client.put(f"{V1}/dojos/{dojo}/transmissoes/{transmissao}/fonte-rtsp", json={"camera_id": camera})


def _preparar(cen: Midia) -> tuple[Pessoa, str, str, GatewayFalso]:
    falso = ligar(cen.mundo.app)
    cen.mundo.app.state.config = dataclasses.replace(cen.mundo.app.state.config, cliente_mobile=True)
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    return k, dojo, _sessao(k, dojo, "luta"), falso


@pytest.mark.postgres
def test_anuncio_renovacao_pausa_e_fim(cen: Midia, capsys: pytest.CaptureFixture[str]) -> None:
    k, *_ = _preparar(cen)
    relogio = cen.mundo.relogio
    r = _anunciar(k, nome="  Moto   do Edu ")
    assert r.status_code == 200, r.text
    assert r.json()["renovar_em_s"] == 15 and r.json()["em_uso"] is False
    assert datetime.fromisoformat(r.json()["expira_em"]) == relogio.agora + timedelta(seconds=45)
    assert _lista(k) == [{"id": CEL, "nome": "Moto do Edu", "estado": "pronta", "em_uso": False}]
    # Só na própria conta, também para o professor, o gestor e o administrador.
    for outra in (cen.kendoca2, cen.a.professor, cen.a.gestor, cen.b.kendoca):
        assert _lista(outra) == []
        assert outra.client.delete(f"{V1}/me/cameras/{CEL}", headers=APP).status_code == 204
    assert len(_lista(k)) == 1

    # Renovar estende; pausar muda o estado; sem renovar por 45 s, some.
    relogio.agora += timedelta(seconds=40)
    assert _anunciar(k, estado="pausada").status_code == 200
    relogio.agora += timedelta(seconds=40)
    assert [c["estado"] for c in _lista(k)] == ["pausada"]
    relogio.agora += timedelta(seconds=5)
    assert _lista(k) == []
    assert _anunciar(k).status_code == 200
    assert k.client.delete(f"{V1}/me/cameras/{CEL}", headers=APP).status_code == 204
    assert _lista(k) == []

    # Até 4 por conta.
    ids = [str(uuid.uuid4()) for _ in range(5)]
    assert [_anunciar(k, c).status_code for c in ids[:4]] == [200] * 4
    assert _codigo(_anunciar(k, ids[4])) == "limite-cameras"
    assert "192.168.50.10" not in capsys.readouterr().out


@pytest.mark.postgres
def test_recusas_do_anuncio(cen: Midia) -> None:
    k, *_ = _preparar(cen)
    estado = cen.mundo.app.state
    for ip in ("192.168.60.10", "8.8.8.8", "127.0.0.1", "celular.local", "1@192.168.50"):
        r = _anunciar(k, ip=ip)
        assert _codigo(r) == "endereco-recusado" and ip not in r.text
    for invalido in ({"porta": 554}, {"porta": 65536}, {"nome": "   "}, {"nome": "a\x00b"}, {"nome": "x" * 41}):
        assert _codigo(_anunciar(k, **invalido)) == "entrada-invalida"
    assert _codigo(_anunciar(k, estado="ligada")) == "entrada-invalida"
    # Só o app anuncia e desliga: sem o cabeçalho, ou com o modo móvel desligado.
    corpo = {"nome": "Cel", "estado": "pronta", "ip": "192.168.50.10", "porta": 8554}
    assert _codigo(k.client.put(f"{V1}/me/cameras/{CEL}", json=corpo)) == "so-no-app"
    assert _codigo(k.delete(f"/me/cameras/{CEL}")) == "so-no-app"
    with _trocar(estado, "config", dataclasses.replace(estado.config, cliente_mobile=False)):
        assert _codigo(_anunciar(k)) == "so-no-app"
        assert _codigo(k.get("/me/cameras")) == "app-desligado"
    with _trocar(estado, "gateway", None):
        assert _codigo(_anunciar(k)) == "gateway-indisponivel"
        assert _codigo(k.get("/me/cameras")) == "gateway-indisponivel"
    assert _lista(k) == []


@pytest.mark.postgres
def test_sessao_do_app_encerrada_tira_a_camera(cen: Midia) -> None:
    k, dojo, sessao, _ = _preparar(cen)
    assert _anunciar(k).status_code == 200
    ((chave, camera),) = cen.mundo.app.state.cameras._cameras.items()
    # A câmera anunciada por outra sessão da mesma pessoa, já revogada (sair do app ou revogar em Conta).
    outra = cen.mundo.sql(
        "INSERT INTO app.sessao_usuario (usuario_id, token_sha256, estado, ultimo_uso_em, expira_em, revogada_em) "
        "VALUES (:u, :t, 'ativa', now(), now() + interval '1 hour', now()) RETURNING id",
        u=k.id,
        t="f" * 64,
    )
    cen.mundo.app.state.cameras._cameras[chave] = dataclasses.replace(camera, sessao_id=outra[0][0])
    assert _lista(k) == []
    assert _codigo(_usar(k, dojo, abrir(k, dojo, sessao))) == "nao-encontrado"


@pytest.mark.postgres
def test_usar_na_luta(cen: Midia, capsys: pytest.CaptureFixture[str]) -> None:
    k, dojo, sessao, falso = _preparar(cen)
    t1, t2 = abrir(k, dojo, sessao), abrir(k, dojo, sessao)
    assert _codigo(_usar(k, dojo, t1)) == "nao-encontrado"
    _anunciar(k, estado="pausada")
    assert _codigo(_usar(k, dojo, t1)) == "camera-pausada"
    _anunciar(k)
    assert falso.caminhos == {}

    r = _usar(k, dojo, t1)
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"whep_url", "token", "token_expira_em", "fonte_expira_em"}
    assert list(falso.caminhos.values()) == ["rtsp://192.168.50.10:8554/live"] and "192.168.50" not in r.text
    assert _acoes(cen.mundo, dojo).count("transmissao.fonte_rtsp") == 1
    assert _lista(k)[0]["em_uso"] is True and _anunciar(k).json()["em_uso"] is True

    # Em outra transmissão, não; na mesma, pode de novo.
    assert _codigo(_usar(k, dojo, t2)) == "camera-em-uso"
    assert _usar(k, dojo, t1).status_code == 200
    # As regras da transmissão vêm antes, e a câmera é só da conta.
    assert _codigo(_usar(cen.kendoca2, dojo, t1)) == "sem-permissao"
    assert _codigo(_usar(cen.b.kendoca, dojo, t1)) == "nao-encontrado"

    # Cancelar solta; trocar pelo endereço e tirar a fonte, também.
    assert k.post(f"/dojos/{dojo}/transmissoes/{t1}/cancelar").status_code == 200
    assert _lista(k)[0]["em_uso"] is False
    fonte = f"/dojos/{dojo}/transmissoes/{t2}/fonte-rtsp"
    assert _usar(k, dojo, t2).status_code == 200
    assert k.client.put(V1 + fonte, json={"endereco": "rtsp://192.168.50.11:8554/live"}).status_code == 200
    assert _lista(k)[0]["em_uso"] is False
    assert _usar(k, dojo, t2).status_code == 200
    assert k.delete(fonte).status_code == 204
    assert _lista(k)[0]["em_uso"] is False

    # Um dos dois, nunca os dois nem nenhum.
    for corpo in ({}, {"camera_id": CEL, "endereco": "rtsp://192.168.50.11:8554/live"}, {"camera_id": "x"}):
        assert _codigo(k.client.put(V1 + fonte, json=corpo)) == "entrada-invalida"
    assert "192.168.50" not in capsys.readouterr().out


@pytest.mark.postgres
def test_aba_fechada_nao_prende_a_camera(cen: Midia) -> None:
    """Sem quadros há mais de 3 minutos, a transmissão antiga deixa de segurar a câmera."""
    k, dojo, sessao, _ = _preparar(cen)
    t1, t2 = abrir(k, dojo, sessao), abrir(k, dojo, sessao)
    _anunciar(k)
    assert _usar(k, dojo, t1).status_code == 200
    cen.mundo.sql("UPDATE app.transmissao SET atualizada_em = :q WHERE id = :i", i=t1, q=_antes(cen, 170))
    assert _codigo(_usar(k, dojo, t2)) == "camera-em-uso"
    cen.mundo.sql("UPDATE app.transmissao SET atualizada_em = :q WHERE id = :i", i=t1, q=_antes(cen, 190))
    assert _lista(k)[0]["em_uso"] is False
    assert _usar(k, dojo, t2).status_code == 200
    assert _lista(k)[0]["em_uso"] is True


def _antes(cen: Midia, segundos: int) -> datetime:
    antes: datetime = cen.mundo.relogio.agora - timedelta(seconds=segundos)
    return antes


@pytest.mark.postgres
def test_reconexao_segue_o_ip_novo(cen: Midia) -> None:
    k, dojo, sessao, falso = _preparar(cen)
    transmissao = abrir(k, dojo, sessao)
    renovar = f"/dojos/{dojo}/transmissoes/{transmissao}/fonte-rtsp/token"
    _anunciar(k)
    assert _usar(k, dojo, transmissao).status_code == 200
    (nome,) = falso.caminhos

    def fonte() -> str:
        assert list(falso.caminhos) == [nome]  # o caminho, e com ele o endereço do vídeo, não muda
        return falso.caminhos[nome]

    # Mesmo IP: a renovação não mexe no gateway.
    antes = falso.chamadas.count("colocar")
    assert k.post(renovar).status_code == 200
    assert falso.chamadas.count("colocar") == antes

    # Voltou com outro IP: pausada ainda não; pronta, sim. Com o gateway fora, tenta de novo depois.
    _anunciar(k, ip="192.168.50.77", estado="pausada")
    assert k.post(renovar).status_code == 200 and fonte() == "rtsp://192.168.50.10:8554/live"
    _anunciar(k, ip="192.168.50.77")
    falso.falhar = {"colocar"}
    assert _codigo(k.post(renovar)) == "gateway-indisponivel"
    falso.falhar = set()
    r = k.post(renovar)
    assert r.status_code == 200 and "192.168.50" not in r.text
    assert fonte() == "rtsp://192.168.50.77:8554/live"

    # Anúncio vencido: vale o último endereço conhecido.
    cen.mundo.relogio.agora += timedelta(seconds=46)
    assert _lista(k) == []
    assert k.post(renovar).status_code == 200 and fonte() == "rtsp://192.168.50.77:8554/live"
    assert gateway.ler_caminho(nome) is not None
