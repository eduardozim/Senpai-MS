"""Publica docs/backlog/issues.json no GitHub Issues e gera docs/backlog/BACKLOG.md.

Uso (na raiz do repositório, com `gh auth login` já feito):
    python tools/backlog/publish_issues.py            # mostra o que faria (sem efeito)
    python tools/backlog/publish_issues.py --apply    # cria rótulos e issues

Idempotente: issues cujo título já existe no repositório não são recriadas.
Itens com "close": true são criados e fechados como resolvidos no código novo.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "docs" / "backlog" / "issues.json"
BACKLOG = ROOT / "docs" / "backlog" / "BACKLOG.md"


def gh(*args: str, capture: bool = True) -> str:
    result = subprocess.run(["gh", *args], capture_output=capture, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise SystemExit(f"gh {' '.join(args[:3])}… falhou: {result.stderr.strip()}")
    return result.stdout


def body_of(item: dict) -> str:
    parts = [
        f"**ID:** {item['id']}",
        f"### Problema\n{item['problema']}",
        f"### Evidência\n{item['evidencia']}",
        f"### Proposta\n{item['proposta']}",
    ]
    if item.get("estado"):
        parts.append(f"### Estado\n{item['estado']}")
    if "regra-kendo" in item["labels"]:
        parts.append("> ⚠️ Altera ou confirma regra de Kendo/YOLO26: exige aprovação explícita do responsável antes de implementar.")
    parts.append("_Origem: engenharia reversa e Fases 00–03 (Senpai AI 1.0)._")
    return "\n\n".join(parts)


def existing_issues() -> dict[str, dict]:
    out = gh("issue", "list", "--state", "all", "--limit", "500", "--json", "number,title,state,url")
    return {i["title"]: i for i in json.loads(out)}


def write_backlog(data: dict, numbers: dict[str, dict]) -> None:
    lines = [
        "# Backlog",
        "",
        "Gerado por `tools/backlog/publish_issues.py` a partir de `issues.json`. Não edite à mão.",
        "",
        "| ID | Issue | Título | Rótulos | Situação |",
        "|---|---|---|---|---|",
    ]
    for item in data["issues"]:
        info = numbers.get(item["title"])
        link = f"[#{info['number']}]({info['url']})" if info else "—"
        state = (info["state"].lower() if info else "não publicada")
        title = item["title"].split("] ", 1)[-1]
        lines.append(f"| {item['id']} | {link} | {title} | {', '.join(item['labels'])} | {state} |")
    BACKLOG.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="cria de fato no GitHub")
    args = parser.parse_args()
    data = json.loads(SOURCE.read_text(encoding="utf-8"))

    if not args.apply:
        for name in data["labels"]:
            print(f"rótulo: {name}")
        for item in data["issues"]:
            print(f"issue: {item['title']}{'  (fechar)' if item.get('close') else ''}")
        print(f"\n{len(data['issues'])} issues. Rode com --apply para publicar.")
        return 0

    for name, meta in data["labels"].items():
        gh("label", "create", name, "--color", meta["color"], "--description", meta["description"], "--force")

    existing = existing_issues()
    for item in data["issues"]:
        if item["title"] in existing:
            print(f"já existe: {item['title']}")
            continue
        cmd = ["issue", "create", "--title", item["title"], "--body", body_of(item)]
        for label in item["labels"]:
            cmd += ["--label", label]
        url = gh(*cmd).strip()
        print(f"criada: {url}")
        if item.get("close"):
            gh("issue", "close", url, "--reason", "completed", "--comment", item.get("estado", "Resolvido no código novo."))

    write_backlog(data, existing_issues())
    print(f"BACKLOG atualizado: {BACKLOG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
