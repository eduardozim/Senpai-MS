"""Modelos do banco (F05-03, #90). Importar este pacote registra todas as tabelas em `Base.metadata`."""

from senpai_backend.models import acesso, busca, dominio, identidade, laboratorio, legado
from senpai_backend.models.base import SCHEMAS, Base

__all__ = ["SCHEMAS", "Base", "acesso", "busca", "dominio", "identidade", "laboratorio", "legado"]
