#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /home/callharu/callharu-prod/backups
file=callharu_prod-$(date +%Y%m%d-%H%M%S)-$$.sql.gz
docker exec callharu-prod-mariadb sh -ec 'export MYSQL_PWD="$MARIADB_PASSWORD"; exec mariadb-dump --single-transaction --quick --hex-blob -u callharu_prod callharu_prod' | gzip > "$file.partial"
gzip -t "$file.partial"
mv "$file.partial" "$file"
echo "Backup: $file"
