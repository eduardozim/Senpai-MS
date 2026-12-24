"""Configuração da API, lida das variáveis de ambiente (F06-02, #106; ADR 0007).

- **Banco:** `SENPAI_DATABASE_URL`, validada por `senpai_backend.db`. Sem ela a API sobe e o `/ready` responde 503;
  com uma URL inválida a API não sobe. Desde a F06-04 (#110), a URL usa o `senpai_app`, sujeito ao RLS; com o
  usuário dono, o `/ready` responde 503 (`banco-usuario-dono`).
- **Identidade** (F06-03, #108): `senpai_backend.identidade.config`. Sem a chave e a pasta de e-mails, as rotas de
  identidade respondem 503.
- **Vídeos e keypoints** (F06-05, #112): `senpai_backend.midia.config`. Sem a pasta dos objetos (ou sem a
  identidade, que dá a chave da cifra), as rotas de sessões, vídeos e keypoints respondem 503.
- **Origens** (decisão P5): `SENPAI_API_ORIGENS`, lista separada por vírgulas, sem barra no fim. Métodos que
  alteram estado só aceitam um `Origin` dessa lista.
- **Documentação** (F06-08a, #124; U5): o Swagger em `/api/v1/docs` só liga com `SENPAI_API_DOCS=1`, para uso em
  desenvolvimento: ele baixa o Swagger UI de um CDN. O `openapi.json` continua servido.
- **Cliente móvel** (ADR 0011): `SENPAI_API_CLIENTE_MOBILE`, 0 ou 1, padrão 0. Com 1, o app SenpAI Mobile
  (`X-Senpai-Cliente: senpai-mobile`) recebe o token da sessão no corpo e o envia por `Authorization: Bearer`.
- **IA da preparação física** (ADR 0013): `SENPAI_LLM_PROVEDOR`, vazio (padrão: IA desligada, `503 ia-indisponivel`),
  `falso` ou `anthropic` (A4b), com `SENPAI_LLM_MODELO`, `SENPAI_LLM_ESFORCO`, `SENPAI_LLM_LIMITE_GLOBAL_DIA` e
  `SENPAI_AMBIENTE` (`senpai_backend.preparacao.ia.provedor`); `SENPAI_PREPARACAO_FOTO_MAX_MB`, de 1 a 20, padrão 8:
  tamanho máximo da foto de ficha.
- **Conexões** (#131, decisão X4): `SENPAI_API_CONEXOES_DB`, de 2 a 80, padrão 20: o tamanho do pool do banco e o
  número de requisições que usam o banco ao mesmo tempo (`senpai_backend.api.admissao`).
- **Gateway RTSP** (F08-08b, #233; ADR 0016): `SENPAI_GATEWAY_API`, `SENPAI_GATEWAY_SEGREDO`, `SENPAI_GATEWAY_REDES` e
  `SENPAI_GATEWAY_WHEP_URL` (`senpai_backend.midia.gateway`). Sem as três primeiras, a fonte RTSP responde 503
  `gateway-indisponivel`.
- **MFA-1** (ADR 0010): com `SENPAI_MFA_OBRIGATORIO=0`, todas as origens precisam ser locais (localhost, 127.0.0.1
  ou ::1); senão a API não sobe.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from sqlalchemy.engine import URL

from senpai_backend.db import DATABASE_URL_ENV, database_url
from senpai_backend.identidade import config as config_identidade
from senpai_backend.identidade.config import ConfigIdentidade
from senpai_backend.midia import config as config_midia
from senpai_backend.midia import gateway as config_gateway
from senpai_backend.midia.config import ConfigMidia
from senpai_backend.midia.gateway import ConfigGateway
from senpai_backend.preparacao.ia import provedor as provedor_ia

PREFIXO = "/api/v1"
ORIGENS_ENV = "SENPAI_API_ORIGENS"
DOCS_ENV = "SENPAI_API_DOCS"
CONEXOES_ENV = "SENPAI_API_CONEXOES_DB"
MOBILE_ENV = "SENPAI_API_CLIENTE_MOBILE"
BACKUP_ENV = "SENPAI_PREPARACAO_BACKUP_MAX_MB"
FOTO_ENV = "SENPAI_PREPARACAO_FOTO_MAX_MB"
CONEXOES_PADRAO = 20
CONEXOES_MIN = 2
CONEXOES_MAX = 80
BACKUP_MB_PADRAO = 5
BACKUP_MB_MAX = 20
FOTO_MB_PADRAO = 8
FOTO_MB_MAX = 20


@dataclass(frozen=True)
class Configuracao:
    database_url: URL | None
    identidade: ConfigIdentidade | None = None
    origens: tuple[str, ...] = field(default=())
    midia: ConfigMidia | None = None
    docs: bool = False
    conexoes_db: int = CONEXOES_PADRAO
    cliente_mobile: bool = False  # ADR 0011: aceita Authorization: Bearer do app SenpAI Mobile
    backup_max_mb: int = BACKUP_MB_PADRAO  # ADR 0012: tamanho máximo do backup da preparação física
    llm_provedor: str | None = None  # ADR 0013: provedor da IA; nulo = IA desligada
    foto_max_mb: int = FOTO_MB_PADRAO  # ADR 0013: tamanho máximo da foto de ficha
    ia: provedor_ia.ConfigIa = field(default_factory=provedor_ia.ConfigIa)  # A4b: modelo, esforço e teto global
    gateway: ConfigGateway | None = None  # ADR 0016: fonte RTSP pelo gateway; nulo = desligada


def carregar(env: Mapping[str, str] | None = None) -> Configuracao:
    """Lê a configuração. Sem `env`, usa as variáveis do processo. URL inválida gera `DatabaseConfigError`."""
    source = os.environ if env is None else env
    url = database_url(source) if source.get(DATABASE_URL_ENV, "").strip() else None
    origens = tuple(o.strip().rstrip("/") for o in source.get(ORIGENS_ENV, "").split(",") if o.strip())
    docs = source.get(DOCS_ENV, "").strip()
    if docs not in ("", "0", "1"):
        raise ValueError(f"{DOCS_ENV} precisa ser 0 ou 1")
    identidade = config_identidade.carregar(source)
    if identidade is not None and not identidade.mfa_obrigatorio and not all(map(config_identidade.local, origens)):
        raise ValueError(f"{config_identidade.MFA_ENV}=0 só vale com todas as origens de {ORIGENS_ENV} locais")
    mobile = source.get(MOBILE_ENV, "").strip()
    if mobile not in ("", "0", "1"):
        raise ValueError(f"{MOBILE_ENV} precisa ser 0 ou 1")
    return Configuracao(
        conexoes_db=_conexoes(source.get(CONEXOES_ENV, "").strip()),
        database_url=url,
        identidade=identidade,
        origens=origens,
        midia=config_midia.carregar(source),
        docs=docs == "1",
        cliente_mobile=mobile == "1",
        backup_max_mb=_megas(source.get(BACKUP_ENV, "").strip(), BACKUP_ENV, BACKUP_MB_PADRAO, BACKUP_MB_MAX),
        llm_provedor=provedor_ia.nome(
            source.get(provedor_ia.PROVEDOR_ENV, ""), source.get(provedor_ia.AMBIENTE_ENV, "")
        ),
        ia=provedor_ia.carregar(source),
        foto_max_mb=_megas(source.get(FOTO_ENV, "").strip(), FOTO_ENV, FOTO_MB_PADRAO, FOTO_MB_MAX),
        gateway=config_gateway.carregar(source),
    )


def _megas(valor: str, nome: str, padrao: int, maximo: int) -> int:
    if not valor:
        return padrao
    if not valor.isdigit() or not 1 <= int(valor) <= maximo:
        raise ValueError(f"{nome} precisa ser um inteiro de 1 a {maximo}")
    return int(valor)


def _conexoes(valor: str) -> int:
    if not valor:
        return CONEXOES_PADRAO
    if not valor.isdigit() or not CONEXOES_MIN <= int(valor) <= CONEXOES_MAX:
        raise ValueError(f"{CONEXOES_ENV} precisa ser um inteiro de {CONEXOES_MIN} a {CONEXOES_MAX}")
    return int(valor)
