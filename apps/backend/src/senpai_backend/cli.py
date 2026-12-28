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
- `python -m senpai_backend admin data-nascimento --email <e-mail> --data AAAA-MM-DD`: corrige a data de nascimento
  (F06-07c1, #118; T9), com a idade mínima de `SENPAI_IDADE_MINIMA`. Usa o dono.
- `python -m senpai_backend admin suspender --email <e-mail> --motivo <motivo>` e `admin reativar --email <e-mail>`:
  suspende ou reativa uma conta (F06-08b, #126; V6), inclusive de administrador. Usa o dono.
- `python -m senpai_backend admin reiniciar-mfa --email <e-mail>`: reinicia o MFA de uma conta, inclusive de
  administrador, e avisa a pessoa por e-mail (MFA-2, #164). Usa o dono, a `SENPAI_CHAVE_SEGREDOS` e a
  `SENPAI_EMAIL_DIR`.
- `python -m senpai_backend admin graduacao --email <e-mail> --graduacao <código>`: atribui a graduação da lista
  fechada (#173; ADR 0014), ou `nao-informada`, inclusive a uma conta sem dojo. Usa o dono.
- `python -m senpai_backend banco senha-app`: liga o login do `senpai_app` com a senha de `SENPAI_APP_DB_PASSWORD`
  (F06-04; Q2). Manda ao servidor só o verificador SCRAM.
- `python -m senpai_backend objetos limpar [--horas-temporarios N] [--horas-pendentes N]`: expira os vídeos com envio
  abandonado e apaga os temporários velhos de `SENPAI_OBJETOS_DIR` (F06-05, #112; R9), além das exportações vencidas
  (F06-07c2, #118; T8) e, desde a A3 + A4 (Senpai_Mobile_Android#3), as fotos de ficha e os resultados de IA com mais
  de 24 h. Usa o usuário dono.
- `python -m senpai_backend perfis registrar --origem <json> --aprovador <texto> [--data AAAA-MM-DD]`: registra os
  perfis de regras do legado como versão 1, aprovados por quem foi indicado (F06-06, #114; ponto 2). Usa o dono.
- `python -m senpai_backend trabalhador [--uma-vez]`: executa as tarefas da fila (análises e, desde a F06-07c2,
  exportações e exclusões de conta; desde a A3 + A4, as tarefas de IA com o `SENPAI_LLM_PROVEDOR`) (F06-06; S2), com
  a mesma configuração da API (`senpai_app`, chave e pasta dos objetos). Para com SIGTERM ou Ctrl+C, no fim da tarefa.

Saída: 0 deu certo; 1 falhou ou não confere (e nada foi gravado no banco); 2 entrada recusada.

Mostra a URL sem a senha e, em caso de falha, só o tipo do erro ou uma mensagem sem valores.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from senpai_backend.analises import fila, perfis
from senpai_backend.api import config as config_api
from senpai_backend.api import contrato
from senpai_backend.armazenamento.local import ArmazenamentoLocal
from senpai_backend.db import DatabaseConfigError, create_db_engine, database_url, safe_url, server_version
from senpai_backend.dojos import contexto, plataforma
from senpai_backend.identidade import config as config_identidade
from senpai_backend.identidade.email import EmailEmPasta
from senpai_backend.identidade.erros import ConfigIdentidadeError
from senpai_backend.legado import conferencia, exportacao, fontes, importador, origem, relatorio, rollback
from senpai_backend.midia import config as config_midia
from senpai_backend.midia import limpeza
from senpai_backend.models.dominio import GRADES
from senpai_backend.models.identidade import SUSPENSION_REASONS
from senpai_backend.preparacao.ia import provedor as provedor_ia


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
    adm = sub.add_parser(
        "admin", help="papel de administrador, data de nascimento, graduação, suspensão de contas e reinício do MFA"
    )
    adm.add_argument(
        "acao",
        choices=("conceder", "revogar", "data-nascimento", "graduacao", "suspender", "reativar", "reiniciar-mfa"),
    )
    adm.add_argument("--email", required=True, help="e-mail da conta (ativa, para conceder e revogar)")
    adm.add_argument("--data", type=date.fromisoformat, help="nova data de nascimento, AAAA-MM-DD (data-nascimento)")
    adm.add_argument("--motivo", choices=SUSPENSION_REASONS, help="motivo da suspensão (suspender)")
    adm.add_argument("--graduacao", choices=(*GRADES, plataforma.NAO_INFORMADA), help="código da graduação (graduacao)")
    ban = sub.add_parser("banco", help="operações no banco com o usuário dono")
    ban.add_argument("acao", choices=("senha-app",), help="senha-app: liga o login do senpai_app")
    obj = sub.add_parser("objetos", help="manutenção do armazenamento de objetos (SENPAI_OBJETOS_DIR)")
    obj.add_argument("acao", choices=("limpar",), help="limpar: expira envios abandonados e apaga temporários")
    obj.add_argument("--horas-temporarios", type=int, default=1, help="idade mínima do temporário (padrão: 1)")
    obj.add_argument("--horas-pendentes", type=int, default=24, help="idade do vídeo pendente que expira (padrão: 24)")
    per = sub.add_parser("perfis", help="perfis de regras aprovados (ADR 0001)")
    per.add_argument("acao", choices=("registrar",), help="registrar: grava os perfis do legado como versão 1")
    per.add_argument("--origem", type=Path, required=True, help="calibration_profiles.json do legado")
    per.add_argument("--aprovador", required=True, help="identificação de quem aprovou (nome ou papel)")
    per.add_argument("--data", type=date.fromisoformat, help="data da aprovação, AAAA-MM-DD (padrão: hoje, UTC)")
    tra = sub.add_parser("trabalhador", help="executa as tarefas da fila de análises")
    tra.add_argument("--uma-vez", action="store_true", help="executa no máximo uma tarefa e sai")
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
    if args.comando == "admin" and args.acao == "data-nascimento":
        return _data_nascimento(args.email, args.data)
    if args.comando == "admin" and args.acao == "graduacao":
        return _graduacao(args.email, args.graduacao)
    if args.comando == "admin" and args.acao in ("suspender", "reativar"):
        return _suspensao(args.acao, args.email, args.motivo)
    if args.comando == "admin" and args.acao == "reiniciar-mfa":
        return _reiniciar_mfa(args.email)
    if args.comando == "admin":
        return _admin(args.acao, args.email)
    if args.comando == "banco":
        return _senha_app()
    if args.comando == "objetos":
        return _limpar_objetos(args.horas_temporarios, args.horas_pendentes)
    if args.comando == "perfis":
        return _registrar_perfis(args.origem, args.aprovador, args.data or datetime.now(UTC).date())
    if args.comando == "trabalhador":
        return _trabalhador(args.uma_vez)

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


def _data_nascimento(email: str, nascimento: date | None) -> int:
    if nascimento is None:
        print("erro de entrada: informe --data AAAA-MM-DD", file=sys.stderr)
        return 2
    try:
        idade_minima = config_identidade.idade_minima(os.environ)
    except ConfigIdentidadeError as exc:
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        resultado = plataforma.corrigir_nascimento(engine, email, nascimento, idade_minima, datetime.now(UTC))
    except plataforma.PlataformaError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print({"corrigida": "data de nascimento corrigida", "igual": "a data já era essa; nada mudou"}[resultado])
    return 0


def _graduacao(email: str, graduacao: str | None) -> int:
    if graduacao is None:
        print("erro de entrada: informe --graduacao", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        resultado = plataforma.atribuir_graduacao(engine, email, graduacao, datetime.now(UTC))
    except plataforma.PlataformaError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print({"corrigida": "graduação atribuída", "igual": "a graduação já era essa; nada mudou"}[resultado])
    return 0


def _suspensao(acao: str, email: str, motivo: str | None) -> int:
    if acao == "suspender" and motivo is None:
        print("erro de entrada: informe --motivo", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        if motivo is not None and acao == "suspender":
            plataforma.suspender_conta(engine, email, motivo, datetime.now(UTC))
        else:
            plataforma.reativar_conta(engine, email, datetime.now(UTC))
    except plataforma.PlataformaError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print("conta suspensa; as sessões terminaram" if acao == "suspender" else "conta reativada")
    return 0


def _reiniciar_mfa(email: str) -> int:
    try:
        config = config_identidade.carregar(os.environ)
        if config is None:
            raise ConfigIdentidadeError("o aviso por e-mail precisa da chave dos segredos e da pasta de e-mails")
        enviador = EmailEmPasta(config.email_dir)
    except ConfigIdentidadeError as exc:
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        plataforma.reiniciar_mfa(engine, email, datetime.now(UTC), enviador, config.app_url)
    except plataforma.PlataformaError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print("MFA reiniciado; as sessões terminaram e a pessoa foi avisada por e-mail")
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
    print(
        f"vídeos expirados: {resultado.videos_expirados}; temporários apagados: {resultado.temporarios_apagados}; "
        f"exportações apagadas: {resultado.exportacoes_apagadas}; fotos apagadas: {resultado.fotos_apagadas}; "
        f"tarefas de IA limpas: {resultado.tarefas_ia_limpas}; "
        f"transmissões abandonadas: {resultado.transmissoes_abandonadas}; "
        f"extrações do laboratório limpas: {resultado.extracoes_limpas}"
    )
    return 0


def _registrar_perfis(origem_perfis: Path, aprovador: str, aprovado_em: date) -> int:
    try:
        lidos = perfis.ler_legado(origem_perfis)
    except perfis.PerfisError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 2
    engine = create_db_engine()
    try:
        registros = perfis.registrar(engine, lidos, aprovador, aprovado_em)
    except perfis.PerfisError as exc:
        print(f"recusado: {exc}", file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    for registro in registros:
        print(f"{registro.nome}: versão {registro.versao} ({registro.situacao})")
    return 0


def _trabalhador(uma_vez: bool) -> int:
    try:
        config = config_api.carregar()
    except ValueError as exc:  # DatabaseConfigError, ConfigIdentidadeError e ConfigMidiaError
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2
    if config.database_url is None or config.identidade is None or config.midia is None:
        print(
            "erro de configuração: o trabalhador precisa do banco, da identidade e da pasta dos objetos",
            file=sys.stderr,
        )
        return 2
    fila.configurar_log()
    engine = create_db_engine(config.database_url)
    fabrica = sessionmaker(engine, class_=Session)
    contexto.instalar(fabrica)
    trabalhador = fila.Trabalhador(
        fabrica,
        ArmazenamentoLocal(config.midia.objetos_dir, config.identidade.chaves),
        lambda: datetime.now(UTC),
        provedor_ia.criar(config.llm_provedor, config.ia),
    )
    try:
        if uma_vez:
            trabalhou = trabalhador.executar_uma()
            print("uma tarefa executada" if trabalhou else "fila vazia")
            return 0
        parar = threading.Event()
        for sinal in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sinal, lambda *_: parar.set())
        print(f"trabalhador iniciado: {safe_url(config.database_url)}", flush=True)
        trabalhador.rodar(parar)
        print("trabalhador parado", flush=True)
        return 0
    except SQLAlchemyError as exc:
        print(f"falhou: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
