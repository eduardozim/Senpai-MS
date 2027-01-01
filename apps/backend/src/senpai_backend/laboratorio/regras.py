"""Um vídeo do laboratório pode treinar? (F09-02, #278; decisões LB4, LC4, LC5 e LC6; F09-03, #299: LE4 e LE8)

A resposta é calculada a cada consulta e nunca fica guardada: uma licença que vence ou é retirada bloqueia os vídeos
dela na hora. Sem nenhum motivo, o vídeo pode treinar. Quem montar um dataset tem de passar por aqui.

As datas da licença valem no dia de São Paulo, e os dois limites contam: vale no primeiro e no último dia.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, get_args
from zoneinfo import ZoneInfo

from senpai_backend.models.laboratorio import LabLicenca, LabVideo

Motivo = Literal[
    "video-retirado",
    "nao-serve",
    "finalidade-referencia",
    "bloqueado-no-legado",
    "sem-licenca",
    "licenca-retirada",
    "licenca-futura",
    "licenca-vencida",
    "sem-permissao-de-treino",
    "sem-permissao-comercial",
    "sem-declaracao-de-menores",
    "sem-declaracao-dos-filmados",
]
MOTIVOS: tuple[Motivo, ...] = get_args(Motivo)
_FUSO = ZoneInfo("America/Sao_Paulo")


def dia(agora: datetime) -> date:
    return agora.astimezone(_FUSO).date()


def motivos(video: LabVideo, licenca: LabLicenca | None, no_legado: bool, hoje: date) -> list[Motivo]:
    """Por que o vídeo não pode treinar, na ordem de `MOTIVOS`; vazio quer dizer que pode."""
    achados: list[Motivo] = []
    if video.retirado_em is not None:
        achados.append("video-retirado")
    if video.nao_serve_em is not None:
        achados.append("nao-serve")
    if video.finalidade != "treino":
        achados.append("finalidade-referencia")
    if no_legado and video.liberado_em is None:
        achados.append("bloqueado-no-legado")
    if licenca is None:
        achados.append("sem-licenca")
        return achados
    if licenca.retirada_em is not None:
        achados.append("licenca-retirada")
    if hoje < licenca.vale_de:
        achados.append("licenca-futura")
    if licenca.vale_ate is not None and hoje > licenca.vale_ate:
        achados.append("licenca-vencida")
    if not licenca.permite_treino:
        achados.append("sem-permissao-de-treino")
    if not licenca.permite_comercial:
        achados.append("sem-permissao-comercial")
    if not licenca.sem_menores:
        achados.append("sem-declaracao-de-menores")
    if not licenca.filmados_autorizaram:
        achados.append("sem-declaracao-dos-filmados")
    return achados


def peso_do_dan(graduacao: str | None) -> int | None:
    """O peso da resposta no treino (LB5; tabela da versão 1 no ADR 0003): o número do Dan. Nulo não treina."""
    if graduacao is None or not graduacao.startswith("dan"):
        return None
    dan = int(graduacao.removeprefix("dan"))
    return dan if dan >= 2 else None


def pode_extrair(achados: list[Motivo]) -> bool:
    """Os mesmos motivos bloqueiam a extração das poses, menos a finalidade: a referência é extraída, só não treina."""
    return set(achados) <= {"finalidade-referencia"}
