"""Leitura dos JSON do legado e divisão em registros (F05-04, #94; decisão J1).

- **Divisão explícita:** cada arquivo do legado tem um plano nesta tabela. Arquivo fora da tabela, ou arquivo esperado
  ausente, interrompe a leitura: nada é importado por adivinhação.
- **Envelope `$`:** guarda o documento sem a coleção principal; os itens guardam o resto. Juntos, remontam o original.
- **Posição:** JSON Pointer (RFC 6901), como `/12` ou `/rotulos/<chave>`; `$` é o envelope.
- **SHA-256 canônico:** JSON com chaves ordenadas, sem espaços e em UTF-8; a ordem das chaves não importa, como no `jsonb`.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from senpai_backend.legado.privacidade import has_personal_data
from senpai_backend.models.legado import UNKNOWN_LICENSE

ENVELOPE = "$"
LEGACY_LICENSE = "interna_legado"

LISTA = "lista"
MAPA = "mapa"
COLECAO = "colecao"
LINHAS = "linhas"
DOCUMENTO = "documento"

_STAMP = r"\d{8}T\d{6}"


class FonteError(ValueError):
    """Problema nos arquivos de origem que impede a importação. A mensagem nunca contém valores."""


@dataclass(frozen=True)
class Plano:
    """Como um arquivo (ou família de arquivos) vira registros."""

    padrao: str
    estrategia: str
    chave: str | None = None
    internet: bool = False
    familia: str | None = None

    def casa(self, rel: str) -> bool:
        return re.fullmatch(self.padrao, rel) is not None


def _exato(rel: str) -> str:
    return re.escape(rel)


# Tabela revisada à mão a partir do dicionário (docs/F05-dicionario-legado.md).
PLANOS: tuple[Plano, ...] = (
    # config/: sempre o documento inteiro, para a view legado.configuracao_vigente (I3).
    Plano(_exato("config/ai_knowledge_base.json"), DOCUMENTO, internet=True),
    Plano(_exato("config/calibration_profiles.json"), DOCUMENTO),
    Plano(_exato("config/exercise_catalog.json"), DOCUMENTO),
    Plano(_exato("config/internet_sources.json"), DOCUMENTO, internet=True),
    Plano(_exato("config/settings.json"), DOCUMENTO),
    # Listas na raiz.
    Plano(_exato("data/active_learning_curated_history.json"), LISTA, familia="curadoria"),
    Plano(_exato("data/active_learning_queue.json"), LISTA),
    Plano(_exato("data/benchmark_golden/golden_dataset.json"), LISTA),
    Plano(_exato("data/feedback_dataset.json"), LISTA, familia="revisao_golpe"),
    Plano(_exato("data/shinpan_reviewed_videos.json"), LISTA),
    Plano(_exato("data/training_history.json"), LISTA, familia="otimizacao_perfil"),
    # Mapa na raiz e coleções numa chave.
    Plano(_exato("data/internet/catalogo.json"), MAPA, internet=True, familia="video_internet"),
    Plano(_exato("data/internet/preprocessados.json"), COLECAO, chave="videos", internet=True),
    Plano(_exato("data/internet/regras.json"), COLECAO, chave="fontes", internet=True),
    Plano(_exato("data/label_bank.json"), COLECAO, chave="rotulos", familia="rotulo"),
    # Os 87 vídeos do gabarito são, por inferência, os baixados da internet (J4): tratados como internet.
    Plano(_exato("data/match_labels/gabarito_lutas.json"), COLECAO, chave="videos", internet=True),
    # Um registro por linha.
    Plano(_exato("data/training_cycles.jsonl"), LINHAS),
    # Documentos pequenos.
    Plano(_exato("data/internet/sessao.json"), DOCUMENTO, internet=True),
    Plano(_exato("data/kenshi_baselines.json"), DOCUMENTO),
    Plano(_exato("data/modality_suggestions.json"), DOCUMENTO),
    Plano(_exato("data/reviewer_trust_registry.json"), DOCUMENTO),
    Plano(_exato("data/strike_reference.json"), DOCUMENTO),
    # Metadados de modelos: histórico, um documento por arquivo (G2; o destino é da F09).
    Plano(_exato("data/models/pose_encoder/active.json"), DOCUMENTO),
    Plano(r"data/models/modality_classifier/modality_" + _STAMP + r"\.json", DOCUMENTO),
    Plano(r"data/models/pose_encoder/pose_encoder_" + _STAMP + r"\.json", DOCUMENTO),
    Plano(r"data/models/strike_filter/strike_filter_" + _STAMP + r"\.json", DOCUMENTO),
    Plano(r"data/models/technique_classifier/technique_" + _STAMP + r"\.json", DOCUMENTO),
)


@dataclass
class Registro:
    """Um registro a importar: um item da coleção principal, o envelope ou o documento inteiro."""

    arquivo: str
    posicao: str
    conteudo: Any
    sha256: str
    origem: str
    licenca: str
    dado_pessoal: bool
    familia: str | None
    bloqueado_treino: bool = True


@dataclass
class ArquivoLido:
    arquivo: str
    sha256_bytes: str
    plano: Plano
    documento: Any
    registros: list[Registro] = field(default_factory=list)


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def pointer(*parts: str | int) -> str:
    """JSON Pointer (RFC 6901)."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def _unpointer(ptr: str) -> list[str]:
    return [p.replace("~1", "/").replace("~0", "~") for p in ptr.split("/")[1:]]


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise FonteError("chave repetida num objeto")
    return dict(pairs)


def _no_constants(name: str) -> Any:
    raise FonteError(f"valor {name} não é JSON válido para o banco")


def _parse(text: str) -> Any:
    return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)


