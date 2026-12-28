"""Casos de uso de dojos, convites e vínculos (F06-04, #110; decisões N3 e Q1 a Q8).

- **Duas barreiras** (N3): este serviço aplica a matriz de permissões; o RLS do banco limita cada transação ao
  dojo declarado (`contexto.py`). O dojo só é declarado depois que o serviço confere o acesso.
- **Respostas negadas** (Q8): dojo de que a pessoa não participa responde `nao-encontrado`, sem revelar se ele
  existe; no próprio dojo, sem o papel, `sem-permissao`. Toda negação gera `acesso.negado` na auditoria, gravada
  antes do erro.
- **Vínculos** (Q7): trocar o papel encerra o vínculo e cria outro, para o histórico ficar completo. Os índices
  únicos do banco garantem um dojo ativo por kendoca e um vínculo vigente por papel, também em corrida.
- **Auditoria:** só IDs, ação e alvo; nunca e-mail, nome ou token. Só o administrador consulta, pela trilha da plataforma
  (`administracao/trilha.py`; AU2, #281).
- **Graduação** (#173; ADR 0014): o gestor atribui a de qualquer membro ativo do dojo, inclusive a própria; o
  administrador, a de qualquer membro. A auditoria registra só quem mudou, de quem e quando, sem o valor.
- **Contas do dojo** (#281, etapa 2; CT2, CT3 e CT7): o gestor vê o e-mail dos membros adultos; o do menor, não. Cada
  consulta fica na auditoria (`dojo.contas_consultadas`), sem o texto buscado.
- **Permissões do perfil** (#281, etapa 4b; `permissoes.py`): depois do papel, cada caso de uso confere se a permissão está
  ligada para ele. Ninguém recupera, dando a si mesmo outro papel, uma permissão desligada no que já tem (PC9).
- **Limite de convites** (F06-08a, #124; U4): por padrão, até 50 pendentes por dojo e 20 por hora por pessoa em cada dojo,
  contados nos próprios convites (o RLS mostra só os do dojo declarado). Acima disso, `limite-convites` (429).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.dojos import contexto, permissoes
from senpai_backend.dojos.erros import ErroDojo
from senpai_backend.identidade import tokens
from senpai_backend.identidade.config import IDADE_PADRAO
from senpai_backend.identidade.email import EnviadorEmail, Mensagem
from senpai_backend.identidade.mascara import mascarar
from senpai_backend.identidade.servico import Autenticacao, nascidos_depois, normalizar_email
from senpai_backend.models.dominio import Convite, Dojo, Usuario, VinculoDojo
from senpai_backend.models.identidade import AdministradorPlataforma

VALIDADE_CONVITE = timedelta(days=7)
LIMITE_PENDENTES = 50
LIMITE_POR_HORA = 20
JANELA_CONVITES = timedelta(hours=1)
TODOS = frozenset({"gestor", "professor", "kendoca"})
GESTAO = frozenset({"gestor"})
CONVIDAM = frozenset({"gestor", "professor"})

# Índice violado -> código da resposta (Q7).
_INDICES = {
    "uq_vinculo_dojo_kendoca_ativo": "kendoca-ja-vinculado",
    "uq_vinculo_dojo_papel_vigente": "ja-vinculado",
}


@dataclass(frozen=True)
class Acesso:
    dojo: Dojo
    papeis: frozenset[str]
    administrador: bool
    # Os papéis que autorizaram a ação: aceitos nela e, quando ela pede uma permissão, com a permissão ligada.
    autorizam: frozenset[str]

    @property
    def gestao(self) -> bool:
        return self.administrador or "gestor" in self.autorizam


@dataclass(frozen=True)
class Membro:
    vinculo: VinculoDojo
    usuario: Usuario


@dataclass(frozen=True)
class ContaDoDojo:
    """Uma linha por pessoa, com todos os papéis dela no dojo."""

    usuario: Usuario
    menor: bool
    email: str | None  # nulo para o menor e para o gestor sem a permissão `ver_email`
    papeis: list[str]
    desde: datetime


@dataclass(frozen=True)
class MeuVinculo:
    vinculo: VinculoDojo
    dojo_nome: str
    permissoes: frozenset[str]


@dataclass(frozen=True)
class ConviteVisto:
    """O e-mail vai mascarado para o gestor sem a permissão `ver_email`, menos nos convites dele."""

    convite: Convite
    email: str


def situacao_convite(convite: Convite, agora: datetime) -> str:
    if convite.aceito_em is not None:
        return "aceito"
    if convite.revogado_em is not None:
        return "revogado"
    if convite.expira_em <= agora:
        return "expirado"
    return "pendente"


class Dojos:
    def __init__(
        self,
        db: Session,
        auth: Autenticacao,
        email: EnviadorEmail,
        app_url: str,
        agora: Callable[[], datetime],
        limites_convite: tuple[int, int] = (LIMITE_PENDENTES, LIMITE_POR_HORA),
        idade_minima: int = IDADE_PADRAO,
    ) -> None:
        self._db = db
        self._idade_minima = idade_minima
        self._limite_pendentes, self._limite_por_hora = limites_convite
        self._eu = auth.usuario
        self._email = email
        self._app_url = app_url
        self._agora = agora
        self.administrador = db.get(AdministradorPlataforma, auth.usuario.id) is not None
        self._permissoes: dict[str, frozenset[str]] | None = None

    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _auditar(self, acao: str, dojo_id: uuid.UUID | None, alvo_tipo: str, alvo_id: uuid.UUID | None) -> None:
        auditoria.registrar(self._db, acao, ator_id=self._eu.id, alvo_tipo=alvo_tipo, alvo_id=alvo_id, dojo_id=dojo_id)

    def _negar(self, codigo: str, dojo_id: uuid.UUID | None, alvo_tipo: str, alvo_id: uuid.UUID | None) -> ErroDojo:
        self._auditar("acesso.negado", dojo_id, alvo_tipo, alvo_id)
        self._db.commit()
        return ErroDojo(codigo)

    def _papeis(self, dojo_id: uuid.UUID) -> frozenset[str]:
        """Os papéis ativos da pessoa no dojo. O RLS mostra os próprios vínculos sem declarar o dojo."""
        return frozenset(
            self._db.scalars(
                select(VinculoDojo.papel).where(
                    VinculoDojo.usuario_id == self._eu.id,
                    VinculoDojo.dojo_id == dojo_id,
                    VinculoDojo.situacao == "ativo",
                )
            )
        )

    def _do_papel(self, papel: str) -> frozenset[str]:
        """As permissões que valem para o papel, lidas uma vez por pedido."""
        if self._permissoes is None:
            self._permissoes = permissoes.dos_papeis(self._db)
        return self._permissoes[papel]

    def papeis_com(self, papeis: frozenset[str], permissao: permissoes.Permissao) -> frozenset[str]:
        return frozenset(papel for papel in papeis if permissao in self._do_papel(papel))

    def _abrir(
        self,
        dojo_id: uuid.UUID,
        permitidos: frozenset[str],
        permissao: permissoes.Permissao | None = None,
        *,
        administrador: bool = True,
    ) -> Acesso:
        """Confere o acesso e só então declara o dojo no contexto do RLS.

        Com `permissao`, o papel também precisa tê-la ligada; o administrador da plataforma não depende dela.
        Com `administrador=False`, o administrador da plataforma vale como qualquer pessoa: só entra com um papel no
        dojo (vídeos e keypoints, F06-05, #112).
        """
        admin = self.administrador and administrador
        papeis = self._papeis(dojo_id)
        if not papeis and not admin:
            raise self._negar("nao-encontrado", None, "dojo", dojo_id)
        contexto.declarar_dojo(self._db, dojo_id)
        dojo = self._db.get(Dojo, dojo_id)
        if dojo is None:  # não existe, ou é o dojo técnico do legado
            contexto.declarar_dojo(self._db, None)
            raise self._negar("nao-encontrado", None, "dojo", dojo_id)
        autorizam = papeis & permitidos
        if permissao is not None:
            autorizam = self.papeis_com(autorizam, permissao)
        if not admin and not autorizam:
            raise self._negar("sem-permissao", dojo_id, "dojo", dojo_id)
        return Acesso(dojo, papeis, admin, autorizam)

    # Usados pelo serviço de vídeos e keypoints (F06-05, #112), com as mesmas regras de acesso e de auditoria.

    @property
    def usuario_id(self) -> uuid.UUID:
        return self._eu.id

    def abrir(
        self,
        dojo_id: uuid.UUID,
        permitidos: frozenset[str],
        permissao: permissoes.Permissao | None = None,
        *,
        administrador: bool = True,
    ) -> Acesso:
        return self._abrir(dojo_id, permitidos, permissao, administrador=administrador)

    def negar(self, codigo: str, dojo_id: uuid.UUID | None, alvo_tipo: str, alvo_id: uuid.UUID | None) -> ErroDojo:
        return self._negar(codigo, dojo_id, alvo_tipo, alvo_id)

    def auditar(self, acao: str, dojo_id: uuid.UUID | None, alvo_tipo: str, alvo_id: uuid.UUID | None) -> None:
        self._auditar(acao, dojo_id, alvo_tipo, alvo_id)

    def _inserir(self, *objetos: object) -> None:
        """Grava num savepoint e traduz a violação de um índice único de vínculo."""
        try:
            with self._db.begin_nested():
                self._db.add_all(objetos)
        except IntegrityError as exc:
            indice = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if indice in _INDICES:
                raise ErroDojo(_INDICES[indice]) from None
            raise

    def _vinculo(self, acesso: Acesso, vinculo_id: uuid.UUID) -> VinculoDojo:
        vinculo = self._db.get(VinculoDojo, vinculo_id)
        if vinculo is None or vinculo.dojo_id != acesso.dojo.id or vinculo.situacao != "ativo":
            raise self._negar("nao-encontrado", acesso.dojo.id, "vinculo", vinculo_id)
        return vinculo

    def _conferir_ultimo_gestor(self, vinculo: VinculoDojo) -> None:
        """Gestor com exclusão agendada não conta: a conta dele vai sumir (F06-07c2, #118; P2)."""
        if vinculo.papel != "gestor":
            return
        gestores = self._db.scalars(
            select(VinculoDojo.id)
            .join(Usuario, Usuario.id == VinculoDojo.usuario_id)
            .where(
                VinculoDojo.dojo_id == vinculo.dojo_id,
                VinculoDojo.papel == "gestor",
                VinculoDojo.situacao == "ativo",
                Usuario.situacao != "exclusao_pendente",
            )
            .with_for_update(of=VinculoDojo)
        ).all()
        if len(gestores) <= 1:
            raise ErroDojo("ultimo-gestor")

    def _conferir_proprio_papel(self, acesso: Acesso, papel: str) -> None:
        """Ninguém recupera, dando a si mesmo outro papel, uma permissão desligada nos que já tem (PC9)."""
        if acesso.administrador:
            return
        tenho = frozenset[str]().union(*(self._do_papel(p) for p in acesso.papeis))
        teto = frozenset[str]().union(*(permissoes.DO_PAPEL[p] for p in acesso.papeis))
        if self._do_papel(papel) & (teto - tenho):
            raise self._negar("sem-permissao", acesso.dojo.id, "vinculo", None)

    def _encerrar(self, vinculo: VinculoDojo) -> None:
        vinculo.situacao = "encerrado"
        vinculo.encerrado_em = self._agora()

    # --- Dojos -----------------------------------------------------------------------------------------------

    def criar_dojo(self, nome: str, gestor_email: str) -> Dojo:
        """Só o administrador da plataforma (Q5). O primeiro gestor recebe um convite."""
        if not self.administrador:
            raise self._negar("sem-permissao", None, "dojo", None)
        email = normalizar_email(gestor_email)
        dojo = Dojo(id=uuid.uuid4(), nome=nome, tipo="real")
        contexto.declarar_dojo(self._db, dojo.id)
        self._db.add(dojo)
        self._db.flush()
        self._auditar("dojo.criado", dojo.id, "dojo", dojo.id)
        self._convidar(dojo, email, "gestor")
        return dojo

    def ver_dojo(self, dojo_id: uuid.UUID) -> Acesso:
        return self._abrir(dojo_id, TODOS)

    def alterar_dojo(self, dojo_id: uuid.UUID, nome: str) -> Acesso:
        acesso = self._abrir(dojo_id, GESTAO, "renomear_dojo")
        acesso.dojo.nome = nome
        self._auditar("dojo.alterado", dojo_id, "dojo", dojo_id)
        return acesso

    # --- Convites --------------------------------------------------------------------------------------------

    def convidar(self, dojo_id: uuid.UUID, email: str, papel: str) -> Convite:
        """O gestor convida qualquer papel; o professor, só kendocas (Q6). A resposta não diz se há conta."""
        acesso = self._abrir(dojo_id, CONVIDAM, "convidar")
        if not acesso.gestao and papel != "kendoca":
            raise self._negar("sem-permissao", dojo_id, "convite", None)
        endereco = normalizar_email(email)
        if endereco == self._eu.email:
            self._conferir_proprio_papel(acesso, papel)
        return self._convidar(acesso.dojo, endereco, papel)

    def _convidar(self, dojo: Dojo, email: str, papel: str) -> Convite:
        agora = self._agora()
        self._conferir_limite_convites(dojo.id, email, papel, agora)
        # Um convite novo substitui o pendente para o mesmo e-mail e papel.
        pendentes = self._db.scalars(
            select(Convite).where(
                Convite.dojo_id == dojo.id,
                Convite.email == email,
                Convite.papel == papel,
                Convite.aceito_em.is_(None),
                Convite.revogado_em.is_(None),
            )
        )
        for antigo in pendentes:
            antigo.revogado_em = agora
        token, resumo = tokens.novo()
        convite = Convite(
            dojo_id=dojo.id,
            email=email,
            papel=papel,
            token_sha256=resumo,
            criado_por=self._eu.id,
            criado_em=agora,
            expira_em=agora + VALIDADE_CONVITE,
        )
        self._db.add(convite)
        self._db.flush()
        self._auditar("convite.criado", dojo.id, "convite", convite.id)
        self._email.enviar(
            Mensagem(
                para=email,
                assunto="SenpAI: convite para um dojo",
                corpo=(
                    f"Você recebeu um convite para o dojo {dojo.nome} no SenpAI, com o papel {papel}.\n\n"
                    "Para aceitar, entre no SenpAI com este e-mail e abra o link abaixo "
                    "(válido por 7 dias, uso único):\n\n"
                    f"{self._app_url}/convite?token={token}\n\n"
                    "Se ainda não tem conta, crie uma com este e-mail antes. "
                    "Se não esperava este convite, ignore esta mensagem.\n"
                ),
            )
        )
        return convite

    def _conferir_limite_convites(self, dojo_id: uuid.UUID, email: str, papel: str, agora: datetime) -> None:
        """O convite que vai ser substituído (mesmo e-mail e papel) não conta entre os pendentes."""
        recentes = list(
            self._db.scalars(
                select(Convite.criado_em)
                .where(
                    Convite.dojo_id == dojo_id,
                    Convite.criado_por == self._eu.id,
                    Convite.criado_em > agora - JANELA_CONVITES,
                )
                .order_by(Convite.criado_em)
            )
        )
        retry: int | None = None
        if len(recentes) >= self._limite_por_hora:
            retry = int((recentes[-self._limite_por_hora] + JANELA_CONVITES - agora).total_seconds()) + 1
        else:
            pendentes = self._db.scalar(
                select(func.count())
                .select_from(Convite)
                .where(
                    Convite.dojo_id == dojo_id,
                    Convite.aceito_em.is_(None),
                    Convite.revogado_em.is_(None),
                    Convite.expira_em > agora,
                    tuple_(Convite.email, Convite.papel) != (email, papel),
                )
            )
            if not pendentes or pendentes < self._limite_pendentes:
                return
        self._auditar("convite.limite", dojo_id, "dojo", dojo_id)
        self._db.commit()
        raise ErroDojo("limite-convites", retry_apos=retry)

    def convites(self, dojo_id: uuid.UUID) -> list[ConviteVisto]:
        acesso = self._abrir(dojo_id, GESTAO, "convidar")
        ve_email = self._ve_email(acesso)
        consulta = select(Convite).where(Convite.dojo_id == dojo_id).order_by(Convite.criado_em.desc())
        return [
            ConviteVisto(c, c.email if ve_email or c.criado_por == self._eu.id else mascarar(c.email))
            for c in self._db.scalars(consulta)
        ]

    def _ve_email(self, acesso: Acesso) -> bool:
        return acesso.administrador or bool(self.papeis_com(acesso.papeis, "ver_email"))

    def revogar_convite(self, dojo_id: uuid.UUID, convite_id: uuid.UUID) -> None:
        """Quem convidou revoga o próprio convite mesmo sem a permissão de convidar; o gestor com ela, qualquer um."""
        acesso = self._abrir(dojo_id, CONVIDAM)
        convite = self._db.get(Convite, convite_id)
        if convite is None or convite.dojo_id != dojo_id:
            raise self._negar("nao-encontrado", dojo_id, "convite", convite_id)
        gestao = acesso.administrador or "gestor" in self.papeis_com(acesso.papeis, "convidar")
        if not gestao and convite.criado_por != self._eu.id:
            raise self._negar("sem-permissao", dojo_id, "convite", convite_id)
        if situacao_convite(convite, self._agora()) != "pendente":
            raise ErroDojo("convite-encerrado")
        convite.revogado_em = self._agora()
        self._auditar("convite.revogado", dojo_id, "convite", convite_id)

    def aceitar(self, token: str) -> MeuVinculo:
        """Só a conta com o e-mail do convite aceita (Q6). O aceite cria o vínculo já ativo."""
        resumo = tokens.resumo(token)
        dojo_id = self._db.scalar(select(func.app.dojo_do_convite(resumo)))
        if dojo_id is None:
            raise ErroDojo("convite-invalido")
        contexto.declarar_dojo(self._db, dojo_id)
        convite = self._db.scalars(select(Convite).where(Convite.token_sha256 == resumo).with_for_update()).one()
        if situacao_convite(convite, self._agora()) != "pendente":
            raise ErroDojo("convite-invalido")
        if convite.email != self._eu.email:
            raise self._negar("convite-outro-email", dojo_id, "convite", convite.id)
        agora = self._agora()
        vinculo = VinculoDojo(
            id=uuid.uuid4(),
            usuario_id=self._eu.id,
            dojo_id=dojo_id,
            papel=convite.papel,
            situacao="ativo",
            criado_em=agora,
        )
        self._inserir(vinculo)
        convite.aceito_em = agora
        convite.aceito_por = self._eu.id
        self._auditar("convite.aceito", dojo_id, "convite", convite.id)
        self._auditar("vinculo.criado", dojo_id, "vinculo", vinculo.id)
        return self._meu_vinculo(vinculo, self._db.get_one(Dojo, dojo_id).nome)

    def _meu_vinculo(self, vinculo: VinculoDojo, dojo_nome: str) -> MeuVinculo:
        return MeuVinculo(vinculo, dojo_nome, self._do_papel(vinculo.papel))

    # --- Vínculos --------------------------------------------------------------------------------------------

    def membros(self, dojo_id: uuid.UUID) -> tuple[Acesso, list[Membro]]:
        acesso = self._abrir(dojo_id, CONVIDAM, "ver_membros")
        linhas = self._db.execute(
            select(VinculoDojo, Usuario)
            .join(Usuario, Usuario.id == VinculoDojo.usuario_id)
            .where(VinculoDojo.dojo_id == dojo_id, VinculoDojo.situacao == "ativo")
            .order_by(Usuario.nome, VinculoDojo.papel)
        )
        return acesso, [Membro(vinculo, usuario) for vinculo, usuario in linhas]

    def contas(self, dojo_id: uuid.UUID, busca: str | None) -> list[ContaDoDojo]:
        """Só o gestor e o administrador. A busca é por nome."""
        ve_email = self._ve_email(self._abrir(dojo_id, GESTAO, "ver_membros"))
        consulta = (
            select(Usuario, func.array_agg(VinculoDojo.papel), func.min(VinculoDojo.criado_em))
            .join(VinculoDojo, VinculoDojo.usuario_id == Usuario.id)
            .where(VinculoDojo.dojo_id == dojo_id, VinculoDojo.situacao == "ativo")
            .group_by(Usuario.id)
            .order_by(Usuario.nome, Usuario.id)
        )
        if busca:
            consulta = consulta.where(func.lower(Usuario.nome).contains(busca.lower(), autoescape=True))
        limite_menor = nascidos_depois(self._agora().date(), self._idade_minima)
        lista = []
        for usuario, papeis, desde in self._db.execute(consulta):
            menor = usuario.data_nascimento > limite_menor
            email = usuario.email if ve_email and not menor else None
            lista.append(ContaDoDojo(usuario, menor, email, sorted(papeis), desde))
        self._auditar("dojo.contas_consultadas", dojo_id, "dojo", dojo_id)
        return lista

    def alterar_vinculo(self, dojo_id: uuid.UUID, vinculo_id: uuid.UUID, papel: str) -> MeuVinculo:
        acesso = self._abrir(dojo_id, GESTAO, "gerir_membros")
        vinculo = self._vinculo(acesso, vinculo_id)
        if vinculo.papel == papel:
            return self._meu_vinculo(vinculo, acesso.dojo.nome)
        if vinculo.usuario_id == self._eu.id:
            self._conferir_proprio_papel(acesso, papel)
        self._conferir_ultimo_gestor(vinculo)
        self._encerrar(vinculo)
        novo = VinculoDojo(
            id=uuid.uuid4(),
            usuario_id=vinculo.usuario_id,
            dojo_id=dojo_id,
            papel=papel,
            situacao="ativo",
            criado_em=self._agora(),
        )
        self._inserir(novo)
        self._auditar("vinculo.papel_alterado", dojo_id, "vinculo", novo.id)
        return self._meu_vinculo(novo, acesso.dojo.nome)

    def encerrar_vinculo(self, dojo_id: uuid.UUID, vinculo_id: uuid.UUID) -> None:
        """O gestor e o administrador encerram qualquer vínculo; cada pessoa, os próprios."""
        acesso = self._abrir(dojo_id, TODOS)
        vinculo = self._vinculo(acesso, vinculo_id)
        gestao = acesso.administrador or "gestor" in self.papeis_com(acesso.papeis, "gerir_membros")
        if vinculo.usuario_id != self._eu.id and not gestao:
            raise self._negar("sem-permissao", dojo_id, "vinculo", vinculo_id)
        self._conferir_ultimo_gestor(vinculo)
        self._encerrar(vinculo)
        self._auditar("vinculo.encerrado", dojo_id, "vinculo", vinculo_id)

    def atribuir_graduacao(self, dojo_id: uuid.UUID, usuario_id: uuid.UUID, graduacao: str | None) -> Usuario:
        """Só o gestor e o administrador. Quem não é membro ativo do dojo responde `nao-encontrado`."""
        self._abrir(dojo_id, GESTAO, "gerir_membros")
        membro = self._db.scalar(
            select(VinculoDojo.id).where(
                VinculoDojo.dojo_id == dojo_id,
                VinculoDojo.usuario_id == usuario_id,
                VinculoDojo.situacao == "ativo",
            )
        )
        if membro is None:
            raise self._negar("nao-encontrado", dojo_id, "usuario", usuario_id)
        usuario = self._db.scalars(select(Usuario).where(Usuario.id == usuario_id).with_for_update()).one()
        if usuario.graduacao != graduacao:
            usuario.graduacao = graduacao
            usuario.atualizado_em = self._agora()
            self._auditar("membro.graduacao_alterada", dojo_id, "usuario", usuario_id)
        return usuario

    # --- Perfil ----------------------------------------------------------------------------------------------

    def meus_vinculos(self) -> list[MeuVinculo]:
        linhas = self._db.execute(
            select(VinculoDojo, Dojo.nome)
            .join(Dojo, Dojo.id == VinculoDojo.dojo_id)
            .where(VinculoDojo.usuario_id == self._eu.id, VinculoDojo.situacao == "ativo")
            .order_by(Dojo.nome, VinculoDojo.papel)
        )
        return [self._meu_vinculo(vinculo, nome) for vinculo, nome in linhas]
