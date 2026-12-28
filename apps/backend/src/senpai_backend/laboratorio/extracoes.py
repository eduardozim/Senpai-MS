"""Extração das poses dos vídeos do laboratório (F09-03, #299; decisões LE4 a LE10).

O navegador lê o vídeo na pasta do responsável e manda só as poses. O vídeo nunca chega aqui.

- **Licença** (LE4): conferida no início, em cada pedaço e na conclusão. Qualquer motivo que bloqueia o treino também
  bloqueia a extração, menos a finalidade de referência, que é extraída e nunca treina.
- **Pedaços** (LE6): numerados a partir de 0, em NDJSON `pose.v1`, com o mesmo validador do envio do arquivo, que
  continua de onde parou. O `source_id` de cada quadro é o ID do vídeo: as poses de um vídeo não entram em outro, nem
  o nome do arquivo é guardado. O pedaço repetido é aceito sem mudar nada; o que veio diferente, ou fora de ordem, é
  recusado. Um pedaço inválido não encerra a extração: nada dele fica, e ele pode ser mandado de novo.
- **Gravação:** o pedaço é gravado antes de a linha mudar. Se a API cair no meio, o arquivo sem registro é regravado
  pelo próximo envio.
- **Recusa** (LE7): só por fato. O navegador diz que o arquivo é ilegível; sem nenhum quadro ou sem nenhuma pessoa é o
  servidor que vê, ao concluir. O fps, o maior intervalo entre quadros e os quadros com duas pessoas são só medidas.
- **Fim sem poses:** recusar e cancelar apagam os pedaços, depois do commit. O que sobrar de uma falha sai na limpeza
  (`objetos limpar`).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from senpai_backend.armazenamento.local import ArmazenamentoLocal, chave_extracao, contexto_extracao
from senpai_backend.identidade.servico import Autenticacao
from senpai_backend.laboratorio import regras
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.laboratorio.servico import Laboratorio
from senpai_backend.midia import poses
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.models.laboratorio import EXTRACTION_ACTIVE, EXTRACTION_RUNTIMES, LabExtracao, LabVideo

# O corpo de um pedaço, como chega (com gzip, se vier com gzip). Um minuto de vídeo fica bem abaixo disso.
PEDACO_MAXIMO = 32 * 1024 * 1024


class Medidor(poses.ValidadorPoses):
    """O validador das poses, que também confere a origem e soma as medidas da extração."""

    def __init__(self, pesos: frozenset[str], dimensoes: tuple[int, int] | None) -> None:
        super().__init__(pesos, dimensoes)
        self.origem = ""
        self.com_pessoa = 0
        self.com_duas = 0
        self.inicio_ms: float | None = None
        self.fim_ms: float | None = None
        self.maior_intervalo_ms: float | None = None

    @classmethod
    def da_extracao(cls, pesos: frozenset[str], extracao: LabExtracao) -> Medidor:
        medidor = cls.retomar(pesos, None, extracao.estado, extracao.quadros)
        medidor.origem = str(extracao.video_id)
        medidor.com_pessoa = extracao.quadros_com_pessoa
        medidor.com_duas = extracao.quadros_com_duas
        medidor.inicio_ms = extracao.inicio_ms
        medidor.fim_ms = extracao.fim_ms
        medidor.maior_intervalo_ms = extracao.maior_intervalo_ms
        return medidor

    def linha(self, texto: bytes) -> dict[str, Any] | None:
        quadro = super().linha(texto)
        if quadro is None:
            return None
        for certo, motivo in (
            (quadro["source_id"] == self.origem, "source_id"),
            (quadro["model"]["runtime"] in EXTRACTION_RUNTIMES, "execucao"),
        ):
            if not certo:
                raise ErroMidia("pose-invalida", quadro=self.quadros - 1, motivo=motivo)
        pessoas = len(quadro["persons"])
        self.com_pessoa += pessoas >= 1
        self.com_duas += pessoas >= 2
        instante = float(quadro["timestamp_ms"])
        if self.fim_ms is None:
            self.inicio_ms = instante
        else:
            self.maior_intervalo_ms = max(self.maior_intervalo_ms or 0.0, instante - self.fim_ms)
        self.fim_ms = instante
        return quadro


def fps(extracao: LabExtracao) -> float | None:
    """Quadros extraídos por segundo de vídeo, medidos pelos instantes; nulo com menos de dois quadros."""
    if extracao.inicio_ms is None or extracao.fim_ms is None or extracao.fim_ms <= extracao.inicio_ms:
        return None
    return round((extracao.quadros - 1) * 1000 / (extracao.fim_ms - extracao.inicio_ms), 3)


def ultimo_quadro(extracao: LabExtracao) -> int | None:
    return None if extracao.estado is None else int(extracao.estado["anterior"]["frame_index"])


class Extracoes(Laboratorio):
    def __init__(
        self,
        db: Session,
        auth: Autenticacao,
        agora: Callable[[], datetime],
        armazenamento: ArmazenamentoLocal,
        pesos: frozenset[str],
    ) -> None:
        super().__init__(db, auth, agora, armazenamento)
        self._objetos = armazenamento
        self._pesos = pesos

    # --- Auxiliares ------------------------------------------------------------------------------------------------

    def _aberta(self, extracao_id: uuid.UUID) -> LabExtracao:
        """A extração aberta, com o vídeo travado antes dela, na mesma ordem da retirada do vídeo."""
        extracao = self._db.get(LabExtracao, extracao_id)
        if extracao is None:
            raise ErroLaboratorio("nao-encontrado")
        self._db.get(LabVideo, extracao.video_id, with_for_update=True)
        self._db.refresh(extracao, with_for_update=True)
        if extracao.situacao != "aberta":
            raise ErroLaboratorio("extracao-encerrada")
        return extracao

    def _conferir_licenca(self, video_id: uuid.UUID) -> None:
        if not regras.pode_extrair(self._ler(video_id).motivos):
            raise ErroLaboratorio("extracao-bloqueada")

    def _exigir_pesos(self) -> None:
        if not self._pesos:
            raise ErroMidia("pose-nao-configurada")

    def _encerrar(self, extracao: LabExtracao, situacao: str, recusa: str | None = None) -> LabExtracao:
        """Encerra sem poses: grava a linha e só depois apaga os pedaços."""
        agora = self._agora()
        extracao.situacao = situacao
        extracao.recusa = recusa
        extracao.atualizada_em = agora
        extracao.encerrada_em = agora
        self._db.commit()
        self._objetos.remover_extracao(extracao.id)
        return extracao

    # --- Casos de uso ----------------------------------------------------------------------------------------------

    def iniciar(self, video_id: uuid.UUID, duracao_ms: float | None) -> LabExtracao:
        """Abre a extração do vídeo, ou devolve a que já está aberta, para continuar do último pedaço (LE6)."""
        self._exigir("lab_video", video_id)
        self._exigir_pesos()
        self._video(video_id)
        self._conferir_licenca(video_id)
        ativa = self._db.scalar(
            select(LabExtracao).where(LabExtracao.video_id == video_id, LabExtracao.situacao.in_(EXTRACTION_ACTIVE))
        )
        if ativa is not None:
            if ativa.situacao == "concluida":
                raise ErroLaboratorio("extracao-concluida")
            return ativa
        agora = self._agora()
        extracao = LabExtracao(
            video_id=video_id, duracao_ms=duracao_ms, iniciada_por=self._eu, iniciada_em=agora, atualizada_em=agora
        )
        self._db.add(extracao)
        self._db.flush()
        self._db.refresh(extracao)
        self._auditar("extracao_iniciada", "lab_extracao", extracao.id)
        return extracao

    def receber_pedaco(
        self, extracao_id: uuid.UUID, numero: int, trechos: Iterable[bytes], *, comprimido: bool
    ) -> LabExtracao:
        self._exigir("lab_extracao", extracao_id)
        self._exigir_pesos()
        extracao = self._aberta(extracao_id)
        self._conferir_licenca(extracao.video_id)
        if extracao.modelo_sha256 is not None and extracao.modelo_sha256 not in self._pesos:
            raise ErroMidia("pose-modelo-nao-aprovado")
        recebidos = extracao.pedacos_sha256
        if numero > len(recebidos):
            raise ErroLaboratorio("pedaco-fora-de-ordem")
        if numero < len(recebidos):
            repetido = poses.receber(
                trechos,
                comprimido=comprimido,
                saida=lambda _: None,
                validador=poses.ValidadorPoses(self._pesos, None),
                limite=PEDACO_MAXIMO,
            )
            if repetido.sha256 != recebidos[numero]:
                raise ErroLaboratorio("pedaco-divergente")
            return extracao
        medidor = Medidor.da_extracao(self._pesos, extracao)
        tamanho = 0
        with self._objetos.gravar(chave_extracao(extracao.id, numero), contexto_extracao(extracao.id)) as cifrador:

            def guardar(dados: bytes) -> None:
                nonlocal tamanho
                tamanho += len(dados)
                cifrador.escrever(dados)

            recebido = poses.receber(
                trechos, comprimido=comprimido, saida=guardar, validador=medidor, limite=PEDACO_MAXIMO
            )
            if recebido.quadros == extracao.quadros:
                raise ErroMidia("pose-invalida", quadro=recebido.quadros, motivo="vazio")
        estado = medidor.estado()
        assert estado is not None  # veio ao menos um quadro
        extracao.estado = estado
        extracao.modelo_sha256 = recebido.modelo_sha256
        extracao.execucao = estado["primeiro"]["model"]["runtime"]
        extracao.pedacos_sha256 = [*recebidos, recebido.sha256]
        extracao.bytes += tamanho
        extracao.quadros = recebido.quadros
        extracao.quadros_com_pessoa = medidor.com_pessoa
        extracao.quadros_com_duas = medidor.com_duas
        extracao.inicio_ms = medidor.inicio_ms
        extracao.fim_ms = medidor.fim_ms
        extracao.maior_intervalo_ms = medidor.maior_intervalo_ms
        extracao.atualizada_em = self._agora()
        self._db.flush()
        return extracao

    def concluir(self, extracao_id: uuid.UUID, pedacos: int) -> LabExtracao:
        """Fecha a extração. Sem nenhum quadro, ou sem nenhuma pessoa, ela vira recusada (LE7)."""
        self._exigir("lab_extracao", extracao_id)
        extracao = self._aberta(extracao_id)
        self._conferir_licenca(extracao.video_id)
        if pedacos != len(extracao.pedacos_sha256):
            raise ErroLaboratorio("pedaco-fora-de-ordem")
        if extracao.quadros_com_pessoa == 0:
            return self._recusar(extracao, "sem-quadros" if extracao.quadros == 0 else "sem-pessoas")
        agora = self._agora()
        extracao.situacao = "concluida"
        extracao.atualizada_em = agora
        extracao.encerrada_em = agora
        self._auditar("extracao_concluida", "lab_extracao", extracao.id)
        self._db.flush()
        return extracao

    def _recusar(self, extracao: LabExtracao, recusa: str) -> LabExtracao:
        self._auditar("extracao_recusada", "lab_extracao", extracao.id)
        return self._encerrar(extracao, "recusada", recusa)

    def recusar_ilegivel(self, extracao_id: uuid.UUID) -> LabExtracao:
        """O navegador não conseguiu ler o arquivo. Vale mesmo com a licença vencida: só encerra e apaga."""
        self._exigir("lab_extracao", extracao_id)
        return self._recusar(self._aberta(extracao_id), "arquivo-ilegivel")

    def cancelar(self, extracao_id: uuid.UUID) -> LabExtracao:
        """Cancela e apaga os pedaços recebidos (LE9); o vídeo pode ser extraído de novo, do começo."""
        self._exigir("lab_extracao", extracao_id)
        extracao = self._aberta(extracao_id)
        self._auditar("extracao_cancelada", "lab_extracao", extracao.id)
        return self._encerrar(extracao, "cancelada")
