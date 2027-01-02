"""Consulta e fecha o Docker Desktop pelos processos do Windows, sem falar com ele: responde mesmo com ele travado.

Uso: python tools/dev/docker_desktop.py idade|fechar

- idade: há quantos segundos o Docker Desktop está aberto; sai com 1 se estiver fechado (LG-5 e LG-8).
- fechar: encerra o Docker Desktop e os comandos presos nele (LG-7). Não apaga nada: os volumes ficam.

Chamado pelo `ligar.sh` e pelo `desligar.sh`.
"""

from __future__ import annotations

import sys
import time

import psutil

SERVICO = "com.docker.backend.exe"
# O resto cai junto, mas pode ficar preso quando o serviço trava.
PROGRAMAS = {
    SERVICO,
    "com.docker.build.exe",
    "docker desktop.exe",
    "docker-agent.exe",
    "docker-desktop.exe",
    "docker.exe",
}


def processos(nomes: set[str]) -> list[psutil.Process]:
    return [
        p
        for p in psutil.process_iter(["name", "create_time"])
        if (p.info["name"] or "").lower() in nomes
    ]


def idade() -> int:
    inicios = [p.info["create_time"] for p in processos({SERVICO})]
    if not inicios:
        return 1
    print(max(0, int(time.time() - min(inicios))))
    return 0


def fechar() -> int:
    alvos = processos(PROGRAMAS)
    for processo in alvos:
        try:
            processo.kill()
        except psutil.Error:
            continue
    _, vivos = psutil.wait_procs(alvos, timeout=20)
    if vivos:
        print(
            "o Docker Desktop não fechou: encerre-o no Gerenciador de Tarefas",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    acoes = {"idade": idade, "fechar": fechar}
    if len(sys.argv) != 2 or sys.argv[1] not in acoes:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(acoes[sys.argv[1]]())
