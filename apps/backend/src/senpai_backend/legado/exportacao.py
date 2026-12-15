"""Exportações iniciais do legado a partir do banco (F05-05, #96; decisão K5).

Cada exportação vai para uma pasta nova, `exportacao_legado_<instante UTC>/`, fora de qualquer repositório:
- `json/`: os documentos do legado remontados a partir do banco, com a versão mais nova de cada posição entre os
  lotes concluídos. Têm os dados pessoais do legado, como a origem;
- `csv/`: as 5 tabelas tipadas, UTF-8 sem BOM, RFC 4180. O `id_legado` sai só como SHA-256 (`id_legado_sha256`):
  em `revisao_golpe` e `rotulo` ele contém nomes de arquivos de vídeo (achado L8);
- `manifesto.json`: contagens e SHA-256 de cada arquivo e, quando a origem é dada, a comparação com ela pelo SHA-256
  canônico de cada documento.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, text

from senpai_backend.legado.fontes import ArquivoLido, canonical_sha256, plano_de, remontar
from senpai_backend.models.legado import TYPED_TABLES

_LATEST = """
SELECT DISTINCT ON (r.arquivo, r.posicao) r.arquivo, r.posicao, r.original
FROM legado.registro_legado AS r
JOIN legado.lote_importacao AS l ON l.id = r.lote_id
WHERE l.situacao = 'concluido'
ORDER BY r.arquivo, r.posicao, l.iniciado_em DESC, r.criado_em DESC
"""

HASHED_COLUMN = "id_legado"


class ExportacaoError(RuntimeError):
    """A exportação não pôde ser feita. A mensagem nunca contém valores do legado."""


@dataclass
class Exportacao:
    pasta: Path
    manifesto: dict[str, Any]

    @property
    def confere(self) -> bool | None:
        comparacao = self.manifesto["comparacao_com_origem"]
        return None if comparacao is None else not comparacao["divergentes"]


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_document(path: Path, arquivo: str, documento: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if arquivo.endswith(".jsonl"):
        content = "".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in documento)
    else:
        content = json.dumps(documento, ensure_ascii=False, indent=2) + "\n"
    path.write_text(content, encoding="utf-8")


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _export_json(engine: Engine, pasta: Path) -> list[dict[str, Any]]:
    partes: dict[str, dict[str, Any]] = defaultdict(dict)
    with engine.connect() as conn:
        for arquivo, posicao, original in conn.execute(text(_LATEST)):
            partes[arquivo][posicao] = original
    entradas = []
    for arquivo in sorted(partes):
        documento = remontar(plano_de(arquivo), partes[arquivo])
        path = pasta / "json" / arquivo
        _write_document(path, arquivo, documento)
        entradas.append(
            {
                "arquivo": arquivo,
                "registros": len(partes[arquivo]),
                "sha256_canonico": canonical_sha256(documento),
                "sha256_arquivo": _file_sha256(path),
            }
        )
    return entradas


def _export_csv(engine: Engine, pasta: Path) -> list[dict[str, Any]]:
    (pasta / "csv").mkdir(parents=True)
    entradas = []
    with engine.connect() as conn:
        for model in TYPED_TABLES:
            table = model.__table__
            names = [c.name for c in table.columns]
            header = [f"{n}_sha256" if n == HASHED_COLUMN else n for n in names]
            path = pasta / "csv" / f"{model.__tablename__}.csv"
            linhas = 0
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\r\n")
                writer.writerow(header)
                for row in conn.execute(table.select().order_by(table.c.registro_id)).mappings():
                    values = []
                    for n in names:
                        value = row[n]
                        if n == HASHED_COLUMN:
                            value = hashlib.sha256(str(value).encode("utf-8")).hexdigest()
                        values.append(_csv_value(value))
                    writer.writerow(values)
                    linhas += 1
            entradas.append(
                {
                    "tabela": model.__tablename__,
                    "linhas": linhas,
                    "colunas": header,
                    "sha256_arquivo": _file_sha256(path),
                }
            )
    return entradas


def comparar(entradas_json: list[dict[str, Any]], lidos: list[ArquivoLido], commit: str) -> dict[str, Any]:
    """Compara os documentos exportados com a origem, pelo SHA-256 canônico. Só nomes de arquivo, nunca valores."""
    exportados = {e["arquivo"]: e["sha256_canonico"] for e in entradas_json}
    origem = {lido.arquivo: canonical_sha256(lido.documento) for lido in lidos}
    divergentes = sorted(a for a in exportados.keys() | origem.keys() if exportados.get(a) != origem.get(a))
    return {
        "commit_legado": commit,
        "arquivos_na_origem": len(origem),
        "arquivos_exportados": len(exportados),
        "iguais": sum(1 for a, sha in exportados.items() if origem.get(a) == sha),
        "divergentes": divergentes,
    }


def exportar(
    engine: Engine,
    destino: Path,
    lidos: list[ArquivoLido] | None = None,
    commit: str = "",
    agora: datetime | None = None,
) -> Exportacao:
    gerado_em = agora or datetime.now(UTC)
    pasta = destino / f"exportacao_legado_{gerado_em.strftime('%Y%m%dT%H%M%SZ')}"
    try:
        pasta.mkdir(parents=True)
    except FileExistsError:
        raise ExportacaoError("a pasta da exportação já existe: rode de novo em outro instante") from None
    entradas_json = _export_json(engine, pasta)
    manifesto = {
        "exportacao": "senpai.exportacao-legado.v1",
        "gerado_em": gerado_em.isoformat(),
        "json": entradas_json,
        "csv": _export_csv(engine, pasta),
        "comparacao_com_origem": None if lidos is None else comparar(entradas_json, lidos, commit),
    }
    (pasta / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return Exportacao(pasta, manifesto)
