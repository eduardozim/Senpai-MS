#!/usr/bin/env bash
# Liga o sistema local (#177; manual, seção 4.4). Rode no Git Bash do Windows, de qualquer pasta do repositório:
#   tools/dev/ligar.sh [--construir] [--sem-mfa] [--gateway] [--celular] [--log-gateway]
#
# Ordem: Docker Desktop, banco, migrações pendentes, API, trabalhador, site e sistema; no fim, confere o /ready e
# mostra os endereços. Rodar de novo com tudo no ar não muda nada.
#   --construir  reconstrói as imagens antes de subir (depois de atualizar o código)
#   --sem-mfa    só para testes locais: MFA opcional (MFA-1, ADR 0010), só neste processo, nunca no .env
#   --gateway    liga também o gateway RTSP (MediaMTX; F08-08b, #233; ADR 0016), para o celular como fonte da luta
#                ao vivo. Pede SENPAI_GATEWAY_REDES no .env (a rede Wi-Fi do celular, como 192.168.1.0/24) ou no
#                ambiente deste processo, que prevalece, e gera um segredo novo a cada partida, só neste processo.
#                Com SENPAI_GATEWAY_IP no ambiente, o WebRTC fica nesse IP, para um navegador em outro computador;
#                sem ela, só em 127.0.0.1. Com o Docker no WSL em modo NAT, o SENPAI_GATEWAY_IP não funciona.
#   --celular    liga o gateway e aceita o app SenpAI Camera na conta (F08-08f, #256; ADR 0011), só nesta execução.
#                Abre a porta 8443 deste computador para o Wi-Fi, com HTTPS e só com as rotas do app (F08-08i, #262),
#                e mostra o endereço e o código a conferir no app. O certificado fica em %LOCALAPPDATA%\SenpAI\celular.
#                Pelo cabo, o adb continua servindo: o comando também aparece no fim. Ligar sem a opção fecha a porta.
#   --log-gateway  com o gateway, grava também cada conexão no log dele (com IPs), para diagnosticar quedas (#266)
#
# Liga também o coletor de vídeos do laboratório (F09-2b-1, #299), se a chave dele já estiver guardada neste
# computador (tools/coletor/README.md). Com --construir, ele é religado com o código novo.
#
# Não apaga volumes, não altera o .env e não imprime segredos. A primeira vez (.env, senha do usuário da API e
# administrador) está no manual, seção 4.4.
set -euo pipefail

CONSTRUIR=0
SEM_MFA=0
GATEWAY=0
CELULAR=0
LOG_GATEWAY=warn
for arg in "$@"; do
  case "$arg" in
    --construir) CONSTRUIR=1 ;;
    --sem-mfa) SEM_MFA=1 ;;
    --gateway) GATEWAY=1 ;;
    --celular) GATEWAY=1; CELULAR=1 ;;
    --log-gateway) LOG_GATEWAY=info ;;
    -h | --ajuda) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $arg (veja --ajuda)" >&2; exit 2 ;;
  esac
done

RAIZ=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
cd "$RAIZ"
RAIZ_WIN=$(pwd -W)
DISTRO=${SENPAI_WSL_DISTRO:-Ubuntu-24.04}
PYTHON="$RAIZ/.venv-baseline/Scripts/python.exe"
API_PORTA=8080
CELULAR_PORTA=8443

[ -f .env ] || { echo "falta o .env na raiz: veja a primeira vez no manual, seção 4.4" >&2; exit 2; }
[ -x "$PYTHON" ] || { echo "falta o .venv-baseline: veja o manual, seção 4.2" >&2; exit 2; }

