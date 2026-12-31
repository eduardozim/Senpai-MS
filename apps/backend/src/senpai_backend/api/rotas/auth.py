"""Rotas de identidade em `/api/v1/auth` (F06-03, #108; decisões N1 e P3 a P7).

Fluxo: cadastro → confirmação do e-mail → login (pré-sessão) → MFA (configurar e ativar na primeira vez; verificar
nas seguintes) → sessão completa. O cadastro e a recuperação respondem 202 com ou sem conta.

Exclusão da conta (F06-07c2, #118; T10): o login de uma conta com exclusão agendada responde `exclusao-pendente`; o
link do e-mail cancela (`POST /api/v1/auth/exclusao/cancelar`).

Menor de idade (F06-07c1, #118; T7): o cadastro exige `responsavel_email`. Depois da confirmação do e-mail, o
responsável recebe o link (`POST /api/v1/responsaveis/confirmar`); até ele confirmar, o login responde
`aguardando-responsavel`.

Cliente móvel (ADR 0011): com `X-Senpai-Cliente: senpai-mobile` e o modo ligado, `login`, `mfa/ativar` e
`mfa/verificar` devolvem o token no campo `token`, sem cookie; o app o envia por `Authorization: Bearer`.

Celular confiável (#287): num celular já registrado (`rotas/celulares.py`), `mfa/celular/desafio` e
`mfa/celular/verificar` conferem uma assinatura no lugar do código. `mfa/verificar` continua valendo na mesma pré-sessão.

Validade do MFA (#316): com `lembrar`, `mfa/ativar` e `mfa/verificar` gravam o cookie `senpai_navegador`. No prazo, o
`login` desse navegador responde `concluido` só com a senha. O app não usa isto.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, StringConstraints

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import (
    Autenticado,
    PreSessao,
    QualquerSessao,
    Servico,
    apagar_cookie,
    cliente_mobile,
    conferir_origem,
    entregar_sessao,
    gravar_navegador,
    ip,
    token_navegador,
)
from senpai_backend.api.erros import ProblemaHTTP, documentar
from senpai_backend.identidade.servico import Autenticacao, Identidade

Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

router = APIRouter(prefix=f"{PREFIXO}/auth", tags=["identidade"], dependencies=[Depends(conferir_origem)])

_ORIGEM = documentar(403, "origem-recusada")
_AMBIGUA = documentar(400, "credencial-ambigua")
_TOKEN_MOBILE = "Só para o app SenpAI Mobile (ADR 0011): o token da sessão vai aqui em vez do cookie"
_SEM_IDENTIDADE = documentar(503, "identidade-nao-configurada", "banco-nao-configurado")


def _erros(*itens: dict[int | str, dict[str, object]]) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (_ORIGEM, _SEM_IDENTIDADE, *itens):
        respostas.update(item)
    return respostas


class Aceito(BaseModel):
    status: Literal["verifique-o-email"]


class Cadastro(BaseModel):
    email: str = Field(max_length=320)
    nome: Nome
    senha: str = Field(max_length=256)
    data_nascimento: date
    responsavel_email: str | None = Field(
        default=None, max_length=320, description="Exigido de menores de idade; ignorado para adultos"
    )


class TokenEntrada(BaseModel):
    token: str = Field(min_length=1, max_length=128)


class Confirmado(BaseModel):
    status: Literal["email-confirmado"]


class Login(BaseModel):
    email: str = Field(max_length=320)
    senha: str = Field(max_length=256)


class EtapaLogin(BaseModel):
    etapa: Literal["configurar_mfa", "verificar_mfa", "concluido"] = Field(
        description="`concluido`: a sessão já está ativa, porque o código ainda vale neste navegador (#316) ou porque "
        "`SENPAI_MFA_OBRIGATORIO=0` (testes locais, MFA-1)."
    )
    validade_mfa_h: int | None = Field(
        default=None,
        description="Só no navegador, quando falta o código: por quantas horas ele pode valer; 0 pede sempre (#316)",
    )
    token: str | None = Field(default=None, description=_TOKEN_MOBILE)


class ConfiguracaoMfa(BaseModel):
    uri: str
    segredo: str


class CodigoMfa(BaseModel):
    codigo: str = Field(min_length=1, max_length=32)
    lembrar: bool = Field(
        default=False, description="Não pedir o código neste navegador durante a validade do MFA (#316); o app não usa"
    )


class CodigosRecuperacao(BaseModel):
    codigos: list[str]
    token: str | None = Field(default=None, description=_TOKEN_MOBILE)


class SessaoAberta(BaseModel):
    status: Literal["autenticado"]
    token: str | None = Field(default=None, description=_TOKEN_MOBILE)


class PedidoDesafio(BaseModel):
    celular_id: uuid.UUID


class Desafio(BaseModel):
    desafio: str = Field(description="Base64url de 32 bytes, sem `=`; o app assina este texto, sem decodificar")
    expira_em: datetime


class AssinaturaCelular(BaseModel):
    celular_id: uuid.UUID
    assinatura: str = Field(max_length=200, description="ECDSA com SHA-256 do texto de entrada, em DER e base64")


class Recuperacao(BaseModel):
    email: str = Field(max_length=320)


class ConcluirRecuperacao(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    nova_senha: str = Field(max_length=256)


class SenhaRedefinida(BaseModel):
    status: Literal["senha-redefinida"]


class ExclusaoCancelada(BaseModel):
    status: Literal["exclusao-cancelada"]


class Sessao(BaseModel):
    id: uuid.UUID
    criada_em: datetime
    ultimo_uso_em: datetime
    expira_em: datetime
    atual: bool


def _agora(request: Request) -> datetime:
    agora: datetime = request.app.state.relogio()
    return agora


@router.post(
    "/cadastro",
    status_code=202,
    summary="Cria a conta e envia a confirmação por e-mail",
    responses=_erros(
        documentar(
            422, "email-invalido", "senha-fraca", "data-nascimento-invalida", "responsavel-invalido", "entrada-invalida"
        ),
        documentar(403, "menor-requer-responsavel", "origem-recusada"),
        documentar(429, "muitas-tentativas"),
    ),
)
def cadastro(dados: Cadastro, request: Request, identidade: Servico) -> Aceito:
    identidade.cadastrar(
        dados.email, dados.nome, dados.senha, dados.data_nascimento, ip(request), dados.responsavel_email
    )
    return Aceito(status="verifique-o-email")


@router.post(
    "/email/confirmar",
    summary="Confirma o e-mail com o token do link",
    responses=_erros(documentar(400, "token-invalido")),
)
def confirmar_email(dados: TokenEntrada, identidade: Servico) -> Confirmado:
    identidade.confirmar_email(dados.token)
    return Confirmado(status="email-confirmado")


@router.post(
    "/login",
    response_model_exclude_none=True,
    summary="Confere e-mail e senha e abre a pré-sessão do MFA",
    responses=_erros(
        documentar(401, "credenciais-invalidas"),
        documentar(
            403,
            "email-nao-confirmado",
            "conta-suspensa",
            "aguardando-responsavel",
            "exclusao-pendente",
            "origem-recusada",
        ),
        documentar(429, "muitas-tentativas"),
    ),
)
def login(dados: Login, request: Request, response: Response, identidade: Servico) -> EtapaLogin:
    resultado = identidade.login(dados.email, dados.senha, ip(request), token_navegador(request))
    token = entregar_sessao(request, response, resultado.sessao, _agora(request))
    validade = None if cliente_mobile(request) or resultado.etapa == "concluido" else identidade.validade_mfa_h()
    return EtapaLogin(etapa=resultado.etapa, token=token, validade_mfa_h=validade)


@router.post(
    "/mfa/configurar",
    summary="Gera o segredo TOTP (primeiro login)",
    responses=_erros(_AMBIGUA, documentar(401, "nao-autenticado", "sessao-expirada"), documentar(409, "mfa-ja-ativo")),
)
def mfa_configurar(auth: PreSessao, identidade: Servico) -> ConfiguracaoMfa:
    uri, segredo = identidade.configurar_mfa(auth)
    return ConfiguracaoMfa(uri=uri, segredo=segredo)


def _lembrar(
    dados: CodigoMfa, auth: Autenticacao, request: Request, response: Response, identidade: Identidade
) -> None:
    """Grava ou apaga o cookie do navegador, conforme a escolha da pessoa (#316, MV2)."""
    if not cliente_mobile(request):
        gravar_navegador(
            response, identidade.lembrar_navegador(auth, dados.codigo, dados.lembrar, token_navegador(request))
        )


@router.post(
    "/mfa/ativar",
    response_model_exclude_none=True,
    summary="Ativa o MFA com o primeiro código e entrega os códigos de recuperação",
    responses=_erros(
        _AMBIGUA,
        documentar(401, "nao-autenticado", "sessao-expirada", "codigo-mfa-invalido"),
        documentar(409, "mfa-ja-ativo", "mfa-nao-configurado"),
        documentar(429, "muitas-tentativas"),
    ),
)
def mfa_ativar(
    dados: CodigoMfa, auth: PreSessao, request: Request, response: Response, identidade: Servico
) -> CodigosRecuperacao:
    sessao, codigos = identidade.ativar_mfa(auth, dados.codigo)
    _lembrar(dados, auth, request, response, identidade)
    token = entregar_sessao(request, response, sessao, _agora(request))
    return CodigosRecuperacao(codigos=codigos, token=token)


@router.post(
    "/mfa/verificar",
    response_model_exclude_none=True,
    summary="Confere o código TOTP ou um código de recuperação e abre a sessão",
    responses=_erros(
        _AMBIGUA,
        documentar(401, "nao-autenticado", "sessao-expirada", "codigo-mfa-invalido"),
        documentar(409, "mfa-nao-configurado"),
        documentar(429, "muitas-tentativas"),
    ),
)
def mfa_verificar(
    dados: CodigoMfa, auth: PreSessao, request: Request, response: Response, identidade: Servico
) -> SessaoAberta:
    sessao = identidade.verificar_mfa(auth, dados.codigo)
    _lembrar(dados, auth, request, response, identidade)
    token = entregar_sessao(request, response, sessao, _agora(request))
    return SessaoAberta(status="autenticado", token=token)


def _so_no_app(request: Request, _: PreSessao) -> None:
    """Depois da autenticação: sem a pré-sessão, a resposta continua 401."""
    if not cliente_mobile(request):
        raise ProblemaHTTP(403, "so-no-app")


@router.post(
    "/mfa/celular/desafio",
    summary="O app pede o desafio para entrar com um celular confiável; vale 2 minutos e uma vez",
    dependencies=[Depends(_so_no_app)],
    responses=_erros(
        _AMBIGUA,
        documentar(401, "nao-autenticado", "sessao-expirada"),
        documentar(403, "so-no-app", "conta-suspensa", "origem-recusada"),
        documentar(404, "celular-nao-encontrado"),
        documentar(409, "mfa-nao-configurado"),
    ),
)
def mfa_celular_desafio(dados: PedidoDesafio, auth: PreSessao, identidade: Servico) -> Desafio:
    desafio, expira_em = identidade.desafiar_celular(auth, dados.celular_id)
    return Desafio(desafio=desafio, expira_em=expira_em)


@router.post(
    "/mfa/celular/verificar",
    response_model_exclude_none=True,
    summary="Confere a assinatura do desafio, no lugar do código TOTP, e abre a sessão",
    dependencies=[Depends(_so_no_app)],
    responses=_erros(
        _AMBIGUA,
        documentar(401, "nao-autenticado", "sessao-expirada", "assinatura-invalida", "desafio-vencido"),
        documentar(403, "so-no-app", "conta-suspensa", "origem-recusada"),
        documentar(404, "celular-nao-encontrado"),
        documentar(409, "mfa-nao-configurado"),
        documentar(429, "muitas-tentativas"),
    ),
)
def mfa_celular_verificar(
    dados: AssinaturaCelular, auth: PreSessao, request: Request, response: Response, identidade: Servico
) -> SessaoAberta:
    sessao = identidade.verificar_celular(auth, dados.celular_id, dados.assinatura)
    return SessaoAberta(status="autenticado", token=entregar_sessao(request, response, sessao, _agora(request)))


@router.post(
    "/recuperacao",
    status_code=202,
    summary="Envia o link de redefinição de senha, se houver conta",
    responses=_erros(documentar(429, "muitas-tentativas")),
)
def recuperacao(dados: Recuperacao, request: Request, identidade: Servico) -> Aceito:
    identidade.solicitar_recuperacao(dados.email, ip(request))
    return Aceito(status="verifique-o-email")


@router.post(
    "/recuperacao/concluir",
    summary="Redefine a senha com o token do link e encerra todas as sessões",
    responses=_erros(documentar(400, "token-invalido"), documentar(422, "senha-fraca", "entrada-invalida")),
)
def recuperacao_concluir(dados: ConcluirRecuperacao, identidade: Servico) -> SenhaRedefinida:
    identidade.concluir_recuperacao(dados.token, dados.nova_senha)
    return SenhaRedefinida(status="senha-redefinida")


@router.post(
    "/exclusao/cancelar",
    summary="Cancela a exclusão agendada da conta com o token do e-mail (F06-07c2); a conta volta à situação anterior",
    responses=_erros(documentar(400, "token-invalido"), documentar(409, "exclusao-em-execucao")),
)
def exclusao_cancelar(dados: TokenEntrada, identidade: Servico) -> ExclusaoCancelada:
    identidade.cancelar_exclusao(dados.token)
    return ExclusaoCancelada(status="exclusao-cancelada")


@router.post(
    "/logout",
    status_code=204,
    summary="Encerra a sessão atual",
    responses=_erros(_AMBIGUA, documentar(401, "nao-autenticado", "sessao-expirada")),
)
def logout(auth: QualquerSessao, response: Response, identidade: Servico) -> None:
    identidade.logout(auth)
    apagar_cookie(response)


@router.get(
    "/sessoes",
    summary="Lista as sessões ativas da conta",
    responses=_erros(_AMBIGUA, documentar(401, "nao-autenticado", "sessao-expirada")),
)
def sessoes(auth: Autenticado, identidade: Servico) -> list[Sessao]:
    return [
        Sessao(
            id=s.id,
            criada_em=s.criada_em,
            ultimo_uso_em=s.ultimo_uso_em,
            expira_em=s.expira_em,
            atual=s.id == auth.sessao.id,
        )
        for s in identidade.sessoes(auth)
    ]


@router.delete(
    "/sessoes/{sessao_id}",
    status_code=204,
    summary="Revoga uma sessão da própria conta",
    responses=_erros(
        _AMBIGUA, documentar(401, "nao-autenticado", "sessao-expirada"), documentar(404, "sessao-nao-encontrada")
    ),
)
def revogar_sessao(sessao_id: uuid.UUID, auth: Autenticado, identidade: Servico) -> None:
    identidade.revogar(auth, sessao_id)
