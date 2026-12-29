#!/usr/bin/env bash
# Desliga o sistema local (#177; manual, seção 4.4). Rode no Git Bash do Windows:
#   tools/dev/desligar.sh
#
# Desliga também o coletor de vídeos do laboratório (F09-2b-1, #299), se estiver ligado.
#
# Remove os contêineres e a rede dos perfis core, web, stream (o gateway RTSP) e celular (a porta do app no Wi-Fi). Os volumes ficam: banco, e-mails e objetos continuam lá
# para a próxima vez. Não usa `down -v`. O Docker Desktop continua aberto.
set -euo pipefail

case "${1:-}" in
  "") ;;
  -h | --ajuda) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
  *) echo "opção desconhecida: $1 (veja --ajuda)" >&2; exit 2 ;;
esac

RAIZ=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
cd "$RAIZ"
DISTRO=${SENPAI_WSL_DISTRO:-Ubuntu-24.04}

PYTHON="$RAIZ/.venv-baseline/Scripts/python.exe"
if [ -x "$PYTHON" ]; then
  "$PYTHON" -X utf8 tools/coletor/coletor.py parar || true
fi

if ! docker desktop status >/dev/null 2>&1; then
  echo "o Docker Desktop não está aberto: não há nada para desligar."
  exit 0
fi
MSYS_NO_PATHCONV=1 wsl.exe -d "$DISTRO" --cd "$(pwd -W)" -- \
  docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core --profile web --profile stream --profile celular down
echo "Sistema desligado. Os dados continuam nos volumes."