# Variáveis só deste processo: a API aceita o sistema servido pelo nginx (8091) e o servidor de desenvolvimento
# (5173), e os links dos e-mails abrem no sistema servido pelo nginx.
VARS="export SENPAI_API_PORT=$API_PORTA"
VARS+=" SENPAI_API_ORIGENS=http://localhost:5173,http://127.0.0.1:$API_PORTA,http://localhost:8091"
VARS+=" SENPAI_APP_URL=http://localhost:8091"
[ "$SEM_MFA" = 1 ] && VARS+=" SENPAI_MFA_OBRIGATORIO=0"
# Sem a opção, o app fica desligado mesmo com a variável no .env.
VARS+=" SENPAI_API_CLIENTE_MOBILE=$CELULAR"
PERFIS="--profile core --profile web"
if [ "$GATEWAY" = 1 ]; then
  # As redes vêm do .env ou, para o E2E local com o celular falso (F08-08c, #237; W9), do ambiente deste processo.
  if [ -n "${SENPAI_GATEWAY_REDES:-}" ]; then
    [[ "$SENPAI_GATEWAY_REDES" =~ ^[0-9./,]+$ ]] || {
      echo "SENPAI_GATEWAY_REDES aceita só redes IPv4 separadas por vírgula" >&2
      exit 2
    }
    VARS+=" SENPAI_GATEWAY_REDES=$SENPAI_GATEWAY_REDES"
  elif ! grep -Eq '^SENPAI_GATEWAY_REDES=.+' .env; then
    echo "falta SENPAI_GATEWAY_REDES no .env (a rede Wi-Fi do celular): veja o manual, seção 4.4" >&2
    exit 2
  fi
  # Segredo compartilhado entre a API e o gateway, novo a cada partida: nunca vai para o .env nem para a tela.
  SEGREDO=$("$PYTHON" -I -c "import secrets; print(secrets.token_urlsafe(32))")
  VARS+=" SENPAI_GATEWAY_API=http://gateway:9997 SENPAI_GATEWAY_SEGREDO=$SEGREDO SENPAI_GATEWAY_LOG=$LOG_GATEWAY"
  if [ -n "${SENPAI_GATEWAY_IP:-}" ]; then
    VARS+=" SENPAI_GATEWAY_IP=$SENPAI_GATEWAY_IP SENPAI_GATEWAY_WHEP_URL=http://$SENPAI_GATEWAY_IP:8889"
  fi
  PERFIS+=" --profile stream"
else
  # Sem o gateway, a fonte RTSP fica desligada mesmo com as redes no .env.
  VARS+=" SENPAI_GATEWAY_REDES="
fi

if [ "$CELULAR" = 1 ]; then
  REDES=${SENPAI_GATEWAY_REDES:-$(sed -n 's/^SENPAI_GATEWAY_REDES=//p' .env | tr -d "\"' \r" | head -1)}
  PASTA_TLS="${LOCALAPPDATA:?falta o LOCALAPPDATA do Windows}\\SenpAI\\celular"
  DADOS_TLS=$("$PYTHON" -I -X utf8 tools/dev/certificado_celular.py "$PASTA_TLS" "$REDES" | tr -d '\r')
  CELULAR_IP=$(sed -n 's/^ip=//p' <<<"$DADOS_TLS")
  CELULAR_CODIGO=$(sed -n 's/^codigo=//p' <<<"$DADOS_TLS")
  PASTA_WSL=$(MSYS_NO_PATHCONV=1 wsl.exe -d "$DISTRO" -- wslpath -a "$(cygpath -m "$PASTA_TLS")" | tr -d '\r')
  VARS+=" SENPAI_CELULAR_TLS='$PASTA_WSL' SENPAI_CELULAR_PORTA=$CELULAR_PORTA"
  PERFIS+=" --profile celular"
fi

no_ubuntu() {
  MSYS_NO_PATHCONV=1 wsl.exe -d "$DISTRO" --cd "$RAIZ_WIN" -- bash -c "$VARS; $1"
}
COMPOSE="docker compose -f infrastructure/docker/compose.yaml --env-file .env $PERFIS"

