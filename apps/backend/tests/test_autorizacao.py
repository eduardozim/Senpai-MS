"""Teste de autorização em massa, gerado do OpenAPI (F06-08b, #126; decisões U4, V8 e V9).

Cada operação do OpenAPI é chamada por cada uma das nove personas de `matriz_autorizacao.PERSONAS`, contra os
recursos do kendoca do dojo A (ou do menor, nas rotas do responsável). O resultado é comparado com a tabela
`matriz_autorizacao.MATRIZ`:

- **permitido:** a resposta não é 401, 403, 404 nem 5xx. Um 409, um 422 ou um 429 contam como permitido: a regra de
  autorização deixou passar e a recusa veio de outra regra.
- **um código:** o `codigo` exato do problema (RFC 9457) com 401, 403 ou 404.

Uma operação sem linha na tabela, ou uma linha sem operação, faz o teste falhar. As operações que apagam, revogam ou
encerram usam recursos criados só para a chamada; as que mexem na sessão de quem chama usam outro cliente ou outra
sessão da mesma pessoa; a exclusão da conta fica por último. As rotas públicas recebem um corpo inválido (422): o
que se confere é que nenhuma barreira de autenticação as fecha, sem gastar os limites por IP.

O cenário é o das análises (F06-06): dois dojos, A e B, um segundo kendoca em A, a luta sintética do ai-engine
analisada pelo trabalhador, um compartilhamento do kendoca com o professor e um menor de A com o responsável.
Contas, vídeos e dados são sintéticos.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import httpx
import pytest
import test_api_analises
from analises_sinteticas import PESOS_CENA
from fastapi.testclient import TestClient
from gateway_falso import ENDERECO
from gateway_falso import ligar as ligar_gateway
from matriz_autorizacao import MATRIZ, PERMITIDO, PERSONAS, documento
from poses_sinteticas import ndjson, quadro
from test_api_analises import LUTA, _pedir, _pose, _trabalhador
from test_api_compartilhamento import VIDEO, Luta, _conceder, _luta
from test_api_dojos import SENHA, V1, Mundo, Pessoa
from test_api_midia import Midia, _declarar, _enviar, _sessao
from test_api_privacidade import _menor_com_responsavel, _nova_janela

from senpai_backend.api import contrato
from senpai_backend.dojos.permissoes import DO_PAPEL
from senpai_backend.identidade import tokens
from senpai_backend.models.acesso import PERMISSIONS, SENSEI_ID
from senpai_backend.privacidade.termos import VERSAO, VERSAO_PREPARACAO

# As mesmas fixtures das análises.
mundo = test_api_analises.mundo
cen = test_api_analises.cen

DOCUMENTO = "docs/F06-matriz-autorizacao.md"
NEGACOES = (401, 403, 404)
# A exclusão de conta encerra a pessoa: fica por último, a do menor antes da própria.
TERMINAIS = (
    "POST /api/v1/responsaveis/menores/{menor_id}/exclusao",
    "POST /api/v1/me/exclusao",
)
TOKEN_FICTICIO = "t" * 43


def operacoes() -> list[str]:
    """As operações do OpenAPI, como `MÉTODO /caminho`, na ordem do documento."""
    caminhos = json.loads(contrato.gerar())["paths"]
    return [f"{metodo.upper()} {caminho}" for caminho, itens in caminhos.items() for metodo in itens]


def classificar(resposta: httpx.Response) -> str:
    if resposta.status_code >= 500:
        return f"erro-{resposta.status_code}"
    if resposta.status_code in NEGACOES:
        codigo: str = resposta.json()["codigo"]
        return codigo
    return PERMITIDO


# --- Cenário -----------------------------------------------------------------------------------------------------


@dataclass
class Ctx:
    m: Mundo
    cen: Midia
    pessoas: dict[str, Pessoa]
    menor: Pessoa
    luta: Luta
    sessao: str  # treino do kendoca, para as poses e os vídeos avulsos
    compartilhamento: str
    exportacao: str
    exportacao_menor: str
    codigos: dict[uuid.UUID, list[str]] = field(default_factory=dict)
    contador: itertools.count[int] = field(default_factory=itertools.count)

    @property
    def dojo(self) -> str:
        return self.cen.a.id

    @property
    def k(self) -> Pessoa:
        return self.pessoas["kendoca"]

    @property
    def responsavel(self) -> Pessoa:
        return self.pessoas["responsavel"]

    def novo(self) -> int:
        return next(self.contador)

    def codigo(self, pessoa: Pessoa) -> str:
        """Um código de recuperação da pessoa (o cenário não guarda o segredo do MFA); a anônima não tem."""
        if not self.codigos.get(pessoa.id):
            chaves = self.m.app.state.config.identidade.chaves
            self.codigos[pessoa.id] = tokens.novos_codigos(8)
            for codigo in self.codigos[pessoa.id]:
                self.m.sql(
                    "INSERT INTO app.codigo_recuperacao (usuario_id, codigo_hmac) "
                    "SELECT id, :h FROM app.usuario WHERE id = :u",
                    u=pessoa.id,
                    h=chaves.hmac(tokens.normalizar_codigo(codigo)),
                )
        return self.codigos[pessoa.id].pop()

    def pre_sessao(self, pessoa: Pessoa) -> TestClient:
        """Uma sessão nova da pessoa, à espera do MFA, num cliente novo; para a anônima, um cliente sem sessão."""
        c = self.m.cliente()
        if pessoa is not self.pessoas["anonimo"]:
            assert c.post(f"{V1}/auth/login", json={"email": pessoa.email, "senha": SENHA}).status_code == 200
        return c

    def outra_sessao(self, pessoa: Pessoa) -> TestClient:
        """Uma sessão completa a mais da pessoa, num cliente novo; para a anônima, um cliente sem sessão."""
        c = self.pre_sessao(pessoa)
        if pessoa is self.pessoas["anonimo"]:
            return c
        r = c.post(f"{V1}/auth/mfa/verificar", json={"codigo": self.codigo(pessoa)})
        assert r.status_code == 200, r.text
        return c

    def mesma_sessao(self, pessoa: Pessoa) -> TestClient:
        """Outro cliente com os mesmos cookies: o que a resposta gravar não muda o cliente da persona."""
        c = self.m.cliente()
        c.cookies = httpx.Cookies(pessoa.client.cookies)
        return c

    def conta_avulsa(self, situacao: str = "ativa") -> uuid.UUID:
        n = self.novo()
        [(usuario,)] = self.m.sql(
            "INSERT INTO app.usuario (email, nome, data_nascimento, situacao, email_confirmado_em) "
            "VALUES (:e, 'Avulsa', '1990-01-01', :s, now()) RETURNING id",
            e=f"avulsa{n}@example.org",
            s=situacao,
        )
        if situacao == "suspensa":
            self.m.sql("INSERT INTO app.suspensao (usuario_id, motivo) VALUES (:u, 'seguranca')", u=usuario)
        return uuid.UUID(str(usuario))

    def vinculo_avulso(self) -> str:
        usuario = self.conta_avulsa()
        [(vinculo,)] = self.m.sql(
            "INSERT INTO app.vinculo_dojo (usuario_id, dojo_id, papel, situacao) "
            "VALUES (:u, :d, 'kendoca', 'ativo') RETURNING id",
            u=usuario,
            d=self.dojo,
        )
        return str(vinculo)

    def video_declarado(self) -> dict[str, Any]:
        dados = VIDEO + self.novo().to_bytes(8, "big")
        # Uma sessão por vídeo: a sessão aceita poucos vídeos (F08-03, #211).
        sessao = _sessao(self.k, self.dojo, "luta")
        envio: dict[str, Any] = _declarar(self.k, self.dojo, sessao, dados, largura=320, altura=180)
        envio["dados"] = dados
        return envio

    def tarefa_pendente(self) -> str:
        sessao = _sessao(self.k, self.dojo, "luta")
        r = _pedir(self.k, self.dojo, sessao, {"pose_id": _pose(self.k, self.dojo, sessao)}, f"avulsa-{sessao}")
        assert r.status_code == 202, r.text
        tarefa: str = r.json()["id"]
        return tarefa


def _montar(cen: Midia) -> Ctx:
    m, a = cen.mundo, cen.a
    ligar_gateway(m.app)  # a fonte RTSP (F08-08b, #233) com o gateway falso
    m.app.state.config = replace(m.app.state.config, cliente_mobile=True)  # o celular na conta (F08-08f, #256)
    k = a.kendoca
    luta = _luta(cen)
    assert _conceder(k, a.id, a.professor, videos=True).status_code == 201
    compartilhamento = k.get(f"/dojos/{a.id}/compartilhamentos").json()[0]["id"]

    _nova_janela(m)
    responsavel = m.pessoa("responsavel")
    menor = _menor_com_responsavel(m, "menor", responsavel).pessoa
    m.convidar(a.gestor, a.id, menor, "kendoca")
    caminho = f"/responsaveis/menores/{menor.id}/dojos/{a.id}/consentimentos"
    assert responsavel.post(caminho, {"finalidade": "servico", "versao_termo": VERSAO}).status_code == 201

    exportacao = k.post("/me/exportacao", {}).json()["id"]
    exportacao_menor = responsavel.post(f"/responsaveis/menores/{menor.id}/exportacao", {}).json()["id"]
    trabalhador = _trabalhador(m)
    while trabalhador.executar_uma():
        pass

    anonimo = Pessoa(m.cliente(), uuid.uuid4(), "anonimo@example.org")
    pessoas = {
        "anonimo": anonimo,
        "sem_vinculo": cen.fora,
        "kendoca": k,
        "outro_kendoca": cen.kendoca2,
        "professor": a.professor,
        "gestor": a.gestor,
        "gestor_outro_dojo": cen.b.gestor,
        "admin": cen.admin,
        "responsavel": responsavel,
    }
    assert tuple(pessoas) == PERSONAS
    return Ctx(m, cen, pessoas, menor, luta, _sessao(k, a.id), compartilhamento, exportacao, exportacao_menor)


# --- Preparo de cada operação ------------------------------------------------------------------------------------


@dataclass
class Chamada:
    caminho: dict[str, str] = field(default_factory=dict)
    params: dict[str, str] | None = None
    json: Any = None
    content: bytes | None = None
    headers: dict[str, str] | None = None
    cliente: TestClient | None = None  # outro cliente da mesma pessoa
    depois: Callable[[httpx.Response], None] | None = None  # desfaz o que a chamada deixou, para a seguinte


Preparo = Callable[[Ctx, Pessoa], Chamada]
PREPAROS: dict[str, Preparo] = {}


def preparo(*chaves: str) -> Callable[[Preparo], Preparo]:
    def registrar(funcao: Preparo) -> Preparo:
        for chave in chaves:
            assert chave not in PREPAROS, chave
            PREPAROS[chave] = funcao
        return funcao

    return registrar


def _simples(**caminho: Callable[[Ctx], str]) -> Preparo:
    return lambda ctx, _: Chamada({nome: valor(ctx) for nome, valor in caminho.items()})


def _com_corpo(corpo: Callable[[Ctx], Any], **caminho: Callable[[Ctx], str]) -> Preparo:
    return lambda ctx, _: Chamada({nome: valor(ctx) for nome, valor in caminho.items()}, json=corpo(ctx))


def _dojo(ctx: Ctx) -> str:
    return ctx.dojo


def _menor(ctx: Ctx) -> str:
    return str(ctx.menor.id)


def _sessao_luta(ctx: Ctx) -> str:
    return ctx.luta.sessao


def _evento(ctx: Ctx) -> str:
    evento: str = ctx.luta.eventos[0]["id"]
    return evento


def _kendoca(ctx: Ctx) -> str:
    return str(ctx.k.id)


# Sem barreira de autenticação: um corpo inválido basta, e não gasta os limites por IP nem cria contas.
for _chave in (
    "POST /api/v1/auth/cadastro",
    "POST /api/v1/auth/email/confirmar",
    "POST /api/v1/auth/login",
    "POST /api/v1/auth/recuperacao",
    "POST /api/v1/auth/recuperacao/concluir",
    "POST /api/v1/auth/exclusao/cancelar",
):
    PREPAROS[_chave] = lambda ctx, pessoa: Chamada(json={}, cliente=ctx.mesma_sessao(pessoa))

preparo("GET /api/v1/health", "GET /api/v1/ready", "GET /api/v1/termos")(_simples())
preparo("GET /api/v1/auth/sessoes", "GET /api/v1/me")(_simples())
preparo(
    "GET /api/v1/admin/dojos",
    "GET /api/v1/admin/contas",
    "GET /api/v1/admin/auditoria",
    "GET /api/v1/admin/perfis",
    "GET /api/v1/admin/configuracoes",
)(_simples())
preparo("GET /api/v1/me/exportacoes", "GET /api/v1/responsaveis/menores")(_simples())


# As rotas do MFA só aceitam a sessão à espera dele: cada chamada abre uma, com login.
@preparo("POST /api/v1/auth/mfa/configurar")
def _mfa_configurar(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    return Chamada(cliente=ctx.pre_sessao(pessoa))


@preparo("POST /api/v1/auth/mfa/ativar", "POST /api/v1/auth/mfa/verificar")
def _mfa_codigo(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    return Chamada(json={"codigo": "000000"}, cliente=ctx.pre_sessao(pessoa))


@preparo("POST /api/v1/auth/logout")
def _logout(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    return Chamada(cliente=ctx.outra_sessao(pessoa))


@preparo("DELETE /api/v1/auth/sessoes/{sessao_id}")
def _encerrar_sessao(ctx: Ctx, _: Pessoa) -> Chamada:
    """Uma sessão a mais do kendoca, criada só para a chamada."""
    extra = ctx.outra_sessao(ctx.k)
    [atual] = [s for s in extra.get(f"{V1}/auth/sessoes").json() if s["atual"]]
    return Chamada({"sessao_id": atual["id"]})


preparo("PATCH /api/v1/me")(_com_corpo(lambda _: {}))


@preparo("POST /api/v1/dojos")
def _criar_dojo(ctx: Ctx, _: Pessoa) -> Chamada:
    n = ctx.novo()
    return Chamada(json={"nome": f"Dojo avulso {n}", "gestor_email": f"gestor-avulso{n}@example.org"})


preparo(
    "GET /api/v1/dojos/{dojo_id}",
    "GET /api/v1/dojos/{dojo_id}/convites",
    "GET /api/v1/dojos/{dojo_id}/perfis",
    "GET /api/v1/dojos/{dojo_id}/membros",
    "GET /api/v1/dojos/{dojo_id}/contas",
    "GET /api/v1/dojos/{dojo_id}/sessoes",
    "GET /api/v1/dojos/{dojo_id}/historico",
    "GET /api/v1/dojos/{dojo_id}/compartilhamentos",
    "GET /api/v1/dojos/{dojo_id}/compartilhamentos/recebidos",
    "GET /api/v1/dojos/{dojo_id}/revisoes/recebidas",
    "GET /api/v1/dojos/{dojo_id}/atividades",
    "GET /api/v1/dojos/{dojo_id}/metas",
    "GET /api/v1/dojos/{dojo_id}/pareceres",
    "GET /api/v1/dojos/{dojo_id}/consentimentos",
)(_simples(dojo_id=_dojo))
preparo("PATCH /api/v1/dojos/{dojo_id}")(_com_corpo(lambda _: {"nome": "Dojo a"}, dojo_id=_dojo))
preparo("POST /api/v1/dojos/{dojo_id}/sessoes")(_com_corpo(lambda _: {"tipo": "treino"}, dojo_id=_dojo))
preparo("POST /api/v1/dojos/{dojo_id}/atividades")(_com_corpo(lambda _: {"titulo": "Keiko"}, dojo_id=_dojo))
preparo("POST /api/v1/dojos/{dojo_id}/compartilhamentos")(
    _com_corpo(lambda ctx: {"destinatario_email": ctx.cen.a.professor.email}, dojo_id=_dojo)
)
preparo("POST /api/v1/dojos/{dojo_id}/consentimentos")(
    _com_corpo(lambda _: {"finalidade": "servico", "versao_termo": VERSAO}, dojo_id=_dojo)
)
preparo("POST /api/v1/dojos/{dojo_id}/kendocas/{kendoca_id}/metas")(
    _com_corpo(lambda _: {"titulo": "Men mais rápido"}, dojo_id=_dojo, kendoca_id=_kendoca)
)
preparo("POST /api/v1/dojos/{dojo_id}/kendocas/{kendoca_id}/pareceres")(
    _com_corpo(lambda _: {"tipo": "feedback", "texto": "Boa postura"}, dojo_id=_dojo, kendoca_id=_kendoca)
)
preparo("GET /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}")(_simples(dojo_id=_dojo, sessao_id=_sessao_luta))
preparo("PATCH /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}")(
    _com_corpo(lambda _: {"lado": "AKA"}, dojo_id=_dojo, sessao_id=_sessao_luta)
)
preparo("GET /api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}")(_simples(dojo_id=_dojo, tarefa_id=lambda c: c.luta.tarefa))
preparo(
    "GET /api/v1/dojos/{dojo_id}/analises/{analise_id}",
    "GET /api/v1/dojos/{dojo_id}/analises/{analise_id}/eventos",
)(_simples(dojo_id=_dojo, analise_id=lambda c: c.luta.analise))
preparo("GET /api/v1/dojos/{dojo_id}/eventos/{evento_id}/revisoes")(_simples(dojo_id=_dojo, evento_id=_evento))
preparo("POST /api/v1/dojos/{dojo_id}/eventos/{evento_id}/revisoes")(
    _com_corpo(lambda _: {"decisao": "confirma"}, dojo_id=_dojo, evento_id=_evento)
)
preparo("PATCH /api/v1/dojos/{dojo_id}/videos/{video_id}")(
    _com_corpo(lambda _: {"deslocamento_ms": 100}, dojo_id=_dojo, video_id=lambda c: str(c.luta.video))
)
preparo("GET /api/v1/dojos/{dojo_id}/videos/{video_id}/url")(
    _simples(dojo_id=_dojo, video_id=lambda c: str(c.luta.video))
)
preparo("GET /api/v1/dojos/{dojo_id}/poses/{pose_id}/url")(_simples(dojo_id=_dojo, pose_id=lambda c: c.luta.pose))
preparo("POST /api/v1/me/exportacao", "POST /api/v1/responsaveis/menores/{menor_id}/exportacao")(
    _com_corpo(lambda _: {}, menor_id=_menor)
)
preparo("GET /api/v1/me/exportacoes/{exportacao_id}/url")(_simples(exportacao_id=lambda c: c.exportacao))
preparo(
    "GET /api/v1/responsaveis/menores/{menor_id}",
    "GET /api/v1/responsaveis/menores/{menor_id}/exportacoes",
)(_simples(menor_id=_menor))
preparo("GET /api/v1/responsaveis/menores/{menor_id}/exportacoes/{exportacao_id}/url")(
    _simples(menor_id=_menor, exportacao_id=lambda c: c.exportacao_menor)
)
preparo("POST /api/v1/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos")(
    _com_corpo(lambda _: {"finalidade": "servico", "versao_termo": VERSAO}, menor_id=_menor, dojo_id=_dojo)
)
preparo("POST /api/v1/convites/aceitar", "POST /api/v1/responsaveis/confirmar")(
    _com_corpo(lambda _: {"token": TOKEN_FICTICIO})
)


@preparo("POST /api/v1/dojos/{dojo_id}/convites")
def _convidar(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"dojo_id": ctx.dojo}, json={"email": f"convidado{ctx.novo()}@example.org", "papel": "kendoca"})


@preparo("DELETE /api/v1/dojos/{dojo_id}/convites/{convite_id}")
def _revogar_convite(ctx: Ctx, _: Pessoa) -> Chamada:
    g = ctx.cen.a.gestor
    r = g.post(f"/dojos/{ctx.dojo}/convites", {"email": f"revogado{ctx.novo()}@example.org", "papel": "kendoca"})
    assert r.status_code == 202, r.text
    return Chamada({"dojo_id": ctx.dojo, "convite_id": r.json()["id"]})


@preparo("PUT /api/v1/dojos/{dojo_id}/membros/{usuario_id}/graduacao")
def _graduar(ctx: Ctx, _: Pessoa) -> Chamada:
    usuario = ctx.m.sql("SELECT usuario_id FROM app.vinculo_dojo WHERE id = :v", v=ctx.vinculo_avulso())[0][0]
    return Chamada({"dojo_id": ctx.dojo, "usuario_id": str(usuario)}, json={"graduacao": "dan1"})


@preparo("PATCH /api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}")
def _trocar_papel(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"dojo_id": ctx.dojo, "vinculo_id": ctx.vinculo_avulso()}, json={"papel": "professor"})


@preparo("DELETE /api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}")
def _encerrar_vinculo(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"dojo_id": ctx.dojo, "vinculo_id": ctx.vinculo_avulso()})


@preparo("POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/videos")
def _declarar_video(ctx: Ctx, _: Pessoa) -> Chamada:
    dados = VIDEO + ctx.novo().to_bytes(8, "big")
    corpo = {
        "sha256": hashlib.sha256(dados).hexdigest(),
        "tamanho_bytes": len(dados),
        "tipo_midia": "video/mp4",
        "largura": 320,
        "altura": 180,
        "fps": 29.97,
        "declaracao_terceiros": VERSAO,
    }
    return Chamada({"dojo_id": ctx.dojo, "sessao_id": ctx.sessao}, json=corpo)


@preparo("POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/poses")
def _enviar_poses(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada(
        {"dojo_id": ctx.dojo, "sessao_id": ctx.sessao}, content=LUTA, headers={"Content-Type": "application/x-ndjson"}
    )


def _transmissao(ctx: Ctx) -> str:
    """Uma transmissão aberta do kendoca, numa sessão nova: o limite é de 4 abertas por sessão (F08-06a, #223)."""
    sessao = ctx.k.post(f"/dojos/{ctx.dojo}/sessoes", {"tipo": "luta"}).json()["id"]
    r = ctx.k.post(f"/dojos/{ctx.dojo}/sessoes/{sessao}/transmissoes")
    assert r.status_code == 201, r.text
    transmissao: str = r.json()["id"]
    return transmissao


@preparo("POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/transmissoes")
def _abrir_transmissao(ctx: Ctx, _: Pessoa) -> Chamada:
    sessao = ctx.k.post(f"/dojos/{ctx.dojo}/sessoes", {"tipo": "luta"}).json()["id"]
    return Chamada({"dojo_id": ctx.dojo, "sessao_id": sessao})


preparo(
    "GET /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}",
    "POST /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/cancelar",
    "DELETE /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp",
)(_simples(dojo_id=_dojo, transmissao_id=_transmissao))
preparo("PUT /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp")(
    _com_corpo(lambda _: {"endereco": ENDERECO}, dojo_id=_dojo, transmissao_id=_transmissao)
)


# Celular na conta (F08-08f, #256): o cabeçalho do app; o modo móvel é ligado junto do gateway.
_CELULAR = {"nome": "Celular", "estado": "pronta", "ip": "192.168.50.10", "porta": 8554}
_CAMERA = "22222222-2222-4222-8222-222222222222"
_DO_APP = {"X-Senpai-Cliente": "senpai-mobile"}
preparo("GET /api/v1/me/cameras", "GET /api/v1/me/celulares")(_simples())
preparo("POST /api/v1/me/celulares")(lambda _, __: Chamada(json={}, headers=_DO_APP))


@preparo("POST /api/v1/auth/mfa/celular/desafio", "POST /api/v1/auth/mfa/celular/verificar")
def _mfa_celular(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    corpo = {"celular_id": _CAMERA, "assinatura": "AAAA"}
    return Chamada(json=corpo, cliente=ctx.pre_sessao(pessoa), headers=_DO_APP)


@preparo("DELETE /api/v1/me/celulares/{celular_id}")
def _remover_celular(ctx: Ctx, _: Pessoa) -> Chamada:
    [(celular,)] = ctx.m.sql(
        "INSERT INTO app.celular_confiavel (usuario_id, nome, chave_publica, expira_em) "
        "VALUES (:u, 'x', decode(repeat('00', 91), 'hex'), now() + interval '10 years') RETURNING id",
        u=ctx.k.id,
    )
    return Chamada({"celular_id": celular})


preparo("PUT /api/v1/me/cameras/{camera_id}", "DELETE /api/v1/me/cameras/{camera_id}")(
    lambda _, __: Chamada({"camera_id": _CAMERA}, json=_CELULAR, headers={"X-Senpai-Cliente": "senpai-mobile"})
)


@preparo("POST /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp/token")
def _renovar_token_fonte(ctx: Ctx, _: Pessoa) -> Chamada:
    """Uma transmissão nova, com a fonte já posta pelo titular (F08-08b, #233)."""
    transmissao = _transmissao(ctx)
    r = ctx.k.client.put(f"{V1}/dojos/{ctx.dojo}/transmissoes/{transmissao}/fonte-rtsp", json={"endereco": ENDERECO})
    assert r.status_code == 200, r.text
    return Chamada({"dojo_id": ctx.dojo, "transmissao_id": transmissao})


@preparo("POST /api/v1/dojos/{dojo_id}/videos/{video_id}/concluir")
def _concluir_video(ctx: Ctx, _: Pessoa) -> Chamada:
    envio = ctx.video_declarado()
    assert _enviar(ctx.k, envio["envio"]["url"], envio["dados"]).status_code == 204
    return Chamada({"dojo_id": ctx.dojo, "video_id": envio["video"]["id"]})


@preparo("DELETE /api/v1/dojos/{dojo_id}/videos/{video_id}")
def _apagar_video(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"dojo_id": ctx.dojo, "video_id": ctx.video_declarado()["video"]["id"]})


def _token(url: str) -> str:
    return url.rsplit("/", 1)[1].split("?", 1)[0]


@preparo("PUT /api/v1/objetos/{token}")
def _enviar_objeto(ctx: Ctx, _: Pessoa) -> Chamada:
    """A URL temporária é a credencial (F06-05): quem a tem envia, com ou sem sessão."""
    envio = ctx.video_declarado()
    return Chamada(
        {"token": _token(envio["envio"]["url"])}, content=envio["dados"], headers={"Content-Type": "video/mp4"}
    )


@preparo("GET /api/v1/objetos/{token}")
def _baixar_objeto(ctx: Ctx, _: Pessoa) -> Chamada:
    """A URL temporária é a credencial (F06-05): quem a tem baixa, com ou sem sessão."""
    r = ctx.k.get(f"/dojos/{ctx.dojo}/videos/{ctx.luta.video}/url")
    assert r.status_code == 200, r.text
    return Chamada({"token": _token(r.json()["url"])})


def _cancelar_se_aberta(ctx: Ctx) -> Callable[[httpx.Response], None]:
    """A fila aceita três tarefas abertas por pessoa: o que a chamada deixou aberto, o kendoca cancela."""

    def cancelar(_: httpx.Response) -> None:
        for (tarefa,) in ctx.m.sql(
            "SELECT id FROM app.tarefa WHERE solicitante_id = :u AND situacao = 'pendente' AND tipo = 'analise'",
            u=ctx.k.id,
        ):
            assert ctx.k.post(f"/dojos/{ctx.dojo}/tarefas/{tarefa}/cancelar").status_code == 200

    return cancelar


@preparo("POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/analises")
def _pedir_analise(ctx: Ctx, _: Pessoa) -> Chamada:
    sessao = _sessao(ctx.k, ctx.dojo, "luta")
    pose = _pose(ctx.k, ctx.dojo, sessao)
    return Chamada(
        {"dojo_id": ctx.dojo, "sessao_id": sessao},
        json={"pose_id": pose},
        headers={"Idempotency-Key": f"autorizacao-{ctx.novo()}"},
        depois=_cancelar_se_aberta(ctx),
    )


@preparo("POST /api/v1/dojos/{dojo_id}/analises/{analise_id}/correcoes")
def _corrigir_lados(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada(
        {"dojo_id": ctx.dojo, "analise_id": ctx.luta.analise},
        json={"tipo": "inverter_aka_shiro"},
        headers={"Idempotency-Key": f"autorizacao-{ctx.novo()}"},
        depois=_cancelar_se_aberta(ctx),
    )


@preparo("POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/analise-fundida")
def _pedir_fusao(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada(
        {"dojo_id": ctx.dojo, "sessao_id": ctx.luta.sessao},
        json={},
        headers={"Idempotency-Key": f"autorizacao-{ctx.novo()}"},
        depois=_cancelar_se_aberta(ctx),
    )


@preparo("POST /api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}/cancelar")
def _cancelar_tarefa(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"dojo_id": ctx.dojo, "tarefa_id": ctx.tarefa_pendente()}, depois=_cancelar_se_aberta(ctx))


@preparo("DELETE /api/v1/dojos/{dojo_id}/compartilhamentos/{compartilhamento_id}")
def _revogar_compartilhamento(ctx: Ctx, _: Pessoa) -> Chamada:
    """Um compartilhamento do kendoca com o gestor, só para a chamada; revogado depois, se ficou."""
    g = ctx.cen.a.gestor
    r = _conceder(ctx.k, ctx.dojo, g)
    assert r.status_code == 201, r.text
    caminho = f"/dojos/{ctx.dojo}/compartilhamentos/{r.json()['id']}"

    def revogar(resposta: httpx.Response) -> None:
        if resposta.status_code != 204:
            assert ctx.k.delete(caminho).status_code == 204

    return Chamada({"dojo_id": ctx.dojo, "compartilhamento_id": r.json()["id"]}, depois=revogar)


@preparo("DELETE /api/v1/dojos/{dojo_id}/atividades/{atividade_id}")
def _cancelar_atividade(ctx: Ctx, _: Pessoa) -> Chamada:
    r = ctx.cen.a.professor.post(f"/dojos/{ctx.dojo}/atividades", {"titulo": f"Avulsa {ctx.novo()}"})
    assert r.status_code == 201, r.text
    return Chamada({"dojo_id": ctx.dojo, "atividade_id": r.json()["id"]})


@preparo("PATCH /api/v1/dojos/{dojo_id}/metas/{meta_id}")
def _encerrar_meta(ctx: Ctx, _: Pessoa) -> Chamada:
    r = ctx.cen.a.professor.post(f"/dojos/{ctx.dojo}/kendocas/{ctx.k.id}/metas", {"titulo": f"Meta {ctx.novo()}"})
    assert r.status_code == 201, r.text
    return Chamada({"dojo_id": ctx.dojo, "meta_id": r.json()["id"]}, json={"situacao": "concluida"})


def _consentimento_treino(quem: Pessoa, caminho: str) -> tuple[str, Callable[[httpx.Response], None]]:
    """Um consentimento de treino novo; revogado depois, se a chamada não revogou."""
    r = quem.post(caminho, {"finalidade": "treino", "versao_termo": VERSAO})
    assert r.status_code == 201, r.text
    consentimento: str = r.json()["id"]

    def revogar(resposta: httpx.Response) -> None:
        if resposta.status_code != 204:
            assert quem.delete(f"{caminho}/{consentimento}").status_code == 204

    return consentimento, revogar


@preparo("DELETE /api/v1/dojos/{dojo_id}/consentimentos/{consentimento_id}")
def _revogar_consentimento(ctx: Ctx, _: Pessoa) -> Chamada:
    consentimento, revogar = _consentimento_treino(ctx.k, f"/dojos/{ctx.dojo}/consentimentos")
    return Chamada({"dojo_id": ctx.dojo, "consentimento_id": consentimento}, depois=revogar)


@preparo("DELETE /api/v1/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos/{consentimento_id}")
def _revogar_consentimento_do_menor(ctx: Ctx, _: Pessoa) -> Chamada:
    caminho = f"/responsaveis/menores/{ctx.menor.id}/dojos/{ctx.dojo}/consentimentos"
    consentimento, revogar = _consentimento_treino(ctx.responsavel, caminho)
    return Chamada(
        {"menor_id": str(ctx.menor.id), "dojo_id": ctx.dojo, "consentimento_id": consentimento}, depois=revogar
    )


# Preparação física do app (A2, Senpai_Mobile_Android#2).
_PESSOAL = {"finalidade": "preparacao-ia", "versao_termo": VERSAO_PREPARACAO}
_BACKUP = {"documento": {"formato": "senpai.treino", "schemaVersion": 1}}
preparo("GET /api/v1/me/consentimentos")(_simples())
preparo("POST /api/v1/me/consentimentos")(_com_corpo(lambda _: _PESSOAL))


@preparo("DELETE /api/v1/me/consentimentos/{consentimento_id}")
def _revogar_pessoal(ctx: Ctx, _: Pessoa) -> Chamada:
    """O consentimento pessoal vigente do kendoca (novo, se a chamada anterior o revogou)."""
    r = ctx.k.post("/me/consentimentos", _PESSOAL)
    assert r.status_code in (200, 201), r.text
    return Chamada({"consentimento_id": r.json()["id"]})


@preparo("GET /api/v1/me/preparacao/backup/versao", "GET /api/v1/me/preparacao/backup")
def _com_backup(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    """A persona grava o próprio backup antes; a anônima não tem sessão para isso."""
    if pessoa is not ctx.pessoas["anonimo"]:
        r = pessoa.client.put(f"{V1}/me/preparacao/backup", json=_BACKUP, headers={"If-None-Match": "*"})
        assert r.status_code in (201, 412), r.text
    return Chamada()


preparo("PUT /api/v1/me/preparacao/backup")(lambda ctx, _: Chamada(json=_BACKUP, headers={"If-None-Match": "*"}))


# IA da preparação física (A3 + A4, Senpai_Mobile_Android#3), com o provedor `falso`.
_JPEG = b"\xff\xd8\xff\xe0" + bytes(64)
_CATALOGO = [{"id": "a", "nome": "Agachamento", "categoria": "membrosInferiores", "medida": "repeticoes"}]
_PEDIDO_FICHA = {"versao": 1, "pedido": "Força", "perfil": {}, "catalogo": _CATALOGO}


def _autorizar_ia(ctx: Ctx, pessoa: Pessoa) -> None:
    """IA ligada, fila de IA livre (as tarefas abertas são canceladas) e o consentimento da persona."""
    ctx.m.app.state.config = replace(ctx.m.app.state.config, llm_provedor="falso")
    ctx.m.sql(
        "UPDATE app.tarefa SET situacao = 'cancelada', concluida_em = now() "
        "WHERE tipo IN ('ia-ficha', 'ia-leitura') AND situacao = 'pendente'"
    )
    if pessoa is not ctx.pessoas["anonimo"]:
        r = pessoa.post("/me/consentimentos", _PESSOAL)
        assert r.status_code in (200, 201), r.text


def _foto_do_kendoca(ctx: Ctx, enviar: bool) -> str:
    _autorizar_ia(ctx, ctx.k)
    dados = _JPEG + ctx.novo().to_bytes(8, "big")
    corpo = {"sha256": hashlib.sha256(dados).hexdigest(), "tamanho_bytes": len(dados), "tipo_midia": "image/jpeg"}
    r = ctx.k.post("/me/preparacao/fotos", corpo)
    assert r.status_code == 201, r.text
    foto: str = r.json()["foto"]["id"]
    if enviar:
        envio = r.json()["envio"]["url"]
        assert ctx.k.client.put(envio, content=dados, headers={"Content-Type": "image/jpeg"}).status_code == 204
        assert ctx.k.post(f"/me/preparacao/fotos/{foto}/concluir").status_code == 200
    return foto


@preparo("POST /api/v1/me/preparacao/fotos")
def _declarar_foto(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    _autorizar_ia(ctx, pessoa)
    corpo = {"sha256": hashlib.sha256(_JPEG).hexdigest(), "tamanho_bytes": len(_JPEG), "tipo_midia": "image/jpeg"}
    return Chamada(json=corpo)


preparo("POST /api/v1/me/preparacao/fotos/{foto_id}/concluir")(
    lambda ctx, _: Chamada({"foto_id": _foto_do_kendoca(ctx, enviar=False)})
)


@preparo("POST /api/v1/me/preparacao/ia/fichas")
def _pedir_ficha(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    _autorizar_ia(ctx, pessoa)
    return Chamada(json=_PEDIDO_FICHA, headers={"Idempotency-Key": f"ia-{ctx.novo()}"})


@preparo("POST /api/v1/me/preparacao/ia/leituras")
def _pedir_leitura(ctx: Ctx, _: Pessoa) -> Chamada:
    corpo = {"versao": 1, "foto_id": _foto_do_kendoca(ctx, enviar=True), "catalogo": _CATALOGO}
    return Chamada(json=corpo, headers={"Idempotency-Key": f"ia-{ctx.novo()}"})


@preparo("GET /api/v1/me/tarefas/{tarefa_id}", "POST /api/v1/me/tarefas/{tarefa_id}/cancelar")
def _tarefa_ia(ctx: Ctx, _: Pessoa) -> Chamada:
    _autorizar_ia(ctx, ctx.k)
    headers = {"Idempotency-Key": f"ia-{ctx.novo()}"}
    r = ctx.k.client.post(f"{V1}/me/preparacao/ia/fichas", json=_PEDIDO_FICHA, headers=headers)
    assert r.status_code == 202, r.text
    return Chamada({"tarefa_id": r.json()["id"]})


@preparo("POST /api/v1/me/exclusao")
def _excluir_conta(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    codigo = TOKEN_FICTICIO if pessoa is ctx.pessoas["anonimo"] else ctx.codigo(pessoa)
    return Chamada(json={"senha": SENHA, "codigo": codigo})


@preparo("POST /api/v1/responsaveis/menores/{menor_id}/exclusao")
def _excluir_menor(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    codigo = TOKEN_FICTICIO if pessoa is ctx.pessoas["anonimo"] else ctx.codigo(pessoa)
    return Chamada({"menor_id": str(ctx.menor.id)}, json={"senha": SENHA, "codigo": codigo})


@preparo("POST /api/v1/me/mfa/reiniciar")
def _reiniciar_mfa(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    """Numa sessão a mais, com um código de recuperação; depois, o MFA e as sessões da persona voltam."""
    if pessoa is ctx.pessoas["anonimo"]:
        return Chamada(json={"senha": SENHA, "codigo": TOKEN_FICTICIO})
    cliente = ctx.outra_sessao(pessoa)
    codigo = ctx.codigo(pessoa)
    [mfa] = ctx.m.sql(
        "SELECT mfa_segredo_cifrado, mfa_ativado_em, mfa_ultimo_passo FROM app.credencial WHERE usuario_id = :u",
        u=pessoa.id,
    )
    abertas = [
        s
        for (s,) in ctx.m.sql(
            "SELECT id FROM app.sessao_usuario WHERE usuario_id = :u AND revogada_em IS NULL", u=pessoa.id
        )
    ]

    def restaurar(resposta: httpx.Response) -> None:
        if resposta.status_code != 204:
            return
        ctx.m.sql(
            "UPDATE app.credencial SET mfa_segredo_cifrado = :s, mfa_ativado_em = :a, mfa_ultimo_passo = :p "
            "WHERE usuario_id = :u",
            s=mfa[0],
            a=mfa[1],
            p=mfa[2],
            u=pessoa.id,
        )
        ctx.m.sql("UPDATE app.sessao_usuario SET revogada_em = NULL WHERE id = ANY(:ids)", ids=abertas)
        ctx.codigos.pop(pessoa.id, None)  # o reinício apagou os códigos de recuperação

    return Chamada(json={"senha": SENHA, "codigo": codigo}, cliente=cliente, depois=restaurar)


@preparo("POST /api/v1/admin/usuarios/{usuario_id}/mfa/reiniciar")
def _reiniciar_mfa_de_outro(ctx: Ctx, _: Pessoa) -> Chamada:
    usuario = ctx.conta_avulsa()
    ctx.m.sql(
        "INSERT INTO app.credencial (usuario_id, senha_hash, mfa_segredo_cifrado, mfa_ativado_em) "
        "VALUES (:u, 'sem-senha', '\\x00', now())",
        u=usuario,
    )
    return Chamada({"usuario_id": str(usuario)})


@preparo("POST /api/v1/admin/usuarios/{usuario_id}/suspender")
def _suspender(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"usuario_id": str(ctx.conta_avulsa())}, json={"motivo": "seguranca"})


@preparo("POST /api/v1/admin/usuarios/{usuario_id}/reativar")
def _reativar(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"usuario_id": str(ctx.conta_avulsa("suspensa"))})


@preparo("PUT /api/v1/admin/perfis/{perfil_id}/permissoes/{permissao}")
def _permissao(ctx: Ctx, _: Pessoa) -> Chamada:
    # Já está ligada: a chamada passa e nada muda para as outras linhas da matriz.
    return Chamada({"perfil_id": str(SENSEI_ID), "permissao": "convidar"}, json={"ligada": True})


@preparo("PUT /api/v1/admin/configuracoes")
def _mudar_configuracoes(ctx: Ctx, pessoa: Pessoa) -> Chamada:
    codigo = TOKEN_FICTICIO if pessoa is ctx.pessoas["anonimo"] else ctx.codigo(pessoa)
    return Chamada(json={"validade_mfa_h": 24, "senha": SENHA, "codigo": codigo})


def _perfil_criado(ctx: Ctx) -> dict[str, str]:
    [(perfil,)] = ctx.m.sql(
        "INSERT INTO app.perfil_acesso (nome, papel_base) VALUES (:n, 'professor') RETURNING id", n=f"P{ctx.novo()}"
    )
    return {"perfil_id": str(perfil)}


preparo("POST /api/v1/admin/perfis")(
    lambda ctx, _: Chamada(json={"nome": f"Novo {ctx.novo()}", "papel_base": "professor", "permissoes": []})
)
preparo("PATCH /api/v1/admin/perfis/{perfil_id}")(
    lambda ctx, _: Chamada(_perfil_criado(ctx), json={"nome": f"Outro {ctx.novo()}"})
)
preparo("DELETE /api/v1/admin/perfis/{perfil_id}")(lambda ctx, _: Chamada(_perfil_criado(ctx)))


# Laboratório de IA (F09-02, #278).
_LAB = "/api/v1/admin/laboratorio"
_LICENCA = {
    "permite_treino": True,
    "permite_comercial": True,
    "vale_de": "2026-01-01",
    "sem_menores": True,
    "filmados_autorizaram": True,
    "referencia": "pasta fictícia",
}


def _fonte_lab(ctx: Ctx) -> str:
    [(fonte,)] = ctx.m.sql(
        "INSERT INTO app.lab_fonte (tipo, nome, criada_por) VALUES ('propria', 'Fonte', :u) RETURNING id",
        u=ctx.conta_avulsa(),
    )
    return str(fonte)


def _video_lab(ctx: Ctx) -> dict[str, Any]:
    sha = hashlib.sha256(f"lab{ctx.novo()}".encode()).hexdigest()
    return {"fonte_id": _fonte_lab(ctx), "sha256": sha, "tamanho_bytes": 1, "finalidade": "treino"}


preparo(f"GET {_LAB}/fontes", f"GET {_LAB}/videos", f"GET {_LAB}/manifesto")(_simples())
preparo(f"POST {_LAB}/fontes")(lambda ctx, _: Chamada(json={"tipo": "propria", "nome": "Fonte"}))
preparo(f"PUT {_LAB}/fontes/{{fonte_id}}")(
    lambda ctx, _: Chamada({"fonte_id": _fonte_lab(ctx)}, json={"nome": "Outro", "endereco": None})
)
preparo(f"DELETE {_LAB}/fontes/{{fonte_id}}")(lambda ctx, _: Chamada({"fonte_id": _fonte_lab(ctx)}))
preparo(f"GET {_LAB}/fontes/{{fonte_id}}/licencas")(lambda ctx, _: Chamada({"fonte_id": _fonte_lab(ctx)}))
preparo(f"POST {_LAB}/fontes/{{fonte_id}}/licencas")(
    lambda ctx, _: Chamada({"fonte_id": _fonte_lab(ctx)}, json=_LICENCA)
)
preparo(f"POST {_LAB}/videos")(lambda ctx, _: Chamada(json=_video_lab(ctx)))


def _nova_licenca(ctx: Ctx, fonte: str) -> str:
    [(licenca,)] = ctx.m.sql(
        "INSERT INTO app.lab_licenca (fonte_id, permite_treino, permite_comercial, vale_de, sem_menores, "
        "filmados_autorizaram, referencia, criada_por) "
        "VALUES (:f, true, true, '2026-01-01', true, true, 'x', :u) RETURNING id",
        f=fonte,
        u=ctx.conta_avulsa(),
    )
    return str(licenca)


@preparo(f"POST {_LAB}/licencas/{{licenca_id}}/aplicar", f"POST {_LAB}/licencas/{{licenca_id}}/retirar")
def _licenca_lab(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"licenca_id": _nova_licenca(ctx, _fonte_lab(ctx))})


def _novo_video(ctx: Ctx, *, licenciado: bool = False) -> str:
    dados = _video_lab(ctx)
    [(video,)] = ctx.m.sql(
        "INSERT INTO app.lab_video (fonte_id, licenca_id, sha256, tamanho_bytes, finalidade, criado_por) "
        "VALUES (:fonte_id, :l, :sha256, :tamanho_bytes, :finalidade, :u) RETURNING id",
        l=_nova_licenca(ctx, dados["fonte_id"]) if licenciado else None,
        u=ctx.conta_avulsa(),
        **dados,
    )
    return str(video)


@preparo(
    f"POST {_LAB}/videos/{{video_id}}/retirar",
    f"POST {_LAB}/videos/{{video_id}}/liberar",
    f"DELETE {_LAB}/videos/{{video_id}}/nao-serve",
)
def _video_do_lab(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"video_id": _novo_video(ctx)})


# Extração das poses (F09-03, #299).
preparo(f"POST {_LAB}/videos/procurar")(lambda ctx, _: Chamada(json={"sha256": ["0" * 64]}))
preparo(f"PUT {_LAB}/videos/{{video_id}}/nao-serve")(
    lambda ctx, _: Chamada({"video_id": _novo_video(ctx)}, json={"motivo": "outro"})
)
preparo(f"POST {_LAB}/videos/{{video_id}}/extracao")(lambda ctx, _: Chamada({"video_id": _novo_video(ctx)}, json={}))


def _nova_extracao(ctx: Ctx, video: str) -> dict[str, str]:
    [(extracao,)] = ctx.m.sql(
        "INSERT INTO app.lab_extracao (video_id, iniciada_por, atualizada_em) VALUES (:v, :u, now()) RETURNING id",
        v=video,
        u=ctx.conta_avulsa(),
    )
    return {"extracao_id": str(extracao)}


@preparo(f"PUT {_LAB}/extracoes/{{extracao_id}}/pedacos/{{numero}}")
def _pedaco_lab(ctx: Ctx, _: Pessoa) -> Chamada:
    video = _novo_video(ctx, licenciado=True)
    return Chamada(
        _nova_extracao(ctx, video) | {"numero": "0"},
        content=ndjson([quadro(0, pesos=PESOS_CENA, source_id=video)]),
        headers={"Content-Type": "application/x-ndjson"},
    )


preparo(f"POST {_LAB}/extracoes/{{extracao_id}}/concluir")(
    lambda ctx, _: Chamada(_nova_extracao(ctx, _novo_video(ctx, licenciado=True)), json={"pedacos": 0})
)
preparo(f"POST {_LAB}/extracoes/{{extracao_id}}/arquivo-ilegivel", f"POST {_LAB}/extracoes/{{extracao_id}}/cancelar")(
    lambda ctx, _: Chamada(_nova_extracao(ctx, _novo_video(ctx)))
)


# Lutadores marcados e golpes sugeridos (F09 entrega 3, #310).
preparo(f"GET {_LAB}/acompanhamentos")(_simples())
preparo(
    f"GET {_LAB}/extracoes/{{extracao_id}}/quadros",
    f"POST {_LAB}/extracoes/{{extracao_id}}/acompanhar",
    f"POST {_LAB}/extracoes/{{extracao_id}}/refazer",
    f"POST {_LAB}/extracoes/{{extracao_id}}/sugestoes",
    f"GET {_LAB}/extracoes/{{extracao_id}}/sugestoes",
)(lambda ctx, _: Chamada(_nova_extracao(ctx, _novo_video(ctx))))
preparo(f"PUT {_LAB}/extracoes/{{extracao_id}}/lutadores")(
    lambda ctx, _: Chamada(
        _nova_extracao(ctx, _novo_video(ctx)), json={"pedaco": 0, "posicao": 0, "lutadores": [0, 1], "lados": "fita"}
    )
)
preparo(f"PUT {_LAB}/extracoes/{{extracao_id}}/lados")(
    lambda ctx, _: Chamada(_nova_extracao(ctx, _novo_video(ctx)), json={"pedaco": 0, "posicao": 0, "aka": 1})
)


# Fila de Curadoria (F09 entrega 3, 3b-1, #322).
preparo(f"POST {_LAB}/curadoria/fila", f"POST {_LAB}/curadoria/marcas")(lambda ctx, _: Chamada(json={"extracoes": []}))
_SEM_GOLPE = {"resposta": "nao-golpe", "lutador": None, "tecnica": None}


def _nova_sugestao(ctx: Ctx) -> tuple[str, str]:
    extracao = _nova_extracao(ctx, _novo_video(ctx))["extracao_id"]
    [(sugestao,)] = ctx.m.sql(
        "INSERT INTO app.lab_sugestao (extracao_id, lutador, inicio_ms, impacto_ms, fim_ms, regras) "
        "VALUES (:e, 1, 0, 1, 2, 'x') RETURNING id",
        e=extracao,
    )
    return extracao, str(sugestao)


preparo(f"POST {_LAB}/curadoria/respostas")(
    lambda ctx, _: Chamada(json=_SEM_GOLPE | {"sugestao_id": _nova_sugestao(ctx)[1]})
)


@preparo(f"POST {_LAB}/curadoria/respostas/{{resposta_id}}/corrigir")
def _corrigir_resposta(ctx: Ctx, _: Pessoa) -> Chamada:
    extracao, sugestao = _nova_sugestao(ctx)
    [(resposta,)] = ctx.m.sql(
        "INSERT INTO app.lab_resposta (extracao_id, sugestao_id, lutador_sugerido, impacto_ms, resposta, revisor_id) "
        "VALUES (:e, :s, 1, 1, 'nao-golpe', :u) RETURNING id",
        e=extracao,
        s=sugestao,
        u=ctx.conta_avulsa(),
    )
    return Chamada({"resposta_id": str(resposta)}, json=_SEM_GOLPE)


# Marcar os golpes na luta inteira (3b-4, #332).
_GOLPE = {"ms": 1, "resposta": "invalido", "lutador": 1, "tecnica": None}


@preparo(f"POST {_LAB}/extracoes/{{extracao_id}}/marcas", f"POST {_LAB}/extracoes/{{extracao_id}}/assistido")
def _marcar_na_luta(ctx: Ctx, _: Pessoa) -> Chamada:
    return Chamada({"extracao_id": _nova_sugestao(ctx)[0]}, json=_GOLPE)


@preparo(
    f"POST {_LAB}/curadoria/marcas/{{resposta_id}}/corrigir", f"POST {_LAB}/curadoria/marcas/{{resposta_id}}/apagar"
)
def _mudar_marca(ctx: Ctx, _: Pessoa) -> Chamada:
    [(resposta,)] = ctx.m.sql(
        "INSERT INTO app.lab_resposta (extracao_id, impacto_ms, resposta, lutador, revisor_id) "
        "VALUES (:e, 1, 'invalido', 1, :u) RETURNING id",
        e=_nova_sugestao(ctx)[0],
        u=ctx.conta_avulsa(),
    )
    return Chamada({"resposta_id": str(resposta)}, json=_GOLPE)


# Busca de vídeos (F09 entrega 2, #299).
preparo(*(f"GET {_LAB}/{rota}" for rota in ("canais", "buscas", "ajustes", "coletor", "conta", "regulamentos")))(
    _simples()
)
preparo(f"POST {_LAB}/coletor/chave")(_simples())
preparo(f"POST {_LAB}/canais")(
    lambda ctx, _: Chamada(json={"endereco": f"https://www.youtube.com/channel/UC{ctx.novo():022d}"})
)


@preparo(f"POST {_LAB}/canais/{{canal_id}}/autorizar", f"POST {_LAB}/canais/{{canal_id}}/rejeitar")
def _canal_lab(ctx: Ctx, _: Pessoa) -> Chamada:
    [(canal,)] = ctx.m.sql(
        "INSERT INTO app.lab_canal (youtube_id, nome) VALUES (:y, 'Canal') RETURNING id", y=f"UC{ctx.novo():022d}"
    )
    garantias = ("permite_treino", "permite_comercial", "sem_menores", "filmados_autorizaram")
    return Chamada({"canal_id": str(canal)}, json=dict.fromkeys(garantias, True) | {"referencia": "pasta fictícia"})


def _chave_lab(ctx: Ctx) -> None:
    ctx.m.sql("UPDATE app.lab_coletor SET cancelada_em = now() WHERE cancelada_em IS NULL")
    resumo = hashlib.sha256(f"chave{ctx.novo()}".encode()).hexdigest()
    ctx.m.sql("INSERT INTO app.lab_coletor (chave_sha256, criada_por) VALUES (:h, :u)", h=resumo, u=ctx.conta_avulsa())


@preparo(f"DELETE {_LAB}/coletor/chave", f"POST {_LAB}/buscas")
def _com_chave_lab(ctx: Ctx, _: Pessoa) -> Chamada:
    _chave_lab(ctx)
    return Chamada()


@preparo(f"POST {_LAB}/buscas/{{busca_id}}/cancelar")
def _busca_lab(ctx: Ctx, _: Pessoa) -> Chamada:
    ctx.m.sql("UPDATE app.lab_busca SET situacao = 'cancelada', encerrada_em = now() WHERE encerrada_em IS NULL")
    [(busca,)] = ctx.m.sql("INSERT INTO app.lab_busca (pedida_por) VALUES (:u) RETURNING id", u=ctx.conta_avulsa())
    return Chamada({"busca_id": str(busca)})


preparo(f"PUT {_LAB}/ajustes")(
    lambda ctx, _: Chamada(
        json={
            "consultas": ["kendo"],
            "resultados": 5,
            "videos_por_rodada": 3,
            "duracao_maxima_min": 20,
            "limite_gb": 10,
            "reserva_gb": 10,
        }
    )
)
preparo(f"PUT {_LAB}/conta")(lambda ctx, _: Chamada(json={"cookies": "nada", "conta_separada": True}))


@preparo(f"DELETE {_LAB}/conta")
def _conta_lab(ctx: Ctx, _: Pessoa) -> Chamada:
    ctx.m.sql(
        "INSERT INTO app.lab_conta (id, cookies, enviada_por) VALUES (1, 'x', :u) ON CONFLICT DO NOTHING",
        u=ctx.conta_avulsa(),
    )
    return Chamada()


# O coletor só entra com a chave dele: a sessão de qualquer persona é recusada antes de o corpo ser lido.
_COLETOR = "/api/v1/coletor"
_NINGUEM = {"busca_id": str(uuid.UUID(int=0)), "canal_id": str(uuid.UUID(int=0)), "codigo": "fik-regras-2021"}
preparo(
    f"POST {_COLETOR}/buscas/proxima",
    f"PUT {_COLETOR}/regulamentos/{{codigo}}",
    f"GET {_COLETOR}/buscas/{{busca_id}}/downloads",
    f"GET {_COLETOR}/buscas/{{busca_id}}/conta",
    *(
        f"POST {_COLETOR}/buscas/{{busca_id}}/{acao}"
        for acao in ("achados", "canais/{canal_id}/identificar", "downloads", "falhas", "conta/resultado", "encerrar")
    ),
)(lambda ctx, _: Chamada(_NINGUEM, json={}))


# --- Execução ----------------------------------------------------------------------------------------------------


def chamar(ctx: Ctx, chave: str, persona: str) -> str:
    metodo, caminho = chave.split(" ", 1)
    pessoa = ctx.pessoas[persona]
    chamada = PREPAROS[chave](ctx, pessoa)
    cliente = chamada.cliente or pessoa.client
    resposta = cliente.request(
        metodo,
        caminho.format(**chamada.caminho),
        params=chamada.params,
        json=chamada.json,
        content=chamada.content,
        headers=chamada.headers,
    )
    if chamada.depois is not None:
        chamada.depois(resposta)
    return classificar(resposta)


def executar(ctx: Ctx) -> dict[str, dict[str, str]]:
    """Cada operação por cada persona; as terminais por último."""
    ordem = [c for c in operacoes() if c not in TERMINAIS] + list(TERMINAIS)
    return {chave: {persona: chamar(ctx, chave, persona) for persona in PERSONAS} for chave in ordem}


# --- Testes ------------------------------------------------------------------------------------------------------


def test_matriz_cobre_o_openapi() -> None:
    """Toda operação tem linha, toda linha tem operação, e cada linha diz o esperado das nove personas."""
    assert set(MATRIZ) == set(operacoes())
    assert set(PREPAROS) == set(MATRIZ)
    assert set(TERMINAIS) <= set(MATRIZ)
    for chave, linha in MATRIZ.items():
        assert tuple(linha) == PERSONAS, chave


def test_perfis_da_tela_seguem_a_matriz() -> None:
    """A tela "Perfis de usuários" (#281, etapa 4a; PU5) não diz "sim" nem "não" diferente do que a API faz."""
    lista = Path(__file__).resolve().parents[2] / "frontend" / "src" / "perfis-de-usuario.json"
    grupos: dict[str, list[dict[str, Any]]] = json.loads(lista.read_text(encoding="utf-8"))
    personas = {"administrador": "admin"}
    for linha in (linha for linhas in grupos.values() for linha in linhas):
        assert linha["operacoes"], linha["id"]
        do_menor = [op for op in linha["operacoes"] if "/responsaveis/menores/" in op]
        demais = [op for op in linha["operacoes"] if op not in do_menor]
        assert set(linha["respostas"]) == {"kendoca", "professor", "gestor", "responsavel", "administrador"}
        for perfil, resposta in linha["respostas"].items():
            assert resposta in {"sim", "nao", "proprio", "compartilhado", "kendocas", "menor"}
            # O responsável chega ao menor por rotas só dele; as outras rotas da mesma linha são dos outros perfis.
            esperado = [(op, resposta == "menor") for op in do_menor]
            esperado += [(op, resposta not in {"nao", "menor"}) for op in demais]
            for operacao, permitido in esperado:
                real = MATRIZ[operacao][personas.get(perfil, perfil)] == PERMITIDO
                assert real is permitido, (linha["id"], perfil, operacao)


def test_interruptores_da_tela_sao_as_permissoes_do_servidor() -> None:
    """A tela "Perfis de usuários" (#281, etapa 4b; PT1 e PT9) liga e desliga o que o servidor configura, e só isso."""
    fonte = Path(__file__).resolve().parents[2] / "frontend" / "src"
    grupos = json.loads((fonte / "perfis-de-usuario.json").read_text(encoding="utf-8"))
    linhas: list[dict[str, Any]] = [linha for do_grupo in grupos.values() for linha in do_grupo]
    com_interruptor = [linha for linha in linhas if "permissao" in linha]
    assert len({linha["permissao"] for linha in com_interruptor}) == len(com_interruptor)
    for papel in ("professor", "gestor"):
        na_tela = {linha["permissao"] for linha in com_interruptor if linha["respostas"][papel] != "nao"}
        assert na_tela == DO_PAPEL[papel], papel
    assert {linha["segue"] for linha in linhas if "segue" in linha} <= set(PERMISSIONS)


def test_documento_da_matriz() -> None:
    """O documento é gerado da tabela (V9): `python tests/matriz_autorizacao.py` o reescreve."""
    caminho = os.path.join(os.path.dirname(__file__), "..", "..", "..", DOCUMENTO)
    with open(caminho, encoding="utf-8", newline="") as arquivo:
        atual = arquivo.read().replace("\r\n", "\n")
    assert atual == documento(), f"{DOCUMENTO} desatualizado: rode python tests/matriz_autorizacao.py"


@pytest.mark.postgres
def test_autorizacao_em_massa(cen: Midia) -> None:
    resultados = executar(_montar(cen))
    divergencias = [
        f"{chave} [{persona}]: esperado {MATRIZ[chave][persona]}, obtido {obtido}"
        for chave, linha in resultados.items()
        for persona, obtido in linha.items()
        if obtido != MATRIZ[chave][persona]
    ]
    assert not divergencias, "\n".join(divergencias)
