"""Legado sintético para os testes do importador (F05-04, #94).

Uma árvore `data/` e `config/` com todos os arquivos da tabela de divisão, mínimos e sem dados reais. Os campos
pessoais levam o texto-sentinela `SECRET`, que nunca pode aparecer em relatórios nem em mensagens.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SECRET = "Sentinela-Pessoal-NaoVaza"
STAMP = "20260110T100000"

FEEDBACK = {
    "id": "fb1",
    "id_event": "e1",
    "video_name": SECRET,
    "profile_key": "normal",
    "label": "falso_positivo",
    "decision_category": "rejeitado",
    "strike_type": "men",
    "timestamp": "01:02.345",
    "total_score": 0.5,
    "sub_scores": {"zanshin": 0.25},
    "notes": SECRET,
    "reviewer_dan": 3,
    "reviewer_dan_name": SECRET,
    "is_shinpan_decision": False,
    "review_date": "2026-01-10T10:00:00",
    "is_edited": False,
    "is_included": True,
}

CURADORIA = {
    "id": "c1",
    "timestamp": "2026-01-10T10:00:00",
    "strike_type": "kote",
    "confidence": None,
    "uncertainty_score": 0.3,
    "prioridade": 1.0,
    "tipo_duvida": "tecnica",
    "motivo": SECRET,
    "kenshi": SECRET,
    "profile_name": "normal",
    "status": "curado",
    "decision": "confirmado",
    "curated_label": "kote",
    "curator_dan": 4,
    "curator_notes": "",
    "curated_at": "2026-01-11T10:00:00Z",
    "tempo_golpe_s": 12.5,
    "clip_deleted": True,
}

TREINO = {
    "id": "t1",
    "timestamp": "2026-01-10T10:00:00.123456",
    "reviewer_dan": 3,
    "reviewer_dan_name": SECRET,
    "is_shinpan_decision": True,
    "profile_key": "normal",
    "items_count": 3,
    "curation_decision": "aplicar",
    "optimization_summary": {
        "status": "ok",
        "optimization_method": None,
        "f1_score": None,
        "accuracy": 0.9,
        "loss_reduction_pct": 1.5,
        "changes": ["a", "b"],
    },
}

CATALOGO_ID = "AbCdEf12345"
CATALOGO = {
    "id": CATALOGO_ID,
    "url": SECRET,
    "titulo": SECRET,
    "duracao_s": 100,
    "licenca": None,
    "status": "novo",
    "modalidade_titulo": None,
    "encontrado_em": "2026-01-10T10:00:00",
    "consulta": "kendo",
}

ROTULO_BOOL = {
    "id": "r1",
    "origin": "curadoria",
    "video_name": SECRET,
    "claim": SECRET,
    "value": True,
    "time_sec": 1.5,
    "confidence": 0.9,
    "reviewer_weight": 1.0,
    "created_at": "2026-01-10T10:00:00",
    "updated_at": "2026-01-10T11:00:00",
}
ROTULO_TEXTO = {**ROTULO_BOOL, "id": "r2", "origin": "internet", "value": "men", "kenshi": None}
ROTULO_CHAVE_PESSOAL = f"{SECRET} vídeo.mp4#1"


def documentos() -> dict[str, Any]:
    """Conteúdo de cada arquivo do legado sintético (caminho relativo → documento; `.jsonl` → lista de linhas)."""
    return {
        "config/ai_knowledge_base.json": {"version": "1", "sources": {}},
        "config/calibration_profiles.json": {"normal": {"last_calibrated_at": "2026-01-10T10:00:00-03:00"}},
        "config/exercise_catalog.json": {"versao": 1, "exercicios": []},
        "config/internet_sources.json": {"regras": [], "videos": {}},
        "config/settings.json": {"processing_device": "cpu"},
        "data/active_learning_curated_history.json": [CURADORIA],
        "data/active_learning_queue.json": [],
        "data/benchmark_golden/golden_dataset.json": [{"id": "g1"}],
        "data/feedback_dataset.json": [FEEDBACK],
        "data/shinpan_reviewed_videos.json": [],
        "data/training_history.json": [TREINO],
        "data/internet/catalogo.json": {CATALOGO_ID: CATALOGO},
        "data/internet/preprocessados.json": {"versao": 1, "videos": {}},
        "data/internet/regras.json": {"fontes": {}},
        "data/label_bank.json": {"versao": 1, "rotulos": {ROTULO_CHAVE_PESSOAL: ROTULO_BOOL, "r2": ROTULO_TEXTO}},
        "data/match_labels/gabarito_lutas.json": {"versao": 1, "videos": {}},
        "data/training_cycles.jsonl": [{"ciclo": 1}, {"ciclo": 2}],
        "data/internet/sessao.json": {"ativa": False},
        "data/kenshi_baselines.json": {"profiles": {}},
        "data/modality_suggestions.json": {"versao": 1, "videos": {}},
        "data/reviewer_trust_registry.json": {},
        "data/strike_reference.json": {"tecnicas": {}},
        "data/models/pose_encoder/active.json": {"model_path": "x"},
        f"data/models/modality_classifier/modality_{STAMP}.json": {"schema": 1},
        f"data/models/pose_encoder/pose_encoder_{STAMP}.json": {"treinado_em": STAMP},
        f"data/models/strike_filter/strike_filter_{STAMP}.json": {"schema": 1},
        f"data/models/technique_classifier/technique_{STAMP}.json": {"schema": 1},
    }


def escrever(raiz: Path, docs: dict[str, Any] | None = None) -> Path:
    """Grava a árvore sintética em `raiz` e devolve `raiz`."""
    for rel, doc in (documentos() if docs is None else docs).items():
        path = raiz / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".jsonl"):
            text = "\n".join(json.dumps(line, ensure_ascii=False) for line in doc) + "\n\n"
        else:
            text = json.dumps(doc, ensure_ascii=False, indent=2)
        path.write_text(text, encoding="utf-8")
    return raiz
