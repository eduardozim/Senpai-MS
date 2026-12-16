"""Carga básica da API local (F06-08c, #128; decisões U9 e W1 a W8).

Mede a API do Compose local como linha de base, sem metas (U9): os números valem para o equipamento e a configuração
registrados em `ambiente.json`, não como capacidade do produto.

Cenários (W3):
- **leitura:** rotas de leitura autenticadas, misturadas, com 1, 10 e 50 conexões simultâneas; cada nível tem um
  aquecimento descartado e repetições de duração fixa (W4);
- **login:** logins seguidos, um por vez (o argon2 é caro de propósito);
- **fila:** análises da luta sintética do `ai-engine`, até 3 abertas por pessoa, com o tempo na fila e o de
  processamento lidos da própria tarefa;
- **ws:** conexões WebSocket abertas por um tempo fixo, com o tempo até a primeira mensagem.

Durante os cenários, `docker stats` é lido a cada 2 s (W5). Tudo vai para a pasta `--saida`, uma linha JSON por
requisição, sem segredos nem e-mails; os rótulos das rotas não têm IDs. As contas são sintéticas (`demo-f0608c-*`,
W6) e ficam no banco.

Pré-requisitos: a API e o trabalhador no ar, a pasta dos e-mails da API acessível (`--emails`) e, para conceder o
administrador pela linha de comando, a `SENPAI_DATABASE_URL` do dono no ambiente. Uso em `tools/carga/README.md`.
"""

from __future__ import annotations

import argparse
import asyncio
import email
import email.policy
import gzip
import json
import math
import os
import platform
import random
import re
import secrets
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

RAIZ = Path(__file__).resolve().parents[2]
CENAS = RAIZ / "services" / "ai-engine" / "tests"
MANIFESTO = RAIZ / "models" / "pose" / "yolo26" / "manifest.json"
PREFIXO = "demo-f0608c"
FINAIS = {"concluida", "falhou", "cancelada"}
CONTEINERES = ("senpai_api", "senpai_worker", "senpai_db")


# --- Estatística (testada em tests/test_estatistica.py) ----------------------------------------------------------


def percentil(valores: Sequence[float], p: float) -> float | None:
    """Percentil por interpolação linear entre os vizinhos (o método padrão do NumPy); `None` sem valores."""
    if not 0 <= p <= 100:
        raise ValueError("p fora de 0 a 100")
    if not valores:
        return None
    ordenados = sorted(valores)
    posicao = (len(ordenados) - 1) * p / 100
    baixo, alto = math.floor(posicao), math.ceil(posicao)
    if baixo == alto:
        return ordenados[baixo]
    return ordenados[baixo] + (ordenados[alto] - ordenados[baixo]) * (posicao - baixo)


def _arred(valor: float | None, casas: int) -> float | None:
    return None if valor is None else round(valor, casas)


def falhou(registro: dict[str, Any]) -> bool:
    """Falha é erro de transporte (status 0) ou resposta fora de 2xx e 3xx."""
    status = int(registro["status"])
    return status == 0 or status >= 400


def resumir(registros: Sequence[dict[str, Any]], duracao_s: float) -> dict[str, Any]:
    """Resumo de um grupo: quantidade, vazão, latências e falhas por status e código."""
    if duracao_s <= 0:
        raise ValueError("duração precisa ser positiva")
    latencias = [float(r["ms"]) for r in registros]
    falhas = Counter(f"{r['status']} {r.get('codigo') or ''}".strip() for r in registros if falhou(r))

    def arred(valor: float | None) -> float | None:
        return None if valor is None else round(valor, 1)

    return {
        "n": len(registros),
        "rps": round(len(registros) / duracao_s, 1),
        "p50_ms": arred(percentil(latencias, 50)),
        "p95_ms": arred(percentil(latencias, 95)),
        "p99_ms": arred(percentil(latencias, 99)),
        "max_ms": arred(max(latencias)) if latencias else None,
        "falhas": sum(falhas.values()),
        "falhas_por_status": dict(sorted(falhas.items())),
    }


def agrupar(registros: Iterable[dict[str, Any]], *chaves: str) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    grupos: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for registro in registros:
        grupos.setdefault(tuple(registro[c] for c in chaves), []).append(registro)
    return grupos


def tabela_md(cabecalho: Sequence[str], linhas: Iterable[Sequence[Any]]) -> str:
    def celula(valor: Any) -> str:
        return "—" if valor is None else str(valor)

    partes = ["| " + " | ".join(cabecalho) + " |", "| " + " | ".join("---" for _ in cabecalho) + " |"]
    partes += ["| " + " | ".join(celula(v) for v in linha) + " |" for linha in linhas]
    return "\n".join(partes)


# --- Cliente e contas ---------------------------------------------------------------------------------------------


