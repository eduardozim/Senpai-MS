#!/usr/bin/env bash
# Restauração do banco local (F05-05, #96; decisão K3). Rode no Ubuntu (WSL), na raiz do repositório:
#   tools/db/restore.sh <arquivo .dump> <banco novo>
# Confere o .sha256 do dump e restaura SEMPRE num banco novo: recusa um banco que já existe, inclusive o senpai_db.
# Depois, aponte a SENPAI_DATABASE_URL para o banco novo e rode `python -m senpai_backend conferir-legado`.
set -euo pipefail

DUMP=${1:?uso: tools/db/restore.sh <arquivo .dump> <banco novo>}
NEW=${2:?uso: tools/db/restore.sh <arquivo .dump> <banco novo>}
COMPOSE=(docker compose -f infrastructure/docker/compose.yaml --env-file .env --profile core)

[[ "$NEW" =~ ^[a-z_][a-z0-9_]{0,62}$ ]] || { echo "nome de banco inválido" >&2; exit 2; }
[ -f "$DUMP" ] && [ -f "$DUMP.sha256" ] || { echo "dump ou .sha256 ausente" >&2; exit 2; }
(cd "$(dirname "$DUMP")" && sha256sum --quiet -c "$(basename "$DUMP").sha256") || { echo "o SHA-256 do dump não confere" >&2; exit 2; }

EXISTS=$("${COMPOSE[@]}" exec -T postgres psql -U senpai -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$NEW'")
[ -z "$EXISTS" ] || { echo "o banco $NEW já existe: a restauração só vai para um banco novo" >&2; exit 2; }

"${COMPOSE[@]}" exec -T postgres createdb -U senpai "$NEW"
if ! "${COMPOSE[@]}" exec -T postgres pg_restore -U senpai -d "$NEW" --exit-on-error < "$DUMP"; then
    echo "a restauração falhou; o banco $NEW ficou incompleto e pode ser apagado" >&2
    exit 1
fi
echo "restaurado em $NEW"
