"""Coletor do laboratório de IA: busca vídeos no YouTube a pedido do sistema (F09-2b-1, #299).

Roda no computador do responsável, fora do Docker. Comandos (na raiz do repositório):

    .venv-baseline\\Scripts\\python.exe tools\\coletor\\coletor.py chave      guarda a chave criada na tela
    ... coletor.py esquecer   apaga a chave deste computador
    ... coletor.py ligar      liga em segundo plano (o tools/dev/ligar.sh já faz isso)
    ... coletor.py parar      desliga (o tools/dev/desligar.sh já faz isso)
    ... coletor.py situacao   diz se há chave e se está ligado
    ... coletor.py agendada   faz uma busca agora, para o Agendador de Tarefas do Windows

A chave, o log e o controle ficam em `%LOCALAPPDATA%\\SenpAI\\coletor`. Nesta parte, nenhum vídeo é baixado.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import logging.handlers
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO

import cofre
from rodada import Parar, Rodada
from servidor import ENDERECO, ChaveRecusada, PedidoRecusado, SemServidor, Servidor
from youtube import YouTube

log = logging.getLogger("senpai.coletor")
RAIZ = Path(__file__).resolve().parents[2]
VIDEOS = RAIZ.parent / "videos-treino"
INTERVALO_S = 10.0
INTERVALO_FALHA_S = 60.0
SEM_CHAVE = 3


def pasta_padrao() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home()) / "SenpAI" / "coletor"


class Trava:
    """Uma cópia por vez. O sistema operacional solta a trava se o programa cair."""

    def __init__(self, pasta: Path) -> None:
        self._caminho = pasta / "trava"
        self._arquivo: IO[bytes] | None = None

    def pegar(self) -> bool:
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        arquivo = self._caminho.open("a+b")
        try:
            if sys.platform == "win32":
                import msvcrt

                arquivo.seek(0)
                msvcrt.locking(arquivo.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            arquivo.close()
            return False
        self._arquivo = arquivo
        return True

    def soltar(self) -> None:
        if self._arquivo is not None:
            self._arquivo.close()
            self._arquivo = None


def ligado(pasta: Path) -> bool:
    trava = Trava(pasta)
    if trava.pegar():
        trava.soltar()
        return False
    return True


class Coletor:
    def __init__(
        self,
        pasta: Path,
        videos: Path,
        endereco: str = ENDERECO,
        abrir: Callable[[str, str], Servidor] = Servidor,
        youtube: YouTube | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._pasta = pasta
        self._videos = videos
        self._endereco = endereco
        self._abrir = abrir
        self._youtube = youtube or YouTube()
        self._dormir = dormir
        self._estado = ""

    @property
    def pedido_de_parada(self) -> Path:
        return self._pasta / "parar"

    def esperar(self, segundos: float) -> None:
        """Espera em passos de até 1 s, para atender logo ao pedido de desligar."""
        while True:
            if self.pedido_de_parada.exists():
                raise Parar
            if segundos <= 0:
                return
            self._dormir(min(segundos, 1.0))
            segundos -= 1.0

    def _avisar(self, estado: str) -> None:
        """Só escreve quando muda: o laço roda a cada 10 segundos."""
        if estado != self._estado:
            self._estado = estado
            log.info(estado)

    def uma_vez(self, *, agendada: bool = False) -> float:
        """Pergunta se há busca e a faz. Devolve quanto esperar até perguntar de novo."""
        try:
            chave = cofre.ler(self._pasta)
        except cofre.ErroCofre:
            chave = None
        if chave is None:
            self._avisar("sem chave: crie uma na tela e guarde-a com o comando `chave`")
            return INTERVALO_FALHA_S
        try:
            with self._abrir(chave, self._endereco) as servidor:
                trabalho = servidor.proxima(agendada=agendada)
                self._avisar("esperando pedidos de busca")
                if trabalho is not None:
                    Rodada(servidor, self._youtube, self._videos, self.esperar).rodar(trabalho)
        except SemServidor:
            self._avisar("o sistema não respondeu; tentando de novo")
            return INTERVALO_FALHA_S
        except ChaveRecusada:
            self._avisar("a chave não vale mais: crie outra na tela e guarde-a com o comando `chave`")
            return INTERVALO_FALHA_S
        except PedidoRecusado as erro:
            self._avisar(f"o sistema recusou o pedido: {erro}")
            return INTERVALO_FALHA_S
        return INTERVALO_S

    def servir(self) -> None:
        log.info("coletor ligado")
        try:
            while True:
                self.esperar(self.uma_vez())
        except Parar:
            log.info("coletor desligado a pedido")


def _ligar_log(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    saida = logging.handlers.RotatingFileHandler(
        pasta / "coletor.log", maxBytes=1024 * 1024, backupCount=2, encoding="utf-8"
    )
    saida.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(saida)
    log.setLevel(logging.INFO)
    log.propagate = False


def _usar_certificados_do_windows() -> None:
    import truststore

    truststore.inject_into_ssl()


def comando_chave(args: argparse.Namespace) -> int:
    try:
        cofre.guardar(args.pasta, getpass.getpass("Cole a chave do coletor (ela não aparece na tela): ").strip())
    except cofre.ErroCofre as erro:
        print(f"Chave não guardada: {erro}.", file=sys.stderr)
        return 1
    print("Chave guardada, protegida pelo Windows. Se o coletor estiver desligado, rode tools/dev/ligar.sh.")
    return 0


def comando_esquecer(args: argparse.Namespace) -> int:
    print("Chave apagada deste computador." if cofre.esquecer(args.pasta) else "Não havia chave guardada.")
    print("Para ela deixar de valer, cancele-a também na tela do sistema.")
    return 0


def comando_ligar(args: argparse.Namespace) -> int:
    if not (args.pasta / cofre.ARQUIVO).exists():
        print("  Coletor: desligado, porque falta a chave (tools/coletor/README.md)")
        return SEM_CHAVE
    if ligado(args.pasta):
        print("  Coletor: já estava ligado")
        return 0
    comando = [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "servir"]
    comando += ["--pasta", str(args.pasta), "--videos", str(args.videos), "--servidor", args.servidor]
    # Sem janela e solto deste terminal, para continuar depois que ele fechar.
    solto = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0
    nada = subprocess.DEVNULL
    subprocess.Popen(comando, stdin=nada, stdout=nada, stderr=nada, close_fds=True, creationflags=solto)
    for _ in range(50):
        if ligado(args.pasta):
            print("  Coletor: ligado, esperando pedidos de busca")
            return 0
        time.sleep(0.2)
    print("  Coletor: não ligou; veja coletor.log em %LOCALAPPDATA%\\SenpAI\\coletor", file=sys.stderr)
    return 1


def comando_parar(args: argparse.Namespace) -> int:
    if not ligado(args.pasta):
        print("Coletor: já estava desligado.")
        return 0
    pedido = args.pasta / "parar"
    pedido.touch()
    # Uma consulta ao YouTube em andamento termina antes: pode levar alguns segundos.
    for _ in range(120):
        if not ligado(args.pasta):
            pedido.unlink(missing_ok=True)
            print("Coletor: desligado.")
            return 0
        time.sleep(0.5)
    print("Coletor: o pedido de desligar foi feito, mas ele ainda não terminou.", file=sys.stderr)
    return 1


def comando_situacao(args: argparse.Namespace) -> int:
    print(f"Chave: {'guardada' if (args.pasta / cofre.ARQUIVO).exists() else 'não há'}")
    print(f"Coletor: {'ligado' if ligado(args.pasta) else 'desligado'}")
    return 0


def comando_servir(args: argparse.Namespace) -> int:
    trava = Trava(args.pasta)
    # Quem confere se o coletor está ligado segura a trava por um instante: por isso, mais de uma tentativa.
    for _ in range(20):
        if trava.pegar():
            break
        time.sleep(0.1)
    else:
        return 1
    _ligar_log(args.pasta)
    try:
        _usar_certificados_do_windows()
        coletor = Coletor(args.pasta, args.videos, args.servidor)
        coletor.pedido_de_parada.unlink(missing_ok=True)
        coletor.servir()
    except Exception as erro:  # noqa: BLE001 - a última linha do log de um programa sem janela
        log.error("o coletor parou: %s", type(erro).__name__)
        return 1
    finally:
        trava.soltar()
    return 0


def comando_agendada(args: argparse.Namespace) -> int:
    """Com o coletor já ligado, só abre a busca: é ele quem a faz."""
    if not (args.pasta / cofre.ARQUIVO).exists():
        print("Falta a chave do coletor.", file=sys.stderr)
        return SEM_CHAVE
    trava = Trava(args.pasta)
    if not trava.pegar():
        try:
            with Servidor(cofre.ler(args.pasta) or "", args.servidor) as servidor:
                servidor.proxima(agendada=True)
        except (cofre.ErroCofre, SemServidor, ChaveRecusada, PedidoRecusado) as erro:
            print(f"A busca não foi pedida: {type(erro).__name__}.", file=sys.stderr)
            return 1
        return 0
    _ligar_log(args.pasta)
    try:
        _usar_certificados_do_windows()
        coletor = Coletor(args.pasta, args.videos, args.servidor)
        coletor.pedido_de_parada.unlink(missing_ok=True)
        return 0 if coletor.uma_vez(agendada=True) == INTERVALO_S else 1
    except Parar:
        return 1
    finally:
        trava.soltar()


COMANDOS: dict[str, Callable[[argparse.Namespace], int]] = {
    "chave": comando_chave,
    "esquecer": comando_esquecer,
    "ligar": comando_ligar,
    "parar": comando_parar,
    "situacao": comando_situacao,
    "servir": comando_servir,
    "agendada": comando_agendada,
}


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(description="Coletor do laboratório de IA (busca de vídeos)")
    analisador.add_argument("comando", choices=COMANDOS)
    analisador.add_argument("--pasta", type=Path, default=pasta_padrao(), help="onde ficam a chave e o log")
    analisador.add_argument("--videos", type=Path, default=VIDEOS, help="onde ficam os arquivos baixados")
    analisador.add_argument("--servidor", default=ENDERECO, help="endereço do sistema, neste computador")
    args = analisador.parse_args(argv)
    return COMANDOS[args.comando](args)


if __name__ == "__main__":
    sys.exit(main())
