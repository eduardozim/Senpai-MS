"""O que cada perfil do dojo pode fazer, dentro do que o papel dele já permite (#281, etapa 4; PC1 a PC12, PD1 a PD10).

- **Teto** (PC2): a matriz de autorização continua no código. Uma permissão desligada tira acesso; ligada, só devolve o
  que o papel já tinha. O que não está em `DO_PAPEL` não é configurável (PC4).
- **Soma** (PC11): com dois papéis no dojo, basta um deles ter a permissão, no alcance desse papel.
- **Dependências:** uma permissão ligada só vale se a que ela exige também valer. Quem não vê análises não revisa golpes.
- **Perfis criados** (etapa 4c): cada um tem as próprias permissões, sem depender das do Sensei ou do Gestor (PD2). O
  vínculo sem perfil usa o original do papel (PD1).
- **Efeito** (PC6): lido do banco em cada pedido. Sem linha, a permissão está desligada.
"""

from __future__ import annotations

import unicodedata
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, get_args

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.orm import Session

from senpai_backend.models.acesso import GESTOR_ID, PERMISSIONS, SENSEI_ID, PerfilAcesso, PerfilPermissao

Permissao = Literal[
    "convidar",
    "criar_atividades",
    "escrever_metas",
    "gerir_membros",
    "renomear_dojo",
    "revisar_golpes",
    "ver_analises",
    "ver_email",
    "ver_membros",
]
assert set(get_args(Permissao)) == set(PERMISSIONS)

_COMUNS = frozenset({"convidar", "criar_atividades", "ver_analises", "ver_membros"})
DO_PAPEL: dict[str, frozenset[str]] = {
    "professor": _COMUNS | {"escrever_metas", "revisar_golpes"},
    "gestor": _COMUNS | {"gerir_membros", "renomear_dojo", "ver_email"},
    "kendoca": frozenset(),
}
EXIGE: dict[str, str] = {
    "escrever_metas": "ver_analises",
    "revisar_golpes": "ver_analises",
    "gerir_membros": "ver_membros",
    "ver_email": "ver_membros",
}

ORIGINAIS: dict[str, uuid.UUID] = {"professor": SENSEI_ID, "gestor": GESTOR_ID}
# Papel da pessoa no dojo -> as permissões que valem para ela nesse papel.
Permissoes = Mapping[str, frozenset[str]]
# Sem acento e em minúsculas. "Sensei" e "Gestor" já são recusados por existirem (PD3).
NOMES_RESERVADOS = frozenset({"kendoca", "professor", "responsavel", "administrador"})


def valem(papel: str, ligadas: frozenset[str]) -> frozenset[str]:
    """As ligadas que o papel tem e cuja exigência também está ligada."""
    possiveis = ligadas & DO_PAPEL[papel]
    return frozenset(p for p in possiveis if p not in EXIGE or EXIGE[p] in possiveis)


def com(permissoes: Permissoes, permissao: Permissao) -> frozenset[str]:
    """Os papéis em que a pessoa tem a permissão valendo."""
    return frozenset(papel for papel, tem in permissoes.items() if permissao in tem)


@dataclass(frozen=True)
class PerfilLido:
    """O perfil como o servidor o usa em cada pedido: só o que vale."""

    id: uuid.UUID
    nome: str
    papel_base: str
    sistema: bool
    arquivado: bool
    permissoes: frozenset[str]


def ler(db: Session) -> dict[uuid.UUID, PerfilLido]:
    """Todos os perfis, inclusive os excluídos, que convites antigos ainda citam."""
    ligadas: dict[uuid.UUID, set[str]] = {}
    for perfil_id, permissao in db.execute(
        select(PerfilPermissao.perfil_id, PerfilPermissao.permissao).where(PerfilPermissao.ligada)
    ):
        ligadas.setdefault(perfil_id, set()).add(permissao)
    return {
        p.id: PerfilLido(
            p.id,
            p.nome,
            p.papel_base,
            p.sistema,
            p.arquivado_em is not None,
            valem(p.papel_base, frozenset(ligadas.get(p.id, ()))),
        )
        for p in db.scalars(select(PerfilAcesso).execution_options(populate_existing=True))
    }


# --- Administração ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SituacaoPermissao:
    permissao: str
    ligada: bool
    vale: bool
    exige: str | None
    alterada_em: datetime | None


@dataclass(frozen=True)
class Perfil:
    id: uuid.UUID
    nome: str
    papel_base: str
    sistema: bool
    permissoes: list[SituacaoPermissao]
    pessoas: int
    convites: int


