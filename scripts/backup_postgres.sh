#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./storage/backups}"
mkdir -p "$BACKUP_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/smart_traffic_ai_${STAMP}.sql.gz"

/opt/homebrew/opt/postgresql@16/bin/pg_dump \
  -h localhost \
  -U traffic_admin \
  -d smart_traffic_ai \
  --no-owner \
  | gzip > "$OUT_FILE"

echo "PostgreSQL backup written to: $OUT_FILE"
