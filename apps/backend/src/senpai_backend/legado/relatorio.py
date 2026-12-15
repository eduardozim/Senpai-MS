"""Relatório da importação do legado, em JSON e Markdown (F05-04, #94; decisão J7).

Só contagens, IDs de lote, commit e SHA-256. As rejeições aparecem com o hash da posição, nunca com a posição: ela pode
ser um nome de vídeo ou de pessoa. Os motivos citam o campo, nunca o valor.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from senpai_backend.legado.importador import Resultado

TOTAL_FIELDS = ("lidos", "importados", "repetidos", "rejeitados")


def posicao_hash(posicao: str) -> str:
    return hashlib.sha256(posicao.encode("utf-8")).hexdigest()[:16]


def como_dict(resultado: Resultado, gerado_em: datetime) -> dict[str, Any]:
    return {
        "relatorio": "senpai.importacao-legado.v1",
        "gerado_em": gerado_em.isoformat(),
        "lote_id": resultado.lote_id,
        "modo": resultado.modo,
        "gravado": resultado.modo == "real",
        "commit_legado": resultado.commit,
        "totais": {campo: resultado.total(campo) for campo in TOTAL_FIELDS},
        "arquivos": [
            {
                "arquivo": a.arquivo,
                "sha256_arquivo": a.sha256_arquivo,
                "lidos": a.lidos,
                "importados": a.importados,
                "repetidos": a.repetidos,
                "rejeitados": a.rejeitados,
                "reconciliado": a.reconciliado,
                "remontagem": a.remontagem,
            }
            for a in resultado.arquivos
        ],
        "rejeicoes": [
            {"arquivo": r.arquivo, "posicao_sha256": posicao_hash(r.posicao), "motivo": r.motivo}
            for r in resultado.rejeicoes
        ],
    }


def como_markdown(dados: dict[str, Any]) -> str:
    totais = dados["totais"]
    linhas = [
        "# Importação do legado",
        "",
        f"- **Lote:** `{dados['lote_id']}` ({dados['modo']}; {'gravado' if dados['gravado'] else 'desfeito no fim'})",
        f"- **Commit do legado:** `{dados['commit_legado']}`",
        f"- **Gerado em:** {dados['gerado_em']}",
        (
            f"- **Totais:** {totais['lidos']} lidos, {totais['importados']} importados, "
            f"{totais['repetidos']} repetidos, {totais['rejeitados']} rejeitados"
        ),
        "",
        "| Arquivo | Lidos | Importados | Repetidos | Rejeitados | Reconciliado | Remontagem |",
        "|---|---|---|---|---|---|---|",
    ]
    for a in dados["arquivos"]:
        linhas.append(
            f"| `{a['arquivo']}` | {a['lidos']} | {a['importados']} | {a['repetidos']} | {a['rejeitados']} "
            f"| {'sim' if a['reconciliado'] else 'NÃO'} | {a['remontagem']} |"
        )
    linhas += ["", "## Rejeições", ""]
    if dados["rejeicoes"]:
        linhas += ["| Arquivo | Posição (SHA-256, 16 caracteres) | Motivo |", "|---|---|---|"]
        linhas += [f"| `{r['arquivo']}` | `{r['posicao_sha256']}` | {r['motivo']} |" for r in dados["rejeicoes"]]
    else:
        linhas.append("Nenhuma.")
    return "\n".join(linhas) + "\n"


def gravar(pasta: Path, nome: str, dados: dict[str, Any], markdown: str, gerado_em: datetime) -> tuple[Path, Path]:
    """Grava `<nome>_<instante UTC>_<modo>.json` e `.md`. Usado pela importação, pelo rollback e pela conferência."""
    pasta.mkdir(parents=True, exist_ok=True)
    base = pasta / f"{nome}_{gerado_em.strftime('%Y%m%dT%H%M%SZ')}_{dados['modo']}"
    json_path = base.with_suffix(".json")
    md_path = base.with_suffix(".md")
    json_path.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    return json_path, md_path


def escrever(resultado: Resultado, pasta: Path, agora: datetime | None = None) -> tuple[Path, Path]:
    gerado_em = agora or datetime.now(UTC)
    dados = como_dict(resultado, gerado_em)
    return gravar(pasta, "importacao_legado", dados, como_markdown(dados), gerado_em)