_USO = text("SELECT perfil_id, pessoas, convites FROM app.uso_dos_perfis(:agora)")
_ARQUIVAR = text("SELECT app.arquivar_perfil(:perfil, :agora)")


def _uso(db: Session, agora: datetime) -> dict[uuid.UUID, tuple[int, int]]:
    """Pessoas e convites pendentes de cada perfil, em todos os dojos; o banco confere o administrador."""
    return {perfil_id: (pessoas, convites) for perfil_id, pessoas, convites in db.execute(_USO, {"agora": agora})}


def _perfil(db: Session, perfil: PerfilAcesso, uso: Mapping[uuid.UUID, tuple[int, int]]) -> Perfil:
    linhas = {
        linha.permissao: linha
        for linha in db.scalars(
            select(PerfilPermissao)
            .where(PerfilPermissao.perfil_id == perfil.id)
            .execution_options(populate_existing=True)
        )
    }
    em_vigor = valem(perfil.papel_base, frozenset(p for p, linha in linhas.items() if linha.ligada))
    return Perfil(
        perfil.id,
        perfil.nome,
        perfil.papel_base,
        perfil.sistema,
        [
            SituacaoPermissao(
                permissao,
                permissao in linhas and linhas[permissao].ligada,
                permissao in em_vigor,
                EXIGE.get(permissao),
                linhas[permissao].alterada_em if permissao in linhas else None,
            )
            for permissao in sorted(DO_PAPEL[perfil.papel_base])
        ],
        *uso.get(perfil.id, (0, 0)),
    )


def perfis(db: Session, agora: datetime) -> list[Perfil]:
    consulta = (
        select(PerfilAcesso)
        .where(PerfilAcesso.arquivado_em.is_(None))
        .order_by(PerfilAcesso.sistema.desc(), PerfilAcesso.papel_base.desc(), func.lower(PerfilAcesso.nome))
    )
    uso = _uso(db, agora)
    return [_perfil(db, perfil, uso) for perfil in db.scalars(consulta)]


def mudar(
    db: Session, perfil_id: uuid.UUID, permissao: str, ligada: bool, agora: Callable[[], datetime]
) -> tuple[Perfil, bool] | None:
    """O perfil depois da mudança e se algo mudou; nulo se o perfil não existe ou não tem essa permissão."""
    perfil = db.get(PerfilAcesso, perfil_id)
    if perfil is None or perfil.arquivado_em is not None or permissao not in DO_PAPEL[perfil.papel_base]:
        return None
    momento = agora()
    # Uma instrução só: dois administradores ao mesmo tempo não registram duas vezes a mesma mudança.
    mudou = db.scalars(
        update(PerfilPermissao)
        .where(
            PerfilPermissao.perfil_id == perfil_id,
            PerfilPermissao.permissao == permissao,
            PerfilPermissao.ligada.is_not(ligada),
        )
        .values(ligada=ligada, alterada_em=momento)
        .returning(PerfilPermissao.permissao)
        .execution_options(synchronize_session=False)
    ).all()
    return _perfil(db, perfil, _uso(db, momento)), bool(mudou)


def normalizar_nome(nome: str) -> str:
    return " ".join(unicodedata.normalize("NFC", nome).split())


def nome_reservado(nome: str) -> bool:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c))
    return sem_acento.casefold() in NOMES_RESERVADOS


def criar(db: Session, nome: str, papel: str, ligadas: Iterable[str], agora: datetime) -> Perfil:
    """Quem chama já conferiu o nome e que as permissões são do papel. Nome repetido viola o índice único do banco."""
    ligadas = frozenset(ligadas)
    perfil_id = uuid.uuid4()
    # Só as colunas que o papel da API pode gravar; pelo ORM, iriam também as nulas.
    db.execute(insert(PerfilAcesso).values(id=perfil_id, nome=nome, papel_base=papel, criado_em=agora))
    db.execute(
        insert(PerfilPermissao).values(
            [
                {"perfil_id": perfil_id, "permissao": permissao, "ligada": permissao in ligadas}
                for permissao in sorted(DO_PAPEL[papel])
            ]
        )
    )
    return _perfil(db, db.get_one(PerfilAcesso, perfil_id), {})


def renomear(db: Session, perfil: PerfilAcesso, nome: str, agora: datetime) -> Perfil:
    perfil.nome = nome
    db.flush()
    return _perfil(db, perfil, _uso(db, agora))


def arquivar(db: Session, perfil_id: uuid.UUID, agora: datetime) -> str | None:
    """Nulo quando excluiu; senão, o código da recusa. A conferência e a trava ficam no banco (PD4)."""
    recusa: str | None = db.scalar(_ARQUIVAR, {"perfil": perfil_id, "agora": agora})
    return recusa