@dataclass
class Alvo:
    base: str
    origem: str
    emails: Path

    @property
    def api(self) -> str:
        return self.base.rstrip("/") + "/api/v1"


@dataclass
class Conta:
    apelido: str
    email: str
    senha: str
    cookie: str = ""
    id: str = ""
    segredo_mfa: str = ""
    codigos: list[str] = field(default_factory=list)

    def cabecalhos(self, alvo: Alvo) -> dict[str, str]:
        cabecalhos = {"Origin": alvo.origem}
        if self.cookie:
            cabecalhos["Cookie"] = f"senpai_sessao={self.cookie}"
        return cabecalhos


class Segredos:
    """Guarda o que não pode aparecer nos logs, para a conferência; nunca imprime."""

    def __init__(self) -> None:
        self.itens: list[str] = []

    def add(self, *valores: str) -> None:
        self.itens.extend(v for v in valores if v)

    def gravar(self, caminho: Path) -> None:
        caminho.write_text("\n".join(self.itens) + "\n", encoding="utf-8")


def _cookie(resposta: Any) -> str | None:
    achado = re.search(r"senpai_sessao=([^;]*)", resposta.headers.get("set-cookie", ""))
    return achado.group(1).strip('"') if achado else None


class Preparo:
    """Contas, dojo, vínculos, consentimentos, compartilhamentos e uma análise por kendoca (síncrono)."""

    def __init__(self, alvo: Alvo, segredos: Segredos) -> None:
        import httpx

        self.alvo = alvo
        self.segredos = segredos
        self.http = httpx.Client(timeout=120)
        self.sufixo = secrets.token_hex(3)

    def chamar(self, conta: Conta | None, metodo: str, caminho: str, **kw: Any) -> Any:
        cabecalhos = (conta.cabecalhos(self.alvo) if conta else {"Origin": self.alvo.origem}) | kw.pop("headers", {})
        r = self.http.request(metodo, self.alvo.api + caminho, headers=cabecalhos, **kw)
        novo = _cookie(r)
        if conta is not None and novo is not None:
            conta.cookie = novo
            self.segredos.add(novo)
        return r

    def esperar(self, r: Any, *status: int) -> Any:
        if r.status_code not in status:
            raise SystemExit(f"preparo: {r.request.method} {r.status_code} inesperado")
        return r

    def token(self, para: str, antes: set[Path]) -> str:
        for _ in range(100):
            for arquivo in sorted(set(self.alvo.emails.glob("*.eml")) - antes, reverse=True):
                mensagem = email.message_from_bytes(arquivo.read_bytes(), policy=email.policy.default)
                if mensagem["To"] == para:
                    assert isinstance(mensagem, email.message.EmailMessage)
                    achado = re.search(r"token=([A-Za-z0-9_-]+)", mensagem.get_content())
                    if achado:
                        self.segredos.add(achado.group(1))
                        return achado.group(1)
            time.sleep(0.2)
        raise SystemExit("preparo: o e-mail não chegou à pasta de e-mails")

    def conta(self, apelido: str) -> Conta:
        import pyotp

        c = Conta(apelido, f"{PREFIXO}-{apelido}-{self.sufixo}@example.invalid", secrets.token_urlsafe(18))
        self.segredos.add(c.senha, c.email)
        antes = set(self.alvo.emails.glob("*.eml"))
        corpo = {"email": c.email, "nome": f"Carga {apelido}", "senha": c.senha, "data_nascimento": "1990-01-01"}
        self.esperar(self.chamar(c, "POST", "/auth/cadastro", json=corpo), 202)
        self.esperar(self.chamar(c, "POST", "/auth/email/confirmar", json={"token": self.token(c.email, antes)}), 200)
        self.esperar(self.chamar(c, "POST", "/auth/login", json={"email": c.email, "senha": c.senha}), 200)
        c.segredo_mfa = self.esperar(self.chamar(c, "POST", "/auth/mfa/configurar"), 200).json()["segredo"]
        r = self.chamar(c, "POST", "/auth/mfa/ativar", json={"codigo": pyotp.TOTP(c.segredo_mfa).now()})
        c.codigos = list(self.esperar(r, 200).json()["codigos"])
        self.segredos.add(c.segredo_mfa, *c.codigos)
        c.id = self.esperar(self.chamar(c, "GET", "/me"), 200).json()["id"]
        return c

    def aceitar(self, quem: Conta, dojo: str, convidado: Conta, papel: str) -> None:
        antes = set(self.alvo.emails.glob("*.eml"))
        r = self.chamar(quem, "POST", f"/dojos/{dojo}/convites", json={"email": convidado.email, "papel": papel})
        self.esperar(r, 202)
        r = self.chamar(convidado, "POST", "/convites/aceitar", json={"token": self.token(convidado.email, antes)})
        self.esperar(r, 200)


