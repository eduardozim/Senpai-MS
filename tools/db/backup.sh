#!/usr/bin/env bash
# Backup do banco local (F05-05, #96; decisão K3). Rode no Ubuntu (WSL), na raiz do repositório:
#   tools/db/backup.sh <pasta fora do repositório> [banco]
# Gera <banco>_<instante UTC>.dump (pg_dump, formato custom) e o .sha256 ao lado. O dump tem os dados pessoais do
# legado, sem criptografia: guarde-o fora do Git. As senhas dos usuários do PostgreSQL não entram no dump.
set -euo pipefail

DEST=${1:?uso: tools/db/backup.sh <pasta fora do repositório> [banco]}
DB=${2:-senpai_db}
COMPOSE=(docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core)

[[ "$DB" =~ ^[a-z_][a-z0-9_]{0,62}$ ]] || { echo "nome de banco inválido" >&2; exit 2; }
ROOT=$(git rev-parse --show-toplevel)
DEST=$(realpath -m "$DEST")
case "$DEST/" in "$ROOT"/*) echo "o backup precisa ficar fora do repositório" >&2; exit 2 ;; esac
mkdir -p "$DEST"

NAME="${DB}_$(date -u +%Y%m%dT%H%M%SZ).dump"
[ ! -e "$DEST/$NAME" ] || { echo "já existe: $DEST/$NAME" >&2; exit 2; }

"${COMPOSE[@]}" exec -T postgres pg_dump -U senpai -d "$DB" --format=custom > "$DEST/$NAME.parcial"
mv "$DEST/$NAME.parcial" "$DEST/$NAME"
(cd "$DEST" && sha256sum "$NAME" > "$NAME.sha256")

echo "backup: $DEST/$NAME ($(stat -c %s "$DEST/$NAME") bytes)"
echo "sha256: $(cut -d' ' -f1 "$DEST/$NAME.sha256")"
echo "objetos no dump: $("${COMPOSE[@]}" exec -T postgres pg_restore --list < "$DEST/$NAME" | grep -vc '^;')"
