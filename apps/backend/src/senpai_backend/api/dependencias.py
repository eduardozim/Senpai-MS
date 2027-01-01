"""Dependências das rotas: banco, identidade, sessão do cookie e conferência de origem (F06-03, #108).

- **Banco:** uma sessão (`Session`) por requisição, com commit no fim; a identidade e os dojos dividem a mesma.
- **RLS** (F06-04, #110; Q3): depois da autenticação, o usuário entra no contexto da transação; o dojo, só quando
  o serviço de dojos confere o acesso.

- **Vídeos e keypoints** (F06-05, #112): o serviço usa o de dojos para conferir o acesso; sem o armazenamento,
  503 `armazenamento-nao-configurado`. `corpo_em_trechos` lê o corpo da requisição dentro de uma rota síncrona.
- **Análises** (F06-06, #114): o serviço usa o de dojos para conferir o acesso; não precisa do armazenamento, que é
  do trabalhador.

- **Cookie** (decisão P3): `senpai_sessao`, HttpOnly, Secure, SameSite=Strict e `Path=/api`. Só leva o token;
  o banco guarda o SHA-256 dele.
- **Origem** (decisão P5): métodos que alteram estado recusam um `Origin` fora de `SENPAI_API_ORIGENS`. Com o
  cookie de sessão, o `Origin` passa a ser obrigatório; sem cookie (cadastro e login por outro cliente), só se
  confere quando vem.
- **Cliente móvel** (ADR 0011): com `SENPAI_API_CLIENTE_MOBILE=1` e `X-Senpai-Cliente: senpai-mobile`, a sessão
  vai no corpo (sem cookie) e volta por `Authorization: Bearer`. Cookie e Bearer juntos: 400 `credencial-ambigua`.
  O Bearer não é enviado sozinho pelo navegador, então a conferência de origem continua só para o cookie.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from datetime import datetime
from typing import Annotated

import anyio.from_thread
from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from senpai_backend.administracao.servico import Administracao
from senpai_backend.analises.servico import Analises
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.erros import ProblemaHTTP
from senpai_backend.compartilhamento.servico import Compartilhamentos
from senpai_backend.dojos import contexto
from senpai_backend.dojos.servico import Dojos
from senpai_backend.ensino.servico import Ensino
from senpai_backend.identidade import navegador
from senpai_backend.identidade.servico import Autenticacao, Identidade, SessaoEmitida
from senpai_backend.laboratorio.busca import Busca, Coleta, abrir_coleta
from senpai_backend.laboratorio.curadoria import Curadoria
from senpai_backend.laboratorio.extracoes import Extracoes
from senpai_backend.laboratorio.lutadores import Lutadores
from senpai_backend.laboratorio.servico import Laboratorio
from senpai_backend.midia.servico import Midia
from senpai_backend.midia.transmissoes import Transmissoes
from senpai_backend.preparacao.fotos import Fotos
from senpai_backend.preparacao.servico import Backups
from senpai_backend.preparacao.tarefas import TarefasIa
from senpai_backend.privacidade.conta import Exportacoes
from senpai_backend.privacidade.pessoal import ConsentimentosPessoais
from senpai_backend.privacidade.servico import Privacidade

COOKIE = "senpai_sessao"
# O navegador em que o código do MFA já foi conferido (#316). Só vai às rotas de acesso.
COOKIE_NAVEGADOR = "senpai_navegador"
CAMINHO_NAVEGADOR = f"{PREFIXO}/auth"
CLIENTE = "x-senpai-cliente"
CLIENTE_MOBILE = "senpai-mobile"
_METODOS_SEGUROS = frozenset({"GET", "HEAD", "OPTIONS"})


def conferir_origem(request: Request) -> None:
    if request.method in _METODOS_SEGUROS:
        return
    origem = request.headers.get("origin")
    if origem is None and COOKIE not in request.cookies:
        return
    if origem is None or origem.rstrip("/") not in request.app.state.config.origens:
        raise ProblemaHTTP(403, "origem-recusada")


def sessao_db(request: Request) -> Iterator[Session]:
    """Uma transação por requisição: commit no fim; rollback se a rota levantar erro."""
    fabrica = request.app.state.sessoes
    if fabrica is None:
        raise ProblemaHTTP(503, "banco-nao-configurado")
    with fabrica() as db:
        yield db
        db.commit()


# scope="function": o commit roda antes de a resposta sair (#239). No escopo padrão, o FastAPI envia a resposta
# primeiro, e a próxima requisição do cliente pode chegar antes de a transação ser gravada; uma falha no commit
# também viraria um falso sucesso.
SessaoDb = Annotated[Session, Depends(sessao_db, scope="function")]


def servico(request: Request, db: SessaoDb) -> Identidade:
    config = request.app.state.config.identidade
    if config is None:
        raise ProblemaHTTP(503, "identidade-nao-configurada")
    return Identidade(db, config, request.app.state.email, request.app.state.relogio)


Servico = Annotated[Identidade, Depends(servico)]


def ip(request: Request) -> str:
    """O IP só serve aos limites de tentativas, e entra no banco como HMAC (P4)."""
    return request.client.host if request.client is not None else "desconhecido"


def cliente_mobile(request: Request) -> bool:
    """O app SenpAI Mobile (ADR 0011): só com `SENPAI_API_CLIENTE_MOBILE=1` e o cabeçalho do cliente."""
    return bool(request.app.state.config.cliente_mobile) and request.headers.get(CLIENTE) == CLIENTE_MOBILE


def token_sessao(request: Request) -> str | None:
    """O token da sessão: cookie (navegador) ou `Authorization: Bearer` (app; ADR 0011).

    Os dois juntos: 400 `credencial-ambigua`. Bearer fora do modo móvel ou mal formado: 401 `nao-autenticado`.
    """
    cookie = request.cookies.get(COOKIE)
    autorizacao = request.headers.get("authorization")
    if autorizacao is None:
        return cookie
    if cookie is not None:
        raise ProblemaHTTP(400, "credencial-ambigua")
    esquema, _, token = autorizacao.partition(" ")
    if esquema.lower() != "bearer" or not token.strip() or not cliente_mobile(request):
        raise ProblemaHTTP(401, "nao-autenticado")
    return token.strip()


def autenticado(request: Request, identidade: Servico, db: SessaoDb) -> Autenticacao:
    auth = identidade.autenticar(token_sessao(request))
    contexto.declarar_usuario(db, auth.usuario.id)
    return auth


def pre_sessao(request: Request, identidade: Servico) -> Autenticacao:
    return identidade.autenticar(token_sessao(request), ("pendente_mfa",))


def qualquer_sessao(request: Request, identidade: Servico) -> Autenticacao:
    return identidade.autenticar(token_sessao(request), ("ativa", "pendente_mfa"))


Autenticado = Annotated[Autenticacao, Depends(autenticado)]
PreSessao = Annotated[Autenticacao, Depends(pre_sessao)]
QualquerSessao = Annotated[Autenticacao, Depends(qualquer_sessao)]


def dojos(request: Request, auth: Autenticado, db: SessaoDb) -> Dojos:
    config = request.app.state.config.identidade
    assert config is not None  # `autenticado` já exigiu a identidade
    limites = (config.convites_pendentes, config.convites_por_hora)
    return Dojos(
        db, auth, request.app.state.email, config.app_url, request.app.state.relogio, limites, config.idade_minima
    )


ServicoDojos = Annotated[Dojos, Depends(dojos)]


def midia(request: Request, servico_dojos: ServicoDojos, db: SessaoDb) -> Midia:
    armazenamento = request.app.state.armazenamento
    config = request.app.state.config.midia
    if armazenamento is None or config is None:
        raise ProblemaHTTP(503, "armazenamento-nao-configurado")
    return Midia(db, servico_dojos, armazenamento, request.app.state.urls, config, request.app.state.relogio)


ServicoMidia = Annotated[Midia, Depends(midia)]


def transmissoes(request: Request, servico_dojos: ServicoDojos, db: SessaoDb) -> Transmissoes:
    """Transmissão ao vivo (F08-06a, #223): o mesmo serviço de mídia, com as transmissões."""
    armazenamento = request.app.state.armazenamento
    config = request.app.state.config.midia
    if armazenamento is None or config is None:
        raise ProblemaHTTP(503, "armazenamento-nao-configurado")
    return Transmissoes(db, servico_dojos, armazenamento, request.app.state.urls, config, request.app.state.relogio)


ServicoTransmissoes = Annotated[Transmissoes, Depends(transmissoes)]


def analises(request: Request, servico_dojos: ServicoDojos, db: SessaoDb) -> Analises:
    return Analises(db, servico_dojos, request.app.state.relogio)


ServicoAnalises = Annotated[Analises, Depends(analises)]


def compartilhamentos(request: Request, servico_dojos: ServicoDojos, db: SessaoDb) -> Compartilhamentos:
    return Compartilhamentos(db, servico_dojos, request.app.state.relogio)


ServicoCompartilhamentos = Annotated[Compartilhamentos, Depends(compartilhamentos)]


def ensino(request: Request, servico_dojos: ServicoDojos, db: SessaoDb) -> Ensino:
    return Ensino(db, servico_dojos, request.app.state.relogio)


ServicoEnsino = Annotated[Ensino, Depends(ensino)]


def privacidade(request: Request, servico_dojos: ServicoDojos, db: SessaoDb) -> Privacidade:
    config = request.app.state.config.identidade
    assert config is not None  # `autenticado` já exigiu a identidade
    return Privacidade(db, servico_dojos, config.idade_minima, request.app.state.relogio)


ServicoPrivacidade = Annotated[Privacidade, Depends(privacidade)]


def exportacoes(
    request: Request, servico_dojos: ServicoDojos, servico_privacidade: ServicoPrivacidade, db: SessaoDb
) -> Exportacoes:
    urls = request.app.state.urls
    assert urls is not None  # existe sempre que a identidade está configurada
    return Exportacoes(db, servico_dojos, servico_privacidade, urls, request.app.state.relogio)


ServicoExportacoes = Annotated[Exportacoes, Depends(exportacoes)]


def administracao(request: Request, auth: Autenticado, db: SessaoDb) -> Administracao:
    config = request.app.state.config.identidade
    assert config is not None  # existe sempre que há uma sessão autenticada
    return Administracao(db, auth, request.app.state.relogio, request.app.state.email, config.app_url, config.idade_minima)


ServicoAdministracao = Annotated[Administracao, Depends(administracao)]


def laboratorio(request: Request, auth: Autenticado, db: SessaoDb) -> Laboratorio:
    return Laboratorio(db, auth, request.app.state.relogio, request.app.state.armazenamento)


ServicoLaboratorio = Annotated[Laboratorio, Depends(laboratorio)]


def extracoes(request: Request, auth: Autenticado, db: SessaoDb) -> Extracoes:
    """Extração das poses do laboratório (F09-03, #299): precisa do armazenamento."""
    armazenamento = request.app.state.armazenamento
    config = request.app.state.config.midia
    if armazenamento is None or config is None:
        raise ProblemaHTTP(503, "armazenamento-nao-configurado")
    return Extracoes(db, auth, request.app.state.relogio, armazenamento, config.pesos)


ServicoExtracoes = Annotated[Extracoes, Depends(extracoes)]


def lutadores(request: Request, auth: Autenticado, db: SessaoDb) -> Lutadores:
    """Lutadores marcados e golpes sugeridos (F09 entrega 3, #310): lê as poses do armazenamento."""
    armazenamento = request.app.state.armazenamento
    config = request.app.state.config.midia
    if armazenamento is None or config is None:
        raise ProblemaHTTP(503, "armazenamento-nao-configurado")
    return Lutadores(db, auth, request.app.state.relogio, armazenamento, config.pesos)


ServicoLutadores = Annotated[Lutadores, Depends(lutadores)]


def curadoria(request: Request, auth: Autenticado, db: SessaoDb) -> Curadoria:
    """Revisão dos golpes (F09 entrega 3, #322 e #334): não lê poses nem vídeos."""
    return Curadoria(db, auth, request.app.state.relogio)


ServicoCuradoria = Annotated[Curadoria, Depends(curadoria)]


def busca(request: Request, auth: Autenticado, db: SessaoDb) -> Busca:
    """Busca de vídeos (F09 entrega 2, #299), do lado do administrador."""
    config = request.app.state.config.identidade
    assert config is not None  # `autenticado` já exigiu a identidade
    return Busca(db, auth, request.app.state.relogio, config.chaves)


ServicoBusca = Annotated[Busca, Depends(busca)]


def coleta(request: Request, db: SessaoDb) -> Coleta:
    """O coletor (LI2): só `Authorization: Bearer <chave>`. Com o cookie da sessão junto: 400."""
    config = request.app.state.config.identidade
    if config is None:
        raise ProblemaHTTP(503, "identidade-nao-configurada")
    esquema, _, chave = request.headers.get("authorization", "").partition(" ")
    if esquema.lower() != "bearer" or not chave.strip():
        raise ProblemaHTTP(401, "chave-invalida")
    if COOKIE in request.cookies:
        raise ProblemaHTTP(400, "credencial-ambigua")
    return abrir_coleta(db, chave.strip(), request.app.state.relogio, config.chaves)


ServicoColeta = Annotated[Coleta, Depends(coleta)]


def _idade_minima(request: Request) -> int:
    config = request.app.state.config.identidade
    assert config is not None  # `autenticado` já exigiu a identidade
    idade: int = config.idade_minima
    return idade


def consentimentos_pessoais(request: Request, auth: Autenticado, db: SessaoDb) -> ConsentimentosPessoais:
    return ConsentimentosPessoais(db, auth.usuario.id, _idade_minima(request), request.app.state.relogio)


ServicoConsentimentosPessoais = Annotated[ConsentimentosPessoais, Depends(consentimentos_pessoais)]


def backups(request: Request, auth: Autenticado, db: SessaoDb) -> Backups:
    return Backups(db, auth.usuario.id, _idade_minima(request), request.app.state.relogio)


ServicoBackups = Annotated[Backups, Depends(backups)]


def fotos(request: Request, auth: Autenticado, db: SessaoDb) -> Fotos:
    armazenamento = request.app.state.armazenamento
    if armazenamento is None:
        raise ProblemaHTTP(503, "armazenamento-nao-configurado")
    config = request.app.state.config
    return Fotos(
        db,
        auth.usuario.id,
        _idade_minima(request),
        armazenamento,
        request.app.state.urls,
        config.foto_max_mb * 1024 * 1024,
        request.app.state.relogio,
    )


ServicoFotos = Annotated[Fotos, Depends(fotos)]


def tarefas_ia(request: Request, auth: Autenticado, db: SessaoDb) -> TarefasIa:
    config = request.app.state.config
    return TarefasIa(
        db,
        auth.usuario.id,
        _idade_minima(request),
        config.llm_provedor,
        request.app.state.relogio,
        config.ia.limite_global_dia,
    )


ServicoTarefasIa = Annotated[TarefasIa, Depends(tarefas_ia)]


def corpo_em_trechos(request: Request) -> Iterator[bytes]:
    """O corpo, trecho a trecho, para uma rota síncrona (que roda numa thread do anyio). Nada fica na memória."""
    fluxo: AsyncIterator[bytes] = request.stream().__aiter__()

    async def proximo() -> bytes | None:
        try:
            return await fluxo.__anext__()
        except StopAsyncIteration:
            return None

    while (trecho := anyio.from_thread.run(proximo)) is not None:
        if trecho:
            yield trecho


def gravar_cookie(response: Response, sessao: SessaoEmitida, agora: datetime) -> None:
    response.set_cookie(
        COOKIE,
        sessao.token,
        max_age=max(int((sessao.expira_em - agora).total_seconds()), 1),
        path="/api",
        secure=True,
        httponly=True,
        samesite="strict",
    )


def entregar_sessao(request: Request, response: Response, sessao: SessaoEmitida, agora: datetime) -> str | None:
    """Navegador: grava o cookie e devolve None. App (ADR 0011): devolve o token para ir no corpo, sem cookie."""
    if cliente_mobile(request):
        return sessao.token
    gravar_cookie(response, sessao, agora)
    return None


def token_navegador(request: Request) -> str | None:
    """O app não usa a validade por navegador (#316): ele tem o celular confiável."""
    return None if cliente_mobile(request) else request.cookies.get(COOKIE_NAVEGADOR)


def gravar_navegador(response: Response, token: str | None) -> None:
    """O cookie dura o prazo máximo; quem decide se ainda vale é o servidor, com o prazo de agora (MV4)."""
    if token is None:
        response.delete_cookie(
            COOKIE_NAVEGADOR, path=CAMINHO_NAVEGADOR, secure=True, httponly=True, samesite="strict"
        )
        return
    response.set_cookie(
        COOKIE_NAVEGADOR,
        token,
        max_age=int(navegador.DURACAO_COOKIE.total_seconds()),
        path=CAMINHO_NAVEGADOR,
        secure=True,
        httponly=True,
        samesite="strict",
    )


def apagar_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/api", secure=True, httponly=True, samesite="strict")
