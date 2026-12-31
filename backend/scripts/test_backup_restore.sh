#!/usr/bin/env bash
set -euo pipefail

# No host database, credentials, writable mounts or external network.
docker run --rm -i --network none --user postgres \
    -v "$(cd "$(dirname "$0")" && pwd):/checks:ro" postgres:16-alpine bash -eu <<'CHECK'
work=$(mktemp -d)
cd "$work"
export PGHOST="$work" DATABASE_URL=postgresql:///postgres
initdb -A trust -D db >/dev/null
pg_ctl -D db -o "-k $work -c listen_addresses=''" -l server.log -w start
export MEDIA_STORAGE_PATH="$work/media"
export INVOICE_PDF_STORAGE_PATH="$work/invoices"
export ELECTRONIC_INVOICE_STORAGE_PATH="$work/electronic"
mkdir media invoices electronic
echo photo > media/image
echo invoice > invoices/document
echo xml > electronic/document
psql -c 'CREATE TABLE check_restore AS SELECT 1 AS value'
bash /checks/backup_workhive.sh
backup=$(echo backups/*)
psql -c 'UPDATE check_restore SET value = 2'
export CONFIRM_RESTORE=RESTORE_WORKHIVE
touch "$backup/EXTERNAL_BACKUP_REQUIRED.txt"
if bash /checks/restore_workhive.sh "$backup"; then exit 1; fi
test "$(psql -Atc 'SELECT value FROM check_restore')" = 2
rm "$backup/EXTERNAL_BACKUP_REQUIRED.txt" media/image invoices/document electronic/document
bash /checks/restore_workhive.sh "$backup"
test "$(psql -Atc 'SELECT value FROM check_restore')" = 1
grep -qx photo media/image
grep -qx invoice invoices/document
grep -qx xml electronic/document
echo corruption >> "$backup/media.tar.gz"
if bash /checks/verify_backup.sh "$backup"; then exit 1; fi
pg_ctl -D db -w stop
CHECK
