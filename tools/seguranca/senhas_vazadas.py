"""Gera a lista de senhas vazadas do backend (F06-08a, #124; decisão U3).

Fonte: SecLists (MIT), `Passwords/Common-Credentials/xato-net-10-million-passwords-1000000.txt`, no commit
`c1c46f91759826d6a5f67871525e662a2f3817e8`. A política já recusa senhas com menos de 12 caracteres, então a
lista guarda só as de 12 a 128 depois da normalização NFKC, em `casefold`, sem repetição e em ordem.

Uso (o arquivo baixado fica numa pasta própria, fora do repositório):

    python -I tools/seguranca/senhas_vazadas.py <xato-net-10-million-passwords-1000000.txt> <saída>

Confere o SHA-256 da fonte antes de gerar e imprime o SHA-256 da saída, que vai para `identidade/senhas.py`.
"""

from __future__ import annotations

import hashlib
import sys
import unicodedata
from pathlib import Path

FONTE_SHA256 = "424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51"
MINIMO = 12
MAXIMO = 128


def gerar(fonte: Path, saida: Path) -> str:
    bruto = fonte.read_bytes()
    if hashlib.sha256(bruto).hexdigest() != FONTE_SHA256:
        raise SystemExit("a fonte não confere com o SHA-256 esperado")
    senhas = set()
    for linha in bruto.decode("utf-8").split("\n"):
        linha = linha.removesuffix("\r")
        normal = unicodedata.normalize("NFKC", linha)
        if MINIMO <= len(normal) <= MAXIMO:
            senhas.add(normal.casefold())
    conteudo = "".join(f"{s}\n" for s in sorted(senhas)).encode("utf-8")
    saida.write_bytes(conteudo)
    return hashlib.sha256(conteudo).hexdigest()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(gerar(Path(sys.argv[1]), Path(sys.argv[2])))
