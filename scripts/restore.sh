#!/usr/bin/env bash
# Restore a backup created by scripts/backup.sh into the compose Postgres DB.
# Usage: ./scripts/restore.sh backups/db-<timestamp>.sql.gz
# WARNING: this overwrites the current database contents.
set -euo pipefail

cd "$(dirname "$0")/.."

FILE="${1:-}"
if [ -z "$FILE" ] || [ ! -f "$FILE" ]; then
  echo "Usage: $0 <backup-file.sql.gz>" >&2
  exit 2
fi

USER="${POSTGRES_USER:-ira}"
DB="${POSTGRES_DB:-ira}"

echo "Restoring $FILE into database '$DB' (user $USER)..."
gunzip -c "$FILE" | docker compose exec -T postgres psql -U "$USER" -d "$DB"
echo "Restore complete."
