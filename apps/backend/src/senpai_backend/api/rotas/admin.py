"""Administração da plataforma em `/api/v1/admin` (F06-08b, #126; decisões U7 e V1 a V5).

Só o administrador da plataforma, com a sessão completa (com MFA); qualquer outra conta recebe 403
(`sem-permissao`). A lista de dojos traz só metadados e contagens. A suspensão e a reativação usam o ID da conta, que
o administrador vê na lista de contas (#281, etapa 2) ou na de membros de cada dojo; ninguém suspende a si mesmo nem outro administrador pela API
(isso só pela linha de comando). O reinício do MFA (MFA-2, #164) segue as mesmas recusas. As configurações da plataforma
(#316) têm hoje a validade do MFA; mudá-la exige a senha e o código de novo.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from senpai_backend.administracao import trilha
from senpai_backend.administracao.contas import Filtros
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import Autenticado, Servico, ServicoAdministracao, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.dojos import Acao, Graduacao, Papel, PerfilResumo, SituacaoConta
from senpai_backend.dojos.permissoes import Permissao
from senpai_backend.models.acesso import PROFILE_NAME_MAX
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import MFA_HOURS_MAX

router = APIRouter(prefix=f"{PREFIXO}/admin", tags=["administracao"], dependencies=[Depends(conferir_origem)])

LIMITE_PADRAO = 50
LIMITE_MAXIMO = 100
PapelBase = Literal["gestor", "professor"]
# Sem caracteres de controle: o nome vai no texto do e-mail do convite.
NomePerfil = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=PROFILE_NAME_MAX,
        pattern=r"^[^\x00-\x1f\x7f-\x9f\u2028\u2029]+$",
    ),
]
Motivo = Literal["seguranca", "uso_indevido", "pedido_do_titular"]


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


class ConfiguracoesSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    validade_mfa_h: int = Field(description="Por quantas horas o código do MFA vale num navegador; 0 pede sempre")
    alterado_em: datetime | None


class MudancaConfiguracoes(BaseModel):
    validade_mfa_h: int = Field(ge=0, le=MFA_HOURS_MAX)
    senha: str = Field(max_length=256)
    codigo: str = Field(min_length=1, max_length=64, description="Código do aplicativo ou um código de recuperação")


class DojoPlataformaSaida(BaseModel):
    id: uuid.UUID
    nome: str
    criado_em: datetime
    gestores: int = Field(description="Vínculos ativos de gestor")
    professores: int
    kendocas: int
    convites_pendentes: int


class DojoDaContaSaida(BaseModel):
    id: uuid.UUID
    nome: str
    papeis: list[Papel]
    perfis: list[PerfilResumo] = Field(description="Só os criados pelo administrador")


class ContaPlataformaSaida(BaseModel):
    """Uma conta da plataforma, para o administrador (#281; CT1, CT3 e CT4). Nunca a data de nascimento."""

    id: uuid.UUID
    nome: str
    email: str = Field(description="Mascarado para o menor: só a primeira letra e o domínio")
    menor: bool
    situacao: SituacaoConta
    graduacao: Graduacao | None = Field(description="Código da graduação; nulo quando não informada")
    criado_em: datetime
    mfa_ativo: bool
    administrador: bool
    dojos: list[DojoDaContaSaida] = Field(description="Os dojos com vínculo ativo; vazio para a conta sem dojo")


class AuditoriaPlataformaSaida(BaseModel):
    """Um registro da trilha da plataforma (#281; AU3 e AU4). Nunca e-mail, conteúdo nem IP."""

    id: uuid.UUID
    em: datetime
    acao: str
    ator_id: uuid.UUID | None = Field(description="Quem fez; nulo para o sistema ou quando não identificado")
    ator_nome: str | None
    dojo_id: uuid.UUID | None = Field(description="Nulo no registro fora de um dojo")
    dojo_nome: str | None
    alvo_tipo: str | None
    alvo_id: uuid.UUID | None
    alvo_nome: str | None = Field(
        description="Quando o alvo é uma conta, um perfil ou uma permissão: o nome atual da conta ou do perfil"
    )


class PermissaoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    permissao: Permissao
    ligada: bool
    vale: bool = Field(description="Falso também quando a permissão que ela exige está desligada")
    exige: Permissao | None = Field(description="A permissão sem a qual esta não vale")
    alterada_em: datetime | None = Field(description="Nulo enquanto ninguém mudou")


class PerfilAcessoSaida(BaseModel):
    """Um perfil do dojo e as permissões configuráveis dele (#281, etapa 4b)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    papel_base: PapelBase = Field(description="O papel de que o perfil parte e que é o teto dele")
    sistema: bool = Field(description="Os perfis originais, que não se renomeiam nem se excluem")
    permissoes: list[PermissaoSaida]
    pessoas: int = Field(description="Quantas pessoas têm o perfil, em todos os dojos")
    convites: int = Field(description="Convites pendentes com o perfil")


class NovoPerfil(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomePerfil
    papel_base: PapelBase
    permissoes: set[Permissao] = Field(description="As ligadas; as outras do papel começam desligadas")


class NomeDoPerfil(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomePerfil


class MudancaPermissao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ligada: bool


class NovaSuspensao(BaseModel):
    motivo: Motivo = Field(description="Lista fechada, sem texto livre")


class ContaSaida(BaseModel):
    id: uuid.UUID
    situacao: str


def _conta(usuario: Usuario) -> ContaSaida:
    return ContaSaida(id=usuario.id, situacao=usuario.situacao)


@router.get("/dojos", summary="Dojos da plataforma, só com metadados e contagens (administrador)", responses=_erros())
def dojos(
    servico: ServicoAdministracao,
    limite: Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)] = LIMITE_PADRAO,
    antes: Annotated[
        datetime | None, Query(description="Pagina: o `criado_em` do último item da página anterior")
    ] = None,
    antes_id: Annotated[uuid.UUID | None, Query(description="Pagina: o `id` do último item da página anterior")] = None,
) -> list[DojoPlataformaSaida]:
    return [DojoPlataformaSaida(**vars(d)) for d in servico.dojos(antes, antes_id, limite)]


@router.get(
    "/contas",
    summary="Contas da plataforma, da mais nova para a mais antiga, sem as excluídas (administrador)",
    responses=_erros(),
)
def contas(
    servico: ServicoAdministracao,
    busca: Annotated[
        str | None, Query(max_length=320, description="Parte do nome ou do e-mail; o do menor, só inteiro")
    ] = None,
    situacao: SituacaoConta | None = None,
    dojo_id: Annotated[uuid.UUID | None, Query(description="Só quem tem vínculo ativo com o dojo")] = None,
    sem_dojo: Annotated[bool, Query(description="Só quem não tem vínculo ativo com nenhum dojo")] = False,
    limite: Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)] = LIMITE_PADRAO,
    antes: Annotated[
        datetime | None, Query(description="Pagina: o `criado_em` do último item da página anterior")
    ] = None,
    antes_id: Annotated[uuid.UUID | None, Query(description="Pagina: o `id` do último item da página anterior")] = None,
) -> list[ContaPlataformaSaida]:
    filtros = Filtros(None if busca is None else busca.strip(), situacao, dojo_id, sem_dojo)
    return [
        ContaPlataformaSaida.model_validate(conta, from_attributes=True)
        for conta in servico.contas(filtros, antes, antes_id, limite)
    ]


@router.get(
    "/auditoria",
    summary="Trilha de auditoria da plataforma, da mais nova para a mais antiga (administrador)",
    responses=_erros(),
)
def auditoria(
    servico: ServicoAdministracao,
    desde: Annotated[datetime | None, Query(description="Desde este instante, inclusive")] = None,
    ate: Annotated[datetime | None, Query(description="Até este instante, exclusive")] = None,
    grupo: Annotated[trilha.Grupo | None, Query(description="Só as ações deste grupo")] = None,
    acao: Annotated[Acao | None, Query(description="Só esta ação, como `plataforma.conta_suspensa`")] = None,
    dojo_id: Annotated[uuid.UUID | None, Query(description="Só os registros deste dojo")] = None,
    sem_dojo: Annotated[bool, Query(description="Só os registros fora de um dojo")] = False,
    pessoa_id: Annotated[
        uuid.UUID | None, Query(description="O que esta conta fez e o que foi feito diretamente nela")
    ] = None,
    limite: Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)] = LIMITE_PADRAO,
    antes: Annotated[datetime | None, Query(description="Pagina: o `em` do último item da página anterior")] = None,
    antes_id: Annotated[uuid.UUID | None, Query(description="Pagina: o `id` do último item da página anterior")] = None,
) -> list[AuditoriaPlataformaSaida]:
    filtros = trilha.Filtros(desde, ate, grupo, acao, dojo_id, sem_dojo, pessoa_id)
    return [
        AuditoriaPlataformaSaida.model_validate(registro, from_attributes=True)
        for registro in servico.auditoria(filtros, antes, antes_id, limite)
    ]


@router.get("/configuracoes", summary="Configurações da plataforma (administrador)", responses=_erros())
def configuracoes(servico: ServicoAdministracao) -> ConfiguracoesSaida:
    return ConfiguracoesSaida.model_validate(servico.configuracoes())


@router.put(
    "/configuracoes",
    summary="Muda a validade do MFA por navegador; exige senha e código de novo (administrador)",
    responses=_erros(
        documentar(403, "reautenticacao-invalida", "sem-permissao", "conta-suspensa", "origem-recusada"),
        documentar(409, "mfa-nao-configurado"),
        documentar(429, "muitas-tentativas"),
    ),
)
def mudar_configuracoes(
    dados: MudancaConfiguracoes, servico: ServicoAdministracao, auth: Autenticado, identidade: Servico
) -> ConfiguracoesSaida:
    ajuste = servico.mudar_validade_mfa(
        dados.validade_mfa_h, lambda: identidade.confirmar_identidade(auth, dados.senha, dados.codigo)
    )
    return ConfiguracoesSaida.model_validate(ajuste)


@router.get("/perfis", summary="Perfis do dojo e as permissões de cada um (administrador)", responses=_erros())
def perfis(servico: ServicoAdministracao) -> list[PerfilAcessoSaida]:
    return [PerfilAcessoSaida.model_validate(p) for p in servico.perfis()]


@router.post(
    "/perfis",
    status_code=201,
    summary="Cria um perfil a partir de Sensei ou Gestor (administrador)",
    responses=_erros(
        documentar(409, "nome-de-perfil-indisponivel"),
        documentar(422, "entrada-invalida", "permissao-de-outro-papel"),
    ),
)
def criar_perfil(dados: NovoPerfil, servico: ServicoAdministracao) -> PerfilAcessoSaida:
    perfil = servico.criar_perfil(dados.nome, dados.papel_base, frozenset(dados.permissoes))
    return PerfilAcessoSaida.model_validate(perfil)


@router.patch(
    "/perfis/{perfil_id}",
    summary="Renomeia um perfil criado pelo administrador (administrador)",
    responses=_erros(
        documentar(404, "nao-encontrado"), documentar(409, "perfil-original", "nome-de-perfil-indisponivel")
    ),
)
def renomear_perfil(perfil_id: uuid.UUID, dados: NomeDoPerfil, servico: ServicoAdministracao) -> PerfilAcessoSaida:
    return PerfilAcessoSaida.model_validate(servico.renomear_perfil(perfil_id, dados.nome))


@router.delete(
    "/perfis/{perfil_id}",
    status_code=204,
    summary="Exclui um perfil sem pessoas nem convites pendentes (administrador)",
    responses=_erros(documentar(404, "nao-encontrado"), documentar(409, "perfil-original", "perfil-em-uso")),
)
def excluir_perfil(perfil_id: uuid.UUID, servico: ServicoAdministracao) -> None:
    servico.excluir_perfil(perfil_id)


@router.put(
    "/perfis/{perfil_id}/permissoes/{permissao}",
    summary="Liga ou desliga uma permissão de um perfil, em todos os dojos (administrador)",
    responses=_erros(documentar(404, "nao-encontrado")),
)
def mudar_permissao(
    perfil_id: uuid.UUID, permissao: Permissao, dados: MudancaPermissao, servico: ServicoAdministracao
) -> PerfilAcessoSaida:
    return PerfilAcessoSaida.model_validate(servico.mudar_permissao(perfil_id, permissao, dados.ligada))


@router.post(
    "/usuarios/{usuario_id}/suspender",
    summary="Suspende uma conta ativa e encerra as sessões dela (administrador)",
    responses=_erros(documentar(404, "nao-encontrado"), documentar(409, "situacao-incompativel")),
)
def suspender(usuario_id: uuid.UUID, dados: NovaSuspensao, servico: ServicoAdministracao) -> ContaSaida:
    return _conta(servico.suspender(usuario_id, dados.motivo))


@router.post(
    "/usuarios/{usuario_id}/reativar",
    summary="Reativa uma conta suspensa pela administração (administrador)",
    responses=_erros(documentar(404, "nao-encontrado"), documentar(409, "situacao-incompativel")),
)
def reativar(usuario_id: uuid.UUID, servico: ServicoAdministracao) -> ContaSaida:
    return _conta(servico.reativar(usuario_id))


@router.post(
    "/usuarios/{usuario_id}/mfa/reiniciar",
    status_code=204,
    summary="Reinicia o MFA de uma conta e encerra as sessões dela; a pessoa configura de novo (administrador)",
    responses=_erros(documentar(404, "nao-encontrado"), documentar(409, "mfa-nao-configurado")),
)
def reiniciar_mfa(usuario_id: uuid.UUID, servico: ServicoAdministracao) -> None:
    servico.reiniciar_mfa(usuario_id)
