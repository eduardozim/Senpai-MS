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
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import case, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.identidade import senhas, tokens, totp
from senpai_backend.identidade.config import ConfigIdentidade
from senpai_backend.identidade.email import EnviadorEmail, Mensagem
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import (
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


@dataclass(frozen=True)
class SessaoEmitida:
    token: str
    expira_em: datetime


@dataclass(frozen=True)
class ResultadoLogin:
    sessao: SessaoEmitida
    etapa: Literal["configurar_mfa", "verificar_mfa"]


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

    def _abrir_sessao(self, usuario_id: uuid.UUID, estado: str) -> SessaoEmitida:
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
        senha = senhas.validar(senha, email)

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

    def login(self, email: str, senha: str, ip: str) -> ResultadoLogin:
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

    def _falha_mfa(self, auth: Autenticacao) -> ErroIdentidade:
        auth.sessao.tentativas_mfa += 1
        self._contar(f"conta:{auth.usuario.id}")
        self._auditar("mfa_recusado", auth.usuario.id)
        codigo = "codigo-mfa-invalido"
        if auth.sessao.tentativas_mfa >= LIMITE_MFA_PRE_SESSAO:
            auth.sessao.revogada_em = self._agora()
            codigo = "muitas-tentativas"
        self._db.commit()
        return ErroIdentidade(codigo)

    def _concluir_login(self, auth: Autenticacao) -> SessaoEmitida:
        """Troca a pré-sessão por uma sessão nova: o token muda quando o privilégio muda."""
        auth.sessao.revogada_em = self._agora()
        self._zerar(f"conta:{auth.usuario.id}")
        self._auditar("login_aceito", auth.usuario.id)
        return self._abrir_sessao(auth.usuario.id, "ativa")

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
        return self._concluir_login(auth), codigos

    def verificar_mfa(self, auth: Autenticacao, codigo: str) -> SessaoEmitida:
        credencial = self._db.get_one(Credencial, auth.usuario.id)
        if credencial.mfa_ativado_em is None:
            raise ErroIdentidade("mfa-nao-configurado")
        codigo = codigo.strip()
        if totp.eh_codigo_totp(codigo):
            passo = totp.conferir(self._segredo(credencial), codigo, self._agora(), credencial.mfa_ultimo_passo)
            if passo is None:
                raise self._falha_mfa(auth)
            credencial.mfa_ultimo_passo = passo
        else:
            hmac_ = self._config.chaves.hmac(tokens.normalizar_codigo(codigo))
            linha = self._db.scalars(
                select(CodigoRecuperacao)
                .where(
                    CodigoRecuperacao.usuario_id == auth.usuario.id,
                    CodigoRecuperacao.codigo_hmac == hmac_,
                    CodigoRecuperacao.usado_em.is_(None),
                )
                .with_for_update()
            ).one_or_none()
            if linha is None:
                raise self._falha_mfa(auth)
            linha.usado_em = self._agora()
            self._auditar("codigo_recuperacao_usado", auth.usuario.id)
        return self._concluir_login(auth)

    # --- Sessões ---------------------------------------------------------------------------------------------

    def autenticar(self, token: str | None, estados: tuple[str, ...] = ("ativa",)) -> Autenticacao:
        if not token:
            raise ErroIdentidade("nao-autenticado")
        sessao = self._db.scalars(
            select(SessaoUsuario).where(SessaoUsuario.token_sha256 == tokens.resumo(token)).with_for_update()
        ).one_or_none()
        if sessao is None or sessao.revogada_em is not None or sessao.estado not in estados:
            raise ErroIdentidade("nao-autenticado")
        agora = self._agora()
        inativa = sessao.estado == "ativa" and sessao.ultimo_uso_em + self._config.inatividade <= agora
        if sessao.expira_em <= agora or inativa:
            raise ErroIdentidade("sessao-expirada")
        usuario = self._db.get_one(Usuario, sessao.usuario_id)
        if usuario.situacao != "ativa":
            raise ErroIdentidade("conta-suspensa")
        sessao.ultimo_uso_em = agora
        return Autenticacao(usuario, sessao)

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
        senha = senhas.validar(nova_senha, usuario.email)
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
        if "graduacao" in campos:
            usuario.graduacao = campos["graduacao"]
        usuario.atualizado_em = self._agora()
        self._auditar("perfil_alterado", usuario.id)
