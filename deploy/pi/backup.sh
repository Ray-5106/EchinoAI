#!/usr/bin/env bash
# Nightly backup of everything EchinoAI has learned (Hopfield memories, confirmed cases, model versions,
# sign-off/audit log). Keeps the last 14 backups. Copies to a USB stick if one is mounted under /media,
# and to AWS S3 if AWS is turned on (deploy/aws/pi_enable_aws.sh).
#   bash deploy/pi/backup.sh            (pi_setup.sh installs it to run every night at 02:30)
set -euo pipefail
APP_DIR="${APP_DIR:-$HOME/EchinoAI}"
DEST="${BACKUP_DIR:-$HOME/echinoai_backups}"
mkdir -p "$DEST"
STAMP=$(date +%Y%m%d_%H%M)
FILE="$DEST/echinoai_$STAMP.tar.gz"
cd "$APP_DIR"
# the SQLite audit DB is copied safely while the server runs
mkdir -p /tmp/echinoai_bk && rm -f /tmp/echinoai_bk/echinoai.db
if [ -f logs/echinoai.db ]; then
  python3 -c "import sqlite3; s=sqlite3.connect('logs/echinoai.db'); d=sqlite3.connect('/tmp/echinoai_bk/echinoai.db'); s.backup(d); d.close(); s.close()"
fi
PARTS=""; for d in memory_store logs models; do [ -e "$d" ] && PARTS="$PARTS $d"; done
if [ -f /tmp/echinoai_bk/echinoai.db ]; then
  tar -czf "$FILE" --exclude='logs/echinoai.db' $PARTS -C /tmp/echinoai_bk echinoai.db
else
  tar -czf "$FILE" $PARTS
fi
ls -1t "$DEST"/echinoai_*.tar.gz | tail -n +15 | xargs -r rm -f
# off-site copy to AWS S3, if deploy/aws/pi_enable_aws.sh turned AWS on (encrypted bucket, kept 90 days)
if [ -r /etc/echinoai/aws.env ] && [ -x "$APP_DIR/.venv/bin/python" ]; then
  ( set -a; . /etc/echinoai/aws.env; set +a; "$APP_DIR/.venv/bin/python" -m echostage.cloud backup "$FILE" ) \
    || echo "S3 backup failed (the local backup is fine; it will try again tomorrow)"
fi
USB=$(ls -d /media/*/* 2>/dev/null | head -1 || true)
if [ -n "$USB" ] && [ -w "$USB" ]; then
  mkdir -p "$USB/echinoai_backups" && cp "$FILE" "$USB/echinoai_backups/" && \
  ls -1t "$USB"/echinoai_backups/echinoai_*.tar.gz | tail -n +15 | xargs -r rm -f
  echo "backup $FILE (+ USB $USB)"
else
  echo "backup $FILE (no USB stick found; plug one in for an off-card copy)"
fi
