"""Executa a suíte do legado Streamlit sem deixar efeitos nos dados reais.

Resolve operacionalmente as issues #9 (testes gravam em dados de produção) e
#20 (vídeo demo ausente), sem alterar o código congelado em legacy/streamlit.

Causa de #9 (diagnosticada): src/utils/test_isolation.py só redireciona para a
sandbox os 12 arquivos de PROTECTED_FILES; os testes também gravam em arquivos
fora da lista (ex.: data/modality_suggestions.json) e o pipeline grava
annotated_tracks_cache.pkl no diretório de trabalho (src/pipeline.py:1318).

O que este script faz:
1. fotografa data/ e config/ (conteúdo em memória e SHA-256);
2. gera demo_kendo_match.mp4 com o gerador do próprio legado, se ausente;
3. roda run_tests.py (opcionalmente sob coverage);
4. compara data/ e config/ com a foto: restaura arquivos alterados ou apagados,
   remove arquivos criados e relata cada vazamento;
5. move logs/ e o cache .pkl criados pela execução para a pasta de saída.

Não usa git checkout: alterações reais ainda não commitadas são preservadas.

Uso (na raiz do repositório):
    .venv-baseline/Scripts/python.exe tools/legacy/run_legacy_tests.py [--coverage] [--out DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEGACY = ROOT / "legacy" / "streamlit"
WATCHED = ("data", "config")
CWD_ARTIFACTS = ("annotated_tracks_cache.pkl", "logs", ".coverage")
DEMO_VIDEO = "demo_kendo_match.mp4"


def snapshot(base: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for folder in WATCHED:
        for path in sorted((base / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                files[path.relative_to(base).as_posix()] = path.read_bytes()
    return files


def restore(base: Path, before: dict[str, bytes]) -> list[dict[str, str]]:
    """Devolve data/ e config/ ao estado da foto; retorna a lista de vazamentos."""
    after = {rel for rel in snapshot(base)}
    leaks: list[dict[str, str]] = []
    for rel, content in before.items():
        path = base / rel
        if not path.exists():
            leaks.append({"arquivo": rel, "evento": "apagado"})
        elif path.read_bytes() != content:
            leaks.append({"arquivo": rel, "evento": "alterado"})
        else:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    for rel in sorted(after - set(before)):
        leaks.append({"arquivo": rel, "evento": "criado"})
        (base / rel).unlink()
    return leaks


def digest(files: dict[str, bytes]) -> str:
    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(rel.encode())
        h.update(hashlib.sha256(files[rel]).digest())
    return h.hexdigest()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--coverage", action="store_true", help="roda sob coverage (src/)")
    parser.add_argument("--out", type=Path, default=None, help="pasta para relatório, logs e cobertura")
    args = parser.parse_args()

    python = sys.executable
    out = args.out or (ROOT.parent / "test-runs" / f"legacy_{datetime.now():%Y%m%d_%H%M%S}")
    out.mkdir(parents=True, exist_ok=True)
    preexisting = {name for name in CWD_ARTIFACTS if (LEGACY / name).exists()}

    before = snapshot(LEGACY)
    print(f"[foto] {len(before)} arquivos em {', '.join(WATCHED)} (sha {digest(before)[:12]})")

    if not (LEGACY / DEMO_VIDEO).exists():
        code = f"from src.utils.demo_generator import generate_demo_kendo_video as g; g({DEMO_VIDEO!r})"
        subprocess.run([python, "-c", code], cwd=LEGACY, check=True)
        print(f"[demo] {DEMO_VIDEO} gerado (sintético, sem pessoas reais)")

    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    cmd = [python, "run_tests.py", "-q"]
    if args.coverage:
        cmd = [python, "-m", "coverage", "run", "--source=src", "run_tests.py", "-q"]
    result = subprocess.run(cmd, cwd=LEGACY, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    summary = [line.strip() for line in result.stdout.splitlines() if "Resultados:" in line]
    (out / "stdout.txt").write_text(result.stdout + "\n--- stderr ---\n" + result.stderr, encoding="utf-8")

    if args.coverage:
        report = subprocess.run([python, "-m", "coverage", "report", "--sort=cover"], cwd=LEGACY, capture_output=True, text=True)
        (out / "coverage.txt").write_text(report.stdout, encoding="utf-8")

    leaks = restore(LEGACY, before)
    for name in CWD_ARTIFACTS:
        path = LEGACY / name
        if path.exists() and name not in preexisting:
            shutil.move(str(path), str(out / name))

    after = snapshot(LEGACY)
    intact = digest(after) == digest(before)
    report = {
        "resultado": summary[-1] if summary else "sem resumo (ver stdout.txt)",
        "codigo_saida": result.returncode,
        "vazamentos_restaurados": leaks,
        "dados_identicos_a_foto": intact,
    }
    (out / "relatorio.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[testes] {report['resultado']} (código {result.returncode})")
    for leak in leaks:
        print(f"[vazamento] {leak['evento']}: {leak['arquivo']} → restaurado")
    print(f"[dados] {'idênticos à foto' if intact else 'DIVERGENTES DA FOTO'}")
    print(f"[saída] {out}")
    if not intact:
        return 2
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
