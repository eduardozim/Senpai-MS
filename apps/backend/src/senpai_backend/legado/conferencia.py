"""Conferência do legado no banco, sem a origem (F05-05, #96; decisão K4).

Serve depois de uma restauração, de um rollback ou a qualquer momento:
- recalcula o SHA-256 canônico de cada original e compara com o gravado;
- compara as linhas de cada lote com as contagens gravadas nele: um lote real concluído tem exatamente os importados;
  um lote revertido, que falhou ou de dry-run não tem nenhuma.

Só contagens e IDs de lote; nunca valores.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, text

from senpai_backend.legado import relatorio
from senpai_backend.legado.fontes import canonical_sha256

_BATCHES = """
SELECT l.id::text, l.modo, l.situacao, l.contagens, count(r.id) AS linhas
FROM legado.lote_importacao AS l
LEFT JOIN legado.registro_legado AS r ON r.lote_id = l.id
GROUP BY l.id
ORDER BY l.iniciado_em, l.id
"""


@dataclass
class LoteConferido:
    lote_id: str
    modo: str
    situacao: str
    esperadas: int
    encontradas: int

    @property
    def confere(self) -> bool:
        return self.esperadas == self.encontradas


@dataclass
class ResultadoConferencia:
    registros: int
    sha_divergentes: int
    lotes: list[LoteConferido] = field(default_factory=list)

    @property
    def problemas(self) -> list[str]:
        found = []
        if self.sha_divergentes:
            found.append(f"{self.sha_divergentes} registro(s) com SHA-256 que não confere com o original")
        found += [
            f"lote {lote.lote_id}: {lote.encontradas} linha(s), esperadas {lote.esperadas}"
            for lote in self.lotes
            if not lote.confere
        ]
        return found


def _expected(modo: str, situacao: str, contagens: dict[str, Any]) -> int:
    if modo != "real" or situacao != "concluido":
        return 0
    return sum(int(c["importados"]) for c in contagens.values() if isinstance(c, dict))


def conferir(engine: Engine) -> ResultadoConferencia:
    with engine.connect() as conn:
        registros = 0
        divergentes = 0
        rows = conn.execution_options(yield_per=1000).execute(
            text("SELECT sha256, original FROM legado.registro_legado")
        )
        for sha256, original in rows:
            registros += 1
            divergentes += canonical_sha256(original) != sha256
        lotes = [
            LoteConferido(lote_id, modo, situacao, _expected(modo, situacao, contagens), int(linhas))
            for lote_id, modo, situacao, contagens, linhas in conn.execute(text(_BATCHES))
        ]
    return ResultadoConferencia(registros, divergentes, lotes)


def como_dict(resultado: ResultadoConferencia, gerado_em: datetime) -> dict[str, Any]:
    return {
        "relatorio": "senpai.conferencia-legado.v1",
        "gerado_em": gerado_em.isoformat(),
        "modo": "leitura",
        "confere": not resultado.problemas,
        "registros": resultado.registros,
        "sha_divergentes": resultado.sha_divergentes,
        "lotes": [
            {
                "lote_id": lote.lote_id,
                "modo": lote.modo,
                "situacao": lote.situacao,
                "linhas_esperadas": lote.esperadas,
                "linhas_encontradas": lote.encontradas,
                "confere": lote.confere,
            }
            for lote in resultado.lotes
        ],
        "problemas": resultado.problemas,
    }


def como_markdown(dados: dict[str, Any]) -> str:
    linhas = [
        "# Conferência do legado no banco",
        "",
        f"- **Gerado em:** {dados['gerado_em']}",
        f"- **Resultado:** {'confere' if dados['confere'] else 'NÃO confere'}",
        f"- **Registros:** {dados['registros']}; SHA-256 divergentes: {dados['sha_divergentes']}",
        "",
        "| Lote | Modo | Situação | Linhas esperadas | Linhas encontradas | Confere |",
        "|---|---|---|---|---|---|",
    ]
    linhas += [
        f"| `{lote['lote_id']}` | {lote['modo']} | {lote['situacao']} | {lote['linhas_esperadas']} "
        f"| {lote['linhas_encontradas']} | {'sim' if lote['confere'] else 'NÃO'} |"
        for lote in dados["lotes"]
    ]
    linhas += ["", "## Problemas", ""]
    linhas += [f"- {p}" for p in dados["problemas"]] or ["Nenhum."]
    return "\n".join(linhas) + "\n"


def escrever(resultado: ResultadoConferencia, pasta: Path, agora: datetime | None = None) -> tuple[Path, Path]:
    gerado_em = agora or datetime.now(UTC)
    dados = como_dict(resultado, gerado_em)
    return relatorio.gravar(pasta, "conferencia_legado", dados, como_markdown(dados), gerado_em)
