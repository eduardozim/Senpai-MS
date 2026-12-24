"""Falhas de análises e tarefas, com `codigo` estável (F06-06, #114; tarefas de IA desde a A3 + A4).

- **Rotas** (`STATUS`): o pedido foi recusado; nada foi gravado além da auditoria.
- **Tarefas** (`FALHAS`): o trabalhador gravou a falha em `tarefa.erro`. O código nunca leva keypoints, notas nem
  mensagens de exceção.

Negações de acesso usam os códigos dos dojos (`nao-encontrado` e `sem-permissao`, Q8).
"""

from __future__ import annotations

# codigo -> status HTTP.
STATUS: dict[str, int] = {
    "chave-idempotencia-ausente": 428,
    "idempotencia-conflito": 409,
    "fila-cheia": 429,
    "perfil-nao-encontrado": 422,
    "parametros-invalidos": 422,
    "tarefa-encerrada": 409,
    "correcao-indisponivel": 409,
    # Análise fundida (F08-05a, #219).
    "sessao-nao-e-luta": 409,
    "angulos-insuficientes": 409,
}

# Falhas gravadas em `tarefa.erro`, com a descrição para a documentação.
FALHAS: dict[str, str] = {
    "keypoints-indisponiveis": "o arquivo dos keypoints sumiu ou não confere",
    "keypoints-ilegiveis": "os keypoints não são pose.v1",
    "sem-quadros": "não há quadros para analisar",
    "fps-indisponivel": "um só quadro: não há como medir o fps",
    "sem-praticantes": "nenhum praticante foi rastreado",
    "trechos-invalidos": "os trechos do treino não cobrem quadros",
    "perfil-invalido": "o perfil aprovado não passou na conferência das regras",
    "tempo-esgotado": "a análise passou do tempo máximo",
    "midia-ilegivel": "um vídeo ou keypoints da exportação deixou de decifrar no meio da leitura (F06-07c2)",
    "tentativas-esgotadas": "falhas passageiras em todas as tentativas",
    # IA da preparação física (A3 + A4, Senpai_Mobile_Android#3; ADR 0013).
    "consentimento-ausente": "o consentimento da IA foi revogado antes da execução",
    "termo-desatualizado": "o termo da IA mudou depois do pedido; é preciso autorizar de novo",
    "ia-resposta-invalida": "a IA recusou o pedido ou respondeu fora do esquema ou do catálogo",
    "foto-indisponivel": "a foto da ficha já foi apagada ou usada",
    "erro-interno": "falha inesperada; o log guarda só o tipo",
}


class ErroAnalise(Exception):
    """Recusa de uma rota (código em `STATUS`) ou falha definitiva de uma tarefa (código em `FALHAS`)."""

    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        if codigo not in STATUS and codigo not in FALHAS:
            raise ValueError(f"código desconhecido: {codigo}")
        self.codigo = codigo
        self.status = STATUS.get(codigo, 422)
