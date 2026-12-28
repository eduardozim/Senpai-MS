"""Tarefas da conta no trabalhador da fila: exportação e exclusão (F06-07c2, #118; decisões T8 e T10).

O trabalhador declara o titular como usuário do RLS. A exportação percorre os dojos dele (`app.dojos_do_titular`,
fora o técnico do legado), declarando um de cada vez; a exclusão usa as funções do banco que conferem o pedido.

- **Exportação:** ZIP gravado cifrado (`contas/{titular}/exportacoes/{id}`). `dados/*.json` com as linhas de cada
  tabela (sem o caminho interno do armazenamento); com mídia, `midia/videos/*` e `midia/poses/*.ndjson.gz` decifrados;
  `manifesto.json` por último, com as contagens e a mídia que não estava disponível. O SHA-256 e o tamanho gravados são
  os do ZIP em claro.
- **Exclusão:** primeiro apaga os arquivos (vídeos, temporários, keypoints e exportações), depois os dados, numa
  transação só com a tarefa concluída. Se o banco falhar depois dos arquivos, a tentativa seguinte refaz tudo: apagar
  arquivo ausente não é erro.
- **Log e auditoria:** só IDs, contagens e ação.
"""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect, or_, select, text
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.armazenamento.cifra import ObjetoCorrompido
from senpai_backend.armazenamento.local import (
    ArmazenamentoLocal,
    chave_exportacao,
    chave_temporaria,
    contexto_exportacao,
    contexto_pose,
    contexto_video,
)
from senpai_backend.dojos import contexto
from senpai_backend.models.acesso import PerfilAcesso
from senpai_backend.models.base import Base
from senpai_backend.models.dominio import (
    IA_TASK_KINDS,
    Analise,
    Avaliacao,
    Compartilhamento,
    Consentimento,
    Dojo,
    Evento,
    Meta,
    Parecer,
    PoseRef,
    PreparacaoBackup,
    PreparacaoFoto,
    Revisao,
    SessaoAnalise,
    Tarefa,
    Transmissao,
    Usuario,
    Video,
    VinculoDojo,
)
from senpai_backend.models.identidade import CelularConfiavel, Exportacao, Responsavel

ESQUEMA = "exportacao.v1"
VALIDADE_ARQUIVO = timedelta(days=7)
# Renovar a reserva a cada tantos trechos de mídia copiados.
TRECHOS_POR_CONTROLE = 64
_EXTENSOES = {"video/mp4": ".mp4", "video/webm": ".webm"}
_OCULTAS = frozenset({"storage_ref", "chave_publica"})
TABELAS = (
    "perfil",
    "celulares_confiaveis",
    "responsavel",
    "dojos",
    "vinculos",
    "consentimentos",
    "compartilhamentos",
    "sessoes",
    "videos",
    "poses",
    "analises",
    "eventos",
    "avaliacoes",
    "revisoes",
    "metas",
    "pareceres",
    "preparacao_backup",
    "preparacao_tarefas_ia",
    "preparacao_fotos",
    "transmissoes",
)


@dataclass(frozen=True)
class Midia:
    caminho: str
    chave: str
    contexto: bytes


@dataclass
class Conteudo:
    tabelas: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: {nome: [] for nome in TABELAS})
    midia: list[Midia] = field(default_factory=list)


def _linha(objeto: Base) -> dict[str, Any]:
    return {a.key: getattr(objeto, a.key) for a in inspect(objeto).mapper.column_attrs if a.key not in _OCULTAS}


def _padrao(valor: object) -> str:
    if isinstance(valor, uuid.UUID | Decimal):
        return str(valor)
    if isinstance(valor, datetime | date):
        return valor.isoformat()
    raise TypeError(type(valor).__name__)


def _json(dados: object) -> bytes:
    return json.dumps(dados, ensure_ascii=False, indent=2, default=_padrao).encode("utf-8")


def _todas(db: Session, consulta: Any) -> list[Any]:
    return list(db.scalars(consulta))


