"""Casos de uso dos consentimentos e do responsável pelo menor (F06-07c1, #118; decisões T6 e T7).

- **Consentimentos** (T6): `servico` e `treino`, separados, por dojo, com a versão do termo aceito. O de serviço é
  exigido para enviar vídeo; o de treino só fica registrado (o treino continua bloqueado). Conceder de novo revoga o
  vigente e cria outro, a não ser que a versão seja a mesma: aí nada muda. Revogar vale para os envios seguintes.
- **Menor de idade** (T7): não concede nem revoga; só o responsável, pelas rotas dele. Revogar o consentimento de
  serviço do menor suspende a conta dele (`suspensa_responsavel`, com as sessões encerradas); conceder de novo a
  reativa.
- **Responsável:** confirma o pedido com uma conta adulta do e-mail indicado, já com MFA (a sessão completa exige o
  MFA). Vê o perfil do menor, os vínculos ativos e os consentimentos, e concede ou revoga. O banco só mostra os dojos do
  menor a quem tem o vínculo confirmado (`app.dojos_do_menor`); o serviço confere o mesmo antes.
- **Respostas negadas:** menor que não é da pessoa, ou que já atingiu a idade mínima, responde `nao-encontrado`, com
  `acesso.negado` na auditoria. Nos dojos, valem as regras da Q8.
- **Auditoria:** só IDs e ação; nunca e-mail, nome, data de nascimento ou token.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.dojos import contexto
from senpai_backend.dojos.servico import Dojos
from senpai_backend.identidade import celulares, navegador, tokens
from senpai_backend.identidade.servico import idade
from senpai_backend.models.dominio import Consentimento, Dojo, Usuario, VinculoDojo
from senpai_backend.models.identidade import Responsavel, SessaoUsuario
from senpai_backend.privacidade import termos
from senpai_backend.privacidade.erros import ErroPrivacidade

KENDOCA = frozenset({"kendoca"})


@dataclass(frozen=True)
class VinculoMenor:
    vinculo: VinculoDojo
    dojo_nome: str


@dataclass(frozen=True)
class DetalheMenor:
    menor: Usuario
    vinculos: list[VinculoMenor]
    consentimentos: list[Consentimento]


def vigente(db: Session, titular_id: uuid.UUID, dojo_id: uuid.UUID, finalidade: str) -> Consentimento | None:
    """O consentimento não revogado, travado até o fim da transação. Exige o dojo declarado (RLS)."""
    return db.scalars(
        select(Consentimento)
        .where(
            Consentimento.titular_id == titular_id,
            Consentimento.dojo_id == dojo_id,
            Consentimento.finalidade == finalidade,
            Consentimento.revogado_em.is_(None),
        )
        .with_for_update()
    ).one_or_none()


class Privacidade:
    def __init__(self, db: Session, dojos: Dojos, idade_minima: int, agora: Callable[[], datetime]) -> None:
        self._db = db
        self._dojos = dojos
        self._eu = dojos.usuario_id
        self._idade_minima = idade_minima
        self._agora = agora

    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _menor_de_idade(self, usuario: Usuario) -> bool:
        return idade(usuario.data_nascimento, self._agora().date()) < self._idade_minima

    def _auditar(self, acao: str, dojo_id: uuid.UUID | None, alvo_tipo: str, alvo_id: uuid.UUID) -> None:
        auditoria.registrar(self._db, acao, ator_id=self._eu, alvo_tipo=alvo_tipo, alvo_id=alvo_id, dojo_id=dojo_id)

    def _conceder(
        self, dojo_id: uuid.UUID, titular_id: uuid.UUID, finalidade: str, versao: str, responsavel_id: uuid.UUID | None
    ) -> tuple[Consentimento, bool]:
        """Concede no dojo já declarado. Devolve o consentimento e se ele é novo."""
        anterior = vigente(self._db, titular_id, dojo_id, finalidade)
        if anterior is not None and anterior.versao_termo == versao and anterior.responsavel_id == responsavel_id:
            return anterior, False
        agora = self._agora()
        if anterior is not None:
            anterior.revogado_em = agora
            self._db.flush()
            self._auditar("consentimento.revogado", dojo_id, "consentimento", anterior.id)
        novo = Consentimento(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            titular_id=titular_id,
            finalidade=finalidade,
            responsavel_id=responsavel_id,
            versao_termo=versao,
            concedido_em=agora,
        )
        try:
            with self._db.begin_nested():
                self._db.add(novo)
        except IntegrityError:
            # Outra requisição concedeu a mesma finalidade ao mesmo tempo.
            raise ErroPrivacidade("consentimento-conflito") from None
        self._auditar("consentimento.concedido", dojo_id, "consentimento", novo.id)
        return novo, True

    def _revogar(self, dojo_id: uuid.UUID, titular_id: uuid.UUID, consentimento_id: uuid.UUID) -> Consentimento:
        consentimento = self._db.get(Consentimento, consentimento_id, with_for_update=True)
        if consentimento is None or consentimento.dojo_id != dojo_id or consentimento.titular_id != titular_id:
            raise self._dojos.negar("nao-encontrado", dojo_id, "consentimento", consentimento_id)
        if consentimento.revogado_em is not None:
            raise ErroPrivacidade("consentimento-encerrado")
        consentimento.revogado_em = self._agora()
        self._auditar("consentimento.revogado", dojo_id, "consentimento", consentimento.id)
        return consentimento

    def _listar(self, dojo_id: uuid.UUID, titular_id: uuid.UUID) -> list[Consentimento]:
        return list(
            self._db.scalars(
                select(Consentimento)
                .where(Consentimento.dojo_id == dojo_id, Consentimento.titular_id == titular_id)
                .order_by(Consentimento.concedido_em, Consentimento.id)
            )
        )

    @staticmethod
    def _versao(chave: str, publico: termos.Publico, versao: str) -> None:
        if versao != termos.vigente(chave, publico).versao:
            raise ErroPrivacidade("termo-desatualizado")

    # --- Consentimentos do titular ---------------------------------------------------------------------------

    def _titular_adulto(self, dojo_id: uuid.UUID) -> None:
        self._dojos.abrir(dojo_id, KENDOCA, administrador=False)
        if self._menor_de_idade(self._db.get_one(Usuario, self._eu)):
            raise ErroPrivacidade("consentimento-do-responsavel")

    def conceder(self, dojo_id: uuid.UUID, finalidade: str, versao: str) -> tuple[Consentimento, bool]:
        self._titular_adulto(dojo_id)
        self._versao(finalidade, "titular", versao)
        return self._conceder(dojo_id, self._eu, finalidade, versao, None)

    def consentimentos(self, dojo_id: uuid.UUID) -> list[Consentimento]:
        """Os próprios, vigentes e revogados. O menor também vê os que o responsável concedeu."""
        self._dojos.abrir(dojo_id, KENDOCA, administrador=False)
        return self._listar(dojo_id, self._eu)

    def revogar(self, dojo_id: uuid.UUID, consentimento_id: uuid.UUID) -> None:
        self._titular_adulto(dojo_id)
        self._revogar(dojo_id, self._eu, consentimento_id)

    # --- Responsável -----------------------------------------------------------------------------------------

    def confirmar_responsavel(self, token: str) -> Usuario:
        pedido = self._db.scalars(
            select(Responsavel).where(Responsavel.token_sha256 == tokens.resumo(token)).with_for_update()
        ).one_or_none()
        agora = self._agora()
        if pedido is None or pedido.expira_em is None or pedido.expira_em <= agora:
            raise ErroPrivacidade("token-invalido")
        eu = self._db.get_one(Usuario, self._eu)
        if self._menor_de_idade(eu):
            raise ErroPrivacidade("responsavel-menor")
        if eu.email != pedido.email:
            raise ErroPrivacidade("responsavel-outro-email")
        pedido.responsavel_id = eu.id
        pedido.confirmado_em = agora
        pedido.token_sha256 = None
        pedido.expira_em = None
        menor = self._db.get_one(Usuario, pedido.menor_id)
        if menor.situacao == "pendente_responsavel":
            menor.situacao = "ativa"
            menor.atualizado_em = agora
        self._auditar("responsavel.confirmado", None, "usuario", menor.id)
        return menor

    def _vinculos_confirmados(self) -> list[Responsavel]:
        return list(
            self._db.scalars(
                select(Responsavel)
                .where(
                    Responsavel.responsavel_id == self._eu,
                    Responsavel.confirmado_em.is_not(None),
                    Responsavel.encerrado_em.is_(None),
                )
                .order_by(Responsavel.confirmado_em, Responsavel.id)
            )
        )

    def menores(self) -> list[Usuario]:
        """Os menores de quem a pessoa é responsável, enquanto ainda são menores."""
        lista = [self._db.get_one(Usuario, v.menor_id) for v in self._vinculos_confirmados()]
        return [menor for menor in lista if self._menor_de_idade(menor)]

    def _menor(self, menor_id: uuid.UUID) -> Usuario:
        if menor_id in {menor.id for menor in self.menores()}:
            return self._db.get_one(Usuario, menor_id)
        self._auditar("acesso.negado", None, "usuario", menor_id)
        self._db.commit()
        raise ErroPrivacidade("nao-encontrado")

    def menor_tutelado(self, menor_id: uuid.UUID) -> Usuario:
        """O menor, se a pessoa é o responsável confirmado dele; senão `nao-encontrado` (F06-07c2: exportação e
        exclusão pelo responsável)."""
        return self._menor(menor_id)

    def _dojos_do_menor(self, menor_id: uuid.UUID) -> list[uuid.UUID]:
        resultado = self._db.execute(text("SELECT app.dojos_do_menor(:m)"), {"m": menor_id})
        return sorted(resultado.scalars(), key=str)

    def _declarar_dojo_do_menor(self, menor_id: uuid.UUID, dojo_id: uuid.UUID) -> None:
        if dojo_id not in self._dojos_do_menor(menor_id):
            self._auditar("acesso.negado", None, "dojo", dojo_id)
            self._db.commit()
            raise ErroPrivacidade("nao-encontrado")
        contexto.declarar_dojo(self._db, dojo_id)

    def menor(self, menor_id: uuid.UUID) -> DetalheMenor:
        menor = self._menor(menor_id)
        vinculos: list[VinculoMenor] = []
        consentimentos: list[Consentimento] = []
        for dojo_id in self._dojos_do_menor(menor.id):
            contexto.declarar_dojo(self._db, dojo_id)
            dojo = self._db.get_one(Dojo, dojo_id)
            ativos = self._db.scalars(
                select(VinculoDojo)
                .where(
                    VinculoDojo.usuario_id == menor.id,
                    VinculoDojo.dojo_id == dojo_id,
                    VinculoDojo.situacao == "ativo",
                )
                .order_by(VinculoDojo.criado_em, VinculoDojo.id)
            )
            vinculos += [VinculoMenor(v, dojo.nome) for v in ativos]
            consentimentos += self._listar(dojo_id, menor.id)
        contexto.declarar_dojo(self._db, None)
        self._auditar("responsavel.menor_lido", None, "usuario", menor.id)
        return DetalheMenor(menor, vinculos, consentimentos)

    def conceder_pelo_menor(
        self, menor_id: uuid.UUID, dojo_id: uuid.UUID, finalidade: str, versao: str
    ) -> tuple[Consentimento, bool]:
        menor = self._menor(menor_id)
        self._versao(finalidade, "responsavel", versao)
        self._declarar_dojo_do_menor(menor.id, dojo_id)
        resultado = self._conceder(dojo_id, menor.id, finalidade, versao, self._eu)
        if finalidade == "servico" and menor.situacao == "suspensa_responsavel":
            menor.situacao = "ativa"
            menor.atualizado_em = self._agora()
            self._auditar("privacidade.conta_reativada", dojo_id, "usuario", menor.id)
        return resultado

    def revogar_pelo_menor(self, menor_id: uuid.UUID, dojo_id: uuid.UUID, consentimento_id: uuid.UUID) -> None:
        menor = self._menor(menor_id)
        self._declarar_dojo_do_menor(menor.id, dojo_id)
        consentimento = self._revogar(dojo_id, menor.id, consentimento_id)
        if consentimento.finalidade == "servico" and menor.situacao == "ativa":
            agora = self._agora()
            menor.situacao = "suspensa_responsavel"
            menor.atualizado_em = agora
            celulares.remover_todos(self._db, menor.id, agora)
            navegador.encerrar_todos(self._db, menor.id, agora)
            self._db.execute(
                update(SessaoUsuario)
                .where(SessaoUsuario.usuario_id == menor.id, SessaoUsuario.revogada_em.is_(None))
                .values(revogada_em=agora)
            )
            self._auditar("privacidade.conta_suspensa", dojo_id, "usuario", menor.id)