def poses_da_cena(semente: int) -> bytes:
    """Quadros da luta sintética do `ai-engine` (sem pessoa real), com o bloco do modelo dos pesos aprovados."""
    if str(CENAS) not in sys.path:
        sys.path.insert(0, str(CENAS))
    import match_scene

    pesos = json.loads(MANIFESTO.read_text(encoding="utf-8"))["exports"]["onnx"]["sha256"]
    modelo = {"name": "yolo26n-pose", "weights_sha256": pesos, "runtime": "webgpu", "precision": "fp32"}
    linhas = []
    for quadro in match_scene.random_scene(semente, complete=True).frames:
        d = quadro.to_dict()
        d["source_id"] = "carga-sintetica"
        d["model"] = modelo | {"params": {"conf": 0.25}}
        linhas.append(json.dumps(d).encode() + b"\n")
    return gzip.compress(b"".join(linhas))


POSES = {"Content-Type": "application/x-ndjson", "Content-Encoding": "gzip"}


@dataclass
class Cenario:
    alvo: Alvo
    admin: Conta
    gestor: Conta
    professor: Conta
    kendocas: list[Conta]
    dojo: str
    analises: dict[str, str]  # id do kendoca -> análise concluída
    tarefas: dict[str, str]  # id do kendoca -> tarefa concluída


def preparar(alvo: Alvo, segredos: Segredos, conceder: Sequence[str]) -> Cenario:
    p = Preparo(alvo, segredos)
    contas = [p.conta(n) for n in ("admin", "gestor", "professor", "kend1", "kend2", "kend3", "kend4")]
    admin, gestor, professor, *kendocas = contas
    print(f"preparo: {len(contas)} contas com MFA")
    comando = [*conceder, "admin", "conceder", "--email", admin.email]
    r = subprocess.run(comando, check=False, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"preparo: a concessão do administrador falhou (código {r.returncode})")
    antes = set(alvo.emails.glob("*.eml"))
    r = p.chamar(admin, "POST", "/dojos", json={"nome": f"Dojo carga {p.sufixo}", "gestor_email": gestor.email})
    dojo = p.esperar(r, 201).json()["id"]
    p.esperar(p.chamar(gestor, "POST", "/convites/aceitar", json={"token": p.token(gestor.email, antes)}), 200)
    p.aceitar(gestor, dojo, professor, "professor")
    termo = {t["chave"]: t["versao"] for t in p.esperar(p.chamar(None, "GET", "/termos"), 200).json()}["servico"]
    analises, tarefas = {}, {}
    for indice, k in enumerate(kendocas):
        p.aceitar(gestor, dojo, k, "kendoca")
        corpo = {"finalidade": "servico", "versao_termo": termo}
        p.esperar(p.chamar(k, "POST", f"/dojos/{dojo}/consentimentos", json=corpo), 201)
        corpo = {"destinatario_email": professor.email, "videos": False}
        p.esperar(p.chamar(k, "POST", f"/dojos/{dojo}/compartilhamentos", json=corpo), 201)
        sessao = p.esperar(p.chamar(k, "POST", f"/dojos/{dojo}/sessoes", json={"tipo": "luta"}), 201).json()["id"]
        r = p.chamar(
            k, "POST", f"/dojos/{dojo}/sessoes/{sessao}/poses", content=poses_da_cena(indice + 1), headers=POSES
        )
        pose = p.esperar(r, 201).json()["id"]
        cabecalho = {"Idempotency-Key": f"preparo-{uuid.uuid4()}"}
        caminho = f"/dojos/{dojo}/sessoes/{sessao}/analises"
        tarefa = p.esperar(p.chamar(k, "POST", caminho, json={"pose_id": pose}, headers=cabecalho), 202).json()["id"]
        for _ in range(600):
            situacao = p.esperar(p.chamar(k, "GET", f"/dojos/{dojo}/tarefas/{tarefa}"), 200).json()
            if situacao["situacao"] in FINAIS:
                break
            time.sleep(0.5)
        if situacao["situacao"] != "concluida":
            raise SystemExit(f"preparo: a análise do kendoca terminou {situacao['situacao']}")
        analises[k.id], tarefas[k.id] = situacao["analise_id"], tarefa
    p.esperar(p.chamar(professor, "POST", f"/dojos/{dojo}/atividades", json={"titulo": "Keiko de carga"}), 201)
    print("preparo: dojo, professor, 4 kendocas com consentimento, compartilhamento e uma análise concluída cada")
    p.http.close()
    return Cenario(alvo, admin, gestor, professor, kendocas, dojo, analises, tarefas)


# --- Amostras do docker stats ------------------------------------------------------------------------------------


