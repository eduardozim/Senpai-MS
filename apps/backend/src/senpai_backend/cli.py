"""Linha de comando do backend.

- `python -m senpai_backend verificar`: confere a configuração e a conexão com o banco.
- `python -m senpai_backend importar-legado --origem <pasta> --relatorio <pasta> [--dry-run]`: importa o JSON do
  legado (F05-04, #94).
- `python -m senpai_backend reverter-lote <lote> --relatorio <pasta> [--dry-run]`: desfaz um lote (F05-05, #96).
- `python -m senpai_backend conferir-legado --relatorio <pasta>`: confere SHA-256 e contagens no banco (F05-05).
- `python -m senpai_backend exportar-legado --destino <pasta> [--origem <pasta>]`: exporta em JSON e CSV (F05-05).
- `python -m senpai_backend openapi [--conferir] [--arquivo <json>]`: grava ou confere o contrato OpenAPI da API
  (F06-02, #106). Não usa o banco.
- `python -m senpai_backend admin conceder|revogar --email <e-mail>`: concede ou revoga o papel de administrador da
  plataforma (F06-04, #110; Q1). Usa a `SENPAI_DATABASE_URL` do dono.
- `python -m senpai_backend banco senha-app`: liga o login do `senpai_app` com a senha de `SENPAI_APP_DB_PASSWORD`
  (F06-04; Q2). Manda ao servidor só o verificador SCRAM.
- `python -m senpai_backend objetos limpar [--horas-temporarios N] [--horas-pendentes N]`: expira os vídeos com envio
  abandonado e apaga os temporários velhos de `SENPAI_OBJETOS_DIR` (F06-05, #112; R9). Usa o usuário dono.

Saída: 0 deu certo; 1 falhou ou não confere (e nada foi gravado no banco); 2 entrada recusada.

Mostra a URL sem a senha e, em caso de falha, só o tipo do erro ou uma mensagem sem valores.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from senpai_backend.api import contrato
from senpai_backend.armazenamento.local import ArmazenamentoLocal
from senpai_backend.db import DatabaseConfigError, create_db_engine, database_url, safe_url, server_version
from senpai_backend.dojos import plataforma
from senpai_backend.legado import conferencia, exportacao, fontes, importador, origem, relatorio, rollback
from senpai_backend.midia import config as config_midia
from senpai_backend.midia import limpeza


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m senpai_backend")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("verificar", help="confere a configuração e a conexão com o PostgreSQL")
    imp = sub.add_parser("importar-legado", help="importa o JSON do legado para o schema legado")
    imp.add_argument("--origem", type=Path, required=True, help="pasta do legado, como legacy/streamlit")
    imp.add_argument("--relatorio", type=Path, required=True, help="pasta do relatório, fora do repositório")
    imp.add_argument("--dry-run", action="store_true", help="importa e desfaz tudo no fim")
    rev = sub.add_parser("reverter-lote", help="apaga os registros de um lote e o marca como revertido")
    rev.add_argument("lote", help="ID (UUID) do lote, como aparece no relatório da importação")
    rev.add_argument("--relatorio", type=Path, required=True, help="pasta do relatório, fora do repositório")
    rev.add_argument("--dry-run", action="store_true", help="reverte e desfaz tudo no fim")
    con = sub.add_parser("conferir-legado", help="confere SHA-256 e contagens do legado no banco")
    con.add_argument("--relatorio", type=Path, required=True, help="pasta do relatório, fora do repositório")
    exp = sub.add_parser("exportar-legado", help="exporta o legado do banco em JSON e CSV")
    exp.add_argument("--destino", type=Path, required=True, help="pasta da exportação, fora do repositório")
    exp.add_argument("--origem", type=Path, help="legado commitado para comparar os documentos exportados")
    api = sub.add_parser("openapi", help="grava ou confere o contrato OpenAPI da API, sem banco")
    api.add_argument("--conferir", action="store_true", help="só confere; sai com 1 se o arquivo divergir do código")
    api.add_argument("--arquivo", type=Path, help="padrão: apps/backend/openapi.json, numa instalação editável")
    adm = sub.add_parser("admin", help="concede ou revoga o papel de administrador da plataforma")
    adm.add_argument("acao", choices=("conceder", "revogar"))
    adm.add_argument("--email", required=True, help="e-mail de uma conta ativa")
    ban = sub.add_parser("banco", help="operações no banco com o usuário dono")
    ban.add_argument("acao", choices=("senha-app",), help="senha-app: liga o login do senpai_app")
    obj = sub.add_parser("objetos", help="manutenção do armazenamento de objetos (SENPAI_OBJETOS_DIR)")
    obj.add_argument("acao", choices=("limpar",), help="limpar: expira envios abandonados e apaga temporários")
    obj.add_argument("--horas-temporarios", type=int, default=1, help="idade mínima do temporário (padrão: 1)")
    obj.add_argument("--horas-pendentes", type=int, default=24, help="idade do vídeo pendente que expira (padrão: 24)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.comando == "openapi":
        return _openapi(args.arquivo, args.conferir)

    try:
        url = database_url()
    except DatabaseConfigError as exc:
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2

    if args.comando == "importar-legado":
        return _importar(args.origem, args.relatorio, args.dry_run)
    if args.comando == "reverter-lote":
        return _reverter(args.lote, args.relatorio, args.dry_run)
    if args.comando == "conferir-legado":
        return _conferir(args.relatorio)
    if args.comando == "exportar-legado":
        return _exportar(args.destino, args.origem)
    if args.comando == "admin":
        return _admin(args.acao, args.email)
    if args.comando == "banco":
        return _senha_app()
    if args.comando == "objetos":
        return _limpar_objetos(args.horas_temporarios, args.horas_pendentes)

    engine = create_db_engine(url)
    try:
        version = server_version(engine)
    except SQLAlchemyError as exc:
        # Só o tipo: a mensagem do driver pode repetir host e usuário.
        print(f"falha na conexão com {safe_url(url)}: {type(exc).__name__}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"conectado a {safe_url(url)}: PostgreSQL {version}")
    return 0


def _importar(caminho: Path, pasta_relatorio: Path, dry_run: bool) -> int:
    try:
        fonte = origem.conferir(caminho, pasta_relatorio)
        lidos = fontes.ler(fonte.caminho)
    except (origem.OrigemError, fontes.FonteError) as exc:
        print(f"origem recusada: {exc}", file=sys.stderr)
        return 2

    engine = create_db_engine()
    try:
        resultado = importador.importar(engine, lidos, fonte.commit, dry_run)
    except importador.ImportacaoError as exc:
        print(f"importação desfeita: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"importação desfeita: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    json_path, md_path = relatorio.escrever(resultado, pasta_relatorio)
    estado = "gravado" if resultado.modo == "real" else "desfeito no fim (dry-run)"
    print(
        f"lote {resultado.lote_id} ({estado}): {resultado.total('lidos')} lidos, "
        f"{resultado.total('importados')} importados, {resultado.total('repetidos')} repetidos, "
        f"{resultado.total('rejeitados')} rejeitados"
    )
    print(f"relatório: {md_path} e {json_path.name}")
    return 0


def _reverter(lote: str, pasta_relatorio: Path, dry_run: bool) -> int:
    try:
        origem.conferir_destino(pasta_relatorio)
    except origem.OrigemError as exc:
        print(f"relatório recusado: {exc}", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        resultado = rollback.reverter(engine, lote, dry_run)
    except rollback.LoteRecusado as exc:
        print(f"lote recusado: {exc}", file=sys.stderr)
        return 2
    except rollback.RollbackError as exc:
        print(f"rollback desfeito: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"rollback desfeito: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    json_path, md_path = rollback.escrever(resultado, pasta_relatorio)
    estado = "gravado" if resultado.modo == "real" else "desfeito no fim (dry-run)"
    print(f"lote {resultado.lote_id} revertido ({estado}): {resultado.registros} registros apagados")
    print(f"relatório: {md_path} e {json_path.name}")
    return 0


def _conferir(pasta_relatorio: Path) -> int:
    try:
        origem.conferir_destino(pasta_relatorio)
    except origem.OrigemError as exc:
        print(f"relatório recusado: {exc}", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        resultado = conferencia.conferir(engine)
    except SQLAlchemyError as exc:
        print(f"conferência interrompida: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    json_path, md_path = conferencia.escrever(resultado, pasta_relatorio)
    problemas = resultado.problemas
    estado = "confere" if not problemas else f"NÃO confere ({len(problemas)} problema(s))"
    print(f"{resultado.registros} registros em {len(resultado.lotes)} lotes: {estado}")
    print(f"relatório: {md_path} e {json_path.name}")
    return 0 if not problemas else 1


def _exportar(destino: Path, caminho_origem: Path | None) -> int:
    try:
        pasta = origem.conferir_destino(destino)
        lidos, commit = None, ""
        if caminho_origem is not None:
            fonte = origem.conferir(caminho_origem, pasta)
            lidos, commit = fontes.ler(fonte.caminho), fonte.commit
    except (origem.OrigemError, fontes.FonteError) as exc:
        print(f"entrada recusada: {exc}", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        resultado = exportacao.exportar(engine, pasta, lidos, commit)
    except (exportacao.ExportacaoError, fontes.FonteError) as exc:
        print(f"exportação interrompida: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"exportação interrompida: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    manifesto = resultado.manifesto
    print(
        f"exportados {len(manifesto['json'])} documentos JSON e {len(manifesto['csv'])} tabelas CSV em {resultado.pasta}"
    )
    comparacao = manifesto["comparacao_com_origem"]
    if comparacao is None:
        return 0
    print(
        f"comparação com a origem ({comparacao['commit_legado'][:12]}): {comparacao['iguais']} iguais, "
        f"{len(comparacao['divergentes'])} divergentes"
    )
    return 0 if resultado.confere else 1


def _openapi(arquivo: Path | None, conferir: bool) -> int:
    if arquivo is None:
        arquivo = contrato.arquivo_padrao()
        if arquivo is None:
            print("sem checkout do backend: indique o arquivo com --arquivo", file=sys.stderr)
            return 2
    if not conferir:
        contrato.gravar(arquivo)
        print(f"contrato gravado em {arquivo}")
        return 0
    if contrato.confere(arquivo):
        print(f"contrato confere: {arquivo}")
        return 0
    print(f"contrato diverge do código: {arquivo}. Gere de novo com python -m senpai_backend openapi", file=sys.stderr)
    return 1


def _admin(acao: str, email: str) -> int:
    engine = create_db_engine()
    try:
        if acao == "conceder":
            resultado = plataforma.conceder_administrador(engine, email)
        else:
            resultado = plataforma.revogar_administrador(engine, email)
    except plataforma.PlataformaError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    mensagens = {
        "concedido": "papel de administrador concedido",
        "ja-era": "a conta já era administradora; nada mudou",
        "revogado": "papel de administrador revogado",
        "nao-era": "a conta não era administradora; nada mudou",
    }
    print(mensagens[resultado])
    return 0


def _senha_app() -> int:
    try:
        senha = plataforma.senha_app(os.environ)
    except plataforma.PlataformaError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        plataforma.definir_senha_app(engine, senha)
    except plataforma.PlataformaError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"login do {plataforma.PAPEL_APP} ligado com a senha de {plataforma.SENHA_APP_ENV}")
    return 0


def _limpar_objetos(horas_temporarios: int, horas_pendentes: int) -> int:
    try:
        config = config_midia.carregar(os.environ)
    except config_midia.ConfigMidiaError as exc:
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2
    if config is None:
        print(f"erro de configuração: {config_midia.OBJETOS_DIR_ENV} não definida", file=sys.stderr)
        return 2
    if horas_temporarios < 1 or horas_pendentes < 1:
        print("erro: as idades precisam ser de ao menos 1 hora", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        resultado = limpeza.limpar(
            engine,
            ArmazenamentoLocal(config.objetos_dir, None),
            datetime.now(UTC),
            horas_temporarios=horas_temporarios,
            horas_pendentes=horas_pendentes,
        )
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"falhou: erro na pasta dos objetos ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"vídeos expirados: {resultado.videos_expirados}; temporários apagados: {resultado.temporarios_apagados}")
    return 0
