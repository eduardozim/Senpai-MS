"""Sessões, análises, tarefas e histórico em `/api/v1/dojos/{id}` (F06-06, #114; S3 a S5, S8 e S9).

Todas as rotas exigem a sessão completa (com MFA) e um vínculo no dojo; cada kendoca só vê o que é seu. Professor e
gestor leem sessões, análises, eventos e histórico do kendoca que lhes concedeu o compartilhamento (F06-07a, #116):
nas listas, com `kendoca_id`. Dojo de que a pessoa não participa responde 404 (`nao-encontrado`); no próprio dojo,
recurso de outra pessoa sem o compartilhamento, ou sem o papel, 403 (`sem-permissao`). O progresso das tarefas também chega pelo WebSocket `/api/v1/ws` (`rotas/ws.py`).

A correção de Aka e Shiro (`POST /analises/{id}/correcoes`, F07-06a, #150; EE3) é uma análise nova, pedida pelo titular
como as outras, com `Idempotency-Key`; a original fica como está.

A análise fundida dos ângulos da luta (`POST /sessoes/{id}/analise-fundida`, F08-05a, #219) também é pedida pelo
titular, com `Idempotency-Key`; a tarefa não tem `pose_id`, porque usa os keypoints de cada ângulo.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, Field, StringConstraints

from senpai_backend.analises.erros import FALHAS, ErroAnalise
from senpai_backend.analises.servico import LIMITE_MAXIMO, LIMITE_PADRAO, DetalheAnalise, EventoAvaliado, Pedido
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoAnalises, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.sessoes import Lado, SessaoSaida, sessao_saida
from senpai_backend.models.dominio import Tarefa

router = APIRouter(prefix=f"{PREFIXO}/dojos", tags=["analises"], dependencies=[Depends(conferir_origem)])

Situacao = Literal["pendente", "executando", "concluida", "falhou", "cancelada"]
Chave = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,200}$")]
NomePerfil = Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,40}$")]
Modalidade = Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,40}$")]
_FALHAS = ", ".join(f"`{codigo}` ({texto})" for codigo, texto in FALHAS.items())


def erros_analises(*itens: dict[int | str, dict[str, object]]) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (
        documentar(401, "nao-autenticado", "sessao-expirada"),
        documentar(403, "sem-permissao", "conta-suspensa", "origem-recusada"),
        documentar(404, "nao-encontrado"),
        documentar(422, "entrada-invalida"),
        documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
        *itens,
    ):
        respostas.update(item)
    return respostas


class Trecho(BaseModel):
    inicio_ms: float = Field(ge=0)
    fim_ms: float = Field(gt=0)
    modalidade: Modalidade


class NovaAnalise(BaseModel):
    """Luta: `perfil` opcional (padrão: `normal`). Treino: `modalidade` e `trechos_ms` opcionais, sem perfil."""

    pose_id: uuid.UUID
    perfil: NomePerfil | None = None
    modalidade: Modalidade | None = None
    trechos_ms: list[Trecho] | None = Field(default=None, min_length=1, max_length=100)


class NovaFusao(BaseModel):
    """`perfil` opcional (padrão: `normal`): o nome escolhe também o quórum e o limiar da fusão (F7)."""

    perfil: NomePerfil | None = None


class PerfilSaida(BaseModel):
    """Perfil aprovado usado na análise. Quem aprovou fica na governança (ADR 0001)."""

    nome: str
    versao: int
    aprovado_em: date


class TarefaSaida(BaseModel):
    id: uuid.UUID
    situacao: Situacao
    sessao_id: uuid.UUID
    pose_id: uuid.UUID | None = Field(description="Os keypoints analisados; nulo na análise fundida (F08-05a)")
    perfil: str | None
    modalidade: str | None
    progresso: int = Field(description="Quadros processados")
    total: int | None = Field(description="Quadros dos keypoints (na análise fundida, a soma dos ângulos)")
    tentativas: int
    erro: str | None = Field(description=f"Código da falha, quando `falhou`: {_FALHAS}")
    analise_id: uuid.UUID | None
    criada_em: datetime
    iniciada_em: datetime | None
    concluida_em: datetime | None
    cancelamento_pedido_em: datetime | None


class AnaliseSaida(BaseModel):
    id: uuid.UUID
    sessao_id: uuid.UUID
    video_id: uuid.UUID | None
    pose_id: uuid.UUID | None
    esquema: Literal["match-analysis.v1", "training-analysis.v1", "fused-match-analysis.v1"]
    perfil: PerfilSaida | None
    modelo_sha256: str | None
    criada_em: datetime
    substitui_id: uuid.UUID | None = Field(description="A análise que esta corrige (correção de Aka e Shiro)")
    lados_invertidos: bool = Field(description="Aka e Shiro trocados em relação ao que o rastreamento decidiu")
    documento: dict[str, Any] = Field(
        description="match-analysis.v1, training-analysis.v1 ou fused-match-analysis.v1 (packages/schemas)"
    )


class AvaliacaoSaida(BaseModel):
    id: uuid.UUID
    esquema: Literal["strike-evaluation.v2"]
    veredito: Literal["VALIDO", "INVALIDO", "INCONCLUSIVO"]
    documento: dict[str, Any] = Field(description="strike-evaluation.v2 (packages/schemas)")


class EventoSaida(BaseModel):
    """Golpe avaliado (com `avaliacao`) ou de tipo indeterminado (`golpe_indeterminado`, sem avaliação)."""

    id: uuid.UUID
    tipo: Literal["golpe", "golpe_indeterminado"]
    quadro: int | None
    instante_ms: float | None
    dados: dict[str, Any]
    avaliacao: AvaliacaoSaida | None


class NotaTreino(BaseModel):
    """Só os números do treino, sem texto: a nota geral e a de cada pilar, de 0 a 100, ou nulas se não medidas."""

    kenshi_id: str
    overall: float | None
    pilares: dict[str, float | None]


class HistoricoItem(BaseModel):
    analise_id: uuid.UUID
    sessao_id: uuid.UUID
    esquema: Literal["match-analysis.v1", "training-analysis.v1", "fused-match-analysis.v1"]
    perfil: PerfilSaida | None
    criada_em: datetime
    avisos: list[str] = Field(description="Ressalvas (`flags`) do documento, como `sem_imagem`")
    contagem: dict[str, int] | None = Field(description="Golpes por veredito (só luta)")
    lado: Lado | None = Field(description="O lado do kendoca na luta, se ele disse (#194)")
    contagem_por_lado: dict[Lado, dict[str, int]] | None = Field(
        description="Golpes por veredito de cada lado, pelo `attacker_id` (só luta, inclusive a fundida; #194)"
    )
    treino: list[NotaTreino] | None = Field(description="Notas de 0 a 100 de cada kenshi (só treino; F07-07a, FF3)")
    angulos: int | None = Field(
        default=None, description="Quantos ângulos a análise fundida juntou (só fundida; F08-05b)"
    )


def tarefa_saida(tarefa: Tarefa) -> TarefaSaida:
    parametros = tarefa.parametros
    return TarefaSaida(
        id=tarefa.id,
        situacao=tarefa.situacao,  # type: ignore[arg-type]
        sessao_id=uuid.UUID(parametros["sessao_id"]),
        pose_id=None if parametros.get("pose_id") is None else uuid.UUID(parametros["pose_id"]),
        perfil=parametros.get("perfil"),
        modalidade=parametros.get("modalidade"),
        progresso=tarefa.progresso,
        total=tarefa.total,
        tentativas=tarefa.tentativas,
        erro=tarefa.erro,
        analise_id=tarefa.analise_id,
        criada_em=tarefa.criada_em,
        iniciada_em=tarefa.iniciada_em,
        concluida_em=tarefa.concluida_em,
        cancelamento_pedido_em=tarefa.cancelamento_pedido_em,
    )


def _perfil(detalhe: DetalheAnalise) -> PerfilSaida | None:
    p = detalhe.perfil
    return None if p is None else PerfilSaida(nome=p.nome, versao=p.versao, aprovado_em=p.aprovado_em)


def _analise(detalhe: DetalheAnalise) -> AnaliseSaida:
    a = detalhe.analise
    return AnaliseSaida(
        id=a.id,
        sessao_id=a.sessao_id,
        video_id=a.video_id,
        pose_id=a.pose_id,
        esquema=a.esquema,  # type: ignore[arg-type]
        perfil=_perfil(detalhe),
        modelo_sha256=a.modelo_sha256,
        criada_em=a.criada_em,
        substitui_id=a.substitui_id,
        lados_invertidos=detalhe.lados_invertidos,
        documento=a.documento,
    )


def _evento(item: EventoAvaliado) -> EventoSaida:
    e, av = item.evento, item.avaliacao
    avaliacao = None
    if av is not None:
        avaliacao = AvaliacaoSaida(id=av.id, esquema=av.esquema, veredito=av.veredito, documento=av.pilares)  # type: ignore[arg-type]
    return EventoSaida(
        id=e.id,
        tipo=e.tipo,  # type: ignore[arg-type]
        quadro=e.quadro,
        instante_ms=None if e.instante_ms is None else float(e.instante_ms),
        dados=e.dados,
        avaliacao=avaliacao,
    )


def _historico(detalhe: DetalheAnalise) -> HistoricoItem:
    a = detalhe.analise
    return HistoricoItem(
        analise_id=a.id,
        sessao_id=a.sessao_id,
        esquema=a.esquema,  # type: ignore[arg-type]
        perfil=_perfil(detalhe),
        criada_em=a.criada_em,
        avisos=list(a.documento.get("flags", [])),
        contagem=a.documento.get("counts"),
        lado=detalhe.lado if a.esquema in LUTA else None,  # type: ignore[arg-type]
        contagem_por_lado=_contagem_por_lado(a.esquema, a.documento),
        treino=_notas_treino(a.documento) if a.esquema == "training-analysis.v1" else None,
        angulos=len(a.documento["cameras"]) if a.esquema == "fused-match-analysis.v1" else None,
    )


LUTA = ("match-analysis.v1", "fused-match-analysis.v1")


def _contagem_por_lado(esquema: str, documento: dict[str, Any]) -> dict[Lado, dict[str, int]] | None:
    if esquema == "match-analysis.v1":
        return contagem_por_lado(documento)
    if esquema == "fused-match-analysis.v1":
        return contagem_por_lado_fundida(documento)
    return None


def contagem_por_lado_fundida(documento: dict[str, Any]) -> dict[Lado, dict[str, int]]:
    """O mesmo da luta, na fundida: cada golpe fundido traz `attacker_id` e `status` (F08-05b, R4).

    A fundida não tem golpe de tipo indeterminado à parte: o candidato sem tipo entra no golpe como câmera
    inconclusiva. `INDETERMINADO` fica 0, com as mesmas chaves da luta.
    """
    lados: dict[Lado, dict[str, int]] = {
        "AKA": {"VALIDO": 0, "INVALIDO": 0, "INCONCLUSIVO": 0, "INDETERMINADO": 0},
        "SHIRO": {"VALIDO": 0, "INVALIDO": 0, "INCONCLUSIVO": 0, "INDETERMINADO": 0},
    }
    for golpe in documento.get("strikes", []):
        lado, situacao = golpe.get("attacker_id"), golpe.get("status")
        if lado in lados and situacao in lados[lado]:
            lados[lado][situacao] += 1
    return lados


def contagem_por_lado(documento: dict[str, Any]) -> dict[Lado, dict[str, int]]:
    """Golpes por veredito de cada lado, com as mesmas chaves de `counts`. Só conta; não muda nenhuma regra."""
    zero = {"VALIDO": 0, "INVALIDO": 0, "INCONCLUSIVO": 0, "INDETERMINADO": 0}
    lados: dict[Lado, dict[str, int]] = {"AKA": dict(zero), "SHIRO": dict(zero)}
    for golpe in documento.get("strikes", []):
        avaliacao = golpe.get("evaluation", {})
        lado, situacao = avaliacao.get("attacker_id"), avaliacao.get("decision", {}).get("status")
        if lado in lados and situacao in lados[lado]:
            lados[lado][situacao] += 1
    for golpe in documento.get("undetermined", []):
        if golpe.get("attacker_id") in lados:
            lados[golpe["attacker_id"]]["INDETERMINADO"] += 1
    return lados


def _notas_treino(documento: dict[str, Any]) -> list[NotaTreino]:
    return [
        NotaTreino(
            kenshi_id=str(k["kenshi_id"]),
            overall=k.get("overall"),
            pilares={nome: p.get("score") for nome, p in k.get("pillars", {}).items()},
        )
        for k in documento.get("kenshis", [])
    ]


Limite = Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)]
Antes = Annotated[datetime | None, Query(description="Pagina: só itens criados antes deste instante")]
Esquema = Annotated[
    Literal["match-analysis.v1", "training-analysis.v1", "fused-match-analysis.v1"] | None,
    Query(description="Só um esquema; para luta com e sem fusão, use `tipo`"),
]
Tipo = Annotated[
    Literal["luta", "treino"] | None,
    Query(description="Só lutas (a de um ângulo e a fundida; F08-05b) ou só treinos"),
]
KendocaId = Annotated[
    uuid.UUID | None,
    Query(description="Kendoca que compartilhou com a pessoa (F06-07a); sem ele, as próprias"),
]


@router.get(
    "/{dojo_id}/sessoes",
    summary="As próprias sessões, ou as de quem compartilhou, da mais nova para a mais antiga",
    responses=erros_analises(),
)
def listar_sessoes(
    dojo_id: uuid.UUID,
    servico: ServicoAnalises,
    limite: Limite = LIMITE_PADRAO,
    antes: Antes = None,
    kendoca_id: KendocaId = None,
) -> list[SessaoSaida]:
    return [sessao_saida(s) for s in servico.listar_sessoes(dojo_id, limite, antes, kendoca_id)]


@router.post(
    "/{dojo_id}/sessoes/{sessao_id}/analises",
    status_code=202,
    summary="Pede a análise dos keypoints da sessão (exige Idempotency-Key). Repetir o pedido devolve a mesma tarefa",
    responses=erros_analises(
        {200: {"description": "Pedido repetido: a mesma tarefa de antes"}},
        documentar(409, "idempotencia-conflito"),
        documentar(422, "perfil-nao-encontrado", "parametros-invalidos", "entrada-invalida"),
        documentar(428, "chave-idempotencia-ausente"),
        documentar(429, "fila-cheia"),
    ),
)
def pedir_analise(
    dojo_id: uuid.UUID,
    sessao_id: uuid.UUID,
    dados: NovaAnalise,
    servico: ServicoAnalises,
    response: Response,
    chave: Annotated[Chave | None, Header(alias="Idempotency-Key")] = None,
) -> TarefaSaida:
    if chave is None:
        raise ErroAnalise("chave-idempotencia-ausente")
    trechos = None if dados.trechos_ms is None else [(t.inicio_ms, t.fim_ms, t.modalidade) for t in dados.trechos_ms]
    pedido = Pedido(dados.pose_id, dados.perfil, dados.modalidade, trechos)
    tarefa, criada = servico.pedir_analise(dojo_id, sessao_id, chave, pedido)
    if not criada:
        response.status_code = 200
    return tarefa_saida(tarefa)


@router.post(
    "/{dojo_id}/sessoes/{sessao_id}/analise-fundida",
    status_code=202,
    summary="Pede a análise fundida dos ângulos da luta (só o titular; exige Idempotency-Key e 2 ou mais ângulos "
    "com análise)",
    responses=erros_analises(
        {200: {"description": "Pedido repetido: a mesma tarefa de antes"}},
        documentar(409, "idempotencia-conflito", "sessao-nao-e-luta", "angulos-insuficientes"),
        documentar(422, "perfil-nao-encontrado", "entrada-invalida"),
        documentar(428, "chave-idempotencia-ausente"),
        documentar(429, "fila-cheia"),
    ),
)
def pedir_fusao(
    dojo_id: uuid.UUID,
    sessao_id: uuid.UUID,
    dados: NovaFusao,
    servico: ServicoAnalises,
    response: Response,
    chave: Annotated[Chave | None, Header(alias="Idempotency-Key")] = None,
) -> TarefaSaida:
    if chave is None:
        raise ErroAnalise("chave-idempotencia-ausente")
    tarefa, criada = servico.pedir_fusao(dojo_id, sessao_id, chave, dados.perfil)
    if not criada:
        response.status_code = 200
    return tarefa_saida(tarefa)


@router.get(
    "/{dojo_id}/tarefas/{tarefa_id}", summary="Situação e progresso da própria tarefa", responses=erros_analises()
)
def ver_tarefa(dojo_id: uuid.UUID, tarefa_id: uuid.UUID, servico: ServicoAnalises) -> TarefaSaida:
    return tarefa_saida(servico.ver_tarefa(dojo_id, tarefa_id))


@router.post(
    "/{dojo_id}/tarefas/{tarefa_id}/cancelar",
    summary="Cancela a própria tarefa: pendente, na hora; em execução, no próximo lote de quadros",
    responses=erros_analises(documentar(409, "tarefa-encerrada")),
)
def cancelar(dojo_id: uuid.UUID, tarefa_id: uuid.UUID, servico: ServicoAnalises) -> TarefaSaida:
    return tarefa_saida(servico.cancelar(dojo_id, tarefa_id))


@router.get(
    "/{dojo_id}/analises/{analise_id}",
    summary="A própria análise, ou a de quem compartilhou, com o documento",
    responses=erros_analises(),
)
def ver_analise(dojo_id: uuid.UUID, analise_id: uuid.UUID, servico: ServicoAnalises) -> AnaliseSaida:
    return _analise(servico.ver_analise(dojo_id, analise_id))


class NovaCorrecao(BaseModel):
    tipo: Literal["inverter_aka_shiro"]


@router.post(
    "/{dojo_id}/analises/{analise_id}/correcoes",
    status_code=202,
    summary="Pede a análise da mesma luta com Aka e Shiro trocados (só o titular; exige Idempotency-Key)",
    responses=erros_analises(
        {200: {"description": "Pedido repetido: a mesma tarefa de antes"}},
        documentar(409, "idempotencia-conflito", "correcao-indisponivel"),
        documentar(428, "chave-idempotencia-ausente"),
        documentar(429, "fila-cheia"),
    ),
)
def corrigir(
    dojo_id: uuid.UUID,
    analise_id: uuid.UUID,
    dados: NovaCorrecao,
    servico: ServicoAnalises,
    response: Response,
    chave: Annotated[Chave | None, Header(alias="Idempotency-Key")] = None,
) -> TarefaSaida:
    if chave is None:
        raise ErroAnalise("chave-idempotencia-ausente")
    tarefa, criada = servico.corrigir_lados(dojo_id, analise_id, chave)
    if not criada:
        response.status_code = 200
    return tarefa_saida(tarefa)


@router.get(
    "/{dojo_id}/analises/{analise_id}/eventos",
    summary="Golpes da análise de luta (própria ou compartilhada), com as avaliações",
    responses=erros_analises(),
)
def eventos(dojo_id: uuid.UUID, analise_id: uuid.UUID, servico: ServicoAnalises) -> list[EventoSaida]:
    return [_evento(item) for item in servico.eventos(dojo_id, analise_id)]


@router.get(
    "/{dojo_id}/historico",
    summary="Histórico das próprias análises, ou das de quem compartilhou, da mais nova para a mais antiga",
    responses=erros_analises(),
)
def historico(
    dojo_id: uuid.UUID,
    servico: ServicoAnalises,
    limite: Limite = LIMITE_PADRAO,
    antes: Antes = None,
    kendoca_id: KendocaId = None,
    antes_id: Annotated[
        uuid.UUID | None, Query(description="Pagina: o `analise_id` do último item; desempata o mesmo instante")
    ] = None,
    esquema: Esquema = None,
    tipo: Tipo = None,
    desde: Annotated[datetime | None, Query(description="Desde este instante, inclusive")] = None,
    ate: Annotated[datetime | None, Query(description="Até este instante, exclusive")] = None,
    sem_substituidas: Annotated[
        bool,
        Query(
            description=(
                "Deixa de fora a análise que uma correção substituiu (#194) e as de cada ângulo de sessões com "
                "análises de 2 ou mais vídeos diferentes (F08-03), para a mesma luta não contar duas vezes no painel; "
                "essa luta conta pela análise fundida vigente (F08-05b)"
            )
        ),
    ] = False,
) -> list[HistoricoItem]:
    detalhes = servico.historico(
        dojo_id,
        limite,
        antes,
        kendoca_id,
        antes_id=antes_id,
        esquema=esquema,
        tipo=tipo,
        desde=desde,
        ate=ate,
        sem_substituidas=sem_substituidas,
    )
    return [_historico(d) for d in detalhes]
