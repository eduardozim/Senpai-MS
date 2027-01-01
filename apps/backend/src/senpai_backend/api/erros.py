"""Erros da API no formato RFC 9457, `application/problem+json` (decisão N6; F06-02, #106).

- **Código estável:** cada problema tem um `codigo`, que o cliente usa no lugar do texto; o `type` é `urn:senpai:erro:`
  seguido dele.
- **Sem valores enviados:** os erros de validação dizem só o local e o tipo, nunca o valor nem a mensagem do Pydantic.
- **500 genérico:** a resposta não descreve a falha; o log guarda só o tipo da exceção (`logs.py`).
- **Servidor ocupado** (#131, decisão X5): sem vaga no limite de admissão, ou se o pool do banco esgotar mesmo
  assim, 503 `servidor-ocupado` com `Retry-After`, no lugar do 500.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import TimeoutError as PoolEsgotado
from starlette.exceptions import HTTPException as StarletteHTTPException

from senpai_backend.administracao.erros import ErroAdministracao
from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.compartilhamento.erros import ErroCompartilhamento
from senpai_backend.dojos.erros import ErroDojo
from senpai_backend.ensino.erros import ErroEnsino
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.preparacao.erros import ErroPreparacao
from senpai_backend.privacidade.erros import ErroPrivacidade

MEDIA_TYPE = "application/problem+json"

TITULOS: dict[str, str] = {
    "nao-encontrado": "Recurso não encontrado",
    "metodo-nao-permitido": "Método não permitido",
    "entrada-invalida": "Entrada inválida",
    "erro-interno": "Erro interno",
    "servidor-ocupado": "Servidor ocupado; tente de novo",
    "banco-nao-configurado": "Banco de dados não configurado",
    "banco-indisponivel": "Banco de dados indisponível",
    "esquema-desatualizado": "Esquema do banco fora da revisão esperada",
    "erro-http": "Erro na requisição",
    "identidade-nao-configurada": "Identidade não configurada",
    "origem-recusada": "Origem da requisição recusada",
    # Identidade (F06-03, #108): os status estão em senpai_backend.identidade.erros.
    "email-invalido": "E-mail inválido",
    "senha-fraca": "Senha fora da política",
    "data-nascimento-invalida": "Data de nascimento inválida",
    "menor-requer-responsavel": "Cadastro de menor exige o e-mail do responsável",
    "responsavel-invalido": "O e-mail do responsável precisa ser outro",
    "aguardando-responsavel": "A conta espera a confirmação do responsável",
    "token-invalido": "Link inválido, usado ou expirado",
    "credenciais-invalidas": "E-mail ou senha incorretos",
    "email-nao-confirmado": "E-mail ainda não confirmado",
    "conta-suspensa": "Conta suspensa",
    "nao-autenticado": "Autenticação necessária",
    "credencial-ambigua": "Envie a sessão pelo cookie ou pelo Authorization, não pelos dois",
    "sessao-expirada": "Sessão expirada",
    "codigo-mfa-invalido": "Código de verificação incorreto",
    "mfa-ja-ativo": "MFA já ativado",
    "mfa-nao-configurado": "MFA não configurado",
    "sessao-nao-encontrada": "Sessão não encontrada",
    "muitas-tentativas": "Muitas tentativas; aguarde",
    # Celular confiável (#287): os status estão em senpai_backend.identidade.erros.
    "confirmacao-antiga": "Entre de novo com o código do autenticador para registrar o celular",
    "limite-de-celulares": "A conta já tem o máximo de 3 celulares confiáveis",
    "celular-nao-encontrado": "Celular não encontrado, removido ou vencido",
    "assinatura-invalida": "A assinatura do celular não confere",
    "desafio-vencido": "O desafio venceu, já foi usado ou não foi pedido",
    "limite-convites": "Limite de convites atingido",
    "situacao-incompativel": "A situação da conta não permite a operação",
    # Dojos (F06-04, #110): os status estão em senpai_backend.dojos.erros.
    "banco-usuario-dono": "API conectada ao banco com o usuário dono",
    "sem-permissao": "Sem permissão para esta ação",
    "convite-invalido": "Convite inválido, usado ou expirado",
    "convite-outro-email": "O convite é para outro e-mail",
    "convite-encerrado": "Convite já aceito, revogado ou expirado",
    "ja-vinculado": "A pessoa já tem esse papel no dojo",
    "kendoca-ja-vinculado": "O kendoca já tem um dojo ativo",
    "ultimo-gestor": "O dojo precisa de ao menos uma pessoa com o perfil Gestor",
    "perfil-invalido": "O perfil não existe, foi excluído ou não serve para este papel",
    "perfil-em-uso": "Há pessoas ou convites pendentes com este perfil",
    "perfil-original": "Os perfis originais não se renomeiam nem se excluem",
    "nome-de-perfil-indisponivel": "Já existe um perfil com este nome, ou o nome é reservado",
    "permissao-de-outro-papel": "O papel de origem do perfil não tem essa permissão",
    # Vídeos e keypoints (F06-05, #112): os status estão em senpai_backend.midia.erros.
    "armazenamento-nao-configurado": "Armazenamento de objetos não configurado",
    "armazenamento-indisponivel": "Armazenamento de objetos indisponível",
    "pose-nao-configurada": "Pesos aprovados do modelo de pose não configurados",
    "url-invalida": "URL temporária inválida ou vencida",
    "objeto-grande": "Arquivo maior que o permitido",
    "tipo-midia-invalido": "Tipo de arquivo não aceito",
    "intervalo-invalido": "Intervalo de bytes fora do arquivo",
    "objeto-divergente": "Arquivo diferente do declarado",
    "video-nao-enviado": "O arquivo do vídeo ainda não foi enviado",
    "video-indisponivel": "O vídeo não está na situação exigida",
    "sessao-nao-e-luta": "Só a sessão de luta aceita este pedido",
    "limite-videos": "A sessão já tem o máximo de 4 vídeos",
    "pose-invalida": "Keypoints fora do contrato pose.v1",
    "pose-modelo-nao-aprovado": "Keypoints de um modelo não aprovado",
    "limite-transmissoes": "A sessão já tem o máximo de 4 transmissões abertas",
    "transmissao-encerrada": "A transmissão já foi concluída, cancelada, abandonada ou falhou",
    "gateway-indisponivel": "O gateway de vídeo RTSP não está ligado ou não respondeu",
    "endereco-recusado": "Endereço RTSP recusado: use um IP da rede local permitida, com usuário e senha ou sem os dois",
    "fonte-ausente": "A transmissão não tem fonte RTSP no gateway",
    "so-no-app": "Só o app SenpAI Camera faz este pedido",
    "app-desligado": "Este servidor não aceita o app SenpAI Camera",
    "limite-cameras": "A conta já tem o máximo de 4 celulares anunciados",
    "camera-pausada": "A câmera do celular está pausada: volte ao app",
    "camera-em-uso": "O celular já está em outra câmera de uma luta ao vivo",
    # Análises e tarefas (F06-06, #114): os status estão em senpai_backend.analises.erros.
    "chave-idempotencia-ausente": "Cabeçalho Idempotency-Key obrigatório",
    "idempotencia-conflito": "Idempotency-Key já usada com outro pedido",
    "fila-cheia": "Muitas tarefas abertas; aguarde uma terminar",
    "perfil-nao-encontrado": "Perfil de regras sem versão aprovada",
    "parametros-invalidos": "Parâmetros que não valem para o tipo da sessão",
    "tarefa-encerrada": "A tarefa já terminou",
    "correcao-indisponivel": "Só análises de luta com keypoints podem ter Aka e Shiro corrigidos",
    "angulos-insuficientes": "A análise fundida exige 2 ou mais ângulos com análise",
    # Compartilhamento e revisões (F06-07a, #116): os status estão em senpai_backend.compartilhamento.erros.
    "destinatario-invalido": "A pessoa não é sensei nem gestor ativo deste dojo, ou não pode ver análises",
    "compartilhamento-encerrado": "O compartilhamento já foi revogado",
    "compartilhamento-conflito": "Outro pedido concedeu à mesma pessoa ao mesmo tempo; tente de novo",
    "evento-sem-avaliacao": "O golpe não tem avaliação para revisar",
    "revisao-invalida": "Só a decisão `discorda` leva veredito, e ela o exige",
    # Ensino (F06-07b, #117): os status estão em senpai_backend.ensino.erros.
    "atividade-cancelada": "A atividade já foi cancelada",
    "meta-encerrada": "A meta já foi concluída ou cancelada",
    "ligacao-invalida": "A sessão ou análise indicada não é do aluno, ou foram indicadas as duas",
    # Privacidade (F06-07c1, #118): os status estão em senpai_backend.privacidade.erros.
    "termo-desatualizado": "A versão do termo não é a vigente",
    "consentimento-do-responsavel": "Consentimentos do menor só pelo responsável",
    "consentimento-ausente": "Falta o consentimento vigente para esta finalidade",
    "consentimento-encerrado": "O consentimento já foi revogado",
    "consentimento-conflito": "Outro pedido concedeu a mesma finalidade ao mesmo tempo; tente de novo",
    "responsavel-menor": "O responsável precisa ser maior de idade",
    "responsavel-outro-email": "O pedido de responsável é para outro e-mail",
    # Exportação e exclusão (F06-07c2, #118): os status estão em senpai_backend.privacidade.erros e
    # senpai_backend.identidade.erros.
    "exportacao-em-andamento": "Já há uma exportação em andamento",
    "exportacao-indisponivel": "A exportação não está pronta ou já expirou",
    "reautenticacao-invalida": "Senha ou código de verificação incorretos",
    "exclusao-pendente": "A conta tem exclusão agendada; use o link do e-mail para cancelar",
    "exclusao-em-andamento": "A conta já tem exclusão agendada",
    "exclusao-em-execucao": "A exclusão já começou ou terminou e não pode mais ser cancelada",
    # Preparação física do app (SenpAI Mobile A2, Senpai_Mobile_Android#2): os status estão em senpai_backend.preparacao.erros.
    "versao-divergente": "O backup na nuvem mudou desde a versão informada",
    "versao-ausente": "Cabeçalho If-Match ou If-None-Match: * obrigatório",
    "documento-invalido": "O documento não é um backup senpai.treino aceito",
    # IA e fotos da preparação física (SenpAI Mobile A3 + A4, Senpai_Mobile_Android#3): status em
    # senpai_backend.preparacao.erros.
    "foto-nao-enviada": "O arquivo da foto ainda não foi enviado",
    "foto-indisponivel": "A foto não está pronta, já foi usada ou foi apagada",
    "ia-indisponivel": "A IA não está disponível neste servidor agora",
    # Laboratório de IA (F09-02, #278): os status estão em senpai_backend.laboratorio.erros.
    "fonte-com-videos": "A fonte já teve vídeos registrados: ela pode ser corrigida, mas não apagada",
    "licenca-retirada": "A licença já foi retirada",
    "licenca-outra-fonte": "A licença é de outra fonte",
    "video-repetido": "O vídeo já está registrado, pelo hash ou pelo ID do YouTube",
    "video-retirado": "O vídeo já foi retirado",
    "video-sem-bloqueio": "O vídeo não está bloqueado pelo legado, ou já foi liberado",
    "id-youtube-incompativel": "O ID do YouTube é obrigatório nos vídeos de canal e só vale neles",
    "video-sem-marca": 'O vídeo não está marcado como "não serve"',
    "extracao-bloqueada": "O vídeo não pode ser extraído agora: veja os motivos dele",
    "extracao-concluida": "As poses deste vídeo já foram extraídas",
    "extracao-encerrada": "A extração já foi encerrada",
    "pedaco-fora-de-ordem": "O pedaço não é o próximo da extração, ou falta algum",
    "pedaco-divergente": "O pedaço já foi recebido com outro conteúdo",
    "extracao-nao-concluida": "As poses deste vídeo não estão prontas, ou já foram apagadas",
    "sem-lutadores": "Ninguém marcou os lutadores deste vídeo ainda",
    "acompanhamento-aberto": "O acompanhamento dos lutadores ainda não chegou ao fim do vídeo",
    "poses-ilegiveis": "Não foi possível ler as poses guardadas deste vídeo",
    "marca-invalida": "O quadro não existe, a pessoa não está nele, ou a mesma pessoa foi marcada duas vezes",
    "sugestao-substituida": "O golpe não vale mais: os lutadores deste vídeo foram acompanhados de novo",
    "golpe-respondido": "Este golpe já tem resposta",
    "resposta-corrigida": "Esta resposta já foi corrigida",
    "golpe-ja-marcado": "Já há um golpe deste lutador marcado neste instante",
    "instante-invalido": "O instante está fora do trecho analisado do vídeo",
    "chave-invalida": "Chave do coletor inválida ou cancelada",
    "coletor-sem-chave": "O coletor ainda não tem chave: crie uma antes de buscar",
    "busca-aberta": "Já existe uma busca pedida ou em andamento",
    "busca-encerrada": "A busca já terminou ou foi cancelada",
    "canal-repetido": "O canal já está na lista",
    "canal-nao-identificado": "O coletor ainda não identificou o canal: faça uma busca antes",
    "canal-ja-identificado": "O canal já foi identificado",
    "canal-nao-autorizado": "O canal não tem autorização válida para baixar",
    "canal-invalido": "O endereço não é de um canal do YouTube",
    "licenca-ja-vencida": "O último dia da autorização já passou",
    "cookies-invalidos": "O arquivo não tem cookies do YouTube no formato esperado",
    "cookies-sem-conta": "Os cookies não são de uma conta conectada ao YouTube",
    "cookies-vencidos": "Os cookies já venceram",
}

_POR_STATUS = {404: "nao-encontrado", 405: "metodo-nao-permitido"}


class ErroCampo(BaseModel):
    local: list[str]
    tipo: str


class Problema(BaseModel):
    """Corpo de erro (RFC 9457) com as extensões `codigo`, `request_id` e `erros`."""

    type: str
    title: str
    status: int
    codigo: str
    detail: str | None = None
    request_id: str | None = None
    erros: list[ErroCampo] | None = None


class ProblemaHTTP(Exception):
    """Erro de uma rota que vira um problema com `codigo` conhecido."""

    def __init__(self, status: int, codigo: str) -> None:
        super().__init__(codigo)
        self.status = status
        self.codigo = codigo


def resposta(
    status: int,
    codigo: str,
    request_id: str | None,
    *,
    erros: list[ErroCampo] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    corpo = Problema(
        type=f"urn:senpai:erro:{codigo}",
        title=TITULOS[codigo],
        status=status,
        codigo=codigo,
        request_id=request_id,
        erros=erros,
    )
    return JSONResponse(corpo.model_dump(exclude_none=True), status_code=status, headers=headers, media_type=MEDIA_TYPE)


def documentar(status: int, *codigos: str) -> dict[int | str, dict[str, Any]]:
    """Resposta de erro para o OpenAPI de uma rota, com o corpo `Problema` e os códigos possíveis."""
    descricao = "; ".join(f"{TITULOS[codigo]} (`{codigo}`)" for codigo in codigos)
    esquema = {"$ref": "#/components/schemas/Problema"}
    return {status: {"description": descricao, "content": {MEDIA_TYPE: {"schema": esquema}}}}


def _request_id(request: Request) -> str | None:
    valor = getattr(request.state, "request_id", None)
    return valor if isinstance(valor, str) else None


async def _problema(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ProblemaHTTP)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _identidade(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroIdentidade)
    headers = None if exc.retry_apos is None else {"Retry-After": str(exc.retry_apos)}
    return resposta(exc.status, exc.codigo, _request_id(request), headers=headers)


async def _dojo(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroDojo)
    headers = None if exc.retry_apos is None else {"Retry-After": str(exc.retry_apos)}
    return resposta(exc.status, exc.codigo, _request_id(request), headers=headers)


async def _midia(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroMidia)
    erros = None
    if exc.motivo is not None:
        local = ["corpo"] if exc.quadro is None else ["quadro", str(exc.quadro)]
        erros = [ErroCampo(local=local, tipo=exc.motivo)]
    return resposta(exc.status, exc.codigo, _request_id(request), erros=erros, headers=exc.headers)


async def _analise(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroAnalise)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _compartilhamento(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroCompartilhamento)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _ensino(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroEnsino)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _privacidade(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroPrivacidade)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _preparacao(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroPreparacao)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _administracao(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroAdministracao)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _laboratorio(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroLaboratorio)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _http(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    codigo = _POR_STATUS.get(exc.status_code, "erro-http")
    return resposta(exc.status_code, codigo, _request_id(request), headers=exc.headers)


async def _ocupado(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, PoolEsgotado)
    return resposta(503, "servidor-ocupado", _request_id(request), headers={"Retry-After": "1"})


async def _validacao(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    erros = [ErroCampo(local=[str(parte) for parte in e["loc"]], tipo=str(e["type"])) for e in exc.errors()]
    return resposta(422, "entrada-invalida", _request_id(request), erros=erros)


def registrar(app: FastAPI) -> None:
    """Instala os tratadores de erro e o esquema `Problema` no OpenAPI."""
    app.add_exception_handler(ProblemaHTTP, _problema)
    app.add_exception_handler(ErroIdentidade, _identidade)
    app.add_exception_handler(ErroDojo, _dojo)
    app.add_exception_handler(ErroMidia, _midia)
    app.add_exception_handler(ErroAnalise, _analise)
    app.add_exception_handler(ErroCompartilhamento, _compartilhamento)
    app.add_exception_handler(ErroEnsino, _ensino)
    app.add_exception_handler(ErroPrivacidade, _privacidade)
    app.add_exception_handler(ErroAdministracao, _administracao)
    app.add_exception_handler(ErroPreparacao, _preparacao)
    app.add_exception_handler(ErroLaboratorio, _laboratorio)
    app.add_exception_handler(StarletteHTTPException, _http)
    app.add_exception_handler(RequestValidationError, _validacao)
    app.add_exception_handler(PoolEsgotado, _ocupado)
