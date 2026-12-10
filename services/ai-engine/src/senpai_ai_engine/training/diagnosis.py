"""Diagnóstico pedagógico do modo treino (#25): achados, pontos fortes, exercícios, plano e metas.

Transcrição de ``training_feedback.py`` do legado (``build_diagnosis``, ``legacy_lists``,
``validate_exercise`` e ``catalog_coverage``), com o catálogo como parâmetro: nada é lido nem gravado
em ``config/``. O catálogo do legado vem no pacote (``data/exercise_catalog.v1.json``, cópia idêntica)
e é identificado pelo SHA-256 do seu conteúdo canônico.

``diagnose`` é o modo explícito (adendo de 2026-12-10 ao ADR 0001):

- só entra no diagnóstico o que foi medido; o resto fica em ``unmeasured``, com o motivo (D1);
- sem modalidade informada, não há exercícios: o formato (solo, dupla, bogu) é desconhecido;
- referências, gravidades, plano e metas são heurística do legado, sem calibração (D6);
- não há recurso silencioso às regras antigas (D4).

Fora do escopo (pendências futuras): texto em Markdown e narrativa (F07), evolução entre sessões
(F05), perfil cinestésico e conhecimento aprendido (F09) e edição do catálogo (F05/F07).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from typing import TYPE_CHECKING, Any

import numpy as np

from .modalities import MODALITIES

if TYPE_CHECKING:  # pragma: no cover - só para o verificador de tipos (evita importação circular)
    from .measured import KenshiTraining, Repetition

SEVERITY_LABEL = {"prioritaria": "PRIORITÁRIO", "moderada": "MODERADO", "leve": "LEVE"}
SEVERITY_RANK = {"prioritaria": 0, "moderada": 1, "leve": 2}
PRIORITY_GAP = 15.0     # abaixo de (referência - 15) é prioritário
MODERATE_GAP = 7.0      # entre 7 e 15 pontos abaixo da referência é moderado
MAX_CORRECTIVE = 3
MAX_EXERCISES = 4
FORMATS = ("solo", "dupla", "bogu")
LEVELS = ("todos", "iniciante", "intermediario", "avancado")
SEVERITIES = ("leve", "moderada", "prioritaria")
KINDS = ("corretivo", "reforco", "modalidade", "manutencao")

DIAGNOSIS_RULES = "legado v0.4.2.0"
CATALOG_FILE = "exercise_catalog.v1.json"
NO_EXERCISES = "modalidade não informada: o formato dos exercícios (solo, dupla, bogu) é desconhecido"

# Cada métrica: rótulo, pilar, referência ("boa a partir de"), o que significa estar abaixo, por que importa,
# causas prováveis, o que dizer quando está forte e qual valor por repetição mostra "onde" aconteceu.
METRICS: dict[str, dict[str, Any]] = {
    "verticalidade_coluna": {
        "label": "Verticalidade da coluna (Shisei)", "pilar": "movimentacao", "ref": 80.0, "rep_key": "postura",
        "abaixo": "O tronco se inclina à frente nos golpes.",
        "por_que": "No kendo o golpe sai do quadril com a coluna ereta; inclinar o tronco tira o equilíbrio, "
                   "encurta o alcance e atrasa o zanshin.",
        "causas": ["Tentar alcançar o alvo com o tronco em vez de entrar com os pés",
                   "Olhar para baixo ou para o alvo, curvando a nuca", "Distância (maai) longa demais"],
        "forte": "Coluna ereta e estável, com o centro de gravidade sobre a base.",
    },
    "nivelamento_ombros": {
        "label": "Nivelamento dos ombros", "pilar": "movimentacao", "ref": 80.0, "rep_key": None,
        "abaixo": "Os ombros ficam em alturas diferentes durante o movimento.",
        "por_que": "Ombros desnivelados indicam força desigual entre os braços: o shinai sai da linha central "
                   "e o golpe perde precisão.",
        "causas": ["Puxar o golpe com a mão direita", "Tensão no ombro direito na subida do shinai"],
        "forte": "Ombros nivelados e relaxados, com os dois braços trabalhando por igual.",
    },
    "alinhamento_base_pes": {
        "label": "Alinhamento da base (Ashi-gamae)", "pilar": "movimentacao", "ref": 80.0, "rep_key": None,
        "abaixo": "A base dos pés perde o alinhamento (pé de trás atrasado ou base aberta demais).",
        "por_que": "A base é o que dá impulso ao fumikomi e permite voltar ao kamae; sem ela o ataque perde "
                   "explosão e o corpo fica exposto depois do golpe.",
        "causas": ["Calcanhar esquerdo apoiado no chão", "Hikitsuke lento (o pé de trás não volta)",
                   "Pés abertos ou cruzados durante o deslocamento"],
        "forte": "Base firme e alinhada, pronta para impulsionar o ataque.",
    },
    "amplitude_furikaburi": {
        "label": "Amplitude do furikaburi", "pilar": "movimentacao", "ref": 75.0, "rep_key": "furikaburi",
        "abaixo": "O shinai sobe pouco antes do golpe (furikaburi curto).",
        "por_que": "O furikaburi completo usa as costas e os ombros e dá trajetória e força ao corte; "
                   "um movimento curto vira um golpe só de braço.",
        "causas": ["Pressa em golpear", "Ombros ou cotovelos travados", "Pegada apertada demais"],
        "forte": "Furikaburi amplo e fluido, usando a força das costas.",
    },
    "trajetoria_alvo": {
        "label": "Trajetória no alvo (Datotsu-bui)", "pilar": "precisao", "ref": 78.0, "rep_key": "alvo",
        "abaixo": "A espada chega fora do ponto de golpe.",
        "por_que": "Só conta golpe que atinge o datotsu-bui com a parte certa do shinai; trajetória errada "
                   "desperdiça a oportunidade.",
        "causas": ["Desvio lateral da mão direita", "Parada baixa ou alta demais na altura do alvo"],
        "forte": "Golpes chegando com precisão no alvo.",
    },
    "kikentai_sincronismo": {
        "label": "Sincronismo Ki-Ken-Tai-Ichi", "pilar": "precisao", "ref": 80.0, "rep_key": "kikentai",
        "abaixo": "O pé do fumikomi e o impacto da espada não chegam juntos.",
        "por_que": "Ki-Ken-Tai-Ichi (espírito, espada e corpo como um só) é condição para o yūkō-datotsu: "
                   "pé e espada separados não valem ponto.",
        "causas": ["Bater o pé depois da mão (o mais comum)", "Antecipar o pé e 'esperar' a espada",
                   "Fumikomi alto demais, que atrasa a chegada do pé"],
        "forte": "Pé e espada chegando juntos no impacto.",
    },
    "controle_linha_centro": {
        "label": "Controle da linha central (Chūshin-sen)", "pilar": "precisao", "ref": 78.0, "rep_key": "centro",
        "abaixo": "A espada sai da linha central durante o corte.",
        "por_que": "Quem domina o centro controla o combate; sair do centro abre a guarda e desvia o golpe.",
        "causas": ["Mão esquerda fora da linha do umbigo", "Puxar com a mão direita", "Cotovelos abertos"],
        "forte": "Controle firme da linha central, com a ponta dominando o centro.",
    },
    "regularidade_ritmo": {
        "label": "Regularidade do ritmo", "pilar": "constancia", "ref": 78.0, "rep_key": None,
        "abaixo": "O ritmo entre as repetições oscila (acelera e para).",
        "por_que": "Ritmo constante mostra controle da respiração e do corpo; oscilação costuma indicar "
                   "respiração presa ou cansaço.",
        "causas": ["Respiração desorganizada", "Pausas para recuperar o fôlego", "Pressa no início da série"],
        "forte": "Ritmo constante entre as repetições.",
    },
    "resistencia_fadiga": {
        "label": "Resistência à fadiga", "pilar": "constancia", "ref": 75.0, "rep_key": None,
        "abaixo": "A postura cai no fim da sessão.",
        "por_que": "A técnica precisa se manter até o último golpe; queda no fim mostra que o fôlego ou a "
                   "força ainda limitam a forma.",
        "causas": ["Condicionamento físico", "Ritmo inicial acima do sustentável", "Tensão desnecessária nos ombros"],
        "forte": "Mantém a qualidade técnica até o fim da sessão.",
    },
    "adequacao_cadencia": {
        "label": "Cadência da modalidade", "pilar": "constancia", "ref": 80.0, "rep_key": None,
        "abaixo": "A cadência ficou fora do ritmo esperado para esta modalidade.",
        "por_que": "Cada modalidade tem um ritmo próprio: rápido demais sacrifica a forma, lento demais não "
                   "treina a resposta.",
        "causas": ["Ritmo acima do que a técnica sustenta", "Pausas longas entre as repetições"],
        "forte": "Cadência dentro do ritmo esperado para a modalidade.",
    },
}


# --- Catálogo -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Catalog:
    """Catálogo de exercícios: versão do arquivo, SHA-256 do conteúdo canônico e revisão."""

    version: int
    sha256: str
    reviewed: bool               # revisado por um sensei; o do legado não foi (pendência)
    exercises: tuple[Mapping[str, Any], ...]


def catalog_sha256(document: Mapping[str, Any]) -> str:
    """SHA-256 do JSON canônico (chaves ordenadas, UTF-8, sem espaços): não depende do fim de linha."""
    text = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def catalog_from_document(document: Mapping[str, Any]) -> Catalog:
    """Valida o catálogo inteiro (como ``save_exercise_catalog``) e o identifica."""
    exercises = list(document.get("exercicios") or [])
    ids = [str(e.get("id")) for e in exercises]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise ValueError(f"Identificadores repetidos: {', '.join(dup)}")
    for e in exercises:
        errs = validate_exercise(e)
        if errs:
            raise ValueError(f"{e.get('nome') or e.get('id')}: {' '.join(errs)}")
    return Catalog(int(document.get("versao", 1)), catalog_sha256(document), bool(document.get("revisado", False)),
                   tuple(copy.deepcopy(exercises)))


def load_catalog() -> Catalog:
    """Catálogo que vem no pacote: cópia do ``config/exercise_catalog.json`` do legado."""
    text = resources.files(__package__).joinpath("data", CATALOG_FILE).read_text(encoding="utf-8")
    return catalog_from_document(json.loads(text))


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_") or "exercicio"


def validate_exercise(ex: Mapping[str, Any]) -> list[str]:
    """Problemas que impedem gravar um exercício (lista vazia = válido)."""
    errs = []
    if not str(ex.get("id", "")).strip():
        errs.append("Falta o identificador (id).")
    if not str(ex.get("nome", "")).strip():
        errs.append("Falta o nome.")
    if ex.get("formato") not in FORMATS:
        errs.append(f"Formato inválido: {ex.get('formato')!r} (use {', '.join(FORMATS)}).")
    if ex.get("nivel", "todos") not in LEVELS:
        errs.append(f"Nível inválido: {ex.get('nivel')!r}.")
    for field in ("corrige", "reforca"):
        bad = [m for m in ex.get(field, []) or [] if m not in METRICS]
        if bad:
            errs.append(f"Métrica desconhecida em '{field}': {', '.join(bad)}.")
    dose = ex.get("dose") or {}
    missing = [s for s in SEVERITIES if not str(dose.get(s, "")).strip()]
    if missing:
        names = {"leve": "Leve", "moderada": "Moderada", "prioritaria": "Prioritária"}
        errs.append(f"Falta a dose para a gravidade: {', '.join(names[m] for m in missing)}.")
    if not (ex.get("corrige") or ex.get("reforca") or ex.get("modalidades") or ex.get("manutencao")):
        errs.append("O exercício precisa corrigir ou reforçar alguma métrica, ser de uma modalidade ou de manutenção; "
                    "senão nunca será recomendado.")
    return errs


def catalog_coverage(exercises: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Quantos exercícios corrigem e reforçam cada métrica (métrica sem corretivo nunca recebe exercício)."""
    return [{"metrica": k, "label": spec["label"],
             "corrige": sum(1 for e in exercises if k in (e.get("corrige") or [])),
             "reforca": sum(1 for e in exercises if k in (e.get("reforca") or []))}
            for k, spec in METRICS.items()]


