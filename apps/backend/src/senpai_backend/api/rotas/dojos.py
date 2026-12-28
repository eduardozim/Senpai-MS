"""Dojos, convites e vínculos em `/api/v1/dojos` (F06-04, #110; decisões Q5 a Q8).

Todas as rotas exigem a sessão completa (com MFA). Dojo de que a pessoa não participa responde 404
(`nao-encontrado`); no próprio dojo, sem o papel, 403 (`sem-permissao`).

Desde a #173 (ADR 0014), a graduação é um código de lista fechada, atribuído pelo gestor ou pelo administrador.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoDojos, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.dojos.permissoes import PerfilLido, Permissao
from senpai_backend.dojos.servico import Acesso, ConviteVisto, MeuVinculo, situacao_convite

Acao = Annotated[str, StringConstraints(pattern=r"^[a-z_-]{1,40}(\.[a-z_]{1,40})?$")]
NomeDojo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Papel = Literal["gestor", "professor", "kendoca"]
# Mesma lista de `models.dominio.GRADES` (conferido em teste). Nulo: não informada.
Graduacao = Literal[
    "sem",
    "kyu6",
    "kyu5",
    "kyu4",
    "kyu3",
    "kyu2",
    "kyu1",
    "dan1",
    "dan2",
    "dan3",
    "dan4",
    "dan5",
    "dan6",
    "dan7",
    "dan8",
    "dan9",
    "dan10",
]
SituacaoConta = Literal[
    "pendente_email",
    "pendente_responsavel",
    "ativa",
    "suspensa",
    "suspensa_responsavel",
    "exclusao_pendente",
    "excluida",
]

router = APIRouter(prefix=f"{PREFIXO}/dojos", tags=["dojos"], dependencies=[Depends(conferir_origem)])


def _erros(*itens: dict[int | str, dict[str, object]]) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (
        documentar(401, "nao-autenticado", "sessao-expirada"),
        documentar(403, "sem-permissao", "conta-suspensa", "origem-recusada"),
        documentar(404, "nao-encontrado"),
        documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
        *itens,
    ):
        respostas.update(item)
    return respostas


class PerfilResumo(BaseModel):
    """Um perfil criado pelo administrador, a partir de um papel do dojo (#281, etapa 4c)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    papel_base: Literal["gestor", "professor"]


class PerfilAtribuivel(PerfilResumo):
    sistema: bool = Field(description="Os originais, Sensei e Gestor: o mesmo que não informar o perfil")


_PERFIL = "O perfil criado pelo administrador; nulo para o original do papel"
_PERFIL_ID = "Perfil do mesmo papel; sem ele, vale o original (Sensei ou Gestor)"


class NovoDojo(BaseModel):
    nome: NomeDojo
    gestor_email: str = Field(max_length=320)


class AlteracaoDojo(BaseModel):
    nome: NomeDojo


class DojoSaida(BaseModel):
    id: uuid.UUID
    nome: str
    criado_em: datetime
    meus_papeis: list[Papel]


class NovoConvite(BaseModel):
    email: str = Field(max_length=320)
    papel: Papel
    perfil_id: uuid.UUID | None = Field(default=None, description=_PERFIL_ID)


class ConviteEnviado(BaseModel):
    id: uuid.UUID
    status: Literal["convite-enviado"]


class ConviteSaida(BaseModel):
    id: uuid.UUID
    email: str = Field(
        description="Mascarado para o gestor sem a permissão `ver_email`, menos nos convites que ele fez"
    )
    papel: Papel
    perfil: PerfilResumo | None = Field(description=_PERFIL)
    situacao: Literal["pendente", "aceito", "revogado", "expirado"]
    criado_em: datetime
    expira_em: datetime
    pode_revogar: bool = Field(description="Se está pendente e a pessoa pode revogá-lo")


class MembroSaida(BaseModel):
    """O professor vê só nome, graduação e papel; o gestor e o administrador, também o vínculo (Q7).

    Só o administrador da plataforma vê a situação da conta, para suspender ou reativar (F07-07d, #154; GG1).
    """

    nome: str
    graduacao: Graduacao | None = Field(description="Código da graduação; nulo quando não informada")
    papel: Papel
    perfil: PerfilResumo | None = Field(default=None, description=f"{_PERFIL}; só para o gestor e o administrador")
    vinculo_id: uuid.UUID | None = None
    usuario_id: uuid.UUID | None = None
    desde: datetime | None = None
    conta_situacao: SituacaoConta | None = Field(
        default=None, description="Situação da conta; só para o administrador da plataforma"
    )


class ContaDoDojoSaida(BaseModel):
    """Uma pessoa do dojo, para o gestor (#281; CT2 a CT4). Sem situação da conta, outros dojos nem data de nascimento."""

    usuario_id: uuid.UUID
    nome: str
    email: str | None = Field(description="Nulo para o menor e para o gestor sem a permissão `ver_email`")
    menor: bool
    graduacao: Graduacao | None = Field(description="Código da graduação; nulo quando não informada")
    papeis: list[Papel]
    perfis: list[PerfilResumo] = Field(description="Só os criados pelo administrador")
    desde: datetime = Field(description="O vínculo ativo mais antigo no dojo")


class AlteracaoVinculo(BaseModel):
    papel: Papel
    perfil_id: uuid.UUID | None = Field(default=None, description=_PERFIL_ID)


class NovaGraduacao(BaseModel):
    graduacao: Graduacao | None = Field(description="Código da graduação; nulo volta para não informada")


class GraduacaoSaida(BaseModel):
    usuario_id: uuid.UUID
    graduacao: Graduacao | None


class VinculoSaida(BaseModel):
    id: uuid.UUID
    dojo_id: uuid.UUID
    dojo_nome: str
    papel: Papel
    perfil: PerfilResumo | None = Field(description=_PERFIL)
    desde: datetime
    permissoes: list[Permissao] = Field(
        description="As permissões configuráveis que valem para este papel, com o perfil dele; vazia para o kendoca"
    )


def _dojo(acesso: Acesso) -> DojoSaida:
    return DojoSaida(
        id=acesso.dojo.id,
        nome=acesso.dojo.nome,
        criado_em=acesso.dojo.criado_em,
        meus_papeis=sorted(acesso.papeis),  # type: ignore[arg-type]
    )


def _resumo(perfil: PerfilLido | None) -> PerfilResumo | None:
    return None if perfil is None else PerfilResumo.model_validate(perfil)


def meu_vinculo_saida(item: MeuVinculo) -> VinculoSaida:
    return VinculoSaida(
        id=item.vinculo.id,
        dojo_id=item.vinculo.dojo_id,
        dojo_nome=item.dojo_nome,
        papel=item.vinculo.papel,  # type: ignore[arg-type]
        perfil=_resumo(item.perfil),
        desde=item.vinculo.criado_em,
        permissoes=sorted(item.permissoes),  # type: ignore[arg-type]
    )


def _convite(visto: ConviteVisto, agora: datetime) -> ConviteSaida:
    convite = visto.convite
    return ConviteSaida(
        id=convite.id,
        email=visto.email,
        papel=convite.papel,  # type: ignore[arg-type]
        perfil=_resumo(visto.perfil),
        pode_revogar=visto.pode_revogar,
        situacao=situacao_convite(convite, agora),  # type: ignore[arg-type]
        criado_em=convite.criado_em,
        expira_em=convite.expira_em,
    )


@router.post(
    "",
    status_code=201,
    summary="Cria um dojo e convida o primeiro gestor (só o administrador da plataforma)",
    responses=_erros(documentar(422, "email-invalido", "entrada-invalida")),
)
def criar(dados: NovoDojo, servico: ServicoDojos) -> DojoSaida:
    dojo = servico.criar_dojo(dados.nome, dados.gestor_email)
    return DojoSaida(id=dojo.id, nome=dojo.nome, criado_em=dojo.criado_em, meus_papeis=[])


@router.get("/{dojo_id}", summary="Dados do dojo e os próprios papéis nele", responses=_erros())
def ver(dojo_id: uuid.UUID, servico: ServicoDojos) -> DojoSaida:
    return _dojo(servico.ver_dojo(dojo_id))


@router.patch(
    "/{dojo_id}",
    summary="Altera o nome do dojo (gestor e administrador)",
    responses=_erros(documentar(422, "entrada-invalida")),
)
def alterar(dojo_id: uuid.UUID, dados: AlteracaoDojo, servico: ServicoDojos) -> DojoSaida:
    return _dojo(servico.alterar_dojo(dojo_id, dados.nome))


@router.post(
    "/{dojo_id}/convites",
    status_code=202,
    summary="Convida por e-mail; o professor convida só kendocas. A resposta não diz se há conta",
    responses=_erros(
        documentar(422, "email-invalido", "entrada-invalida", "perfil-invalido"), documentar(429, "limite-convites")
    ),
)
def convidar(dojo_id: uuid.UUID, dados: NovoConvite, servico: ServicoDojos) -> ConviteEnviado:
    convite = servico.convidar(dojo_id, dados.email, dados.papel, dados.perfil_id)
    return ConviteEnviado(id=convite.id, status="convite-enviado")


@router.get("/{dojo_id}/convites", summary="Convites do dojo (gestor e administrador)", responses=_erros())
def convites(dojo_id: uuid.UUID, request: Request, servico: ServicoDojos) -> list[ConviteSaida]:
    agora: datetime = request.app.state.relogio()
    return [_convite(c, agora) for c in servico.convites(dojo_id)]


@router.delete(
    "/{dojo_id}/convites/{convite_id}",
    status_code=204,
    summary="Revoga um convite pendente (gestor, administrador ou quem convidou)",
    responses=_erros(documentar(409, "convite-encerrado")),
)
def revogar_convite(dojo_id: uuid.UUID, convite_id: uuid.UUID, servico: ServicoDojos) -> None:
    servico.revogar_convite(dojo_id, convite_id)


@router.get(
    "/{dojo_id}/perfis",
    summary="Os perfis que a pessoa pode atribuir no dojo (gestor e administrador)",
    responses=_erros(),
)
def perfis(dojo_id: uuid.UUID, servico: ServicoDojos) -> list[PerfilAtribuivel]:
    return [PerfilAtribuivel.model_validate(p) for p in servico.perfis(dojo_id)]


@router.get(
    "/{dojo_id}/membros",
    summary="Membros ativos: metadados para gestor e administrador; nome e graduação para o professor",
    responses=_erros(),
)
def membros(dojo_id: uuid.UUID, servico: ServicoDojos) -> list[MembroSaida]:
    acesso, lista = servico.membros(dojo_id)
    saida = []
    for m in lista:
        item = MembroSaida(
            nome=m.usuario.nome,
            graduacao=m.usuario.graduacao,  # type: ignore[arg-type]
            papel=m.vinculo.papel,  # type: ignore[arg-type]
        )
        if acesso.gestao:
            item.vinculo_id, item.usuario_id, item.desde = m.vinculo.id, m.usuario.id, m.vinculo.criado_em
            item.perfil = _resumo(m.perfil)
        if acesso.administrador:
            item.conta_situacao = m.usuario.situacao  # type: ignore[assignment]
        saida.append(item)
    return saida


@router.get(
    "/{dojo_id}/contas",
    summary="Contas do dojo, uma linha por pessoa, com o e-mail dos adultos (gestor e administrador)",
    responses=_erros(documentar(422, "entrada-invalida")),
)
def contas(
    dojo_id: uuid.UUID,
    servico: ServicoDojos,
    busca: Annotated[str | None, Query(max_length=200, description="Parte do nome")] = None,
) -> list[ContaDoDojoSaida]:
    return [
        ContaDoDojoSaida(
            usuario_id=c.usuario.id,
            nome=c.usuario.nome,
            email=c.email,
            menor=c.menor,
            graduacao=c.usuario.graduacao,  # type: ignore[arg-type]
            papeis=c.papeis,  # type: ignore[arg-type]
            perfis=[PerfilResumo.model_validate(p) for p in c.perfis],
            desde=c.desde,
        )
        for c in servico.contas(dojo_id, busca)
    ]


@router.put(
    "/{dojo_id}/membros/{usuario_id}/graduacao",
    summary="Atribui a graduação de um membro ativo, inclusive a própria (gestor e administrador)",
    responses=_erros(documentar(422, "entrada-invalida")),
)
def atribuir_graduacao(
    dojo_id: uuid.UUID, usuario_id: uuid.UUID, dados: NovaGraduacao, servico: ServicoDojos
) -> GraduacaoSaida:
    usuario = servico.atribuir_graduacao(dojo_id, usuario_id, dados.graduacao)
    return GraduacaoSaida(usuario_id=usuario.id, graduacao=usuario.graduacao)  # type: ignore[arg-type]


@router.patch(
    "/{dojo_id}/vinculos/{vinculo_id}",
    summary="Troca o papel ou o perfil: encerra o vínculo e cria outro (gestor e administrador)",
    responses=_erros(
        documentar(409, "ja-vinculado", "kendoca-ja-vinculado", "ultimo-gestor"),
        documentar(422, "entrada-invalida", "perfil-invalido"),
    ),
)
def alterar_vinculo(
    dojo_id: uuid.UUID, vinculo_id: uuid.UUID, dados: AlteracaoVinculo, servico: ServicoDojos
) -> VinculoSaida:
    return meu_vinculo_saida(servico.alterar_vinculo(dojo_id, vinculo_id, dados.papel, dados.perfil_id))


@router.delete(
    "/{dojo_id}/vinculos/{vinculo_id}",
    status_code=204,
    summary="Encerra um vínculo sem apagá-lo (gestor, administrador ou a própria pessoa)",
    responses=_erros(documentar(409, "ultimo-gestor")),
)
def encerrar_vinculo(dojo_id: uuid.UUID, vinculo_id: uuid.UUID, servico: ServicoDojos) -> None:
    servico.encerrar_vinculo(dojo_id, vinculo_id)
