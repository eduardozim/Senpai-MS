"""Perfis de regras aprovados (F06-06, #114; ponto 2 e ADR 0001).

- **Registro inicial:** `registrar` grava cada perfil do `calibration_profiles.json` do legado como versão 1 em
  `perfil_regra_versao`, com o aprovador indicado pelo responsável. Roda pela linha de comando, com o usuário dono:
  o `senpai_app` só lê os perfis.
- **Campos:** só as chaves das regras. A descrição (texto livre, que pode ter dado pessoal) e a data de calibração do
  legado ficam de fora.
- **Conferência:** cada perfil passa pelo `validate_profile` do `kendo-rules`. Um perfil já registrado com os mesmos
  parâmetros não muda; com parâmetros diferentes, é recusado: versão nova só pelo fluxo de proposta e aprovação
  (#17), fora desta etapa.
- **Vigente:** a maior versão de cada nome. Sem nome no pedido de análise de luta, vale o `normal`.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import senpai_kendo_rules as kr
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.models.dominio import PerfilRegraVersao

PADRAO = "normal"
CHAVES_DAS_REGRAS = (
    "name",
    "min_total_score",
    "weights",
    "weights_by_strike_type",
    "sub_thresholds",
    "platt_scaling",
    "pilares_eliminatorios",
    "ku_totsu_maai_3d",
)


class PerfisError(ValueError):
    """Arquivo ou perfil recusado. A mensagem não repete o conteúdo do arquivo."""


@dataclass(frozen=True)
class Registro:
    nome: str
    versao: int
    situacao: str  # "registrado" ou "ja-registrado"


def ler_legado(caminho: Path) -> dict[str, dict[str, Any]]:
    """Perfis do legado, só com as chaves das regras, já conferidos."""
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PerfisError("arquivo ilegível ou fora do formato JSON") from None
    if not isinstance(bruto, dict) or not bruto:
        raise PerfisError("o arquivo não tem perfis")
    perfis: dict[str, dict[str, Any]] = {}
    for nome, perfil in bruto.items():
        if not isinstance(perfil, dict):
            raise PerfisError(f"perfil {nome!r} fora do formato")
        regras = {chave: perfil[chave] for chave in CHAVES_DAS_REGRAS if chave in perfil}
        try:
            kr.validate_profile(regras)
        except kr.ProfileGovernanceError:
            raise PerfisError(f"perfil {nome!r} não passou na conferência das regras") from None
        perfis[nome] = regras
    return perfis


def registrar(
    engine: Engine, perfis: Mapping[str, Mapping[str, Any]], aprovador: str, aprovado_em: date
) -> list[Registro]:
    """Grava a versão 1 de cada perfil, numa transação só."""
    aprovador = aprovador.strip()
    if not aprovador:
        raise PerfisError("a aprovação exige a identificação de quem aprova")
    resultado: list[Registro] = []
    with Session(engine) as db, db.begin():
        for nome, parametros in perfis.items():
            existentes = db.scalars(
                select(PerfilRegraVersao).where(PerfilRegraVersao.nome == nome).order_by(PerfilRegraVersao.versao)
            ).all()
            if existentes:
                if existentes[0].parametros != dict(parametros):
                    raise PerfisError(f"perfil {nome!r} já registrado com outros parâmetros: use o fluxo de proposta")
                resultado.append(Registro(nome, existentes[-1].versao, "ja-registrado"))
                continue
            perfil = PerfilRegraVersao(
                id=uuid.uuid4(),
                nome=nome,
                versao=1,
                parametros=dict(parametros),
                aprovador=aprovador,
                aprovado_em=aprovado_em,
            )
            db.add(perfil)
            auditoria.registrar(db, "perfil.registrado", ator_id=None, alvo_tipo="perfil", alvo_id=perfil.id)
            resultado.append(Registro(nome, 1, "registrado"))
    return resultado


def vigente(db: Session, nome: str) -> PerfilRegraVersao | None:
    return db.scalars(
        select(PerfilRegraVersao)
        .where(PerfilRegraVersao.nome == nome)
        .order_by(PerfilRegraVersao.versao.desc())
        .limit(1)
    ).first()


def versao(perfil: PerfilRegraVersao) -> kr.ProfileVersion:
    """O perfil no formato do `kendo-rules`. O aprovador fica na governança e não entra no documento (P5)."""
    return kr.ProfileVersion(
        key=perfil.nome,
        version=perfil.versao,
        config=perfil.parametros,
        source=f"perfil_regra_versao:{perfil.id}",
        approved_by=perfil.aprovador,
        approved_at=perfil.aprovado_em.isoformat(),
    )
