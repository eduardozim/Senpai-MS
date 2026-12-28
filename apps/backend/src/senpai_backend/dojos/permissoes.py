"""O que cada perfil do dojo pode fazer, dentro do que o papel dele já permite (#281, etapa 4b; PC1 a PC12).

- **Teto** (PC2): a matriz de autorização continua no código. Uma permissão desligada tira acesso; ligada, só devolve o
  que o papel já tinha. O que não está em `DO_PAPEL` não é configurável (PC4).
- **Soma** (PC11): com dois papéis no dojo, basta um deles ter a permissão, no alcance desse papel.
- **Dependências:** uma permissão ligada só vale se a que ela exige também valer. Quem não vê análises não revisa golpes.
- **Efeito** (PC6): lido do banco em cada pedido. Sem linha, a permissão está desligada.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, get_args

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from senpai_backend.models.acesso import PERMISSIONS, PerfilAcesso, PerfilPermissao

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


def valem(papel: str, ligadas: frozenset[str]) -> frozenset[str]:
    """As ligadas que o papel tem e cuja exigência também está ligada."""
    possiveis = ligadas & DO_PAPEL[papel]
    return frozenset(p for p in possiveis if p not in EXIGE or EXIGE[p] in possiveis)


def dos_papeis(db: Session) -> dict[str, frozenset[str]]:
    """As permissões que valem para quem tem cada papel, pelos perfis do sistema."""
    linhas = db.execute(
        select(PerfilAcesso.papel_base, PerfilPermissao.permissao)
        .join(PerfilPermissao, PerfilPermissao.perfil_id == PerfilAcesso.id)
        .where(PerfilAcesso.sistema, PerfilPermissao.ligada)
    )
    ligadas: dict[str, set[str]] = {}
    for papel, permissao in linhas:
        ligadas.setdefault(papel, set()).add(permissao)
    return {papel: valem(papel, frozenset(ligadas.get(papel, ()))) for papel in DO_PAPEL}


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


def _perfil(db: Session, perfil: PerfilAcesso) -> Perfil:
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
    )


def perfis(db: Session) -> list[Perfil]:
    consulta = (
        select(PerfilAcesso)
        .where(PerfilAcesso.arquivado_em.is_(None))
        .order_by(PerfilAcesso.sistema.desc(), PerfilAcesso.papel_base.desc(), func.lower(PerfilAcesso.nome))
    )
    return [_perfil(db, perfil) for perfil in db.scalars(consulta)]


def mudar(
    db: Session, perfil_id: uuid.UUID, permissao: str, ligada: bool, agora: Callable[[], datetime]
) -> tuple[Perfil, bool] | None:
    """O perfil depois da mudança e se algo mudou; nulo se o perfil não existe ou não tem essa permissão."""
    perfil = db.get(PerfilAcesso, perfil_id)
    if perfil is None or perfil.arquivado_em is not None or permissao not in DO_PAPEL[perfil.papel_base]:
        return None
    # Uma instrução só: dois administradores ao mesmo tempo não registram duas vezes a mesma mudança.
    mudou = db.scalars(
        update(PerfilPermissao)
        .where(
            PerfilPermissao.perfil_id == perfil_id,
            PerfilPermissao.permissao == permissao,
            PerfilPermissao.ligada.is_not(ligada),
        )
        .values(ligada=ligada, alterada_em=agora())
        .returning(PerfilPermissao.permissao)
        .execution_options(synchronize_session=False)
    ).all()
    return _perfil(db, perfil), bool(mudou)
