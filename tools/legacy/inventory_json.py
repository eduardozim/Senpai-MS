"""Dicionário de dados dos JSON do legado (F05-01, #86): só estrutura e contagens, nunca valores.

Uso (na raiz do repositório):
    python tools/legacy/inventory_json.py [--root legacy/streamlit] --out docs/F05-dicionario-legado.md

Lê os ``.json`` e ``.jsonl`` de ``data/`` e ``config/`` e escreve um Markdown com, para cada arquivo:
caminho de cada campo, tipos, presença, nulos, formatos de texto, unidade sugerida pelo nome,
duplicatas de identificadores e marcas de dados pessoais.

Privacidade:
- nenhum valor é escrito: só nomes de campos, tipos e contagens;
- chaves de dicionário que não têm forma de nome de campo (IDs de vídeo, nomes de arquivo,
  identificadores em maiúsculas) viram ``*`` no caminho e nunca são escritas; o documento informa só
  quantas são e de que forma;
- arquivos de mesma família (nomes que só diferem pelo instante, como os metadados de modelos) são
  agrupados.

Não grava nada dentro de ``--root``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FIELD_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")
ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
COMPACT_STAMP = re.compile(r"^\d{8}T\d{6}$")
NUMERIC = re.compile(r"^-?\d+([.,]\d+)?$")
FAMILY_STAMP = re.compile(r"\d{8}T\d{6}")
GENERATED_ID = re.compile(r"^[a-z]+_[0-9a-f]{8,}$")
MAP_MIN_KEYS = 20

# Campos com nome de pessoa ou texto livre (que pode conter dados pessoais). Lista revisada à mão.
PERSONAL_NAME_FIELDS = {"reviewer_dan_name", "display_name"}
FREE_TEXT_FIELDS = {"curator_notes", "notes", "observacoes", "description", "motivo", "claim"}
PERSON_REFERENCE_FIELDS = {"kenshi", "kenshi_id", "aka", "shiro"}
FILE_REFERENCE_FIELDS = {"video_name", "video_url", "clip_path", "video_source", "video_identifier", "pasta", "url"}

UNIT_SUFFIXES = (
    ("_ms", "ms"),
    ("_s", "s"),
    ("_sec", "s"),
    ("_seconds", "s"),
    ("_fps", "quadros/s"),
    ("_px", "px"),
    ("_deg", "graus"),
)


@dataclass
class FieldStats:
    present: int = 0
    nulls: int = 0
    types: Counter[str] = field(default_factory=Counter)
    formats: Counter[str] = field(default_factory=Counter)
    hashes: Counter[str] = field(default_factory=Counter)


@dataclass
class MapStats:
    keys: int = 0
    shapes: Counter[str] = field(default_factory=Counter)


@dataclass
class FileReport:
    name: str
    files: int = 0
    size: int = 0
    records: int = 0
    duplicate_records: int = 0
    errors: list[str] = field(default_factory=list)
    fields: dict[str, FieldStats] = field(default_factory=dict)
    maps: dict[str, MapStats] = field(default_factory=dict)


def key_shape(key: str) -> str:
    if GENERATED_ID.match(key):
        return "ID gerado (prefixo e hexadecimal)"
    if re.match(r"^[A-Za-z0-9_-]{11}$", key) and not FIELD_NAME.match(key):
        return "ID de 11 caracteres (forma de ID do YouTube)"
    if re.match(r"^[A-Z0-9_]+$", key):
        return "identificador em maiúsculas"
    if re.search(r"\.(mp4|avi|mov|mkv|webm)$", key, re.IGNORECASE):
        return "nome de arquivo de vídeo"
    if " " in key or re.search(r"[^\x00-\x7f]", key):
        return "texto com espaço ou acento"
    return "outro identificador"


def string_format(value: str) -> str:
    if value == "":
        return "vazio"
    if ISO_DATETIME.match(value):
        return "data e hora ISO"
    if ISO_DATE.match(value):
        return "data ISO"
    if COMPACT_STAMP.match(value):
        return "instante compacto (AAAAMMDDTHHMMSS)"
    if value.startswith(("http://", "https://")):
        return "URL"
    if NUMERIC.match(value):
        return "número em texto"
    if "/" in value or "\\" in value:
        return "caminho"
    return "texto"


def value_type(value: Any) -> str:
    if value is None:
        return "nulo"
    if isinstance(value, bool):
        return "booleano"
    if isinstance(value, int):
        return "inteiro"
    if isinstance(value, float):
        return "decimal"
    if isinstance(value, str):
        return "texto"
    if isinstance(value, list):
        return "lista"
    return "objeto"


def canonical_hash(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def is_map(value: dict[str, Any]) -> bool:
    """Mapa: chaves que não têm forma de nome de campo, IDs gerados ou muitas chaves com objetos."""
    if any(not FIELD_NAME.match(k) or GENERATED_ID.match(k) for k in value):
        return True
    return len(value) >= MAP_MIN_KEYS and all(isinstance(v, dict) for v in value.values())


def walk(value: Any, path: str, report: FileReport) -> None:
    stats = report.fields.setdefault(path, FieldStats())
    stats.present += 1
    kind = value_type(value)
    stats.types[kind] += 1
    if value is None:
        stats.nulls += 1
        return
    if isinstance(value, str):
        stats.formats[string_format(value)] += 1
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        stats.hashes[canonical_hash(value)] += 1
    if isinstance(value, dict):
        if is_map(value):
            m = report.maps.setdefault(path, MapStats())
            m.keys += len(value)
            for key, item in value.items():
                m.shapes[key_shape(key)] += 1
                walk(item, f"{path}.*", report)
        else:
            for key, item in value.items():
                walk(item, f"{path}.{key}", report)
    elif isinstance(value, list):
        for item in value:
            walk(item, f"{path}[]", report)


def records_of(data: Any) -> list[Any]:
    """Coleção principal: a lista da raiz, ou a maior lista ou mapa no primeiro nível."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if is_map(data):
            return list(data.values())
        best: list[Any] = []
        for item in data.values():
            if isinstance(item, list) and len(item) > len(best):
                best = item
            elif isinstance(item, dict) and is_map(item) and len(item) > len(best):
                best = list(item.values())
        return best
    return []


