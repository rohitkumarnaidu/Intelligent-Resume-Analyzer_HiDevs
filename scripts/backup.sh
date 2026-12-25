#!/usr/bin/env bash
# Back up the compose Postgres database to ./backups/db-<UTC timestamp>.sql.gz
# Usage: ./scripts/backup.sh   (honors POSTGRES_USER/POSTGRES_DB/BACKUP_RETENTION_DAYS)
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p backups

TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="backups/db-${TS}.sql.gz"
USER="${POSTGRES_USER:-ira}"
DB="${POSTGRES_DB:-ira}"

docker compose exec -T postgres pg_dump -U "$USER" "$DB" | gzip > "$OUT"
echo "Backup written: $OUT"

RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
find backups -name 'db-*.sql.gz' -mtime "+${RETENTION_DAYS}" -delete
echo "Pruned backups older than ${RETENTION_DAYS} days."
