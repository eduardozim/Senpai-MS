"""Conferência da origem antes de importar (F05-04, #94; decisões J6 e J7).

- **Só o estado commitado:** a origem não pode ter alterações nem arquivos fora do Git em `data/` e `config/`.
  Isso protege do vazamento conhecido da suíte do legado (#9), que altera `data/modality_suggestions.json`.
- **Relatório fora do repositório:** o relatório não pode ficar dentro da árvore do Git da origem.
- **Saídas fora de qualquer repositório** (F05-05, #96): relatórios de rollback e de conferência e exportações
  não podem ficar dentro de uma árvore com `.git`.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from senpai_backend.legado.fontes import listar_arquivos


class OrigemError(ValueError):
    """A origem ou o destino do relatório não serve para importar. A mensagem nunca contém valores."""


@dataclass(frozen=True)
class Origem:
    caminho: Path
    commit: str
    raiz_git: Path


def _git(cwd: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-c", "core.quotepath=off", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except FileNotFoundError:
        raise OrigemError("git não encontrado: a origem precisa ser conferida pelo Git") from None
    if result.returncode != 0:
        raise OrigemError(f"git {args[0]} falhou na origem (ela está num repositório Git?)")
    return result.stdout


def conferir_destino(pasta: Path) -> Path:
    """A pasta de saída não pode ficar dentro de um repositório Git: as saídas têm dados do legado (J7, K5)."""
    destino = pasta.resolve()
    for parte in (destino, *destino.parents):
        if (parte / ".git").exists():
            raise OrigemError("a pasta de saída precisa ficar fora de qualquer repositório Git")
    return destino


def conferir(caminho: Path, relatorio: Path) -> Origem:
    caminho = caminho.resolve()
    if not caminho.is_dir():
        raise OrigemError("a origem não é uma pasta")
    raiz = Path(_git(caminho, "rev-parse", "--show-toplevel").strip()).resolve()
    commit = _git(caminho, "rev-parse", "HEAD").strip()
    if _git(caminho, "status", "--porcelain", "--untracked-files=all", "--", "data", "config").strip():
        raise OrigemError("a origem tem alterações não commitadas em data/ ou config/: importe só o estado commitado")
    versionados = set(_git(caminho, "ls-files", "--", "data", "config").splitlines())
    fora = [rel for rel in listar_arquivos(caminho) if rel not in versionados]
    if fora:
        raise OrigemError(f"{len(fora)} arquivo(s) JSON fora do Git em data/ ou config/ (ignorados ou não versionados)")
    destino = relatorio.resolve()
    if destino == raiz or raiz in destino.parents:
        raise OrigemError("o relatório precisa ficar fora do repositório")
    return Origem(caminho, commit, raiz)