def coletar(db: Session, titular_id: uuid.UUID, incluir_midia: bool) -> Conteudo:
    """Lê os dados do titular em todos os dojos dele. Exige o titular declarado no RLS; termina sem dojo declarado."""
    conteudo = Conteudo()
    t = conteudo.tabelas
    t["perfil"].append(_linha(db.get_one(Usuario, titular_id)))
    celulares = select(CelularConfiavel).where(CelularConfiavel.usuario_id == titular_id)
    t["celulares_confiaveis"] += map(_linha, _todas(db, celulares))
    for pedido in _todas(db, select(Responsavel).where(Responsavel.menor_id == titular_id)):
        # O e-mail e o token são do responsável, não do titular.
        t["responsavel"].append(
            {"id": pedido.id, "confirmado_em": pedido.confirmado_em, "encerrado_em": pedido.encerrado_em}
        )
    dojos = list(db.execute(text("SELECT * FROM app.dojos_do_titular()")).scalars())
    for dojo_id in dojos:
        contexto.declarar_dojo(db, dojo_id)
        dojo = db.get_one(Dojo, dojo_id)
        t["dojos"].append({"id": dojo.id, "nome": dojo.nome})
        vinculos = select(VinculoDojo).where(VinculoDojo.dojo_id == dojo_id, VinculoDojo.usuario_id == titular_id)
        # O nome do perfil junto do ID, que sozinho não diria nada à pessoa (#281, etapa 4c).
        t["vinculos"] += [
            {**_linha(v), "perfil": None if v.perfil_id is None else db.get_one(PerfilAcesso, v.perfil_id).nome}
            for v in _todas(db, vinculos)
        ]
        consentimentos = select(Consentimento).where(
            Consentimento.dojo_id == dojo_id, Consentimento.titular_id == titular_id
        )
        t["consentimentos"] += map(_linha, _todas(db, consentimentos))
        t["compartilhamentos"] += map(
            _linha,
            _todas(
                db,
                select(Compartilhamento).where(
                    Compartilhamento.dojo_id == dojo_id,
                    or_(Compartilhamento.titular_id == titular_id, Compartilhamento.destinatario_id == titular_id),
                ),
            ),
        )
        sessoes = _todas(
            db, select(SessaoAnalise).where(SessaoAnalise.dojo_id == dojo_id, SessaoAnalise.criada_por == titular_id)
        )
        ids_sessoes = [s.id for s in sessoes]
        videos = _todas(db, select(Video).where(Video.sessao_id.in_(ids_sessoes)))
        poses = _todas(db, select(PoseRef).where(PoseRef.sessao_id.in_(ids_sessoes)))
        # Transmissões ao vivo (F08-06a, #223): a posição e as métricas; os pedaços ainda abertos não vão no arquivo.
        transmissoes = _todas(db, select(Transmissao).where(Transmissao.sessao_id.in_(ids_sessoes)))
        analises = _todas(db, select(Analise).where(Analise.sessao_id.in_(ids_sessoes)))
        eventos = _todas(db, select(Evento).where(Evento.analise_id.in_([a.id for a in analises])))
        avaliacoes = _todas(db, select(Avaliacao).where(Avaliacao.evento_id.in_([e.id for e in eventos])))
        revisoes = _todas(db, select(Revisao).where(Revisao.avaliacao_id.in_([a.id for a in avaliacoes])))
        metas = _todas(db, select(Meta).where(Meta.dojo_id == dojo_id, Meta.kendoca_id == titular_id))
        pareceres = _todas(db, select(Parecer).where(Parecer.dojo_id == dojo_id, Parecer.kendoca_id == titular_id))
        for nome, linhas in (
            ("sessoes", sessoes),
            ("videos", videos),
            ("poses", poses),
            ("transmissoes", transmissoes),
            ("analises", analises),
            ("eventos", eventos),
            ("avaliacoes", avaliacoes),
            ("revisoes", revisoes),
            ("metas", metas),
            ("pareceres", pareceres),
        ):
            t[nome] += map(_linha, linhas)
        if incluir_midia:
            conteudo.midia += [
                Midia(f"midia/videos/{v.id}{_EXTENSOES.get(v.tipo_midia, '')}", v.storage_ref, contexto_video(v.id))
                for v in videos
                if v.storage_ref is not None
            ]
            conteudo.midia += [
                Midia(f"midia/poses/{p.id}.ndjson.gz", p.storage_ref, contexto_pose(p.id)) for p in poses
            ]
    contexto.declarar_dojo(db, None)
    # Fora de dojo (A2, Senpai_Mobile_Android#2): os consentimentos pessoais e o backup da preparação física do app.
    pessoais = select(Consentimento).where(Consentimento.dojo_id.is_(None), Consentimento.titular_id == titular_id)
    t["consentimentos"] += map(_linha, _todas(db, pessoais))
    backup = select(PreparacaoBackup).where(PreparacaoBackup.usuario_id == titular_id)
    t["preparacao_backup"] += map(_linha, _todas(db, backup))
    # IA da preparação física (A3 + A4, Senpai_Mobile_Android#3): as tarefas (com pedido e resultado, enquanto
    # guardados) e o registro das fotos, sem o arquivo.
    tarefas_ia = select(Tarefa).where(Tarefa.tipo.in_(IA_TASK_KINDS), Tarefa.solicitante_id == titular_id)
    t["preparacao_tarefas_ia"] += map(_linha, _todas(db, tarefas_ia))
    fotos = select(PreparacaoFoto).where(PreparacaoFoto.usuario_id == titular_id)
    t["preparacao_fotos"] += map(_linha, _todas(db, fotos))
    return conteudo


class _Saida(io.RawIOBase):
    """Fluxo só de escrita, sem `seek`: o `zipfile` grava os tamanhos depois de cada arquivo."""

    def __init__(self, escrever: Callable[[bytes], None]) -> None:
        self._escrever = escrever

    def write(self, dados: Any) -> int:
        pedaco = bytes(dados)
        self._escrever(pedaco)
        return len(pedaco)


