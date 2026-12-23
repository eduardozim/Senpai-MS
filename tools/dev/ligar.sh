#!/usr/bin/env bash
# Liga o sistema local (#177; manual, seção 4.4). Rode no Git Bash do Windows, de qualquer pasta do repositório:
#   tools/dev/ligar.sh [--construir] [--sem-mfa]
#
# Ordem: Docker Desktop, banco, migrações pendentes, API, trabalhador, site e sistema; no fim, confere o /ready e
# mostra os endereços. Rodar de novo com tudo no ar não muda nada.
#   --construir  reconstrói as imagens antes de subir (depois de atualizar o código)
#   --sem-mfa    só para testes locais: MFA opcional (MFA-1, ADR 0010), só neste processo, nunca no .env
#
# Não apaga volumes, não altera o .env e não imprime segredos. A primeira vez (.env, senha do usuário da API e
# administrador) está no manual, seção 4.4.
set -euo pipefail

CONSTRUIR=0
SEM_MFA=0
for arg in "$@"; do
  case "$arg" in
    --construir) CONSTRUIR=1 ;;
    --sem-mfa) SEM_MFA=1 ;;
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

[ -f .env ] || { echo "falta o .env na raiz: veja a primeira vez no manual, seção 4.4" >&2; exit 2; }
[ -x "$PYTHON" ] || { echo "falta o .venv-baseline: veja o manual, seção 4.2" >&2; exit 2; }

# Variáveis só deste processo: a API aceita o sistema servido pelo nginx (8091) e o servidor de desenvolvimento
# (5173), e os links dos e-mails abrem no sistema servido pelo nginx.
VARS="export SENPAI_API_PORT=$API_PORTA"
VARS+=" SENPAI_API_ORIGENS=http://localhost:5173,http://127.0.0.1:$API_PORTA,http://localhost:8091"
VARS+=" SENPAI_APP_URL=http://localhost:8091"
[ "$SEM_MFA" = 1 ] && VARS+=" SENPAI_MFA_OBRIGATORIO=0"

no_ubuntu() {
  MSYS_NO_PATHCONV=1 wsl.exe -d "$DISTRO" --cd "$RAIZ_WIN" -- bash -c "$VARS; $1"
}
COMPOSE="docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core --profile web"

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

echo "5/5 API, trabalhador, site e sistema"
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
echo "Para analisar vídeo, use o servidor de desenvolvimento: npm run dev -w apps/frontend (http://localhost:5173)."
echo "Para desligar: tools/dev/desligar.sh"