def load(path: Path) -> list[Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return [json.loads(text)]


def family_name(rel: str) -> str:
    return FAMILY_STAMP.sub("<instante>", rel)


def inventory(root: Path) -> list[FileReport]:
    reports: dict[str, FileReport] = {}
    paths = sorted(
        p for sub in ("data", "config") for p in (root / sub).rglob("*") if p.suffix in (".json", ".jsonl")
    )
    for path in paths:
        rel = path.relative_to(root).as_posix()
        report = reports.setdefault(family_name(rel), FileReport(family_name(rel)))
        report.files += 1
        report.size += path.stat().st_size
        try:
            documents = load(path)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            report.errors.append(f"{type(exc).__name__} em {rel}")
            continue
        if path.suffix == ".jsonl":
            records = documents
            for doc in documents:
                walk(doc, "$[]", report)
        else:
            records = records_of(documents[0])
            walk(documents[0], "$", report)
        report.records += len(records)
        seen = Counter(canonical_hash(r) for r in records)
        report.duplicate_records += sum(n - 1 for n in seen.values() if n > 1)
    return list(reports.values())


def leaf(path: str) -> str:
    return re.split(r"[.\[\]*]+", path.rstrip("[]*."))[-1]


def unit_hint(path: str) -> str:
    name = leaf(path)
    for suffix, unit in UNIT_SUFFIXES:
        if name.endswith(suffix):
            return unit
    return "—"


def notes(path: str, stats: FieldStats) -> str:
    name = leaf(path)
    out = []
    if name in PERSONAL_NAME_FIELDS:
        out.append("**pessoal: nome**")
    elif name in FREE_TEXT_FIELDS:
        out.append("**texto livre: pode ter dado pessoal**")
    elif name in PERSON_REFERENCE_FIELDS:
        out.append("**referência a praticante**")
    elif name in FILE_REFERENCE_FIELDS:
        out.append("referência a arquivo ou vídeo: pode identificar pessoas")
    if name == "id" or name.endswith("_id") or name.startswith("id_"):
        total = sum(stats.hashes.values())
        dup = sum(n - 1 for n in stats.hashes.values() if n > 1)
        out.append(f"identificador: {len(stats.hashes)} distintos em {total}" + (f", **{dup} repetidos**" if dup else ""))
    return "; ".join(out) or "—"


def fmt_counter(counter: Counter[str]) -> str:
    return ", ".join(f"{k} ({n})" for k, n in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))) or "—"


def render(reports: list[FileReport]) -> str:
    lines = [
        "# F05: dicionário de dados dos JSON do legado",
        "",
        ("Gerado por `tools/legacy/inventory_json.py` a partir de `legacy/streamlit/data` e `legacy/streamlit/config`"
        " (F05-01, #86). Não edite à mão: gere de novo."),
        "",
        ("- **Sem valores:** só nomes de campos, tipos e contagens. Chaves de dicionário que não têm forma de nome"
        " de campo (IDs de vídeo, nomes de arquivo, identificadores em maiúsculas) aparecem como `*`."),
        "- **Caminho:** `$` é a raiz; `.campo` entra num objeto; `[]` entra numa lista; `*` é qualquer chave de um mapa.",
        "- **Presente:** quantas vezes o caminho aparece; **nulos:** quantas dessas são `null`.",
        "- **Unidade:** sugerida só pelo sufixo do nome; confirmar na F05-03.",
        "- **Pessoal:** marcado pelo nome do campo, numa lista revisada à mão no script.",
        ("- **Coleção principal:** a lista da raiz, ou a maior lista ou mapa no primeiro nível; 0 quando o arquivo"
        " é um objeto de configuração. **Itens idênticos:** itens com o mesmo conteúdo de outro item."),
        "",
        "## Resumo",
        "",
        "| Arquivo | Arquivos | Bytes | Itens da coleção principal | Itens idênticos | Erros |",
        "|---|---|---|---|---|---|",
    ]
    for r in reports:
        lines.append(
            f"| `{r.name}` | {r.files} | {r.size} | {r.records} | {r.duplicate_records} | {len(r.errors) or '—'} |"
        )
    for r in reports:
        lines += ["", f"## `{r.name}`", ""]
        if r.errors:
            lines += [f"- **Erro de leitura:** {e}" for e in r.errors] + [""]
        if r.maps:
            lines.append("**Mapas** (chaves não listadas):")
            lines.append("")
            for path, m in r.maps.items():
                lines.append(f"- `{path}`: {m.keys} chaves; formas: {fmt_counter(m.shapes)}")
            lines.append("")
        lines += [
            "| Caminho | Tipos | Presente | Nulos | Formatos de texto | Unidade | Observações |",
            "|---|---|---|---|---|---|---|",
        ]
        for path, s in r.fields.items():
            lines.append(
                f"| `{path}` | {fmt_counter(s.types)} | {s.present} | {s.nulls} | {fmt_counter(s.formats)}"
                f" | {unit_hint(path)} | {notes(path, s)} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default="legacy/streamlit")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    out = Path(args.out).resolve()
    if out.is_relative_to(root):
        print("erro: --out não pode ficar dentro de --root (o legado não recebe escrita)", file=sys.stderr)
        return 2
    out.write_text(render(inventory(root)), encoding="utf-8", newline="\r\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