echo "1/5 Docker Desktop"
if ! docker desktop status >/dev/null 2>&1 || ! no_ubuntu "docker info" >/dev/null 2>&1; then
  docker desktop start >/dev/null 2>&1 || true
  for _ in $(seq 1 60); do
    no_ubuntu "docker info" >/dev/null 2>&1 && break
    sleep 2
  done
  no_ubuntu "docker info" >/dev/null 2>&1 || { echo "o Docker não respondeu no Ubuntu ($DISTRO)" >&2; exit 1; }
fi

echo "2/5 Banco"
no_ubuntu "$COMPOSE up -d --wait postgres"

echo "3/5 Migrações pendentes"
"$PYTHON" -I -X utf8 tools/dev/migrar.py "$RAIZ_WIN/.env" "$RAIZ_WIN/apps/backend/alembic.ini"

if [ "$CONSTRUIR" = 1 ]; then
  echo "4/5 Imagens (reconstruindo)"
  no_ubuntu "$COMPOSE build api worker site web"
else
  echo "4/5 Imagens (as que faltarem são construídas; para reconstruir, use --construir)"
fi

if [ "$GATEWAY" = 1 ]; then
  echo "5/5 API, trabalhador, site, sistema e gateway"
else
  echo "5/5 API, trabalhador, site e sistema"
  # Um gateway de uma partida anterior ficaria com o segredo antigo: sai junto (não tem dados).
  no_ubuntu "docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core --profile stream rm -sf gateway" \
    >/dev/null 2>&1 || true
fi
if [ "$CELULAR" = 0 ]; then
  # A porta aberta no Wi-Fi por uma partida anterior fecha (não tem dados).
  no_ubuntu "docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core --profile celular rm -sf celular" \
    >/dev/null 2>&1 || true
fi
no_ubuntu "$COMPOSE up -d --wait"

PRONTO=""
for _ in $(seq 1 15); do
  PRONTO=$(curl -s "http://127.0.0.1:$API_PORTA/api/v1/ready" || true)
  case "$PRONTO" in *'"pronto"'*) break ;; esac
  sleep 2
done
case "$PRONTO" in
  *'"pronto"'*) ;;
  *)
    echo "a API não ficou pronta: ${PRONTO:-sem resposta}" >&2
    echo "veja os códigos do /ready no manual, seção 4.4 (primeira vez: senha do usuário da API)" >&2
    exit 1
    ;;
esac

echo
echo "Sistema no ar."
echo "  Site:    http://localhost:8090"
echo "  Sistema: http://localhost:8091"
echo "  API:     http://127.0.0.1:$API_PORTA/api/v1/ready"
if [ "$SEM_MFA" = 1 ]; then
  echo "  MFA:     opcional (só neste ambiente local; ligue de novo sem --sem-mfa para voltar ao obrigatório)"
else
  echo "  MFA:     obrigatório"
fi
[ "$GATEWAY" = 1 ] && echo "  Gateway: WebRTC em http://${SENPAI_GATEWAY_IP:-127.0.0.1}:8889 (redes de SENPAI_GATEWAY_REDES)"
if [ "$CELULAR" = 1 ]; then
  echo "  Celular: https://${CELULAR_IP:-<IP deste computador>}:$CELULAR_PORTA (pelo Wi-Fi)"
  echo "           código a conferir no app: $CELULAR_CODIGO"
  echo "           Esta porta fica aberta na rede até você ligar sem --celular ou desligar."
  echo "           Pelo cabo: adb reverse tcp:$API_PORTA tcp:$API_PORTA e, no app, http://127.0.0.1:$API_PORTA"
fi
if [ "$CONSTRUIR" = 1 ]; then
  "$PYTHON" -X utf8 tools/coletor/coletor.py parar >/dev/null || true
fi
"$PYTHON" -X utf8 tools/coletor/coletor.py ligar || true
echo "Para analisar vídeo, use o servidor de desenvolvimento: npm run dev -w apps/frontend (http://localhost:5173)."
echo "Para desligar: tools/dev/desligar.sh"
