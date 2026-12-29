"""Busca de vídeos do laboratório (F09 entrega 2, #299; decisões LH, LI e LJ).

- **`/api/v1/admin/laboratorio`:** canais, buscas, ajustes, chave do coletor, conta de download e regulamentos. Só o
  administrador da plataforma.
- **`/api/v1/coletor`:** o que o coletor faz com a chave dele. Uma sessão não entra aqui, e a chave não entra em nenhuma
  outra rota.

Os cookies da conta de download só entram por `PUT /conta` e só saem para o coletor (LJ1, LJ2).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoBusca, ServicoColeta, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.laboratorio import TAMANHO_MAXIMO, Referencia
from senpai_backend.laboratorio import cookies
from senpai_backend.laboratorio.busca import Achado, Ajustes, Autorizacao, CanalSituacao
from senpai_backend.models.base import SHA256_PATTERN
from senpai_backend.models.busca import CANDIDATE_TITLE_MAX, CHANNEL_ID_PATTERN, LabCandidato
from senpai_backend.models.laboratorio import SOURCE_ADDRESS_MAX, SOURCE_NAME_MAX, YOUTUBE_ID_PATTERN

admin = APIRouter(prefix=f"{PREFIXO}/admin/laboratorio", tags=["laboratorio"], dependencies=[Depends(conferir_origem)])
coletor = APIRouter(prefix=f"{PREFIXO}/coletor", tags=["coletor"])

SituacaoCanal = Literal["aguardando", "autorizado", "rejeitado"]
SituacaoBusca = Literal["pedida", "andando", "concluida", "interrompida", "cancelada"]
AvisoBusca = Literal["youtube-recusou", "sem-espaco", "limite-da-pasta", "sem-conexao", "outro"]
SituacaoConta = Literal["nao-testada", "funcionando", "recusada"]
Falha = Literal["longo", "indisponivel", "sem-formato", "outro"]
Regulamento = Literal["fik-regras-2021", "fik-revisao-2023", "fik-manual-2025"]
ACHADOS_MAXIMO = 200
DURACAO_MAXIMA_S = 7 * 24 * 3600

IdCanal = Annotated[str, StringConstraints(pattern=CHANNEL_ID_PATTERN)]
IdVideo = Annotated[str, StringConstraints(pattern=YOUTUBE_ID_PATTERN)]
NomeCanal = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SOURCE_NAME_MAX)]
Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CANDIDATE_TITLE_MAX)]
Consulta = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Sha256 = Annotated[str, StringConstraints(pattern=SHA256_PATTERN)]


def _erros(*itens: dict[int | str, dict[str, object]]) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (
        documentar(401, "nao-autenticado", "sessao-expirada"),
        documentar(403, "sem-permissao", "conta-suspensa", "origem-recusada"),
        documentar(422, "entrada-invalida"),
        documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
        *itens,
    ):
        respostas.update(item)
    return respostas


def _erros_coletor(*itens: dict[int | str, dict[str, object]]) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (
        documentar(400, "credencial-ambigua"),
        documentar(401, "chave-invalida"),
        documentar(422, "entrada-invalida"),
        documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
        *itens,
    ):
        respostas.update(item)
    return respostas


_AUSENTE = documentar(404, "nao-encontrado")
_ENCERRADA = documentar(409, "busca-encerrada")


class _Saida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CanalEntrada(BaseModel):
    endereco: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SOURCE_ADDRESS_MAX)] = (
        Field(description="Link do canal: youtube.com/channel/… ou youtube.com/@…")
    )


class AutorizacaoEntrada(BaseModel):
    """As quatro garantias precisam ser confirmadas, todas (LH1)."""

    permite_treino: Literal[True] = Field(description="O dono permite treinar modelos de IA")
    permite_comercial: Literal[True] = Field(description="O dono permite uso comercial")
    sem_menores: Literal[True] = Field(description="Declaração: não há menores nos vídeos")
    filmados_autorizaram: Literal[True] = Field(description="Declaração: todos os filmados autorizaram")
    vale_ate: date | None = Field(default=None, description="Último dia de validade; nulo quer dizer sem prazo")
    referencia: Referencia = Field(description="Onde está o documento; nunca o contrato nem dados pessoais")


class ExemploSaida(BaseModel):
    youtube_id: str
    titulo: str
    duracao_s: int | None


class CanalSaida(BaseModel):
    id: uuid.UUID
    youtube_id: str | None = Field(description="Nulo enquanto o coletor não identificar o canal colado pelo apelido")
    apelido: str | None
    nome: str
    situacao: SituacaoCanal
    fonte_id: uuid.UUID | None
    encontrado_em: datetime
    decidido_em: datetime | None
    pode_baixar: bool = Field(description="Se há uma autorização que vale hoje")
    vale_ate: date | None = Field(description="Último dia da autorização de hoje, se tiver prazo")
    exemplos: list[ExemploSaida]
    novos: int = Field(description="Vídeos encontrados que ainda não foram baixados")
    baixados: int


class BuscaSaida(_Saida):
    id: uuid.UUID
    situacao: SituacaoBusca
    aviso: AvisoBusca | None = Field(description="Por que foi interrompida")
    canais_novos: int
    videos_novos: int
    baixados: int
    pedida_em: datetime
    iniciada_em: datetime | None
    encerrada_em: datetime | None


class AjustesDados(_Saida):
    consultas: list[Consulta] = Field(min_length=1, max_length=50)
    resultados: int = Field(ge=1, le=50, description="Resultados por consulta")
    videos_por_rodada: int = Field(ge=1, le=50)
    duracao_maxima_min: int = Field(ge=1, le=240)
    limite_gb: int = Field(ge=1, le=2000, description="Quanto os vídeos baixados podem ocupar")
    reserva_gb: int = Field(ge=5, le=2000, description="Quanto tem de sobrar livre no disco")


class ColetorSaida(BaseModel):
    tem_chave: bool
    criada_em: datetime | None
    usada_em: datetime | None = Field(description="Última vez em que o coletor se apresentou")


class ChaveSaida(BaseModel):
    chave: str = Field(description="Mostrada só agora")
    criada_em: datetime


class ContaDownloadEntrada(BaseModel):
    cookies: SecretStr = Field(min_length=1, max_length=cookies.TAMANHO_MAXIMO, description="O arquivo cookies.txt")
    conta_separada: Literal[True] = Field(description="Confirmação: é uma conta separada, não a pessoal (LJ5)")


class ContaDownloadSaida(BaseModel):
    guardada: bool
    enviada_em: datetime | None
    situacao: SituacaoConta | None
    situacao_em: datetime | None


class RegulamentoSaida(_Saida):
    codigo: Regulamento
    sha256: str
    tamanho_bytes: int
    conferido_em: datetime
    mudou_em: datetime | None = Field(description="Quando o arquivo ficou diferente do anterior; nulo se nunca mudou")


def _canal(situacao: CanalSituacao) -> CanalSaida:
    c = situacao.canal
    return CanalSaida(
        id=c.id,
        youtube_id=c.youtube_id,
        apelido=c.apelido,
        nome=c.nome,
        situacao=c.situacao,  # type: ignore[arg-type]
        fonte_id=c.fonte_id,
        encontrado_em=c.encontrado_em,
        decidido_em=c.decidido_em,
        pode_baixar=situacao.licenca is not None,
        vale_ate=None if situacao.licenca is None else situacao.licenca.vale_ate,
        exemplos=[
            ExemploSaida(youtube_id=e.youtube_id, titulo=e.titulo, duracao_s=e.duracao_s) for e in situacao.exemplos
        ],
        novos=situacao.novos,
        baixados=situacao.baixados,
    )


@admin.get("/canais", summary="Canais encontrados ou colados (administrador)", responses=_erros())
def canais(servico: ServicoBusca) -> list[CanalSaida]:
    return [_canal(c) for c in servico.canais()]


@admin.post(
    "/canais",
    status_code=201,
    summary="Inclui um canal pelo link, à espera de autorização (administrador)",
    responses=_erros(documentar(409, "canal-repetido"), documentar(422, "entrada-invalida", "canal-invalido")),
)
def colar_canal(dados: CanalEntrada, servico: ServicoBusca) -> CanalSaida:
    return _canal(servico.colar_canal(dados.endereco))


@admin.post(
    "/canais/{canal_id}/autorizar",
    summary="Autoriza o canal ou renova a autorização, criando a licença (administrador)",
    responses=_erros(
        _AUSENTE,
        documentar(409, "canal-nao-identificado"),
        documentar(422, "entrada-invalida", "licenca-ja-vencida"),
    ),
)
def autorizar_canal(canal_id: uuid.UUID, dados: AutorizacaoEntrada, servico: ServicoBusca) -> CanalSaida:
    return _canal(servico.autorizar_canal(canal_id, Autorizacao(dados.vale_ate, dados.referencia)))


@admin.post(
    "/canais/{canal_id}/rejeitar",
    summary="Rejeita o canal e retira as licenças dele, se houver (administrador)",
    responses=_erros(_AUSENTE),
)
def rejeitar_canal(canal_id: uuid.UUID, servico: ServicoBusca) -> CanalSaida:
    return _canal(servico.rejeitar_canal(canal_id))


@admin.get("/buscas", summary="As últimas buscas (administrador)", responses=_erros())
def buscas(servico: ServicoBusca) -> list[BuscaSaida]:
    return [BuscaSaida.model_validate(b) for b in servico.buscas()]


@admin.post(
    "/buscas",
    status_code=201,
    summary="Pede uma busca ao coletor (administrador)",
    responses=_erros(documentar(409, "busca-aberta", "coletor-sem-chave")),
)
def pedir_busca(servico: ServicoBusca) -> BuscaSaida:
    return BuscaSaida.model_validate(servico.pedir_busca())


@admin.post(
    "/buscas/{busca_id}/cancelar",
    summary="Cancela a busca; o coletor para no próximo pedido (administrador)",
    responses=_erros(_AUSENTE, _ENCERRADA),
)
def cancelar_busca(busca_id: uuid.UUID, servico: ServicoBusca) -> BuscaSaida:
    return BuscaSaida.model_validate(servico.cancelar_busca(busca_id))


@admin.get("/ajustes", summary="Consultas e limites da busca (administrador)", responses=_erros())
def ajustes(servico: ServicoBusca) -> AjustesDados:
    return AjustesDados.model_validate(servico.ajustes())


@admin.put("/ajustes", summary="Muda as consultas e os limites da busca (administrador)", responses=_erros())
def ajustar(dados: AjustesDados, servico: ServicoBusca) -> AjustesDados:
    return AjustesDados.model_validate(servico.ajustar(Ajustes(**dados.model_dump())))


@admin.get("/coletor", summary="Se o coletor tem chave e quando foi usada (administrador)", responses=_erros())
def situacao_coletor(servico: ServicoBusca) -> ColetorSaida:
    atual = servico.coletor()
    if atual is None:
        return ColetorSaida(tem_chave=False, criada_em=None, usada_em=None)
    return ColetorSaida(tem_chave=True, criada_em=atual.criada_em, usada_em=atual.usada_em)


@admin.post(
    "/coletor/chave",
    status_code=201,
    summary="Cria a chave do coletor, mostrada só agora; a anterior deixa de valer (administrador)",
    responses=_erros(),
)
def criar_chave(servico: ServicoBusca) -> ChaveSaida:
    criada, chave = servico.criar_chave()
    return ChaveSaida(chave=chave, criada_em=criada.criada_em)


@admin.delete(
    "/coletor/chave", status_code=204, summary="Cancela a chave do coletor (administrador)", responses=_erros(_AUSENTE)
)
def cancelar_chave(servico: ServicoBusca) -> None:
    servico.cancelar_chave()


def _conta(servico: ServicoBusca) -> ContaDownloadSaida:
    atual = servico.conta()
    if atual is None:
        return ContaDownloadSaida(guardada=False, enviada_em=None, situacao=None, situacao_em=None)
    return ContaDownloadSaida(
        guardada=True,
        enviada_em=atual.enviada_em,
        situacao=atual.situacao,  # type: ignore[arg-type]
        situacao_em=atual.situacao_em,
    )


@admin.get("/conta", summary="Situação da conta de download, sem os cookies (administrador)", responses=_erros())
def conta(servico: ServicoBusca) -> ContaDownloadSaida:
    return _conta(servico)


@admin.put(
    "/conta",
    summary="Guarda os cookies da conta de download, cifrados; ninguém os vê depois (administrador)",
    responses=_erros(documentar(422, "entrada-invalida", "cookies-invalidos", "cookies-sem-conta", "cookies-vencidos")),
)
def guardar_conta(dados: ContaDownloadEntrada, servico: ServicoBusca) -> ContaDownloadSaida:
    servico.guardar_conta(dados.cookies.get_secret_value())
    return _conta(servico)


@admin.delete(
    "/conta",
    status_code=204,
    summary="Apaga os cookies da conta de download (administrador)",
    responses=_erros(_AUSENTE),
)
def apagar_conta(servico: ServicoBusca) -> None:
    servico.apagar_conta()


@admin.get("/regulamentos", summary="Regulamentos oficiais conferidos pelo coletor (administrador)", responses=_erros())
def regulamentos(servico: ServicoBusca) -> list[RegulamentoSaida]:
    return [RegulamentoSaida.model_validate(r) for r in servico.regulamentos()]


# --- Coletor -----------------------------------------------------------------------------------------------------------


class ProximaEntrada(BaseModel):
    agendada: bool = Field(default=False, description="Abre uma busca, se não houver, numa rodada agendada")


class CanalAutorizado(BaseModel):
    id: uuid.UUID
    youtube_id: str


class CanalAIdentificar(BaseModel):
    id: uuid.UUID
    apelido: str


class TrabalhoSaida(BaseModel):
    busca_id: uuid.UUID
    ajustes: AjustesDados
    autorizados: list[CanalAutorizado] = Field(description="Canais com autorização válida hoje")
    a_identificar: list[CanalAIdentificar] = Field(description="Canais colados pelo apelido, ainda sem ID")
    tem_conta: bool = Field(description="Se há cookies guardados para baixar")


class ProximaSaida(BaseModel):
    trabalho: TrabalhoSaida | None = Field(description="Nulo quando não há busca pedida")


class AchadoEntrada(BaseModel):
    youtube_id: IdVideo
    titulo: Titulo
    duracao_s: int | None = Field(default=None, gt=0, le=DURACAO_MAXIMA_S)
    canal_youtube_id: IdCanal
    canal_nome: NomeCanal


class AchadosEntrada(BaseModel):
    achados: list[AchadoEntrada] = Field(min_length=1, max_length=ACHADOS_MAXIMO)


class ContagensSaida(_Saida):
    canais_novos: int
    videos_novos: int


class IdentificacaoEntrada(BaseModel):
    youtube_id: IdCanal
    nome: NomeCanal


class DownloadSaida(BaseModel):
    candidato_id: uuid.UUID
    youtube_id: str


class DownloadEntrada(BaseModel):
    candidato_id: uuid.UUID
    sha256: Sha256
    tamanho_bytes: int = Field(gt=0, le=TAMANHO_MAXIMO)


class DownloadRegistrado(BaseModel):
    video_id: uuid.UUID


class FalhaEntrada(BaseModel):
    candidato_id: uuid.UUID
    falha: Falha


class CookiesSaida(BaseModel):
    cookies: str = Field(description="O arquivo cookies.txt, só com as linhas do YouTube")


class ResultadoConta(BaseModel):
    funcionou: bool


class FimBusca(BaseModel):
    aviso: AvisoBusca | None = Field(default=None, description="Por que parou antes do fim; nulo quando terminou")


class RegulamentoEntrada(BaseModel):
    sha256: Sha256
    tamanho_bytes: int = Field(gt=0, le=TAMANHO_MAXIMO)


def _download(candidato: LabCandidato) -> DownloadSaida:
    return DownloadSaida(candidato_id=candidato.id, youtube_id=candidato.youtube_id)


@coletor.post("/buscas/proxima", summary="Começa ou continua a busca pedida (coletor)", responses=_erros_coletor())
def proxima(dados: ProximaEntrada, servico: ServicoColeta) -> ProximaSaida:
    trabalho = servico.proxima(dados.agendada)
    if trabalho is None:
        return ProximaSaida(trabalho=None)
    return ProximaSaida(
        trabalho=TrabalhoSaida(
            busca_id=trabalho.busca.id,
            ajustes=AjustesDados.model_validate(trabalho.ajustes),
            autorizados=[CanalAutorizado(id=c.id, youtube_id=str(c.youtube_id)) for c in trabalho.autorizados],
            a_identificar=[CanalAIdentificar(id=c.id, apelido=str(c.apelido)) for c in trabalho.a_identificar],
            tem_conta=trabalho.tem_conta,
        )
    )


@coletor.post(
    "/buscas/{busca_id}/achados",
    summary="Envia os vídeos encontrados e os canais deles (coletor)",
    responses=_erros_coletor(_AUSENTE, _ENCERRADA),
)
def achados(busca_id: uuid.UUID, dados: AchadosEntrada, servico: ServicoColeta) -> ContagensSaida:
    itens = [Achado(**a.model_dump()) for a in dados.achados]
    return ContagensSaida.model_validate(servico.achados(busca_id, itens))


@coletor.post(
    "/buscas/{busca_id}/canais/{canal_id}/identificar",
    status_code=204,
    summary="Informa o ID do canal colado pelo apelido (coletor)",
    responses=_erros_coletor(_AUSENTE, documentar(409, "busca-encerrada", "canal-ja-identificado")),
)
def identificar(busca_id: uuid.UUID, canal_id: uuid.UUID, dados: IdentificacaoEntrada, servico: ServicoColeta) -> None:
    servico.identificar(busca_id, canal_id, dados.youtube_id, dados.nome)


@coletor.get(
    "/buscas/{busca_id}/downloads",
    summary="O que falta baixar nesta rodada, só de canais autorizados hoje (coletor)",
    responses=_erros_coletor(_AUSENTE, _ENCERRADA),
)
def downloads(busca_id: uuid.UUID, servico: ServicoColeta) -> list[DownloadSaida]:
    return [_download(c) for c in servico.downloads(busca_id)]


@coletor.post(
    "/buscas/{busca_id}/downloads",
    summary="Registra um vídeo baixado, com a licença do canal; repetir não muda nada (coletor)",
    responses=_erros_coletor(_AUSENTE, documentar(409, "busca-encerrada", "canal-nao-autorizado", "video-repetido")),
)
def registrar_download(busca_id: uuid.UUID, dados: DownloadEntrada, servico: ServicoColeta) -> DownloadRegistrado:
    video_id = servico.baixado(busca_id, dados.candidato_id, dados.sha256, dados.tamanho_bytes)
    return DownloadRegistrado(video_id=video_id)


@coletor.post(
    "/buscas/{busca_id}/falhas",
    status_code=204,
    summary="Informa que um vídeo não pôde ser baixado (coletor)",
    responses=_erros_coletor(_AUSENTE, documentar(409, "busca-encerrada", "video-repetido")),
)
def registrar_falha(busca_id: uuid.UUID, dados: FalhaEntrada, servico: ServicoColeta) -> None:
    servico.falhou(busca_id, dados.candidato_id, dados.falha)


@coletor.get(
    "/buscas/{busca_id}/conta",
    summary="Os cookies da conta de download, só durante uma busca com canal autorizado (coletor)",
    responses=_erros_coletor(_AUSENTE, documentar(409, "busca-encerrada", "canal-nao-autorizado")),
)
def cookies_da_conta(busca_id: uuid.UUID, servico: ServicoColeta) -> CookiesSaida:
    return CookiesSaida(cookies=servico.cookies(busca_id))


@coletor.post(
    "/buscas/{busca_id}/conta/resultado",
    status_code=204,
    summary="Informa se o YouTube aceitou a conta (coletor)",
    responses=_erros_coletor(_AUSENTE, _ENCERRADA),
)
def resultado_da_conta(busca_id: uuid.UUID, dados: ResultadoConta, servico: ServicoColeta) -> None:
    servico.conta_usada(busca_id, dados.funcionou)


@coletor.post(
    "/buscas/{busca_id}/encerrar",
    summary="Encerra a busca, com o aviso se parou antes do fim (coletor)",
    responses=_erros_coletor(_AUSENTE, _ENCERRADA),
)
def encerrar(busca_id: uuid.UUID, dados: FimBusca, servico: ServicoColeta) -> BuscaSaida:
    return BuscaSaida.model_validate(servico.encerrar(busca_id, dados.aviso))


@coletor.put(
    "/regulamentos/{codigo}",
    summary="Registra o hash de um regulamento oficial e se ele mudou (coletor)",
    responses=_erros_coletor(),
)
def conferir_regulamento(codigo: Regulamento, dados: RegulamentoEntrada, servico: ServicoColeta) -> RegulamentoSaida:
    return RegulamentoSaida.model_validate(servico.regulamento(codigo, dados.sha256, dados.tamanho_bytes))
