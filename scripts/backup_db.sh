#!/usr/bin/env bash
# Respaldo diario comprimido de PostgreSQL con retención de 7 días.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BACKUP_DIR="$PROJECT_DIR/storage/backups"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"

if [ -f "$PROJECT_DIR/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_DIR/.env"
  set +a
fi

DB_USER="${POSTGRES_USER:-agente_cv}"
DB_NAME="${POSTGRES_DB:-agente_cv}"
OUT_FILE="$BACKUP_DIR/agente_cv_${TIMESTAMP}.sql.gz"

docker exec agente_cv_postgres pg_dump -U "$DB_USER" "$DB_NAME" | gzip > "$OUT_FILE"
find "$BACKUP_DIR" -name "agente_cv_*.sql.gz" -type f -mtime +7 -delete

echo "Respaldo guardado en: $OUT_FILE"
