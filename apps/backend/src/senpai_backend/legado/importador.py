"""Importação do legado para o schema `legado` (F05-04, #94; protocolo da F05-01).

1. **Preparo:** valida cada registro e calcula as colunas tipadas; o que não converte é rejeitado (J3).
2. **Staging:** tabela temporária com todos os registros válidos; confere que não há posição repetida.
3. **Transação única por lote:** `INSERT ... ON CONFLICT DO NOTHING` na chave `(arquivo, posicao, sha256)`. O que já
   existia conta como repetido; só os registros novos ganham linha tipada.
4. **Verificações antes do commit:** reconciliação por arquivo, SHA-256 dos originais relidos do banco e remontagem
   de cada documento. Qualquer falha desfaz tudo, e o lote fica registrado como `falhou`.
5. **Dry-run (J2):** a mesma importação, desfeita no fim. Nada fica gravado.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Connection, Engine, insert, text

from senpai_backend.legado.conversao import ConversaoError
from senpai_backend.legado.fontes import ArquivoLido, Registro, canonical_json, canonical_sha256, remontar
from senpai_backend.legado.tipadas import FAMILIAS
from senpai_backend.models.dominio import LEGACY_DOJO_ID

# Uma importação por vez (pg_advisory_xact_lock).
LOCK_KEY = 5_005_004
AUDIT_ACTION = "importacao_legado"

REMONTAGEM_OK = "ok"
REMONTAGEM_NAO_VERIFICAVEL = "não verificável (há rejeições)"


class ImportacaoError(RuntimeError):
    """A importação falhou e foi desfeita. A mensagem nunca contém valores do legado."""


@dataclass
class Rejeicao:
    arquivo: str
    posicao: str
    motivo: str


@dataclass
class ContagemArquivo:
    arquivo: str
    sha256_arquivo: str
    lidos: int
    importados: int = 0
    repetidos: int = 0
    rejeitados: int = 0
    remontagem: str = ""

    @property
    def reconciliado(self) -> bool:
        return self.lidos == self.importados + self.repetidos + self.rejeitados


@dataclass
class Resultado:
    lote_id: str
    modo: str
    commit: str
    arquivos: list[ContagemArquivo] = field(default_factory=list)
    rejeicoes: list[Rejeicao] = field(default_factory=list)

    def total(self, campo: str) -> int:
        return sum(int(getattr(a, campo)) for a in self.arquivos)


@dataclass
class _Preparado:
    registro: Registro
    colunas: dict[str, Any] | None


def _has_nul(value: Any) -> bool:
    if isinstance(value, str):
        return "\x00" in value
    if isinstance(value, dict):
        return any("\x00" in k or _has_nul(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_has_nul(v) for v in value)
    return False


def preparar(lidos: list[ArquivoLido]) -> tuple[list[_Preparado], list[Rejeicao]]:
    validos: list[_Preparado] = []
    rejeicoes: list[Rejeicao] = []
    for lido in lidos:
        for reg in lido.registros:
            if _has_nul(reg.conteudo) or "\x00" in reg.posicao:
                rejeicoes.append(Rejeicao(reg.arquivo, reg.posicao, "texto com \\u0000, que o jsonb não aceita"))
                continue
            colunas = None
            if reg.familia is not None:
                try:
                    colunas = FAMILIAS[reg.familia][1](reg.conteudo)
                except ConversaoError as exc:
                    rejeicoes.append(Rejeicao(reg.arquivo, reg.posicao, f"{reg.familia}: {exc}"))
                    continue
            validos.append(_Preparado(reg, colunas))
    return validos, rejeicoes


_STAGING = """
CREATE TEMP TABLE staging_registro (
    ordem integer NOT NULL,
    arquivo text NOT NULL,
    posicao text NOT NULL,
    sha256 text NOT NULL,
    original jsonb NOT NULL,
    origem text NOT NULL,
    licenca text NOT NULL,
    bloqueado boolean NOT NULL,
    pessoal boolean NOT NULL
) ON COMMIT DROP
"""

_STAGE_ROW = """
INSERT INTO staging_registro VALUES
    (:ordem, :arquivo, :posicao, :sha256, CAST(:original AS jsonb), :origem, :licenca, :bloqueado, :pessoal)
"""

_MOVE = """
INSERT INTO legado.registro_legado
    (lote_id, dojo_id, arquivo, posicao, sha256, original, origem, licenca, bloqueado_treino, dado_pessoal)