class Docker:
    """Lê `docker stats` a cada `intervalo` segundos, numa thread, marcando o cenário em curso."""

    def __init__(self, comando: Sequence[str], arquivo: Path, intervalo: float = 2.0) -> None:
        self.comando = list(comando)
        self.arquivo = arquivo
        self.intervalo = intervalo
        self.rotulo = "ocioso"
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._ler, daemon=True)

    def _ler(self) -> None:
        # Vírgula, não ponto e vírgula: pelo `wsl.exe -- docker`, o comando passa por um shell.
        formato = "{{.Name}},{{.CPUPerc}},{{.MemUsage}}"
        with self.arquivo.open("a", encoding="utf-8") as saida:
            while not self._parar.is_set():
                inicio = time.time()
                try:
                    r = subprocess.run(
                        [*self.comando, "stats", "--no-stream", "--format", formato, *CONTEINERES],
                        check=False,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    for linha in r.stdout.splitlines():
                        nome, cpu, memoria = linha.split(",")
                        registro = {"t": round(inicio, 3), "cenario": self.rotulo, "nome": nome}
                        registro |= {"cpu_pct": float(cpu.rstrip("%")), "mem": memoria.split("/")[0].strip()}
                        saida.write(json.dumps(registro) + "\n")
                except (subprocess.SubprocessError, ValueError, OSError):
                    saida.write(json.dumps({"t": round(inicio, 3), "cenario": self.rotulo, "erro": "docker"}) + "\n")
                saida.flush()
                self._parar.wait(max(0.0, self.intervalo - (time.time() - inicio)))

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._parar.set()
        self._thread.join(timeout=40)


# --- Cenários ------------------------------------------------------------------------------------------------------


def _codigo(resposta: Any) -> str | None:
    if resposta.headers.get("content-type") == "application/problem+json":
        try:
            codigo: str = resposta.json().get("codigo")
            return codigo
        except ValueError:
            return None
    return None


def rotas_de_leitura(c: Cenario) -> list[tuple[Conta, str, str]]:
    """(conta, rótulo sem IDs, caminho) da mistura de leitura."""
    d = c.dojo
    rotas: list[tuple[Conta, str, str]] = []
    for k in c.kendocas:
        a = c.analises[k.id]
        rotas += [
            (k, "GET /me", "/me"),
            (k, "GET /dojos/{d}/sessoes", f"/dojos/{d}/sessoes"),
            (k, "GET /dojos/{d}/historico", f"/dojos/{d}/historico"),
            (k, "GET /dojos/{d}/analises/{a}", f"/dojos/{d}/analises/{a}"),
            (k, "GET /dojos/{d}/analises/{a}/eventos", f"/dojos/{d}/analises/{a}/eventos"),
            (k, "GET /dojos/{d}/atividades", f"/dojos/{d}/atividades"),
        ]
    a = c.analises[c.kendocas[0].id]
    rotas += [
        (c.professor, "GET /dojos/{d}/analises/{a} (professor)", f"/dojos/{d}/analises/{a}"),
        (c.professor, "GET /dojos/{d}/membros", f"/dojos/{d}/membros"),
        (c.gestor, "GET /dojos/{d}/auditoria", f"/dojos/{d}/auditoria"),
        (c.admin, "GET /admin/dojos", "/admin/dojos"),
    ]
    return rotas


async def _leitura(c: Cenario, nivel: int, duracao: float, semente: int) -> list[dict[str, Any]]:
    import httpx

    rotas = rotas_de_leitura(c)
    sorteio = random.Random(semente)
    registros: list[dict[str, Any]] = []
    inicio = time.perf_counter()
    fim = inicio + duracao
    limites = httpx.Limits(max_connections=nivel, max_keepalive_connections=nivel)
    async with httpx.AsyncClient(base_url=c.alvo.api, timeout=60, limits=limites) as http:

        async def trabalhador() -> None:
            while time.perf_counter() < fim:
                conta, rotulo, caminho = sorteio.choice(rotas)
                t0 = time.perf_counter()
                try:
                    r = await http.get(caminho, headers=conta.cabecalhos(c.alvo))
                    status, codigo = r.status_code, _codigo(r)
                except httpx.HTTPError as exc:
                    status, codigo = 0, type(exc).__name__
                ms = (time.perf_counter() - t0) * 1000
                registros.append(
                    {
                        "rotulo": rotulo,
                        "status": status,
                        "codigo": codigo,
                        "ms": round(ms, 2),
                        "t": round(t0 - inicio, 3),
                    }
                )

        await asyncio.gather(*(trabalhador() for _ in range(nivel)))
    return registros


def cenario_leitura(c: Cenario, args: argparse.Namespace, saida: Path, docker: Docker) -> list[dict[str, Any]]:
    linhas = []
    with (saida / "brutos.jsonl").open("a", encoding="utf-8") as brutos:
        for nivel in args.niveis:
            docker.rotulo = f"leitura-{nivel}-aquecimento"
            asyncio.run(_leitura(c, nivel, args.aquecimento, semente=nivel))
            for repeticao in range(1, args.repeticoes + 1):
                time.sleep(args.pausa)
                docker.rotulo = f"leitura-{nivel}-r{repeticao}"
                registros = asyncio.run(_leitura(c, nivel, args.duracao, semente=nivel * 100 + repeticao))
                for r in registros:
                    r |= {"cenario": "leitura", "nivel": nivel, "repeticao": repeticao}
                    brutos.write(json.dumps(r) + "\n")
                resumo = resumir(registros, args.duracao) | {"nivel": nivel, "repeticao": repeticao}
                linhas.append(resumo)
                print(
                    f"leitura nível {nivel:>2} repetição {repeticao}: {resumo['n']} req, {resumo['rps']} req/s, "
                    f"p50 {resumo['p50_ms']} ms, p95 {resumo['p95_ms']} ms, p99 {resumo['p99_ms']} ms, "
                    f"falhas {resumo['falhas']}"
                )
            docker.rotulo = "ocioso"
    return linhas


def cenario_login(c: Cenario, args: argparse.Namespace, saida: Path, docker: Docker) -> dict[str, Any]:
    """Logins seguidos de uma conta, um por vez; cada um abre uma sessão à espera do MFA, que vence sozinha."""
    import httpx

    docker.rotulo = "login"
    registros = []
    inicio = time.perf_counter()
    with (
        httpx.Client(base_url=c.alvo.api, timeout=60) as http,
        (saida / "brutos.jsonl").open("a", encoding="utf-8") as brutos,
    ):
        for i in range(args.logins):
            t0 = time.perf_counter()
            r = http.post(
                "/auth/login",
                json={"email": c.gestor.email, "senha": c.gestor.senha},
                headers={"Origin": c.alvo.origem},
            )
            ms = (time.perf_counter() - t0) * 1000
            registro = {"rotulo": "POST /auth/login", "status": r.status_code, "codigo": _codigo(r), "ms": round(ms, 2)}
            registro |= {"t": round(t0 - inicio, 3), "cenario": "login", "nivel": 1, "repeticao": i + 1}
            registros.append(registro)
            brutos.write(json.dumps(registro) + "\n")
            http.cookies.clear()
    docker.rotulo = "ocioso"
    resumo = resumir(registros, time.perf_counter() - inicio)
    print(
        f"login: {resumo['n']} seguidos, p50 {resumo['p50_ms']} ms, p95 {resumo['p95_ms']} ms, falhas {resumo['falhas']}"
    )
    return resumo


def _instante(valor: str | None) -> float | None:
    from datetime import datetime

    return None if valor is None else datetime.fromisoformat(valor).timestamp()


async def _fila(c: Cenario, total: int, saida: Path) -> list[dict[str, Any]]:
    import httpx

    por_kendoca = math.ceil(total / len(c.kendocas))
    resultados: list[dict[str, Any]] = []
    brutos = (saida / "brutos.jsonl").open("a", encoding="utf-8")
    inicio = time.perf_counter()
    async with httpx.AsyncClient(base_url=c.alvo.api, timeout=120) as http:

        async def chamar(k: Conta, rotulo: str, metodo: str, caminho: str, **kw: Any) -> Any:
            cabecalhos = k.cabecalhos(c.alvo) | kw.pop("headers", {})
            t0 = time.perf_counter()
            r = await http.request(metodo, caminho, headers=cabecalhos, **kw)
            registro = {"rotulo": rotulo, "status": r.status_code, "codigo": _codigo(r)}
            registro |= {"ms": round((time.perf_counter() - t0) * 1000, 2), "t": round(t0 - inicio, 3)}
            registro |= {"cenario": "fila", "nivel": len(c.kendocas), "repeticao": 1}
            brutos.write(json.dumps(registro) + "\n")
            return r

        async def uma(k: Conta, semente: int, vaga: asyncio.Semaphore) -> None:
            async with vaga:
                d = c.dojo
                r = await chamar(k, "POST /dojos/{d}/sessoes", "POST", f"/dojos/{d}/sessoes", json={"tipo": "luta"})
                if r.status_code != 201:
                    resultados.append({"situacao": f"sessao recusada {r.status_code} {_codigo(r)}"})
                    return
                sessao = r.json()["id"]
                corpo = poses_da_cena(semente)
                caminho = f"/dojos/{d}/sessoes/{sessao}/poses"
                r = await chamar(k, "POST /dojos/{d}/sessoes/{s}/poses", "POST", caminho, content=corpo, headers=POSES)
                if r.status_code != 201:
                    resultados.append({"situacao": f"pose recusada {r.status_code} {_codigo(r)}"})
                    return
                pose = r.json()["id"]
                cabecalho = {"Idempotency-Key": f"carga-{uuid.uuid4()}"}
                caminho = f"/dojos/{d}/sessoes/{sessao}/analises"
                t_pedido = time.time()
                r = await chamar(
                    k,
                    "POST /dojos/{d}/sessoes/{s}/analises",
                    "POST",
                    caminho,
                    json={"pose_id": pose},
                    headers=cabecalho,
                )
                if r.status_code != 202:
                    resultados.append({"situacao": f"recusada {r.status_code} {_codigo(r)}"})
                    return
                tarefa = r.json()["id"]
                while True:
                    await asyncio.sleep(0.5)
                    r = await chamar(k, "GET /dojos/{d}/tarefas/{t}", "GET", f"/dojos/{d}/tarefas/{tarefa}")
                    corpo_tarefa = r.json()
                    if corpo_tarefa["situacao"] in FINAIS:
                        break
                t_visto = time.time()
                criada = _instante(corpo_tarefa["criada_em"])
                iniciada = _instante(corpo_tarefa["iniciada_em"])
                concluida = _instante(corpo_tarefa["concluida_em"])
                resultados.append(
                    {
                        "situacao": corpo_tarefa["situacao"],
                        "quadros": corpo_tarefa["total"],
                        "criada": criada,
                        "concluida": concluida,
                        "espera_s": None if iniciada is None or criada is None else round(iniciada - criada, 3),
                        "processamento_s": None
                        if concluida is None or iniciada is None
                        else round(concluida - iniciada, 3),
                        "visto_pelo_cliente_s": round(t_visto - t_pedido, 3),
                    }
                )

        vagas = {k.id: asyncio.Semaphore(3) for k in c.kendocas}  # o limite da fila: 3 abertas por pessoa (S3)
        pedidos = [
            (k, 100 + indice * por_kendoca + i) for indice, k in enumerate(c.kendocas) for i in range(por_kendoca)
        ]
        await asyncio.gather(*(uma(k, semente, vagas[k.id]) for k, semente in pedidos[:total]))
    brutos.close()
    return resultados


def cenario_fila(c: Cenario, args: argparse.Namespace, saida: Path, docker: Docker) -> dict[str, Any]:
    docker.rotulo = "fila"
    resultados = asyncio.run(_fila(c, args.analises, saida))
    docker.rotulo = "ocioso"
    with (saida / "fila.jsonl").open("w", encoding="utf-8") as arquivo:
        for r in resultados:
            arquivo.write(json.dumps(r) + "\n")
    concluidas = [r for r in resultados if r["situacao"] == "concluida"]
    espera = [r["espera_s"] for r in concluidas if r["espera_s"] is not None]
    processamento = [r["processamento_s"] for r in concluidas if r["processamento_s"] is not None]
    janela = None
    if concluidas:
        janela = max(r["concluida"] for r in concluidas) - min(r["criada"] for r in concluidas)
    resumo = {
        "pedidas": len(resultados),
        "situacoes": dict(Counter(r["situacao"] for r in resultados)),
        "quadros_por_analise": sorted({r["quadros"] for r in concluidas}),
        "espera_p50_s": _arred(percentil(espera, 50), 2),
        "espera_p95_s": _arred(percentil(espera, 95), 2),
        "processamento_p50_s": _arred(percentil(processamento, 50), 3),
        "processamento_p95_s": _arred(percentil(processamento, 95), 3),
        "janela_s": None if janela is None else round(janela, 1),
        "analises_por_minuto": None if not janela else round(len(concluidas) / janela * 60, 1),
    }
    print(f"fila: {json.dumps(resumo)}")
    return resumo


async def _ws(c: Cenario, conexoes: int, duracao: float) -> list[dict[str, Any]]:
    from websockets.asyncio.client import connect
    from websockets.typing import Origin

    url = c.alvo.base.replace("http", "ws", 1).rstrip("/") + "/api/v1/ws"

    async def uma(k: Conta) -> dict[str, Any]:
        t0 = time.perf_counter()
        resultado: dict[str, Any] = {"aberta": False}
        try:
            cabecalhos = {"Cookie": f"senpai_sessao={k.cookie}"}
            async with connect(url, origin=Origin(c.alvo.origem), additional_headers=cabecalhos) as ws:
                resultado["aberta"] = True
                resultado["conexao_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                t1 = time.perf_counter()
                await ws.send(json.dumps({"assinar": {"dojo_id": c.dojo, "tarefa_id": c.tarefas[k.id]}}))
                mensagem = json.loads(await asyncio.wait_for(ws.recv(), timeout=30))
                resultado["primeira_ms"] = round((time.perf_counter() - t1) * 1000, 2)
                resultado["tipo"] = mensagem.get("tipo")
                restante = duracao - (time.perf_counter() - t0)
                if restante > 0:
                    await asyncio.sleep(restante)
                await ws.ping()
                resultado["viva_no_fim"] = True
        except Exception as exc:  # noqa: BLE001 - qualquer falha da conexão conta como falha
            resultado["erro"] = type(exc).__name__
        return resultado

    contas = [c.kendocas[i % len(c.kendocas)] for i in range(conexoes)]
    return list(await asyncio.gather(*(uma(k) for k in contas)))


def cenario_ws(c: Cenario, args: argparse.Namespace, saida: Path, docker: Docker) -> list[dict[str, Any]]:
    linhas = []
    with (saida / "ws.jsonl").open("a", encoding="utf-8") as arquivo:
        for conexoes in args.ws:
            docker.rotulo = f"ws-{conexoes}"
            resultados = asyncio.run(_ws(c, conexoes, args.duracao))
            for r in resultados:
                arquivo.write(json.dumps(r | {"conexoes": conexoes}) + "\n")
            primeiras = [r["primeira_ms"] for r in resultados if "primeira_ms" in r]
            abertura = [r["conexao_ms"] for r in resultados if "conexao_ms" in r]
            linha = {
                "conexoes": conexoes,
                "abertas": sum(r["aberta"] for r in resultados),
                "vivas_no_fim": sum(bool(r.get("viva_no_fim")) for r in resultados),
                "falhas": dict(Counter(r["erro"] for r in resultados if "erro" in r)),
                "abertura_p50_ms": _arred(percentil(abertura, 50), 1),
                "abertura_p95_ms": _arred(percentil(abertura, 95), 1),
                "primeira_p50_ms": _arred(percentil(primeiras, 50), 1),
                "primeira_p95_ms": _arred(percentil(primeiras, 95), 1),
            }
            linhas.append(linha)
            print(f"ws: {json.dumps(linha)}")
            docker.rotulo = "ocioso"
            time.sleep(args.pausa)
    return linhas


# --- Ambiente e resumo ---------------------------------------------------------------------------------------------


def _saida_de(comando: Sequence[str]) -> str | None:
    try:
        r = subprocess.run(list(comando), check=False, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def ambiente(args: argparse.Namespace, docker: Sequence[str]) -> dict[str, Any]:
    import httpx

    pronto = httpx.get(args.base.rstrip("/") + "/api/v1/ready", timeout=30)
    return {
        "data": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "hardware": args.hardware,
        "sistema": platform.platform(),
        "processadores_logicos": os.cpu_count(),
        "python": platform.python_version(),
        "commit": _saida_de(["git", "-C", str(RAIZ), "rev-parse", "--short", "HEAD"]),
        "docker": _saida_de([*docker, "version", "--format", "{{.Server.Version}}"]),
        "imagem_api": _saida_de([*docker, "inspect", "--format", "{{.Image}}", "senpai_api"]),
        "api_ready": pronto.json(),
        "alvo": args.base,
        "parametros": {
            "niveis": args.niveis,
            "aquecimento_s": args.aquecimento,
            "repeticoes": args.repeticoes,
            "duracao_s": args.duracao,
            "pausa_s": args.pausa,
            "logins": args.logins,
            "analises": args.analises,
            "ws": args.ws,
            "cenarios": args.cenarios,
        },
    }


def resumo_docker(arquivo: Path) -> list[dict[str, Any]]:
    if not arquivo.exists():
        return []
    amostras = [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines() if linha]
    linhas = []
    for (cenario, nome), grupo in sorted(agrupar((a for a in amostras if "nome" in a), "cenario", "nome").items()):
        cpu = [a["cpu_pct"] for a in grupo]
        linhas.append(
            {
                "cenario": cenario,
                "conteiner": nome,
                "amostras": len(grupo),
                "cpu_p50_pct": _arred(percentil(cpu, 50), 1),
                "cpu_max_pct": round(max(cpu), 1),
                "mem_ultima": grupo[-1]["mem"],
            }
        )
    return linhas


def escrever_resumo(saida: Path, resultados: dict[str, Any]) -> None:
    (saida / "resumo.json").write_text(json.dumps(resultados, indent=1, ensure_ascii=False), encoding="utf-8")
    partes = ["# Resumo da carga", ""]
    if "leitura" in resultados:
        partes += ["## Leitura", ""]
        cab = ("Nível", "Repetição", "Requisições", "req/s", "p50 (ms)", "p95 (ms)", "p99 (ms)", "máx. (ms)", "Falhas")
        partes.append(
            tabela_md(
                cab,
                (
                    (
                        r["nivel"],
                        r["repeticao"],
                        r["n"],
                        r["rps"],
                        r["p50_ms"],
                        r["p95_ms"],
                        r["p99_ms"],
                        r["max_ms"],
                        r["falhas"],
                    )
                    for r in resultados["leitura"]
                ),
            )
        )
        partes.append("")
    for chave in ("login", "fila"):
        if chave in resultados:
            partes += [f"## {chave.title()}", "", "```json", json.dumps(resultados[chave], indent=1), "```", ""]
    if "ws" in resultados:
        partes += ["## WebSocket", "", "```json", json.dumps(resultados["ws"], indent=1), "```", ""]
    if resultados.get("docker"):
        partes += ["## Contêineres", ""]
        cab_docker = ("Cenário", "Contêiner", "Amostras", "CPU p50 (%)", "CPU máx. (%)", "Memória (última)")
        partes.append(
            tabela_md(
                cab_docker,
                (
                    (d["cenario"], d["conteiner"], d["amostras"], d["cpu_p50_pct"], d["cpu_max_pct"], d["mem_ultima"])
                    for d in resultados["docker"]
                ),
            )
        )
        partes.append("")
    (saida / "resumo.md").write_text("\n".join(partes), encoding="utf-8")


def _inteiros(texto: str) -> list[int]:
    return [int(v) for v in texto.split(",") if v.strip()]


def argumentos(argv: Sequence[str] | None = None) -> argparse.Namespace:
    a = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    a.add_argument("--saida", type=Path, required=True, help="pasta nova para os resultados (fora do repositório)")
    a.add_argument("--emails", type=Path, required=True, help="pasta dos e-mails da API (SENPAI_EMAIL_DIR)")
    a.add_argument("--base", default="http://127.0.0.1:8080")
    a.add_argument("--origem", default="http://127.0.0.1:8080", help="um valor de SENPAI_API_ORIGENS")
    a.add_argument(
        "--docker", default="docker", help='comando do docker, por exemplo "wsl.exe -d Ubuntu-24.04 -- docker"'
    )
    a.add_argument(
        "--conceder",
        default=f"{sys.executable} -m senpai_backend",
        help="comando do backend que concede o administrador (precisa da SENPAI_DATABASE_URL do dono)",
    )
    a.add_argument("--hardware", default="", help="descrição do equipamento, para o ambiente.json")
    a.add_argument("--segredos", type=Path, help="arquivo para os segredos, para conferir os logs depois")
    a.add_argument("--cenarios", default="leitura,login,fila,ws")
    a.add_argument("--niveis", type=_inteiros, default=[1, 10, 50])
    a.add_argument("--aquecimento", type=float, default=15)
    a.add_argument("--repeticoes", type=int, default=3)
    a.add_argument("--duracao", type=float, default=60)
    a.add_argument("--pausa", type=float, default=10)
    a.add_argument("--logins", type=int, default=20)
    a.add_argument("--analises", type=int, default=40)
    a.add_argument("--ws", type=_inteiros, default=[10, 50])
    args = a.parse_args(argv)
    args.cenarios = [c for c in args.cenarios.split(",") if c]
    desconhecidos = set(args.cenarios) - {"leitura", "login", "fila", "ws"}
    if desconhecidos:
        a.error(f"cenários desconhecidos: {sorted(desconhecidos)}")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = argumentos(argv)
    if args.saida.exists() and any(args.saida.iterdir()):
        print("a pasta de saída já tem arquivos: use uma nova", file=sys.stderr)
        return 2
    args.saida.mkdir(parents=True, exist_ok=True)
    docker_cmd = args.docker.split()
    (args.saida / "ambiente.json").write_text(json.dumps(ambiente(args, docker_cmd), indent=1), encoding="utf-8")
    segredos = Segredos()
    alvo = Alvo(args.base, args.origem, args.emails)
    resultados: dict[str, Any] = {}
    try:
        cenario = preparar(alvo, segredos, args.conceder.split())
        with Docker(docker_cmd, args.saida / "docker.jsonl") as docker:
            time.sleep(4)  # amostras em repouso
            if "leitura" in args.cenarios:
                resultados["leitura"] = cenario_leitura(cenario, args, args.saida, docker)
            if "login" in args.cenarios:
                resultados["login"] = cenario_login(cenario, args, args.saida, docker)
            if "fila" in args.cenarios:
                resultados["fila"] = cenario_fila(cenario, args, args.saida, docker)
            if "ws" in args.cenarios:
                resultados["ws"] = cenario_ws(cenario, args, args.saida, docker)
        resultados["docker"] = resumo_docker(args.saida / "docker.jsonl")
        escrever_resumo(args.saida, resultados)
    finally:
        if args.segredos is not None:
            segredos.gravar(args.segredos)
    print(f"resultados em {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
