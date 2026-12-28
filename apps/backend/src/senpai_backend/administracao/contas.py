"""Lista de contas da plataforma, só para o administrador (#281, etapa 2; decisões CT1 a CT7).

- **Vínculos sem furar o RLS:** a política do banco mostra só os vínculos do dojo declarado. A lista declara um dojo por
  vez, entre os de `app.dojos_da_plataforma`, e só depois que o serviço conferiu o administrador. O custo cresce com o
  número de dojos: se pesar, a alternativa é uma função própria no banco, com migração.
- **Menores** (CT3): a marca `menor` e o e-mail mascarado; a busca só acha o menor pelo e-mail inteiro. A data de
  nascimento nunca sai daqui.
- **Fora da lista:** as contas já excluídas, que estão anonimizadas, e o dojo técnico do legado.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, func, or_, select, text, tuple_
from sqlalchemy.orm import Session

from senpai_backend.dojos import contexto, permissoes
from senpai_backend.identidade.mascara import mascarar
from senpai_backend.identidade.servico import nascidos_depois
from senpai_backend.models.dominio import Usuario, VinculoDojo
from senpai_backend.models.identidade import AdministradorPlataforma, Credencial

# Sem limite: LIMIT NULL devolve todos.
_DOJOS = text("SELECT id, nome FROM app.dojos_da_plataforma(NULL, NULL, NULL, :agora) ORDER BY nome, id")


@dataclass(frozen=True)
class Filtros:
    busca: str | None = None
    situacao: str | None = None
    dojo_id: uuid.UUID | None = None
    sem_dojo: bool = False


@dataclass(frozen=True)
class DojoDaConta:
    id: uuid.UUID
    nome: str
    papeis: list[str]
    perfis: list[permissoes.PerfilLido]  # só os criados pelo administrador


@dataclass(frozen=True)
class Conta:
    id: uuid.UUID
    nome: str
    email: str
    menor: bool
    situacao: str
    graduacao: str | None
    criado_em: datetime
    mfa_ativo: bool
    administrador: bool
    dojos: list[DojoDaConta] = field(default_factory=list)


def _vinculos(
    db: Session, agora: datetime, *, dojo_id: uuid.UUID | None = None, contas: Iterable[uuid.UUID] | None = None
) -> dict[uuid.UUID, list[DojoDaConta]]:
    """Os vínculos ativos por conta, um dojo declarado por vez."""
    mapa: dict[uuid.UUID, list[DojoDaConta]] = {}
    lidos = permissoes.ler(db)
    condicao: list[ColumnElement[bool]] = [] if contas is None else [VinculoDojo.usuario_id.in_(list(contas))]
    try:
        for dojo, nome in db.execute(_DOJOS, {"agora": agora}).all():
            if dojo_id not in (None, dojo):
                continue
            contexto.declarar_dojo(db, dojo)
            linhas = db.execute(
                select(VinculoDojo.usuario_id, func.array_agg(VinculoDojo.papel), func.array_agg(VinculoDojo.perfil_id))
                .where(VinculoDojo.dojo_id == dojo, VinculoDojo.situacao == "ativo", *condicao)
                .group_by(VinculoDojo.usuario_id)
            )
            for usuario_id, papeis, ids in linhas:
                perfis = sorted((lidos[i] for i in ids if i is not None), key=lambda p: p.nome.casefold())
                mapa.setdefault(usuario_id, []).append(DojoDaConta(dojo, nome, sorted(papeis), perfis))
    finally:
        contexto.declarar_dojo(db, None)
    return mapa


def _busca(termo: str, limite_menor: date) -> ColumnElement[bool]:
    termo = termo.lower()
    return or_(
        func.lower(Usuario.nome).contains(termo, autoescape=True),
        # Parte do e-mail só acha adultos: no do menor, revelaria aos poucos o que a máscara esconde.
        and_(Usuario.data_nascimento <= limite_menor, Usuario.email.contains(termo, autoescape=True)),
        Usuario.email == termo,
    )


def listar(
    db: Session,
    agora: datetime,
    idade_minima: int,
    filtros: Filtros,
    antes: datetime | None,
    antes_id: uuid.UUID | None,
    limite: int,
) -> list[Conta]:
    """Da conta mais nova para a mais antiga. Quem chama já conferiu o administrador."""
    limite_menor = nascidos_depois(agora.date(), idade_minima)
    consulta = (
        select(Usuario, Credencial.mfa_ativado_em, AdministradorPlataforma.usuario_id)
        .outerjoin(Credencial, Credencial.usuario_id == Usuario.id)
        .outerjoin(AdministradorPlataforma, AdministradorPlataforma.usuario_id == Usuario.id)
        .where(Usuario.situacao != "excluida")
        .order_by(Usuario.criado_em.desc(), Usuario.id.desc())
        .limit(limite)
    )
    if filtros.busca:
        consulta = consulta.where(_busca(filtros.busca, limite_menor))
    if filtros.situacao is not None:
        consulta = consulta.where(Usuario.situacao == filtros.situacao)
    if filtros.dojo_id is not None:
        consulta = consulta.where(Usuario.id.in_(list(_vinculos(db, agora, dojo_id=filtros.dojo_id))))
    if filtros.sem_dojo:
        consulta = consulta.where(Usuario.id.not_in(list(_vinculos(db, agora))))
    if antes is not None:
        anterior = Usuario.criado_em < antes
        if antes_id is not None:
            anterior = tuple_(Usuario.criado_em, Usuario.id) < (antes, antes_id)
        consulta = consulta.where(anterior)
    linhas = db.execute(consulta).all()
    dojos = _vinculos(db, agora, contas=[usuario.id for usuario, _, _ in linhas]) if linhas else {}
    contas = []
    for usuario, mfa_em, administrador in linhas:
        menor = usuario.data_nascimento > limite_menor
        contas.append(
            Conta(
                id=usuario.id,
                nome=usuario.nome,
                email=mascarar(usuario.email) if menor else usuario.email,
                menor=menor,
                situacao=usuario.situacao,
                graduacao=usuario.graduacao,
                criado_em=usuario.criado_em,
                mfa_ativo=mfa_em is not None,
                administrador=administrador is not None,
                dojos=dojos.get(usuario.id, []),
            )
        )
    return contas
