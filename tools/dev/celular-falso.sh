#!/usr/bin/env bash
# Celular falso para o E2E local da fonte RTSP (F08-08c, #237; W9; docs/SETUP.md, seção 18). Rode no Git Bash do
# Windows, com o sistema no ar (tools/dev/ligar.sh):
#   tools/dev/celular-falso.sh [--arquivo CAMINHO]   sobe o celular falso
#   tools/dev/celular-falso.sh --parar               desliga
#
# Sobe o contêiner senpai_celular_falso (MediaMTX com ffmpeg, só para desenvolvimento, fora do Compose) na rede do
# Compose. Ele serve uma imagem de teste por RTSP com Digest, com usuário e senha novos a cada partida. O endereço
# completo vai só para o arquivo (padrão: senpai-celular-falso.url na pasta temporária do Windows), nunca para a
# tela; o E2E o lê por SENPAI_E2E_RTSP_ARQUIVO. A rede a informar ao gateway aparece no fim.
set -euo pipefail

IMAGEM="bluenviron/mediamtx:1.23.0-ffmpeg@sha256:5eaaa67d61e2202458684c8b7da2c4f91f9536970a69db37858b3044a8b016d0"
NOME=senpai_celular_falso
REDE=senpai_default
ARQUIVO="${TEMP:-/tmp}/senpai-celular-falso.url"
PARAR=0
while [ $# -gt 0 ]; do
  case "$1" in
    --parar) PARAR=1 ;;
    --arquivo) shift; ARQUIVO=${1:?falta o caminho depois de --arquivo} ;;
    -h | --ajuda) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1 (veja --ajuda)" >&2; exit 2 ;;
  esac
  shift
done

RAIZ=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
cd "$RAIZ"
RAIZ_WIN=$(pwd -W)
DISTRO=${SENPAI_WSL_DISTRO:-Ubuntu-24.04}
PYTHON="$RAIZ/.venv-baseline/Scripts/python.exe"

no_ubuntu() {
  MSYS_NO_PATHCONV=1 wsl.exe -d "$DISTRO" --cd "$RAIZ_WIN" -- bash -c "$1"
}

if [ "$PARAR" = 1 ]; then
  # O contêiner sobe com --rm: parado, ele some.
  no_ubuntu "docker stop $NOME >/dev/null 2>&1 || true"
  rm -f -- "$ARQUIVO"
  echo "Celular falso desligado."
  exit 0
fi

no_ubuntu "docker network inspect $REDE >/dev/null 2>&1" || {
  echo "a rede $REDE não existe: ligue o sistema antes (tools/dev/ligar.sh)" >&2
  exit 2
}

# Usuário de 8 e senha de 20 caracteres alfanuméricos, como o app SenpAI Mobile (M1).
CRED=$("$PYTHON" -I -c "import secrets, string; a = string.ascii_letters + string.digits; print(''.join(secrets.choice(a) for _ in range(8)), ''.join(secrets.choice(a) for _ in range(20)))")
USUARIO=${CRED% *}
SENHA=${CRED#* }

no_ubuntu "docker stop $NOME >/dev/null 2>&1 || true; sleep 1; docker run -d --rm --name $NOME --network $REDE \
  -e MTX_AUTHINTERNALUSERS_1_USER=$USUARIO -e MTX_AUTHINTERNALUSERS_1_PASS=$SENHA \
  -v ./tools/dev/celular-falso.yml:/mediamtx.yml:ro $IMAGEM /mediamtx.yml >/dev/null"
IP=$(no_ubuntu "docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $NOME" | tr -d '\r')
SUBREDE=$(no_ubuntu "docker network inspect $REDE -f '{{range .IPAM.Config}}{{.Subnet}}{{end}}'" | tr -d '\r')
[ -n "$IP" ] || { echo "o celular falso não subiu: veja docker logs $NOME" >&2; exit 1; }

umask 077
printf 'rtsp://%s:%s@%s:8554/live\n' "$USUARIO" "$SENHA" "$IP" > "$ARQUIVO"

echo "Celular falso no ar."
echo "  Endereço RTSP: no arquivo $ARQUIVO"
echo "  Para o gateway: SENPAI_GATEWAY_REDES=$SUBREDE tools/dev/ligar.sh --gateway"
echo "Para desligar: tools/dev/celular-falso.sh --parar"
