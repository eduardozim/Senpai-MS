"""Colunas tipadas das 5 famílias grandes do legado (F05-04, #94; decisão I2).

Cada função recebe o item original e devolve as colunas da tabela tipada, sem campos pessoais. Campo ausente vira
nulo; campo presente com tipo ou formato inesperado levanta `ConversaoError` (rejeição estrita, J3).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from senpai_backend.legado.conversao import (
    ConversaoError,
    booleano,
    decimal,
    instante,
    instante_video_ms,
    inteiro,
    texto,
    texto_obrigatorio,
)
from senpai_backend.models.base import Base
from senpai_backend.models.legado import Curadoria, OtimizacaoPerfil, RevisaoGolpe, Rotulo, VideoInternet

Colunas = dict[str, Any]


def _objeto(valor: Any) -> dict[str, Any]:
    if not isinstance(valor, dict):
        raise ConversaoError("item não é objeto")
    return valor


def revisao_golpe(item: Any) -> Colunas:
    """`data/feedback_dataset.json`."""
    v = _objeto(item)
    return {
        "id_legado": texto_obrigatorio("id", v.get("id")),
        "id_evento": texto("id_event", v.get("id_event")),
        "perfil": texto("profile_key", v.get("profile_key")),
        "rotulo": texto("label", v.get("label")),
        "categoria_decisao": texto("decision_category", v.get("decision_category")),
        "golpe": texto("strike_type", v.get("strike_type")),
        "instante_video_ms": instante_video_ms("timestamp", v.get("timestamp")),
        "nota_total": decimal("total_score", v.get("total_score")),
        "dan_revisor": inteiro("reviewer_dan", v.get("reviewer_dan")),
        "decisao_shinpan": booleano("is_shinpan_decision", v.get("is_shinpan_decision")),
        "revisado_em": instante("review_date", v.get("review_date")),
        "editado": booleano("is_edited", v.get("is_edited")),
        "incluido": booleano("is_included", v.get("is_included")),
    }


def curadoria(item: Any) -> Colunas:
    """`data/active_learning_curated_history.json`."""
    v = _objeto(item)
    return {
        "id_legado": texto_obrigatorio("id", v.get("id")),
        "registrado_em": instante("timestamp", v.get("timestamp")),
        "golpe": texto("strike_type", v.get("strike_type")),
        "confianca": decimal("confidence", v.get("confidence")),
        "incerteza": decimal("uncertainty_score", v.get("uncertainty_score")),
        "prioridade": decimal("prioridade", v.get("prioridade")),
        "tipo_duvida": texto("tipo_duvida", v.get("tipo_duvida")),
        "perfil": texto("profile_name", v.get("profile_name")),
        "situacao": texto("status", v.get("status")),
        "decisao": texto("decision", v.get("decision")),
        "rotulo_curado": texto("curated_label", v.get("curated_label")),
        "dan_curador": inteiro("curator_dan", v.get("curator_dan")),
        "curado_em": instante("curated_at", v.get("curated_at")),
        "instante_golpe_s": decimal("tempo_golpe_s", v.get("tempo_golpe_s")),
        "clip_removido": booleano("clip_deleted", v.get("clip_deleted")),
    }


def rotulo(item: Any) -> Colunas:
    """`data/label_bank.json`: o `value` é booleano ou texto (achado L2)."""
    v = _objeto(item)
    valor = v.get("value")
    if valor is not None and not isinstance(valor, (bool, str)):
        raise ConversaoError("value: não é booleano nem texto")
    return {
        "id_legado": texto_obrigatorio("id", v.get("id")),
        "origem": texto("origin", v.get("origin")),
        "valor_bool": valor if isinstance(valor, bool) else None,
        "valor_texto": valor if isinstance(valor, str) else None,
        "instante_s": decimal("time_sec", v.get("time_sec")),
        "confianca": decimal("confidence", v.get("confidence")),
        "peso_revisor": decimal("reviewer_weight", v.get("reviewer_weight")),
        "decisao_shinpan": booleano("is_shinpan", v.get("is_shinpan")),
        "golpe": texto("strike_type", v.get("strike_type")),
        "nota_total": decimal("total_score", v.get("total_score")),
        "criado_em_legado": instante("created_at", v.get("created_at")),
        "atualizado_em_legado": instante("updated_at", v.get("updated_at")),
    }


def otimizacao_perfil(item: Any) -> Colunas:
    """`data/training_history.json`."""
    v = _objeto(item)
    resumo = v.get("optimization_summary")
    if resumo is None:
        resumo = {}
    elif not isinstance(resumo, dict):
        raise ConversaoError("optimization_summary: não é objeto")
    return {
        "id_legado": texto_obrigatorio("id", v.get("id")),
        "registrado_em": instante("timestamp", v.get("timestamp")),
        "dan_revisor": inteiro("reviewer_dan", v.get("reviewer_dan")),
        "decisao_shinpan": booleano("is_shinpan_decision", v.get("is_shinpan_decision")),
        "perfil": texto("profile_key", v.get("profile_key")),
        "quantidade_itens": inteiro("items_count", v.get("items_count")),
        "decisao_curadoria": texto("curation_decision", v.get("curation_decision")),
        "situacao": texto("optimization_summary.status", resumo.get("status")),
        "metodo": texto("optimization_summary.optimization_method", resumo.get("optimization_method")),
        "f1": decimal("optimization_summary.f1_score", resumo.get("f1_score")),
        "acuracia": decimal("optimization_summary.accuracy", resumo.get("accuracy")),
        "reducao_perda_pct": decimal("optimization_summary.loss_reduction_pct", resumo.get("loss_reduction_pct")),
    }


def video_internet(item: Any) -> Colunas:
    """`data/internet/catalogo.json`."""
    v = _objeto(item)
    return {
        "id_legado": texto_obrigatorio("id", v.get("id")),
        "duracao_s": inteiro("duracao_s", v.get("duracao_s")),
        "situacao": texto("status", v.get("status")),
        "modalidade_titulo": texto("modalidade_titulo", v.get("modalidade_titulo")),
        "encontrado_em": instante("encontrado_em", v.get("encontrado_em")),
        "baixado_em": instante("baixado_em", v.get("baixado_em")),
    }


FAMILIAS: dict[str, tuple[type[Base], Callable[[Any], Colunas]]] = {
    "revisao_golpe": (RevisaoGolpe, revisao_golpe),
    "curadoria": (Curadoria, curadoria),
    "rotulo": (Rotulo, rotulo),
    "otimizacao_perfil": (OtimizacaoPerfil, otimizacao_perfil),
    "video_internet": (VideoInternet, video_internet),
}
