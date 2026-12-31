"""Casos de uso da identidade (F06-03, #108; decisões N1, N8 e P2 a P7).

- **Transação:** a API abre uma sessão do banco por requisição e faz o commit no fim. Quando uma falha precisa
  ficar gravada (contador de tentativas, pré-sessão revogada, auditoria da recusa), o serviço faz o commit antes
  de levantar o erro.
- **Enumeração:** cadastro e recuperação respondem igual com ou sem conta; o login dá o mesmo erro para e-mail
  desconhecido e senha errada, gastando o mesmo tempo.
- **Auditoria:** cada evento vira uma linha em `app.auditoria`, só com o ID do usuário; nunca e-mail, IP, senha,
  token ou código.
- **Menor de idade** (F06-07c1, #118; T7): o cadastro exige o e-mail do responsável. Depois que o menor confirma o
  próprio e-mail, a conta fica `pendente_responsavel` e o responsável recebe o link de confirmação; até ele confirmar,
  o login responde `aguardando-responsavel` (e reenvia o link vencido). Quando o menor atinge a idade mínima, o
  vínculo com o responsável termina no login seguinte.
- **Exclusão da conta** (F06-07c2, #118; T10): exige a senha e o MFA de novo. A conta fica `exclusao_pendente` na hora,
  com as sessões encerradas, e a tarefa de exclusão só fica disponível ao trabalhador depois do prazo (7 dias). O link
  enviado por e-mail cancela e devolve a conta à situação anterior. O responsável pede pelo menor com a própria senha e
  o próprio MFA; o link vai para ele. Quem é o único gestor ativo de um dojo não pede (P2).
- **Autenticação sem lock** (#131; X1 a X3): a sessão completa é lida sem `FOR UPDATE`, e o `ultimo_uso_em` só é
  gravado se tiver mais de `INTERVALO_USO`, por um `UPDATE` que pula a linha travada por outra requisição. Assim,
  requisições da mesma sessão não esperam umas pelas outras. A inatividade conta com até `INTERVALO_USO` de folga, e
  uma revogação gravada durante uma requisição já autenticada vale a partir da seguinte. A pré-sessão do MFA continua
  com lock: ele protege o contador de tentativas e a troca pela sessão completa.
- **Reinício do MFA** (MFA-2, #164): a própria pessoa reinicia com a senha e o MFA de novo, como na exclusão; a regra
  comum fica em `mfa.py`.
- **Validade do MFA** (#316): num navegador que conferiu o código há pouco, o login pede só a senha e abre a sessão
  completa. A regra fica em `navegador.py`. Exclusão, reinício do MFA e registro de celular continuam pedindo o código.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import case, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from senpai_backend import auditoria
from senpai_backend.dojos import contexto
from senpai_backend.identidade import celulares, mfa, navegador, senhas, tokens, totp
from senpai_backend.identidade.config import ConfigIdentidade
from senpai_backend.identidade.email import EnviadorEmail, Mensagem
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.models.dominio import Tarefa, Usuario
from senpai_backend.models.identidade import (
    CelularConfiavel,
    CodigoRecuperacao,
    Credencial,
    LimiteTentativa,
    Responsavel,
    SessaoUsuario,
    TokenUsoUnico,
)
from senpai_backend.privacidade import tutela

EMAIL_MAXIMO = 254
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

# Limites de tentativas (decisão P4): (máximo, janela).
JANELA = timedelta(minutes=15)
LIMITE_CONTA = 5
LIMITE_IP_LOGIN = 20
LIMITE_IP_EMAIL = 10
LIMITE_MFA_PRE_SESSAO = 5

# Registro de uso da sessão completa (#131, X2).
INTERVALO_USO = timedelta(seconds=60)


@dataclass(frozen=True)
class SessaoEmitida:
    token: str
    expira_em: datetime


@dataclass(frozen=True)
class ResultadoLogin:
    sessao: SessaoEmitida
    etapa: Literal["configurar_mfa", "verificar_mfa", "concluido"]


@dataclass(frozen=True)
class Autenticacao:
    usuario: Usuario
    sessao: SessaoUsuario


def normalizar_email(email: str) -> str:
    normal = email.strip().lower()
    if len(normal) > EMAIL_MAXIMO or _EMAIL.fullmatch(normal) is None:
        raise ErroIdentidade("email-invalido")
    return normal


def idade(nascimento: date, hoje: date) -> int:
    return hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))


def nascidos_depois(hoje: date, idade_minima: int) -> date:
    """O limite da menoridade: quem nasceu depois desta data tem menos que a idade mínima (a mesma conta de `idade`)."""
    ano = hoje.year - idade_minima
    try:
        return hoje.replace(year=ano)
    except ValueError:  # 29 de fevereiro num ano que não é bissexto
        return date(ano, 2, 28)


class Identidade:
    def __init__(
        self,
        db: Session,
        config: ConfigIdentidade,
        email: EnviadorEmail,
        agora: Callable[[], datetime],
    ) -> None:
        self._db = db
        self._config = config
        self._email = email
        self._agora = agora

    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _auditar(self, acao: str, usuario_id: uuid.UUID | None) -> None:
        auditoria.registrar(self._db, f"identidade.{acao}", ator_id=usuario_id, alvo_tipo="usuario", alvo_id=usuario_id)

    def _chave_ip(self, prefixo: str, ip: str) -> str:
        return f"{prefixo}:{self._config.chaves.hmac(ip)}"

    def _conferir_limite(self, chave: str, maximo: int) -> None:
        linha = self._db.get(LimiteTentativa, chave)
        if linha is None or linha.contagem < maximo:
            return
        fim = linha.janela_inicio + JANELA
        restante = (fim - self._agora()).total_seconds()
        if restante > 0:
            raise ErroIdentidade("muitas-tentativas", retry_apos=int(restante) + 1)

    def _contar(self, chave: str) -> None:
        agora = self._agora()
        reinicia = LimiteTentativa.janela_inicio <= agora - JANELA
        comando = insert(LimiteTentativa).values(chave=chave, janela_inicio=agora, contagem=1)
        comando = comando.on_conflict_do_update(
            index_elements=[LimiteTentativa.chave],
            set_={
                "contagem": case((reinicia, 1), else_=LimiteTentativa.contagem + 1),
                "janela_inicio": case((reinicia, agora), else_=LimiteTentativa.janela_inicio),
            },
        )
        self._db.execute(comando)

    def _zerar(self, chave: str) -> None:
        linha = self._db.get(LimiteTentativa, chave)
        if linha is not None:
            self._db.delete(linha)

    def _emitir_token(self, usuario_id: uuid.UUID, finalidade: str, validade: timedelta) -> str:
        token, resumo = tokens.novo()
        self._db.add(
            TokenUsoUnico(
                usuario_id=usuario_id,
                finalidade=finalidade,
                token_sha256=resumo,
                expira_em=self._agora() + validade,
            )
        )
        return token

    def _usar_token(self, token: str, finalidade: str) -> TokenUsoUnico:
        linha = self._db.scalars(
            select(TokenUsoUnico)
            .where(TokenUsoUnico.token_sha256 == tokens.resumo(token), TokenUsoUnico.finalidade == finalidade)
            .with_for_update()
        ).one_or_none()
        if linha is None or linha.usado_em is not None or linha.expira_em <= self._agora():
            raise ErroIdentidade("token-invalido")
        linha.usado_em = self._agora()
        return linha

    def _abrir_sessao(
        self, usuario_id: uuid.UUID, estado: str, fator: str | None = None, celular_id: uuid.UUID | None = None
    ) -> SessaoEmitida:
        agora = self._agora()
        duracao = self._config.pre_sessao if estado == "pendente_mfa" else self._config.duracao_maxima
        token, resumo = tokens.novo()
        expira = agora + duracao
        self._db.add(
            SessaoUsuario(
                usuario_id=usuario_id,
                token_sha256=resumo,
                estado=estado,
                criada_em=agora,
                ultimo_uso_em=agora,
                expira_em=expira,
                fator=fator,
                celular_id=celular_id,
            )
        )
        return SessaoEmitida(token, expira)

    def _revogar_todas(self, usuario_id: uuid.UUID) -> None:
        self._db.execute(
            update(SessaoUsuario)
            .where(SessaoUsuario.usuario_id == usuario_id, SessaoUsuario.revogada_em.is_(None))
            .values(revogada_em=self._agora())
        )

    def _enviar(self, para: str, assunto: str, corpo: str) -> None:
        self._email.enviar(Mensagem(para=para, assunto=assunto, corpo=corpo))

    def _por_email(self, email: str) -> Usuario | None:
        return self._db.scalars(select(Usuario).where(Usuario.email == email)).one_or_none()

    # --- Cadastro e confirmação ------------------------------------------------------------------------------

    def cadastrar(
        self, email: str, nome: str, senha: str, nascimento: date, ip: str, responsavel_email: str | None = None
    ) -> None:
        """Sempre termina igual, com ou sem conta.

        Menor de idade sem o e-mail do responsável é recusado sem gravar nada (P7). Com ele, a conta nova guarda o
        pedido ao responsável (T7); para adultos, o campo é ignorado.
        """
        hoje = self._agora().date()
        if nascimento > hoje or idade(nascimento, hoje) > 130:
            raise ErroIdentidade("data-nascimento-invalida")
        responsavel: str | None = None
        if idade(nascimento, hoje) < self._config.idade_minima:
            if responsavel_email is None:
                raise ErroIdentidade("menor-requer-responsavel")
            responsavel = normalizar_email(responsavel_email)
        email = normalizar_email(email)
        if responsavel == email:
            raise ErroIdentidade("responsavel-invalido")
        senha = senhas.validar(senha, email, self._config.senhas_vazadas)

        chave_ip = self._chave_ip("ip-email", ip)
        self._conferir_limite(chave_ip, LIMITE_IP_EMAIL)
        self._contar(chave_ip)

        # O hash é calculado nos dois caminhos, para o tempo da resposta não revelar a conta.
        hash_ = senhas.gerar_hash(senha)
        existente = self._por_email(email)
        if existente is None:
            usuario = Usuario(email=email, nome=nome, data_nascimento=nascimento)
            self._db.add(usuario)
            self._db.flush()
            self._db.add(Credencial(usuario_id=usuario.id, senha_hash=hash_))
            if responsavel is not None:
                self._db.add(Responsavel(menor_id=usuario.id, email=responsavel))
            self._auditar("cadastro", usuario.id)
            self._enviar_confirmacao(usuario)
        elif existente.email_confirmado_em is None:
            self._enviar_confirmacao(existente)
        else:
            self._enviar(
                existente.email,
                "SenpAI: tentativa de cadastro com o seu e-mail",
                "Alguém tentou criar uma conta no SenpAI com este e-mail, que já tem conta.\n"
                "Se foi você e esqueceu a senha, use a recuperação de senha. Se não foi, ignore esta mensagem.\n",
            )

    def _enviar_confirmacao(self, usuario: Usuario) -> None:
        token = self._emitir_token(usuario.id, "confirmacao_email", self._config.validade_confirmacao)
        self._enviar(
            usuario.email,
            "SenpAI: confirme o seu e-mail",
            "Para confirmar o seu e-mail no SenpAI, abra o link abaixo (válido por 24 horas, uso único):\n\n"
            f"{self._config.app_url}/confirmar-email?token={token}\n\n"
            "Se você não criou esta conta, ignore esta mensagem.\n",
        )

    def confirmar_email(self, token: str) -> None:
        linha = self._usar_token(token, "confirmacao_email")
        usuario = self._db.get_one(Usuario, linha.usuario_id)
        if usuario.email_confirmado_em is None:
            usuario.email_confirmado_em = self._agora()
            usuario.atualizado_em = self._agora()
            if usuario.situacao == "pendente_email":
                pedido = tutela.vigente(self._db, usuario.id)
                if pedido is None:
                    usuario.situacao = "ativa"
                else:
                    usuario.situacao = "pendente_responsavel"
                    self._convidar_responsavel(pedido)
            self._auditar("email_confirmado", usuario.id)

    def _convidar_responsavel(self, pedido: Responsavel) -> None:
        """Gera o token do pedido (só o SHA-256 fica no banco) e o envia ao e-mail que o menor indicou."""
        token, resumo = tokens.novo()
        pedido.token_sha256 = resumo
        pedido.expira_em = self._agora() + self._config.validade_responsavel
        self._auditar("responsavel_convidado", pedido.menor_id)
        self._enviar(
            pedido.email,
            "SenpAI: pedido para você ser o responsável por uma conta",
            "Uma pessoa menor de idade criou uma conta no SenpAI e indicou este e-mail como o do responsável legal.\n"
            "Para confirmar, entre no SenpAI com uma conta adulta deste e-mail, com a verificação em duas etapas, e "
            "abra o link abaixo (válido por 7 dias, uso único):\n\n"
            f"{self._config.app_url}/responsavel/confirmar?token={token}\n\n"
            "Os termos de uso ainda são rascunho. Se você não reconhece este pedido, ignore esta mensagem.\n",
        )

    # --- Login e MFA -----------------------------------------------------------------------------------------

    def login(self, email: str, senha: str, ip: str, token_navegador: str | None = None) -> ResultadoLogin:
        chave_ip = self._chave_ip("ip-login", ip)
        self._conferir_limite(chave_ip, LIMITE_IP_LOGIN)
        try:
            email = normalizar_email(email)
        except ErroIdentidade:
            email = ""
        usuario = self._por_email(email) if email else None
        if usuario is not None:
            self._conferir_limite(f"conta:{usuario.id}", LIMITE_CONTA)

        credencial = self._db.get(Credencial, usuario.id) if usuario is not None else None
        if usuario is None or credencial is None or not senhas.conferir(credencial.senha_hash, senha):
            if usuario is None or credencial is None:
                senhas.conferir_ficticio(senha)
            self._contar(chave_ip)
            if usuario is not None:
                self._contar(f"conta:{usuario.id}")
            self._auditar("login_recusado", usuario.id if usuario is not None else None)
            self._db.commit()
            raise ErroIdentidade("credenciais-invalidas")

        agora = self._agora()
        if idade(usuario.data_nascimento, agora.date()) >= self._config.idade_minima:
            tutela.encerrar(self._db, usuario, agora, usuario.id)
        if usuario.situacao == "exclusao_pendente":
            raise ErroIdentidade("exclusao-pendente")
        if usuario.situacao in ("suspensa", "suspensa_responsavel"):
            raise ErroIdentidade("conta-suspensa")
        if usuario.email_confirmado_em is None:
            raise ErroIdentidade("email-nao-confirmado")
        if usuario.situacao == "pendente_responsavel":
            pedido = tutela.vigente(self._db, usuario.id)
            assert pedido is not None and pedido.expira_em is not None
            if pedido.expira_em <= agora:
                self._convidar_responsavel(pedido)
            self._db.commit()
            raise ErroIdentidade("aguardando-responsavel")
        if senhas.precisa_rehash(credencial.senha_hash):  # pragma: no cover - só quando o perfil do argon2 mudar
            credencial.senha_hash = senhas.gerar_hash(senha)
        if credencial.mfa_ativado_em is None and not self._config.mfa_obrigatorio:
            # MFA-1 (ADR 0010): só em ambiente local; a configuração recusa o 0 fora dele.
            self._zerar(f"conta:{usuario.id}")
            self._auditar("login_sem_mfa", usuario.id)
            return ResultadoLogin(self._abrir_sessao(usuario.id, "ativa"), "concluido")
        if credencial.mfa_ativado_em is not None and navegador.confirmado(self._db, usuario.id, token_navegador, agora):
            self._zerar(f"conta:{usuario.id}")
            self._auditar("login_navegador_confirmado", usuario.id)
            return ResultadoLogin(self._abrir_sessao(usuario.id, "ativa", "navegador"), "concluido")
        sessao = self._abrir_sessao(usuario.id, "pendente_mfa")
        if credencial.mfa_ativado_em is not None:
            return ResultadoLogin(sessao, "verificar_mfa")
        return ResultadoLogin(sessao, "configurar_mfa")

    def configurar_mfa(self, auth: Autenticacao) -> tuple[str, str]:
        """Gera um segredo novo, ainda inativo. Devolve o URI `otpauth://` e o segredo em base32."""
        credencial = self._db.get_one(Credencial, auth.usuario.id)
        if credencial.mfa_ativado_em is not None:
            raise ErroIdentidade("mfa-ja-ativo")
        segredo = totp.novo_segredo()
        credencial.mfa_segredo_cifrado = self._config.chaves.cifrar(segredo.encode("ascii"), auth.usuario.id.bytes)
        credencial.mfa_ultimo_passo = None
        return totp.uri(segredo, auth.usuario.email), segredo

    def _segredo(self, credencial: Credencial) -> str:
        assert credencial.mfa_segredo_cifrado is not None
        return self._config.chaves.decifrar(credencial.mfa_segredo_cifrado, credencial.usuario_id.bytes).decode()

    def _falha_mfa(
        self, auth: Autenticacao, codigo: str = "codigo-mfa-invalido", acao: str = "mfa_recusado"
    ) -> ErroIdentidade:
        auth.sessao.tentativas_mfa += 1
        self._contar(f"conta:{auth.usuario.id}")
        self._auditar(acao, auth.usuario.id)
        if auth.sessao.tentativas_mfa >= LIMITE_MFA_PRE_SESSAO:
            auth.sessao.revogada_em = self._agora()
            codigo = "muitas-tentativas"
        self._db.commit()
        return ErroIdentidade(codigo)

    def _concluir_login(self, auth: Autenticacao, fator: str, celular_id: uuid.UUID | None = None) -> SessaoEmitida:
        """Troca a pré-sessão por uma sessão nova: o token muda quando o privilégio muda."""
        auth.sessao.revogada_em = self._agora()
        self._zerar(f"conta:{auth.usuario.id}")
        self._auditar("login_aceito", auth.usuario.id)
        return self._abrir_sessao(auth.usuario.id, "ativa", fator, celular_id)

    def ativar_mfa(self, auth: Autenticacao, codigo: str) -> tuple[SessaoEmitida, list[str]]:
        credencial = self._db.get_one(Credencial, auth.usuario.id)
        if credencial.mfa_ativado_em is not None:
            raise ErroIdentidade("mfa-ja-ativo")
        if credencial.mfa_segredo_cifrado is None:
            raise ErroIdentidade("mfa-nao-configurado")
        passo = totp.conferir(self._segredo(credencial), codigo.strip(), self._agora(), None)
        if passo is None:
            raise self._falha_mfa(auth)
        credencial.mfa_ativado_em = self._agora()
        credencial.mfa_ultimo_passo = passo
        codigos = tokens.novos_codigos()
        for texto in codigos:
            hmac_ = self._config.chaves.hmac(tokens.normalizar_codigo(texto))
            self._db.add(CodigoRecuperacao(usuario_id=auth.usuario.id, codigo_hmac=hmac_))
        self._auditar("mfa_ativado", auth.usuario.id)
        return self._concluir_login(auth, "codigo"), codigos

    def _segundo_fator(self, credencial: Credencial, codigo: str) -> bool:
        """Confere o código TOTP ou um código de recuperação e o gasta. False se não confere.

        Só com o MFA ativado (#204): sem ele, nem o segredo pendente de um `/mfa/configurar` vale, e a falta de segredo
        não vira erro interno. Isso só acontece com `SENPAI_MFA_OBRIGATORIO=0` (MFA-1), em ambiente local.
        """
        if credencial.mfa_ativado_em is None:
            return False
        codigo = codigo.strip()
        if totp.eh_codigo_totp(codigo):
            passo = totp.conferir(self._segredo(credencial), codigo, self._agora(), credencial.mfa_ultimo_passo)
            if passo is None:
                return False
            credencial.mfa_ultimo_passo = passo
            return True
        hmac_ = self._config.chaves.hmac(tokens.normalizar_codigo(codigo))
        linha = self._db.scalars(
            select(CodigoRecuperacao)
            .where(
                CodigoRecuperacao.usuario_id == credencial.usuario_id,
                CodigoRecuperacao.codigo_hmac == hmac_,
                CodigoRecuperacao.usado_em.is_(None),
            )
            .with_for_update()
        ).one_or_none()
        if linha is None:
            return False
        linha.usado_em = self._agora()
        self._auditar("codigo_recuperacao_usado", credencial.usuario_id)
        return True

    def verificar_mfa(self, auth: Autenticacao, codigo: str) -> SessaoEmitida:
        credencial = self._db.get_one(Credencial, auth.usuario.id)
        if credencial.mfa_ativado_em is None:
            raise ErroIdentidade("mfa-nao-configurado")
        if not self._segundo_fator(credencial, codigo):
            raise self._falha_mfa(auth)
        return self._concluir_login(auth, "codigo" if totp.eh_codigo_totp(codigo.strip()) else "recuperacao")

    # --- Validade do MFA (#316) ------------------------------------------------------------------------------

    def validade_mfa_h(self) -> int:
        return navegador.ajuste(self._db).validade_mfa_h

    def lembrar_navegador(self, auth: Autenticacao, codigo: str, lembrar: bool, anterior: str | None) -> str | None:
        """Depois do código aceito. Devolve o token do navegador, ou None se o próximo login deve pedir o código."""
        agora = self._agora()
        if anterior is not None:
            navegador.encerrar(self._db, auth.usuario.id, anterior, agora)
        if not lembrar or not totp.eh_codigo_totp(codigo.strip()) or self.validade_mfa_h() == 0:
            return None
        return navegador.confirmar(self._db, auth.usuario.id, agora)

    def confirmar_identidade(self, auth: Autenticacao, senha: str, codigo: str) -> None:
        """Senha e código de novo, para uma mudança que mexe na segurança de todos (MV5)."""
        self._exigir_mfa(auth)
        self._reautenticar(auth, senha, codigo)

    # --- Celular confiável (#287) ----------------------------------------------------------------------------

    def _exigir_mfa(self, auth: Autenticacao) -> None:
        if not self.mfa_ativo(auth.usuario):
            raise ErroIdentidade("mfa-nao-configurado")

    def registrar_celular(
        self, auth: Autenticacao, nome: str, chave_publica: str, assinatura: str, substitui_id: uuid.UUID | None
    ) -> CelularConfiavel:
        """Só na sessão aberta com o código do autenticador há pouco. A mesma chave de novo devolve o que já existe."""
        agora = self._agora()
        if auth.sessao.fator != "codigo" or agora - auth.sessao.criada_em > celulares.JANELA_REGISTRO:
            raise ErroIdentidade("confirmacao-antiga")
        chave = celulares.ler_chave(chave_publica)
        texto = celulares.texto_registrar(auth.sessao.token_sha256, chave_publica)
        if chave is None or not celulares.conferir(chave, assinatura, texto):
            raise ErroIdentidade("entrada-invalida")
        # Um registro por vez na conta: o limite não passa com dois pedidos juntos.
        self._db.get_one(Credencial, auth.usuario.id, with_for_update=True)
        meus = celulares.validos(self._db, auth.usuario.id, agora)
        igual = next((c for c in meus if c.chave_publica == chave), None)
        anterior = next((c for c in meus if c.id == substitui_id and c is not igual), None)
        if anterior is not None:
            self._remover_celular(auth, anterior, agora)
        if igual is None:
            if len(meus) - (anterior is not None) >= celulares.MAXIMO:
                raise ErroIdentidade("limite-de-celulares")
            igual = CelularConfiavel(
                id=uuid.uuid4(),
                usuario_id=auth.usuario.id,
                nome=nome,
                chave_publica=chave,
                criado_em=agora,
                expira_em=agora + celulares.VALIDADE,
            )
            self._db.add(igual)
            self._db.flush()
            self._auditar("celular_registrado", auth.usuario.id)
            self._email.enviar(celulares.aviso(auth.usuario, igual, self._config.app_url))
        auth.sessao.celular_id = igual.id
        return igual

    def celulares(self, auth: Autenticacao) -> list[CelularConfiavel]:
        return celulares.validos(self._db, auth.usuario.id, self._agora())

    def _remover_celular(self, auth: Autenticacao, celular: CelularConfiavel, agora: datetime) -> None:
        """Encerra também as outras sessões ligadas ao celular; a que fez o pedido continua."""
        celular.removido_em = agora
        self._db.flush()
        self._db.execute(
            update(SessaoUsuario)
            .where(
                SessaoUsuario.celular_id == celular.id,
                SessaoUsuario.estado == "ativa",
                SessaoUsuario.id != auth.sessao.id,
                SessaoUsuario.revogada_em.is_(None),
            )
            .values(revogada_em=agora)
        )
        self._auditar("celular_removido", auth.usuario.id)

    def remover_celular(self, auth: Autenticacao, celular_id: uuid.UUID) -> None:
        agora = self._agora()
        celular = celulares.valido(self._db, auth.usuario.id, celular_id, agora, travar=True)
        if celular is None:
            raise ErroIdentidade("celular-nao-encontrado")
        self._remover_celular(auth, celular, agora)

    def desafiar_celular(self, auth: Autenticacao, celular_id: uuid.UUID) -> tuple[str, datetime]:
        """Um desafio novo na pré-sessão; o anterior deixa de valer."""
        self._exigir_mfa(auth)
        agora = self._agora()
        if celulares.valido(self._db, auth.usuario.id, celular_id, agora) is None:
            raise ErroIdentidade("celular-nao-encontrado")
        desafio = secrets.token_urlsafe(32)
        expira = agora + celulares.VALIDADE_DESAFIO
        auth.sessao.celular_id = celular_id
        auth.sessao.desafio = desafio
        auth.sessao.desafio_expira_em = expira
        return desafio, expira

    def verificar_celular(self, auth: Autenticacao, celular_id: uuid.UUID, assinatura: str) -> SessaoEmitida:
        """Confere a assinatura do desafio. Ele é gasto em qualquer resposta; só a assinatura errada conta."""
        self._exigir_mfa(auth)
        agora = self._agora()
        sessao = auth.sessao
        desafio, expira, esperado = sessao.desafio, sessao.desafio_expira_em, sessao.celular_id
        sessao.desafio = sessao.desafio_expira_em = sessao.celular_id = None
        if desafio is None or expira is None or expira <= agora:
            self._db.commit()
            raise ErroIdentidade("desafio-vencido")
        if celular_id != esperado:
            raise self._falha_mfa(auth, "assinatura-invalida", "celular_recusado")
        # Travado até o fim: uma remoção que chega depois espera e encerra também a sessão que nasce aqui.
        celular = celulares.valido(self._db, auth.usuario.id, celular_id, agora, travar=True)
        if celular is None:
            self._db.commit()
            raise ErroIdentidade("celular-nao-encontrado")
        if not celulares.conferir(celular.chave_publica, assinatura, celulares.texto_entrar(celular.id, desafio)):
            raise self._falha_mfa(auth, "assinatura-invalida", "celular_recusado")
        celular.ultimo_uso_em = agora
        self._auditar("celular_aceito", auth.usuario.id)
        return self._concluir_login(auth, "celular", celular.id)

    # --- Sessões ---------------------------------------------------------------------------------------------

    def autenticar(self, token: str | None, estados: tuple[str, ...] = ("ativa",)) -> Autenticacao:
        if not token:
            raise ErroIdentidade("nao-autenticado")
        consulta = select(SessaoUsuario).where(SessaoUsuario.token_sha256 == tokens.resumo(token))
        travar = "pendente_mfa" in estados
        if travar:
            consulta = consulta.with_for_update()
        sessao = self._db.scalars(consulta).one_or_none()
        if sessao is None or sessao.revogada_em is not None or sessao.estado not in estados:
            raise ErroIdentidade("nao-autenticado")
        agora = self._agora()
        inativa = sessao.estado == "ativa" and sessao.ultimo_uso_em + self._config.inatividade <= agora
        if sessao.expira_em <= agora or inativa:
            raise ErroIdentidade("sessao-expirada")
        usuario = self._db.get_one(Usuario, sessao.usuario_id)
        if usuario.situacao != "ativa":
            raise ErroIdentidade("conta-suspensa")
        if travar:
            sessao.ultimo_uso_em = agora
        elif agora - sessao.ultimo_uso_em >= INTERVALO_USO:
            self._registrar_uso(sessao, agora)
        return Autenticacao(usuario, sessao)

    def _registrar_uso(self, sessao: SessaoUsuario, agora: datetime) -> None:
        """Grava o uso sem esperar: se outra requisição trava a linha, ela já está registrando (X2)."""
        livre = (
            select(SessaoUsuario.id)
            .where(SessaoUsuario.id == sessao.id, SessaoUsuario.ultimo_uso_em <= agora - INTERVALO_USO)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        gravada = self._db.execute(
            update(SessaoUsuario)
            .where(SessaoUsuario.id == livre)
            .values(ultimo_uso_em=agora)
            .returning(SessaoUsuario.id)
            .execution_options(synchronize_session=False)
        ).first()
        if gravada is not None:
            set_committed_value(sessao, "ultimo_uso_em", agora)

    def sessoes(self, auth: Autenticacao) -> list[SessaoUsuario]:
        agora = self._agora()
        return list(
            self._db.scalars(
                select(SessaoUsuario)
                .where(
                    SessaoUsuario.usuario_id == auth.usuario.id,
                    SessaoUsuario.estado == "ativa",
                    SessaoUsuario.revogada_em.is_(None),
                    SessaoUsuario.expira_em > agora,
                    SessaoUsuario.ultimo_uso_em > agora - self._config.inatividade,
                )
                .order_by(SessaoUsuario.criada_em)
            )
        )

    def revogar(self, auth: Autenticacao, sessao_id: uuid.UUID) -> None:
        sessao = self._db.get(SessaoUsuario, sessao_id)
        if sessao is None or sessao.usuario_id != auth.usuario.id or sessao.revogada_em is not None:
            raise ErroIdentidade("sessao-nao-encontrada")
        sessao.revogada_em = self._agora()
        self._auditar("sessao_revogada", auth.usuario.id)

    def logout(self, auth: Autenticacao) -> None:
        auth.sessao.revogada_em = self._agora()
        self._auditar("logout", auth.usuario.id)

    # --- Recuperação de senha --------------------------------------------------------------------------------

    def solicitar_recuperacao(self, email: str, ip: str) -> None:
        """Sempre termina igual, com ou sem conta."""
        chave_ip = self._chave_ip("ip-email", ip)
        self._conferir_limite(chave_ip, LIMITE_IP_EMAIL)
        self._contar(chave_ip)
        try:
            email = normalizar_email(email)
        except ErroIdentidade:
            return
        usuario = self._por_email(email)
        if usuario is None or usuario.email_confirmado_em is None:
            return
        token = self._emitir_token(usuario.id, "recuperacao", self._config.validade_recuperacao)
        self._auditar("recuperacao_solicitada", usuario.id)
        self._enviar(
            usuario.email,
            "SenpAI: redefinição de senha",
            "Para redefinir a sua senha no SenpAI, abra o link abaixo (válido por 30 minutos, uso único):\n\n"
            f"{self._config.app_url}/recuperar-senha?token={token}\n\n"
            "O MFA continua valendo no próximo login. Se você não pediu, ignore esta mensagem.\n",
        )

    def concluir_recuperacao(self, token: str, nova_senha: str) -> None:
        linha = self._usar_token(token, "recuperacao")
        usuario = self._db.get_one(Usuario, linha.usuario_id)
        senha = senhas.validar(nova_senha, usuario.email, self._config.senhas_vazadas)
        credencial = self._db.get_one(Credencial, usuario.id)
        credencial.senha_hash = senhas.gerar_hash(senha)
        credencial.senha_alterada_em = self._agora()
        self._db.execute(
            update(TokenUsoUnico)
            .where(
                TokenUsoUnico.usuario_id == usuario.id,
                TokenUsoUnico.finalidade == "recuperacao",
                TokenUsoUnico.usado_em.is_(None),
            )
            .values(usado_em=self._agora())
        )
        celulares.remover_todos(self._db, usuario.id, self._agora())
        navegador.encerrar_todos(self._db, usuario.id, self._agora())
        self._revogar_todas(usuario.id)
        self._zerar(f"conta:{usuario.id}")
        self._auditar("senha_redefinida", usuario.id)

    # --- Perfil ----------------------------------------------------------------------------------------------

    def mfa_ativo(self, usuario: Usuario) -> bool:
        return self._db.get_one(Credencial, usuario.id).mfa_ativado_em is not None

    def alterar_perfil(self, auth: Autenticacao, campos: dict[str, str | None]) -> None:
        usuario = auth.usuario
        if "nome" in campos and campos["nome"] is not None:
            usuario.nome = campos["nome"]
        usuario.atualizado_em = self._agora()
        self._auditar("perfil_alterado", usuario.id)

    def reiniciar_mfa(self, auth: Autenticacao, senha: str, codigo: str) -> None:
        """A própria pessoa reinicia o MFA (MFA-2, #164): senha e código de novo; as sessões terminam."""
        if not self.mfa_ativo(auth.usuario):
            raise ErroIdentidade("mfa-nao-configurado")
        self._reautenticar(auth, senha, codigo)
        mfa.reiniciar(self._db, auth.usuario, self._agora())
        self._auditar("mfa_reiniciado", auth.usuario.id)
        self._email.enviar(mfa.aviso(auth.usuario, self._config.app_url))

    # --- Exclusão da conta (F06-07c2, #118; T10) -------------------------------------------------------------

    def _reautenticar(self, auth: Autenticacao, senha: str, codigo: str) -> None:
        """Senha e MFA de novo, com o limite de tentativas da conta. A falha é gravada antes do erro."""
        chave = f"conta:{auth.usuario.id}"
        self._conferir_limite(chave, LIMITE_CONTA)
        credencial = self._db.get_one(Credencial, auth.usuario.id)
        if not senhas.conferir(credencial.senha_hash, senha) or not self._segundo_fator(credencial, codigo):
            self._contar(chave)
            self._auditar("reautenticacao_recusada", auth.usuario.id)
            self._db.commit()
            raise ErroIdentidade("reautenticacao-invalida")
        self._zerar(chave)

    def pedir_exclusao(self, auth: Autenticacao, senha: str, codigo: str, titular: Usuario) -> datetime:
        """Agenda a exclusão do titular (a própria conta, ou a do menor, pelo responsável). Devolve quando ela roda.

        Exige o usuário declarado no RLS (`autenticado`): a tarefa da conta e `app.unico_gestor` dependem dele.
        """
        self._reautenticar(auth, senha, codigo)
        if titular.situacao in ("exclusao_pendente", "excluida"):
            raise ErroIdentidade("exclusao-em-andamento")
        if self._db.scalar(text("SELECT app.unico_gestor(:t)"), {"t": titular.id}):
            raise ErroIdentidade("ultimo-gestor")
        agora = self._agora()
        executar_em = agora + self._config.prazo_exclusao
        tarefa_id = uuid.uuid4()
        chave = f"exclusao:{tarefa_id}"
        self._db.add(
            Tarefa(
                id=tarefa_id,
                dojo_id=None,
                solicitante_id=auth.usuario.id,
                titular_id=titular.id,
                tipo="exclusao",
                situacao="pendente",
                chave_idempotencia=chave,
                pedido_sha256=hashlib.sha256(chave.encode()).hexdigest(),
                parametros={"situacao_anterior": titular.situacao},
                tentativas=0,
                max_tentativas=3,
                disponivel_em=executar_em,
                progresso=0,
                criada_em=agora,
            )
        )
        titular.situacao = "exclusao_pendente"
        titular.atualizado_em = agora
        celulares.remover_todos(self._db, titular.id, agora)
        navegador.encerrar_todos(self._db, titular.id, agora)
        self._revogar_todas(titular.id)
        token = self._emitir_token(titular.id, "cancelar_exclusao", self._config.prazo_exclusao)
        auditoria.registrar(
            self._db, "identidade.exclusao_solicitada", ator_id=auth.usuario.id, alvo_tipo="usuario", alvo_id=titular.id
        )
        propria = titular.id == auth.usuario.id
        self._enviar(
            auth.usuario.email,
            "SenpAI: exclusão de conta agendada",
            (
                "A exclusão da sua conta no SenpAI"
                if propria
                else "A exclusão da conta do menor sob sua responsabilidade"
            )
            + " foi pedida e roda em 7 dias. Até lá, a conta fica bloqueada.\n"
            "Depois, os dados são apagados e não há como recuperá-los; as cópias de segurança são descartadas no ciclo "
            "normal delas.\n\nPara cancelar, abra o link abaixo antes do prazo (uso único):\n\n"
            f"{self._config.app_url}/cancelar-exclusao?token={token}\n\n"
            "Se você não pediu, abra o link para cancelar e troque a senha.\n",
        )
        return executar_em

    def cancelar_exclusao(self, token: str) -> None:
        """Pelo link do e-mail, enquanto a tarefa não começou: a conta volta à situação anterior."""
        linha = self._usar_token(token, "cancelar_exclusao")
        contexto.declarar_usuario(self._db, linha.usuario_id)
        usuario = self._db.get_one(Usuario, linha.usuario_id, with_for_update=True)
        tarefa = self._db.scalars(
            select(Tarefa)
            .where(Tarefa.titular_id == usuario.id, Tarefa.tipo == "exclusao", Tarefa.situacao == "pendente")
            .with_for_update()
        ).one_or_none()
        if tarefa is None or usuario.situacao != "exclusao_pendente":
            raise ErroIdentidade("exclusao-em-execucao")
        agora = self._agora()
        tarefa.situacao = "cancelada"
        tarefa.cancelamento_pedido_em = agora
        tarefa.concluida_em = agora
        usuario.situacao = tarefa.parametros["situacao_anterior"]
        usuario.atualizado_em = agora
        self._auditar("exclusao_cancelada", usuario.id)
