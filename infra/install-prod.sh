#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[[ $(id -un) == callharu && $HOME == /home/callharu ]]
export CALLHARU_HOME="$HOME/callharu-prod" CALLHARU_USER="$(id -u):$(id -g)"
base=$CALLHARU_HOME
rel=$(realpath "$(dirname "$0")/..")
cd "$base"
exec 9>.deploy.lock
flock -n 9
[[ $(dirname "$rel") == "$base/releases" ]]
mkdir -p data models public-keys secrets backups
chmod 700 secrets backups
previous=$(readlink -e current || true)
compose() {
  local dir=$1
  shift
  RELEASE="${dir##*/}" docker compose --project-directory "$dir" -f "$dir/infra/compose.prod.yaml" "$@"
}
if [[ ! -f secrets/env && ! -f secrets/mariadb.env && ! -e current ]]; then
  if docker volume inspect callharu-prod_database >/dev/null 2>&1; then
    echo 'Existing database volume without credentials. Restore secrets first.' >&2
    exit 1
  fi
  python3 - <<'PY'
import secrets
pw = secrets.token_hex(32)
with open('secrets/mariadb.env','x') as db:
    print('MARIADB_ROOT_PASSWORD='+secrets.token_hex(32), 'MARIADB_PASSWORD='+pw, sep='\n',file=db)
with open('secrets/env','x') as app:
    print('CG_DB_PASSWORD='+pw,'CALLHARU_BOOKING_KEY='+secrets.token_urlsafe(32)+'=',sep='\n',file=app)
PY
fi
grep -q '^CG_DB_PASSWORD=.' secrets/env
grep -q '^CALLHARU_BOOKING_KEY=.' secrets/env
grep -q '^MARIADB_PASSWORD=.' secrets/mariadb.env
compose "$rel" config --quiet
if [[ -z $previous ]]; then
  for name in callharu-prod callharu-prod-mariadb; do
    if docker container inspect "$name" >/dev/null 2>&1; then
      [[ $(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$name") == callharu-prod ]]
    fi
  done
fi
web=/var/www/callharu
static=$(mktemp -d "$web/${rel##*/}-XXXXXX")
cp -R "$rel/talk/." "$static/"
mkdir -p "$static/shared"
cp -R "$rel/shared/assets" "$static/shared/"
chmod -R a+rX "$static"
compose "$rel" build callharu-prod
compose "$rel" up -d --wait --wait-timeout 180 --no-recreate callharu-prod-mariadb
bash "$rel/infra/backup-prod.sh"
if ! compose "$rel" up -d --no-deps --wait --wait-timeout 180 callharu-prod ||
   ! curl -fsS --max-time 10 -H 'Host: callharu.kr' http://127.0.0.1:8017/api/options >/dev/null ||
   ! curl -fsS --max-time 10 -H 'Host: callharu.kr' http://127.0.0.1:8017/api/haru-options >/dev/null; then
  if [[ -n $previous ]]; then
    compose "$previous" up -d --no-deps --wait --wait-timeout 180 callharu-prod
  else
    compose "$rel" stop callharu-prod
  fi
  exit 1
fi
ln -sfn "$static" "$web/current.next"
mv -Tf "$web/current.next" "$web/current"
ln -sfn "$rel" current.next
mv -Tf current.next current
echo "Active release: $rel"