def gravar_zip(
    escrever: Callable[[bytes], None],
    conteudo: Conteudo,
    titular_id: uuid.UUID,
    gerada_em: datetime,
    abrir: Callable[[Midia], Iterable[bytes]],
    controlar: Callable[[int], None],
) -> list[str]:
    """Grava o ZIP. Devolve os caminhos da mídia que não estava disponível (arquivo ausente ou ilegível na abertura)."""
    momento = gerada_em.timetuple()[:6]

    def info(nome: str, compressao: int) -> zipfile.ZipInfo:
        item = zipfile.ZipInfo(nome, date_time=momento)
        item.compress_type = compressao
        return item

    indisponiveis: list[str] = []
    arquivos = 0
    with zipfile.ZipFile(_Saida(escrever), "w") as zf:
        for nome, linhas in conteudo.tabelas.items():
            zf.writestr(info(f"dados/{nome}.json", zipfile.ZIP_DEFLATED), _json(linhas))
        for midia in conteudo.midia:
            controlar(arquivos)
            try:
                trechos = iter(abrir(midia))
                primeiro = next(trechos, b"")
            except (FileNotFoundError, ObjetoCorrompido):
                indisponiveis.append(midia.caminho)
                continue
            try:
                with zf.open(info(midia.caminho, zipfile.ZIP_STORED), "w", force_zip64=True) as destino:
                    destino.write(primeiro)
                    for i, trecho in enumerate(trechos, start=1):
                        destino.write(trecho)
                        if i % TRECHOS_POR_CONTROLE == 0:
                            controlar(arquivos)
            except ObjetoCorrompido:
                raise ErroAnalise("midia-ilegivel") from None
            arquivos += 1
        manifesto = {
            "esquema": ESQUEMA,
            "titular_id": titular_id,
            "gerada_em": gerada_em,
            "contagens": {nome: len(linhas) for nome, linhas in conteudo.tabelas.items()},
            "midia_incluida": arquivos,
            "midia_indisponivel": indisponiveis,
            "observacao": "Dados da conta no SenpAI. Conteúdo escrito por outras pessoas sobre terceiros não entra.",
        }
        zf.writestr(info("manifesto.json", zipfile.ZIP_DEFLATED), _json(manifesto))
    return indisponiveis


def exportar(
    db: Session,
    armazenamento: ArmazenamentoLocal,
    tarefa: Tarefa,
    controlar: Callable[[int], None],
    concluir: Callable[[], None],
    agora: Callable[[], datetime],
) -> None:
    """Monta e grava a exportação. `concluir` encerra a tarefa na mesma transação (ou levanta, se a reserva se perdeu).

    `controlar` renova a reserva (e faz commit); exige o titular declarado no RLS.
    """
    assert tarefa.titular_id is not None
    titular_id = tarefa.titular_id
    exportacao_id = uuid.UUID(tarefa.parametros["exportacao_id"])
    conteudo = coletar(db, titular_id, bool(tarefa.parametros.get("incluir_midia")))
    controlar(0)
    chave = chave_exportacao(titular_id, exportacao_id)

    def abrir(midia: Midia) -> Iterable[bytes]:
        return armazenamento.abrir(midia.chave, midia.contexto).trechos()

    gerada_em = agora()
    with armazenamento.gravar(chave, contexto_exportacao(exportacao_id)) as cifrador:
        gravar_zip(cifrador.escrever, conteudo, titular_id, gerada_em, abrir, controlar)
    controlar(len(conteudo.midia))
    concluida = agora()
    concluir()
    exportacao = db.get_one(Exportacao, exportacao_id)
    exportacao.storage_ref = chave
    exportacao.sha256 = cifrador.sha256
    exportacao.tamanho_bytes = cifrador.tamanho
    exportacao.concluida_em = concluida
    exportacao.expira_em = concluida + VALIDADE_ARQUIVO
    auditoria.registrar(
        db, "privacidade.exportacao_concluida", ator_id=None, alvo_tipo="exportacao", alvo_id=exportacao_id
    )


def excluir(
    db: Session,
    armazenamento: ArmazenamentoLocal,
    tarefa: Tarefa,
    concluir: Callable[[], None],
    agora: Callable[[], datetime],
) -> None:
    """Apaga os arquivos e os dados do titular. `concluir` encerra a tarefa na mesma transação."""
    assert tarefa.titular_id is not None
    titular_id = tarefa.titular_id
    chaves = list(db.execute(text("SELECT * FROM app.arquivos_do_titular(:t)"), {"t": titular_id}).scalars())
    # Fotos de ficha ainda guardadas (A3, Senpai_Mobile_Android#3): o RLS já mostra as do titular declarado.
    for foto in _todas(db, select(PreparacaoFoto).where(PreparacaoFoto.usuario_id == titular_id)):
        chaves.append(foto.storage_ref or chave_temporaria(foto.id))
    for chave in chaves:
        armazenamento.remover(chave)
    db.execute(text("SELECT app.excluir_titular(:t, :agora)"), {"t": titular_id, "agora": agora()})
    concluir()
    auditoria.registrar(db, "privacidade.conta_excluida", ator_id=None, alvo_tipo="usuario", alvo_id=titular_id)