def _format_ok(exercise: Mapping[str, Any], solo_or_pair: str) -> bool:
    fmt = exercise.get("formato", "solo")
    if solo_or_pair == "solo":
        return fmt == "solo"
    return True


def _modality_ok(exercise: Mapping[str, Any], modality_key: str) -> bool:
    mods = exercise.get("modalidades")
    return not mods or modality_key in mods


def modality_meta(modality_key: str | None) -> dict[str, Any]:
    """Os campos de ``TRAINING_MODALITIES_METADATA`` que o diagnóstico lê."""
    m = MODALITIES.get(modality_key)  # type: ignore[arg-type]
    if m is None:
        return {}
    return {"name": m.name, "solo_or_pair": m.solo_or_pair, "expected_cadence_cpm": m.expected_cadence_cpm}


# --- Diagnóstico (composição idêntica ao legado) -------------------------------------------------

def fmt_time(sec: float | None) -> str:
    if sec is None:
        return "—"
    sec = max(0.0, float(sec))
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def _severity(value: float, ref: float) -> str | None:
    gap = ref - value
    if gap <= 0:
        return None
    if gap >= PRIORITY_GAP:
        return "prioritaria"
    if gap >= MODERATE_GAP:
        return "moderada"
    return "leve"


def _where(metric: str, spec: Mapping[str, Any], reps: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    """Piores momentos de uma métrica. Cada momento leva a repetição de origem em ``_rep``."""
    if not reps:
        return [], ""
    rep_key = spec.get("rep_key")
    if rep_key:
        scored = [r for r in reps if r.get(rep_key) is not None and r.get("tempo_s") is not None]
        worst = sorted(scored, key=lambda r: r[rep_key])[:3]
        worst = [r for r in worst if r[rep_key] < spec["ref"]]
        out = []
        for r in worst:
            det = ""
            if metric == "kikentai_sincronismo" and r.get("kikentai_ms") is not None:
                ms = r["kikentai_ms"]
                det = f"pé {abs(ms):.0f} ms {'depois' if ms > 0 else 'antes'} da espada"
            out.append({"tempo_s": r["tempo_s"], "valor": r[rep_key], "detalhe": det, "_rep": r})
        if not out:
            return [], ""
        txt = "Piores repetições: " + ", ".join(
            f"{fmt_time(o['tempo_s'])} ({o['valor']:.0f}%{'; ' + o['detalhe'] if o['detalhe'] else ''})" for o in out)
        return out, txt
    timed = sorted((r for r in reps if r.get("tempo_s") is not None), key=lambda r: float(r["tempo_s"]))
    times = [float(r["tempo_s"]) for r in timed]
    if metric == "resistencia_fadiga" and len(times) >= 3:
        i0 = int(len(times) * 2 / 3)
        t0 = times[i0]
        return ([{"tempo_s": t0, "valor": None, "detalhe": "início do último terço", "_rep": timed[i0]}],
                f"A queda aparece a partir de {fmt_time(t0)}.")
    if metric == "regularidade_ritmo" and len(times) >= 4:
        gaps = [(times[i] - times[i - 1], times[i], timed[i]) for i in range(1, len(times))]
        med = float(np.median([g for g, _, _ in gaps]))
        # Só intervalos bem fora do normal (25% acima ou abaixo da mediana)
        off = [g for g in gaps if abs(g[0] - med) > 0.25 * max(med, 0.1)]
        worst_gaps = sorted(off, key=lambda g: -abs(g[0] - med))[:3]
        if not worst_gaps:
            return [], ""
        moments = [{"tempo_s": t, "valor": None, "_rep": r,
                    "detalhe": f"{'pausa' if g > med else 'aceleração'}: {g:.1f}s entre golpes (o normal é {med:.1f}s)"}
                   for g, t, r in sorted(worst_gaps, key=lambda g: g[1])]
        return moments, "Maiores quebras de ritmo: " + ", ".join(
            f"{fmt_time(o['tempo_s'])} ({o['detalhe']})" for o in moments)  # type: ignore[arg-type]
    return [], ""


def _kikentai_cause(reps: list[dict[str, Any]]) -> str | None:
    offs = [r["kikentai_ms"] for r in reps if r.get("kikentai_ms") is not None]
    if len(offs) < 2:
        return None
    mean = float(np.mean(offs))
    late = sum(1 for o in offs if o > 30)
    early = sum(1 for o in offs if o < -30)
    if late >= early and mean > 30:
        return f"Medido: em média o pé chega {mean:.0f} ms depois da espada ({late} de {len(offs)} repetições atrasadas)"
    if early > late and mean < -30:
        return f"Medido: em média o pé chega {abs(mean):.0f} ms antes da espada ({early} de {len(offs)} repetições adiantadas)"
    return None


def _diagnosis(p: Mapping[str, Any], modality_key: str | None, meta: Mapping[str, Any],
               catalog: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    solo_or_pair = meta.get("solo_or_pair", "solo_or_pair")
    reps = list(p.get("rep_details") or [])
    values: dict[str, float] = {}
    for group in ("movimentacao_submetrics", "precisao_submetrics", "constancia_submetrics"):
        for k, v in (p.get(group) or {}).items():
            if k in METRICS and isinstance(v, (int, float)):
                values[k] = float(v)
    not_measured = list(p.get("nao_medidos") or [])

    findings, strengths = [], []
    for key, spec in METRICS.items():
        if key not in values:
            continue
        v = values[key]
        sev = _severity(v, spec["ref"])
        if sev is None:
            strengths.append({"metrica": key, "label": spec["label"], "valor": round(v, 1), "ref": spec["ref"],
                              "texto": spec["forte"]})
            continue
        moments, where_txt = _where(key, spec, reps)
        causes = list(spec["causas"])
        if key == "kikentai_sincronismo":
            measured_cause = _kikentai_cause(reps)
            if measured_cause:
                causes.insert(0, measured_cause)
        if key == "adequacao_cadencia":
            exp = meta.get("expected_cadence_cpm")
            cpm = p.get("cadence_cpm")
            if exp and cpm is not None:
                lado = "acima" if float(cpm) > exp[1] else "abaixo"
                causes.insert(0, f"Medido: {float(cpm):.0f} golpes por minuto, {lado} da faixa de {exp[0]}–{exp[1]} da modalidade")
        findings.append({
            "metrica": key, "label": spec["label"], "pilar": spec["pilar"], "valor": round(v, 1), "ref": spec["ref"],
            "gravidade": sev, "o_que": spec["abaixo"], "onde": where_txt, "momentos": moments,
            "por_que": spec["por_que"], "causas": causes,
        })
    findings.sort(key=lambda f: (SEVERITY_RANK[f["gravidade"]], -(f["ref"] - f["valor"])))
    strengths.sort(key=lambda s: -(s["valor"] - s["ref"]))

    # Exercícios: corretivos para as prioridades, um de reforço para o ponto mais forte, específico da modalidade
    exercises: list[dict[str, Any]] = []
    used = set()

    def pick(match: Callable[[Mapping[str, Any]], bool], kind: str, reason_metric: Mapping[str, Any],
             severity: str) -> bool:
        cands = [e for e in catalog if e.get("id") not in used and match(e)
                 and _format_ok(e, solo_or_pair) and _modality_ok(e, modality_key)]  # type: ignore[arg-type]
        if not cands:
            return False
        cands.sort(key=lambda e: (0 if e.get("modalidades") else 1, 0 if e.get("formato") == "solo" else 1))
        ex = cands[0]
        used.add(ex.get("id"))
        exercises.append(_exercise_entry(ex, kind, reason_metric, severity))
        return True

    for f in findings:
        if sum(1 for e in exercises if e["tipo"] == "corretivo") >= MAX_CORRECTIVE:
            break
        pick(lambda e, m=f["metrica"]: m in e.get("corrige", []), "corretivo", f, f["gravidade"])  # type: ignore[misc]
    for s in strengths:
        if len(exercises) >= MAX_EXERCISES:  # pragma: no cover - D7: inalcançável (no máximo 3 corretivos)
            break
        if pick(lambda e, m=s["metrica"]: m in e.get("reforca", []), "reforco", s, "moderada"):  # type: ignore[misc]
            break
    if len(exercises) < MAX_EXERCISES:
        pick(lambda e: bool(e.get("modalidades")), "modalidade", {"label": meta.get("name", modality_key)}, "moderada")
    if not exercises:
        pick(lambda e: bool(e.get("manutencao")), "manutencao", {"label": "Fundamentos"}, "leve")
    exp_cpm = meta.get("expected_cadence_cpm")
    if exp_cpm:
        for ex in exercises:
            if "ritmo alvo" in ex["dose"]:
                ex["dose"] = ex["prescription"] = ex["dose"].replace(
                    "ritmo alvo", f"ritmo alvo ({exp_cpm[0]}–{exp_cpm[1]} golpes por minuto)")

    goals = []
    for f in findings[:MAX_CORRECTIVE]:
        target = min(f["ref"], round(f["valor"] + 10.0))
        goals.append({"metrica": f["metrica"], "label": f["label"], "atual": f["valor"], "meta": target,
                      "texto": f"{f['label']}: de {f['valor']:.0f}% para {target:.0f}% ou mais"})

    return {
        "versao": 1,
        "modality_key": modality_key,
        "achados": findings,
        "pontos_fortes": strengths,
        "nao_medidos": not_measured,
        "exercicios": exercises,
        "plano": _weekly_plan(exercises, findings),
        "metas": goals,
        "repeticoes_analisadas": len(reps),
    }


def build_diagnosis(pillars: Mapping[str, Any], modality_key: str | None,
                    meta: Mapping[str, Any] | None, catalog: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """``build_diagnosis`` do legado, com o catálogo explícito (``pillars`` no formato ``to_dict``)."""
    diag = _diagnosis(pillars, modality_key, meta or {}, catalog)
    for f in diag["achados"]:
        f["momentos"] = [{k: v for k, v in m.items() if k != "_rep"} for m in f["momentos"]]
    for ex in diag["exercicios"]:
        del ex["_gravidade"]
    return diag


def _exercise_entry(ex: Mapping[str, Any], kind: str, reason: Mapping[str, Any], severity: str) -> dict[str, Any]:
    dose = (ex.get("dose") or {}).get(severity) or (ex.get("dose") or {}).get("moderada", "")
    if kind == "corretivo":
        motivo = f"Corrige: {reason['label']} ({reason['valor']:.0f}%, referência {reason['ref']:.0f}%)"
    elif kind == "reforco":
        motivo = f"Leva adiante o ponto forte: {reason['label']} ({reason['valor']:.0f}%)"
    elif kind == "modalidade":
        motivo = f"Específico da modalidade: {reason['label']}"
    else:
        motivo = "Manutenção dos fundamentos"
    alvo = ", ".join(METRICS[m]["label"] for m in (ex.get("corrige") or ex.get("reforca") or []) if m in METRICS)
    return {
        "id": ex.get("id"), "tipo": kind, "motivo": motivo, "_gravidade": severity,
        "name": ex.get("nome", "Exercício"), "target": alvo or reason.get("label", "Fundamentos"),
        "prescription": dose, "dose": dose, "formato": ex.get("formato", "solo"), "nivel": ex.get("nivel", "todos"),
        "passos": copy.deepcopy(ex.get("passos", [])), "pontos_de_atencao": copy.deepcopy(ex.get("pontos_de_atencao", [])),
        "erros_comuns": copy.deepcopy(ex.get("erros_comuns", [])), "como_medir": ex.get("como_medir", ""),
    }


def _weekly_plan(exercises: list[dict[str, Any]], findings: list[dict[str, Any]]) -> list[str]:
    if not exercises:
        return []
    corr = [e for e in exercises if e["tipo"] == "corretivo"]
    other = [e for e in exercises if e["tipo"] != "corretivo"]
    plan = ["Aquecimento (5 min): mobilidade de ombros e 30 Jōge-buri lentos."]
    if corr:
        first = corr[0]
        plan.append(f"Todos os dias de treino, primeiro: {first['name']} — {first['dose']}.")
        if len(corr) > 1:
            plan.append("Alternar entre os dias: " + "; ".join(f"{e['name']} — {e['dose']}" for e in corr[1:]) + ".")
    for e in other:
        plan.append(f"2 vezes na semana, depois dos corretivos: {e['name']} — {e['dose']}.")
    plan.append("Frequência sugerida: 3 sessões por semana. Grave uma nova sessão da mesma modalidade "
                "em 1 a 2 semanas e compare com as metas abaixo.")
    return plan


def legacy_lists(diag: Mapping[str, Any]) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Pontos fortes, pontos de atenção e exercícios no formato de lista do perfil do praticante."""
    strengths = [f"{s['label']} ({s['valor']:.0f}%): {s['texto']}" for s in diag.get("pontos_fortes", [])]
    improvements = []
    for f in diag.get("achados", []):
        txt = f"[{SEVERITY_LABEL[f['gravidade']]}] {f['o_que']} {f['label']}: {f['valor']:.0f}% (referência {f['ref']:.0f}%)."
        if f.get("onde"):
            txt += f" {f['onde']}"
        improvements.append(txt)
    return strengths, improvements, list(diag.get("exercicios", []))


# --- Modo explícito -----------------------------------------------------------------------------

@dataclass(frozen=True)
class Moment:
    position: int                    # posição da repetição de origem (frame entregue)
    value: float | None
    detail: str


@dataclass(frozen=True)
class Finding:
    metric: str
    label: str
    pillar: str
    value: float
    reference: float
    severity: str
    what: str
    where: str
    moments: tuple[Moment, ...]
    why: str
    causes: tuple[str, ...]


@dataclass(frozen=True)
class Strength:
    metric: str
    label: str
    value: float
    reference: float
    text: str


@dataclass(frozen=True)
class Unmeasured:
    metric: str
    label: str
    reason: str


@dataclass(frozen=True)
class Exercise:
    exercise_id: str
    kind: str
    reason: str
    severity: str                    # gravidade que escolheu a dose
    dose: str
    format: str
    level: str
    target: str


@dataclass(frozen=True)
class Goal:
    metric: str
    label: str
    current: float
    target: float
    text: str


@dataclass(frozen=True)
class Diagnosis:
    findings: tuple[Finding, ...]
    strengths: tuple[Strength, ...]
    unmeasured: tuple[Unmeasured, ...]
    exercises: tuple[Exercise, ...]
    exercises_reason: str | None  # por que não há exercícios, quando não há
    plan: tuple[str, ...]
    goals: tuple[Goal, ...]
    repetitions_analyzed: int


def _rep_dict(index: int, rep: Repetition, time_s: Callable[[int], float]) -> dict[str, Any]:
    """A repetição no formato ``rep_details`` do legado, com a posição em ``_pos``."""
    pos = rep.strike.impact_frame
    out: dict[str, Any] = {"rep": index + 1, "tempo_s": round(time_s(pos), 2), "_pos": pos}
    for key, value in (("centro", rep.center), ("alvo", rep.target), ("postura", rep.posture),
                       ("furikaburi", rep.furikaburi)):
        if value is not None:
            out[key] = round(value, 1)
    if rep.kikentai is not None:
        out["kikentai_ms"], out["kikentai"] = rep.kikentai_ms, rep.kikentai
    return out


def diagnose(kenshi: KenshiTraining, modality_key: str | None, catalog: Catalog, fps: float,
             time_s: Callable[[int], float] | None = None) -> Diagnosis:
    """Diagnóstico de um praticante só com o que foi medido.

    ``time_s(posição)`` dá o instante da repetição no vídeo (padrão: posição / fps).
    """
    clock = time_s or (lambda pos: pos / fps)
    measurements = {name: m for pillar in (kenshi.movimentacao, kenshi.precisao, kenshi.constancia)
                    for name, m in pillar.submetrics.items()}
    groups: dict[str, dict[str, float]] = {f"{pillar}_submetrics": {} for pillar in ("movimentacao", "precisao",
                                                                                    "constancia")}
    unmeasured = []
    for name, spec in METRICS.items():
        m = measurements[name]
        if m.measured:
            groups[f"{spec['pilar']}_submetrics"][name] = round(float(m.value), 1)  # type: ignore[arg-type]
        else:
            unmeasured.append(Unmeasured(name, spec["label"], m.reason or ""))
    reps = [_rep_dict(i, r, clock) for i, r in enumerate(kenshi.repetitions)]
    pillars = {**groups, "cadence_cpm": round(kenshi.cadence_cpm, 1), "rep_details": reps}
    exercises_catalog = catalog.exercises if modality_key is not None else ()
    diag = _diagnosis(pillars, modality_key, modality_meta(modality_key), exercises_catalog)

    findings = tuple(Finding(
        f["metrica"], f["label"], f["pilar"], f["valor"], f["ref"], f["gravidade"], f["o_que"], f["onde"],
        tuple(Moment(m["_rep"]["_pos"], m["valor"], m["detalhe"]) for m in f["momentos"]),
        f["por_que"], tuple(f["causas"]),
    ) for f in diag["achados"])
    return Diagnosis(
        findings=findings,
        strengths=tuple(Strength(s["metrica"], s["label"], s["valor"], s["ref"], s["texto"])
                        for s in diag["pontos_fortes"]),
        unmeasured=tuple(unmeasured),
        exercises=tuple(Exercise(e["id"], e["tipo"], e["motivo"], e["_gravidade"], e["dose"], e["formato"],
                                 e["nivel"], e["target"]) for e in diag["exercicios"]),
        exercises_reason=NO_EXERCISES if modality_key is None else None,
        plan=tuple(diag["plano"]),
        goals=tuple(Goal(g["metrica"], g["label"], g["atual"], g["meta"], g["texto"]) for g in diag["metas"]),
        repetitions_analyzed=diag["repeticoes_analisadas"],
    )
