#!/usr/bin/env bash
# Desliga o sistema local (#177; manual, seção 4.4). Rode no Git Bash do Windows:
#   tools/dev/desligar.sh
#
# Desliga também o coletor de vídeos do laboratório (F09-2b-1, #299), se estiver ligado, e o servidor de desenvolvimento desta
# pasta (5173), aberto pelo `ligar.sh --analise` ou à mão.
#
# Remove os contêineres e a rede dos perfis core, web, stream (o gateway RTSP) e celular (a porta do app no Wi-Fi). Os volumes ficam: banco, e-mails e objetos continuam lá
# para a próxima vez. Não usa `down -v`. O Docker Desktop continua aberto.
# Se ele estiver travado, mostra como destravar (LG-8).
set -euo pipefail

case "${1:-}" in
  "") ;;
  -h | --ajuda) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
  *) echo "opção desconhecida: $1 (veja --ajuda)" >&2; exit 2 ;;
esac

RAIZ=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
cd "$RAIZ"
RAIZ_WIN=$(pwd -W)
DISTRO=${SENPAI_WSL_DISTRO:-Ubuntu-24.04}

PYTHON="$RAIZ/.venv-baseline/Scripts/python.exe"
. "$RAIZ/tools/dev/docker_comum.sh"
if [ -x "$PYTHON" ]; then
  "$PYTHON" -X utf8 tools/coletor/coletor.py parar || true
  "$PYTHON" -X utf8 tools/dev/analise.py parar || true
fi

travado() {
  echo "o Docker não respondeu: os contêineres não foram desligados." >&2
  como_destravar
  exit 1
}
# Pergunta ao Windows, e não ao Docker, que pode estar travado (LG-8).
if [ -x "$PYTHON" ] && ! "$PYTHON" -I -X utf8 tools/dev/docker_desktop.py idade >/dev/null; then
  echo "o Docker Desktop não está aberto: não há nada para desligar."
  exit 0
fi
docker_responde || docker_responde || travado
SAIDA=0
MSYS_NO_PATHCONV=1 timeout --foreground -k 5 180 wsl.exe -d "$DISTRO" --cd "$RAIZ_WIN" -- \
  docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core --profile web --profile stream --profile celular down || SAIDA=$?
case "$SAIDA" in
  0) ;;
  124 | 137) travado ;;
  *) exit "$SAIDA" ;;
esac
echo "Sistema desligado. Os dados continuam nos volumes."