SELECT :lote, :dojo, arquivo, posicao, sha256, original, origem, licenca, bloqueado, pessoal
FROM staging_registro ORDER BY ordem
ON CONFLICT ON CONSTRAINT uq_registro_legado_arquivo_posicao_sha256 DO NOTHING
RETURNING id, arquivo, posicao
"""

_STORED = """
SELECT s.arquivo, s.posicao, r.sha256, r.original
FROM staging_registro AS s
JOIN legado.registro_legado AS r USING (arquivo, posicao, sha256)
"""


def _stage(conn: Connection, validos: list[_Preparado]) -> None:
    conn.execute(text(_STAGING))
    rows = [
        {
            "ordem": i,
            "arquivo": p.registro.arquivo,
            "posicao": p.registro.posicao,
            "sha256": p.registro.sha256,
            "original": canonical_json(p.registro.conteudo),
            "origem": p.registro.origem,
            "licenca": p.registro.licenca,
            "bloqueado": p.registro.bloqueado_treino,
            "pessoal": p.registro.dado_pessoal,
        }
        for i, p in enumerate(validos)
    ]
    if rows:
        conn.execute(text(_STAGE_ROW), rows)
    repeated = conn.execute(
        text("SELECT count(*) - count(DISTINCT (arquivo, posicao)) FROM staging_registro")
    ).scalar_one()
    if repeated:
        raise ImportacaoError("staging: posição repetida no mesmo arquivo")


def _verify(conn: Connection, lidos: list[ArquivoLido], contagens: dict[str, ContagemArquivo], staged: int) -> None:
    stored = conn.execute(text(_STORED)).all()
    if len(stored) != staged:
        raise ImportacaoError("verificação: registros da origem ausentes no banco")
    partes: dict[str, dict[str, Any]] = defaultdict(dict)
    for arquivo, posicao, sha256, original in stored:
        if canonical_sha256(original) != sha256:
            raise ImportacaoError(f"verificação: SHA-256 do original relido não confere em {arquivo}")
        partes[arquivo][posicao] = original
    for lido in lidos:
        contagem = contagens[lido.arquivo]
        if not contagem.reconciliado:
            raise ImportacaoError(f"reconciliação: contagens não fecham em {lido.arquivo}")
        if contagem.rejeitados:
            contagem.remontagem = REMONTAGEM_NAO_VERIFICAVEL
            continue
        rebuilt = remontar(lido.plano, partes[lido.arquivo])
        if canonical_sha256(rebuilt) != canonical_sha256(lido.documento):
            raise ImportacaoError(f"remontagem: o documento não confere com a origem em {lido.arquivo}")
        contagem.remontagem = REMONTAGEM_OK


def _contagens_json(contagens: dict[str, ContagemArquivo]) -> str:
    return canonical_json(
        {
            a: {"lidos": c.lidos, "importados": c.importados, "repetidos": c.repetidos, "rejeitados": c.rejeitados}
            for a, c in contagens.items()
        }
    )


def _new_batch(conn: Connection, modo: str, commit: str, lidos: list[ArquivoLido], situacao: str) -> str:
    return str(
        conn.execute(
            text(
                "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, situacao) "
                "VALUES (:modo, :commit, CAST(:shas AS jsonb), :situacao) RETURNING id"
            ),
            {
                "modo": modo,
                "commit": commit,
                "shas": canonical_json({lido.arquivo: lido.sha256_bytes for lido in lidos}),
                "situacao": situacao,
            },
        ).scalar_one()
    )


def importar(engine: Engine, lidos: list[ArquivoLido], commit: str, dry_run: bool) -> Resultado:
    """Importa os registros lidos num único lote. No dry-run, tudo é desfeito no fim."""
    modo = "dry-run" if dry_run else "real"
    validos, rejeicoes = preparar(lidos)
    contagens = {lido.arquivo: ContagemArquivo(lido.arquivo, lido.sha256_bytes, len(lido.registros)) for lido in lidos}
    for rej in rejeicoes:
        contagens[rej.arquivo].rejeitados += 1

    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_KEY})
            lote_id = _new_batch(conn, modo, commit, lidos, "em_andamento")
            _stage(conn, validos)
            new_rows = conn.execute(text(_MOVE), {"lote": lote_id, "dojo": LEGACY_DOJO_ID}).all()

            colunas = {(p.registro.arquivo, p.registro.posicao): p for p in validos}
            typed: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for registro_id, arquivo, posicao in new_rows:
                contagens[arquivo].importados += 1
                preparado = colunas[(arquivo, posicao)]
                if preparado.colunas is not None:
                    assert preparado.registro.familia is not None
                    typed[preparado.registro.familia].append({"registro_id": registro_id, **preparado.colunas})
            for familia, rows in typed.items():
                conn.execute(insert(FAMILIAS[familia][0]), rows)
            # Repetidos: estavam no staging, mas a chave já existia no banco.
            staged = Counter(p.registro.arquivo for p in validos)
            for contagem in contagens.values():
                contagem.repetidos = staged[contagem.arquivo] - contagem.importados

            if rejeicoes:
                conn.execute(
                    text(
                        "INSERT INTO legado.rejeicao_importacao (lote_id, arquivo, posicao, motivo) "
                        "VALUES (:lote, :arquivo, :posicao, :motivo)"
                    ),
                    [
                        {"lote": lote_id, "arquivo": r.arquivo, "posicao": r.posicao, "motivo": r.motivo}
                        for r in rejeicoes
                    ],
                )

            _verify(conn, lidos, contagens, len(validos))

            conn.execute(
                text(
                    "UPDATE legado.lote_importacao SET situacao = 'concluido', concluido_em = now(), "
                    "contagens = CAST(:c AS jsonb) WHERE id = :id"
                ),
                {"c": _contagens_json(contagens), "id": lote_id},
            )
            conn.execute(
                text(
                    "INSERT INTO app.auditoria (dojo_id, acao, alvo_tipo, alvo_id) "
                    "VALUES (:dojo, :acao, 'lote_importacao', :lote)"
                ),
                {"dojo": LEGACY_DOJO_ID, "acao": AUDIT_ACTION, "lote": lote_id},
            )
            if dry_run:
                transaction.rollback()
            else:
                transaction.commit()
        except Exception as exc:
            transaction.rollback()
            if not dry_run:
                _record_failure(engine, commit, lidos, exc)
            raise

    return Resultado(lote_id, modo, commit, list(contagens.values()), rejeicoes)


def _record_failure(engine: Engine, commit: str, lidos: list[ArquivoLido], exc: Exception) -> None:
    """Registra o lote que falhou, sem registros, para a trilha de auditoria. Só o tipo do erro."""
    with engine.begin() as conn:
        lote_id = _new_batch(conn, "real", commit, lidos, "falhou")
        conn.execute(
            text(
                "UPDATE legado.lote_importacao SET concluido_em = now(), contagens = CAST(:c AS jsonb) WHERE id = :id"
            ),
            {"c": canonical_json({"erro": type(exc).__name__}), "id": lote_id},
        )