def _load(path: Path, estrategia: str) -> Any:
    text = path.read_bytes().decode("utf-8")
    if estrategia == LINHAS:
        return [_parse(line) for line in text.splitlines() if line.strip()]
    return _parse(text)


def plano_de(rel: str) -> Plano:
    for plano in PLANOS:
        if plano.casa(rel):
            return plano
    raise FonteError(f"arquivo fora da tabela de divisão: {rel}")


def listar_arquivos(origem: Path) -> list[str]:
    """Os `.json` e `.jsonl` de `data/` e `config/`, relativos à origem, em ordem."""
    found: list[str] = []
    for top in ("data", "config"):
        base = origem / top
        if base.is_dir():
            found += [p.relative_to(origem).as_posix() for p in base.rglob("*") if p.suffix in (".json", ".jsonl")]
    return sorted(found)


def conferir_cobertura(arquivos: Iterable[str]) -> None:
    """Todo arquivo tem plano; todo plano exato tem arquivo; toda família com instante tem ao menos um."""
    arquivos = list(arquivos)
    for rel in arquivos:
        plano_de(rel)
    for plano in PLANOS:
        if not any(plano.casa(rel) for rel in arquivos):
            raise FonteError(f"arquivo esperado ausente: {plano.padrao.replace(chr(92), '')}")


def _registro(arquivo: str, plano: Plano, posicao: str, conteudo: Any, item: bool) -> Registro:
    internet = plano.internet or (
        # Rótulos do label_bank vindos de vídeos da internet (87 no legado; J4).
        plano.familia == "rotulo" and isinstance(conteudo, dict) and conteudo.get("origin") == "internet"
    )
    return Registro(
        arquivo=arquivo,
        posicao=posicao,
        conteudo=conteudo,
        sha256=canonical_sha256(conteudo),
        origem="internet" if internet else "legado",
        licenca=UNKNOWN_LICENSE if internet else LEGACY_LICENSE,
        dado_pessoal=has_personal_data(conteudo, posicao),
        familia=plano.familia if item else None,
    )


def dividir(arquivo: str, plano: Plano, documento: Any) -> list[Registro]:
    """Divide o documento conforme o plano. O envelope vem primeiro; depois os itens, na ordem do arquivo."""
    estrategia = plano.estrategia
    if estrategia == DOCUMENTO:
        return [_registro(arquivo, plano, ENVELOPE, documento, item=False)]
    if estrategia == LINHAS:
        return [_registro(arquivo, plano, pointer(i), linha, item=True) for i, linha in enumerate(documento)]
    if estrategia == LISTA:
        if not isinstance(documento, list):
            raise FonteError(f"{arquivo}: a raiz deveria ser uma lista")
        itens = [_registro(arquivo, plano, pointer(i), v, item=True) for i, v in enumerate(documento)]
        return [_registro(arquivo, plano, ENVELOPE, [], item=False), *itens]
    if estrategia == MAPA:
        if not isinstance(documento, dict):
            raise FonteError(f"{arquivo}: a raiz deveria ser um objeto")
        itens = [_registro(arquivo, plano, pointer(k), v, item=True) for k, v in documento.items()]
        return [_registro(arquivo, plano, ENVELOPE, {}, item=False), *itens]
    # COLECAO
    chave = plano.chave
    assert chave is not None
    if not isinstance(documento, dict) or not isinstance(documento.get(chave), (list, dict)):
        raise FonteError(f"{arquivo}: falta a coleção {chave}")
    colecao = documento[chave]
    envelope = {**documento, chave: [] if isinstance(colecao, list) else {}}
    pares = enumerate(colecao) if isinstance(colecao, list) else colecao.items()
    itens = [_registro(arquivo, plano, pointer(chave, k), v, item=True) for k, v in pares]
    return [_registro(arquivo, plano, ENVELOPE, envelope, item=False), *itens]


def remontar(plano: Plano, partes: dict[str, Any]) -> Any:
    """Remonta o documento a partir do envelope e dos itens (posição → conteúdo)."""
    estrategia = plano.estrategia
    if estrategia == DOCUMENTO:
        return partes[ENVELOPE]
    itens = {p: v for p, v in partes.items() if p != ENVELOPE}
    if estrategia == LINHAS:
        return [itens[p] for p in sorted(itens, key=lambda p: int(_unpointer(p)[0]))]
    envelope = partes[ENVELOPE]
    if estrategia == LISTA:
        return [itens[p] for p in sorted(itens, key=lambda p: int(_unpointer(p)[0]))]
    if estrategia == MAPA:
        return {**envelope, **{_unpointer(p)[0]: v for p, v in itens.items()}}
    chave = plano.chave
    assert chave is not None
    if isinstance(envelope[chave], list):
        colecao: Any = [itens[p] for p in sorted(itens, key=lambda p: int(_unpointer(p)[1]))]
    else:
        colecao = {_unpointer(p)[1]: v for p, v in itens.items()}
    return {**envelope, chave: colecao}


def ler(origem: Path) -> list[ArquivoLido]:
    """Lê e divide todos os arquivos da origem, conferindo a cobertura da tabela antes de ler qualquer um."""
    arquivos = listar_arquivos(origem)
    conferir_cobertura(arquivos)
    lidos: list[ArquivoLido] = []
    for rel in arquivos:
        plano = plano_de(rel)
        path = origem / rel
        try:
            documento = _load(path, plano.estrategia)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise FonteError(f"{rel}: não é JSON válido em UTF-8") from None
        except FonteError as exc:
            raise FonteError(f"{rel}: {exc}") from None
        lido = ArquivoLido(rel, hashlib.sha256(path.read_bytes()).hexdigest(), plano, documento)
        lido.registros = dividir(rel, plano, documento)
        lidos.append(lido)
    return lidos
