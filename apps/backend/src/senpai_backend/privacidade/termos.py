"""Termos de consentimento e a declaração sobre terceiros filmados (F06-07c1, #118; T6 e T7).

**Rascunho:** os textos abaixo não passaram por validação jurídica (N8). Servem para o fluxo do produto guardar qual
versão a pessoa aceitou; a versão muda sempre que o texto mudar, e quem aceitou a anterior precisa aceitar de novo.

- `titular`: a própria pessoa, adulta, aceita.
- `responsavel`: o responsável legal aceita pelo menor. O menor não concede nem revoga consentimentos (T7).
- `menor`: texto informativo, em linguagem para a idade; o menor não o aceita.

`preparacao-ia` (SenpAI Mobile A2, Senpai_Mobile_Android#2; ADR 0012) é pessoal, fora de dojo, e tem versão própria: mudar este texto
não obriga quem aceitou os outros a aceitar de novo. Só o titular adulto o aceita, por enquanto.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Publico = Literal["titular", "responsavel", "menor"]
Chave = Literal["servico", "treino", "terceiros", "menor", "preparacao-ia"]

VERSAO = "2026-12-16-rascunho"
VERSAO_PREPARACAO = "2026-12-21-rascunho"


@dataclass(frozen=True)
class Termo:
    chave: Chave
    publico: Publico
    versao: str
    titulo: str
    texto: str
    rascunho: bool = True


_AVISO = "RASCUNHO, sem validação jurídica. "

TERMOS: tuple[Termo, ...] = (
    Termo(
        "servico",
        "titular",
        VERSAO,
        "Uso dos meus vídeos e keypoints no serviço",
        _AVISO + "Autorizo o SenpAI a guardar os vídeos e os keypoints que eu enviar a este dojo, e a analisá-los para "
        "me mostrar os resultados e a quem eu compartilhar. Posso revogar quando quiser; a revogação impede novos "
        "envios. Os dados não são usados para treinar modelos sem um consentimento separado.",
    ),
    Termo(
        "servico",
        "responsavel",
        VERSAO,
        "Uso dos vídeos e keypoints do menor no serviço",
        _AVISO + "Como responsável legal, autorizo o SenpAI a guardar os vídeos e os keypoints que o menor enviar a "
        "este dojo, e a analisá-los para mostrar os resultados a ele e a quem ele compartilhar. Posso revogar quando "
        "quiser; a revogação suspende a conta do menor até eu conceder de novo.",
    ),
    Termo(
        "treino",
        "titular",
        VERSAO,
        "Uso dos meus dados para treinar modelos",
        _AVISO + "Autorizo, separadamente do serviço, o uso dos meus vídeos e keypoints para treinar modelos. Por "
        "enquanto o SenpAI só registra esta escolha: nenhum dado é usado em treino. Posso revogar quando quiser.",
    ),
    Termo(
        "treino",
        "responsavel",
        VERSAO,
        "Uso dos dados do menor para treinar modelos",
        _AVISO + "Como responsável legal, autorizo, separadamente do serviço, o uso dos vídeos e keypoints do menor "
        "para treinar modelos. Por enquanto o SenpAI só registra esta escolha: nenhum dado é usado em treino. Posso "
        "revogar quando quiser.",
    ),
    Termo(
        "terceiros",
        "titular",
        VERSAO,
        "Pessoas filmadas no vídeo",
        _AVISO + "Declaro que as outras pessoas que aparecem no vídeo autorizaram o uso dele no SenpAI, para análise "
        "neste dojo.",
    ),
    Termo(
        "menor",
        "menor",
        VERSAO,
        "Como o SenpAI cuida dos seus dados",
        _AVISO + "O SenpAI guarda os vídeos que você envia para mostrar como foram os seus golpes. Quem decide se "
        "você pode enviar vídeos é o seu responsável. Ele pode ver o seu perfil e as autorizações, e pode mudar de "
        "ideia quando quiser. Ninguém usa os seus vídeos para treinar computadores.",
    ),
    Termo(
        "preparacao-ia",
        "titular",
        VERSAO_PREPARACAO,
        "Preparação física com IA no app SenpAI Mobile",
        _AVISO + "Autorizo o SenpAI a receber, para montar ou ler fichas de treino com IA: o meu pedido em texto; o "
        "perfil de treino (graduação, dias de keiko e de treino, duração da sessão, equipamentos, regiões sensíveis e "
        "restrições, que podem ser dados de saúde); a lista de exercícios; e, na leitura, a foto da ficha. Não são "
        "enviados o meu nome, o histórico de sessões, as dores registradas nem os testes. O SenpAI usa um modelo de "
        "IA de um fornecedor para responder, apaga a foto depois da leitura e não guarda o pedido. Posso revogar "
        "quando quiser; a revogação vale para os pedidos seguintes.",
    ),
)

_VIGENTES: dict[tuple[str, str], Termo] = {(termo.chave, termo.publico): termo for termo in TERMOS}


def vigente(chave: str, publico: Publico) -> Termo:
    return _VIGENTES[(chave, publico)]
