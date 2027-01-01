"""Liga e desliga o servidor de desenvolvimento do sistema (porta 5173), o único que analisa vídeo (LG-4).

Uso: python tools/dev/analise.py ligar|parar

Chamado pelo `ligar.sh --analise` e pelo `desligar.sh`. Só encerra o Vite desta pasta do repositório: outro programa
na mesma porta fica como está.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil

PORTA = 5173
ENDERECO = f"http://localhost:{PORTA}"
RAIZ = Path(__file__).resolve().parents[2]
VITE = RAIZ / "node_modules" / "vite" / "bin" / "vite.js"


def na_porta(porta: int = PORTA) -> psutil.Process | None:
    """O programa que atende na porta, se houver."""
    for conexao in psutil.net_connections("tcp"):
        if (
            conexao.status == psutil.CONN_LISTEN
            and conexao.laddr.port == porta
            and conexao.pid
        ):
            try:
                return psutil.Process(conexao.pid)
            except psutil.NoSuchProcess:
                continue
    return None


def e_o_nosso(processo: psutil.Process) -> bool:
    """Se é o Vite desta pasta, aberto por este script ou à mão com `npm run dev`."""
    try:
        argumentos = processo.cmdline()
    except psutil.Error:
        return False
    return any(
        a.endswith("vite.js") and Path(a).resolve() == VITE for a in argumentos[1:]
    )


def responde() -> bool:
    try:
        with urllib.request.urlopen(ENDERECO, timeout=5) as resposta:
            return bool(resposta.status == 200)
    except OSError:
        return False


def ligar() -> int:
    atual = na_porta()
    if atual is not None:
        if e_o_nosso(atual):
            print(f"  Análise: {ENDERECO} (já estava ligado)")
            return 0
        print(
            f"  Análise: não ligou, porque outro programa usa a porta {PORTA}",
            file=sys.stderr,
        )
        return 1
    node = shutil.which("node")
    if node is None or not VITE.exists():
        print(
            "  Análise: não ligou; falta o Node ou o `npm ci` (manual, seção 4.2)",
            file=sys.stderr,
        )
        return 1
    # Sem janela e solto deste terminal, para continuar depois que ele fechar.
    solto = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0
    nada = subprocess.DEVNULL
    subprocess.Popen(
        [node, str(VITE)],
        cwd=RAIZ / "apps" / "frontend",
        stdin=nada,
        stdout=nada,
        stderr=nada,
        close_fds=True,
        creationflags=solto,
    )
    prazo = time.monotonic() + 60
    while time.monotonic() < prazo:
        if responde():
            print(f"  Análise: {ENDERECO}")
            return 0
        time.sleep(0.5)
    print(
        "  Análise: não respondeu em 1 minuto; para ver o erro, rode npm run dev -w apps/frontend",
        file=sys.stderr,
    )
    return 1


def parar() -> int:
    atual = na_porta()
    if atual is None:
        print("Análise (5173): já estava desligada.")
        return 0
    if not e_o_nosso(atual):
        print(f"Análise: a porta {PORTA} é de outro programa, que continua aberto.")
        return 0
    processos = [*atual.children(recursive=True), atual]
    for processo in processos:
        try:
            processo.terminate()
        except psutil.NoSuchProcess:
            pass
    _, vivos = psutil.wait_procs(processos, timeout=10)
    if vivos:
        print("Análise (5173): não desligou.", file=sys.stderr)
        return 1
    print("Análise (5173): desligada.")
    return 0


def main(argumentos: list[str]) -> int:
    acoes = {"ligar": ligar, "parar": parar}
    if len(argumentos) != 1 or argumentos[0] not in acoes:
        print("uso: analise.py ligar|parar", file=sys.stderr)
        return 2
    return acoes[argumentos[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
