#!/bin/bash
# Run as knowlearn on 175.126.146.186 whenever the code or its keys change (scripts\Setup-Callharu-Server.cmd).
# Builds and starts the phone container. Touches only its own folder; no sudo.
#   install.sh dev    development: ~/callharu-dev, container callharu-dev-phone, local port 8027
# The production service under the new name is set up later; the old one (~/answerly) is never touched.
set -Eeuo pipefail
mode=${1:-}
case $mode in
  dev) base=$HOME/callharu-dev; svc=callharu-dev-phone; file=compose.dev.yaml; port=8027
       pages=app-dev.callharu.kr; tel=tel-dev.callharu.kr; conf=callharu-dev.conf ;;
  *) echo "Usage: install.sh dev. Nothing changed."; exit 1 ;;
esac
src=$base/deploy/src
secrets=$base/secrets
rel=$base/releases/$(date +%Y%m%d-%H%M%S)
umask 077
mkdir -p "$base/releases" "$secrets" "$base/data" "$base/models" "$base/dev" "$rel"
chmod 755 "$base" "$base/releases" "$base/models" "$rel"
exec 9>"$base/.lock"
flock -n 9
# Tests, documents and the 21 MB sample call are not needed to answer the phone.
tar -C "$src" --exclude='./test_*' --exclude='./*.pdf' --exclude='./*.md' --exclude='./*.cmd' \
  --exclude='./parking-four.json' -cf - . | tar -C "$rel" -xf -
cp "$rel/infra/$file" "$rel/compose.yaml"
chmod -R go+rX "$rel"

# Secrets are typed here or arrive over SSH from the administrator's PC. They are never shown.
setenv() {  # setenv NAME: stores the value read from standard input in the env file
  python3 -c '
import os, sys
path, name = sys.argv[1:]
value = sys.stdin.read().strip()
if not value or any(c in value for c in "\r\n\"\x27 "): sys.exit("Unusable value for " + name + ". Nothing stored.")
rows = dict(l.rstrip("\n").split("=", 1) for l in open(path, encoding="utf-8")) if os.path.exists(path) else {}
rows[name] = value
fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.write(fd, "".join(k + "=" + v + "\n" for k, v in rows.items()).encode())
os.close(fd)
os.replace(path + ".new", path)' "$secrets/env" "$1"
}
has() { grep -q "^$1=." "$secrets/env" 2>/dev/null; }
sent=$base/deploy/naver.env   # written by scripts\Setup-Callharu-Server.cmd from the PC's own key file
trap 'rm -f "$sent"' EXIT

if [ $mode = dev ]; then
  # No telephone company sends calls here yet. The secret is made here and never shown, so only
  # the measuring tool, which runs inside the container and reads the same file, can sign a call.
  [ -s "$secrets/kat-secret" ] || printf 'whsec_%s\n' "$(python3 -c 'import secrets; print(secrets.token_hex(24))')" > "$secrets/kat-secret"
  # The development database's password stays on the server: it goes from one file to the other.
  if ! has CG_DB_PASSWORD; then
    sed -n 's/^MARIADB_PASSWORD=//p' "$HOME/callharu-dev-db/init.env" | head -1 | setenv CG_DB_PASSWORD
    echo "Database password stored."
  fi
  # Customer names and numbers of bookings are stored encrypted with this key. It is made once and
  # kept: with another key the contacts already stored cannot be read. Production gets its own key
  # by a deliberate step, not here.
  if ! has CALLHARU_BOOKING_KEY; then
    python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())' | setenv CALLHARU_BOOKING_KEY
    echo "Booking contact key made."
  fi
elif [ ! -s "$secrets/kat-secret" ]; then
  read -rsp "KAT webhook signing secret (whsec_...): " value; echo
  value=$(printf %s "$value" | tr -d '[:space:]')
  case $value in whsec_*) ;; *) echo "That does not start with whsec_. Nothing changed."; rm -rf "$rel"; exit 1 ;; esac
  printf '%s\n' "$value" > "$secrets/kat-secret"
  unset value
  echo "Signing secret stored."
fi
chmod 400 "$secrets/kat-secret"

# Development uses the local voice only: no Naver keys, no database prompt, no default project.
if [ $mode != dev ]; then
if ! has NAVER_CLOVA_CLIENT_ID || ! has NAVER_CLOVA_CLIENT_SECRET; then
  line() { sed -n "s/^$1=//p" "$sent" 2>/dev/null | head -1; }
  if [ -n "$(line ID)" ] && [ -n "$(line KEY)" ]; then
    line ID | setenv NAVER_CLOVA_CLIENT_ID
    line KEY | setenv NAVER_CLOVA_CLIENT_SECRET
  else
    read -rsp "Naver API key ID (X-NCP-APIGW-API-KEY-ID): " value; echo
    printf %s "$value" | setenv NAVER_CLOVA_CLIENT_ID
    read -rsp "Naver API key (X-NCP-APIGW-API-KEY): " value; echo
    printf %s "$value" | setenv NAVER_CLOVA_CLIENT_SECRET
    unset value
  fi
  echo "Naver voice keys stored."
fi
rm -f "$sent"
if ! has CG_DB_PASSWORD; then
  read -rsp "MariaDB password of the callharu account: " value; echo
  printf %s "$value" | setenv CG_DB_PASSWORD
  unset value
  echo "Database password stored."
fi
if ! has CG_KAT_PROJECT; then
  read -rp "Number of the project that answers calls [1]: " value
  case ${value:=1} in *[!0-9]*) echo "Not a number. Nothing changed."; rm -rf "$rel"; exit 1 ;; esac
  printf %s "$value" | setenv CG_KAT_PROJECT
fi
fi
rm -f "$sent"
chmod 600 "$secrets/env"

previous=$(readlink -f "$base/current" 2>/dev/null || true)
export CALLHARU_HOME=$base CALLHARU_USER="$(id -u):$(id -g)"
compose() { docker compose -f "$1/compose.yaml" --project-directory "$1" "${@:2}"; }
healthy() {
  for _ in $(seq 40); do
    id=$(compose "$1" ps -q $svc)
    [ -n "$id" ] && [ "$(docker inspect -f '{{.State.Health.Status}}' "$id")" = healthy ] && return 0
    sleep 3
  done
  return 1
}
if [ -z "$previous" ] && ss -ltnH "sport = :$port" | grep -q .; then
  echo "Port $port is already in use on this server. Nothing started."
  rm -rf "$rel"
  exit 1
fi

compose "$rel" build $svc
# The model files (about 5 GB) are downloaded once into ~/callharu/models. The phone lines do
# not need them, so a failed download does not stop the release: run this script again later.
# Raise the number when the list of models changes; files already there are not fetched again.
ready=$base/models/.ready-2
if [ $mode = dev ] && [ ! -f "$ready" ] && [ -f "$HOME/answerly/models/.ready-2" ]; then
  # A copy, not a shared folder: the old service's folder goes away in a month. It is only read.
  echo "Copying the model files (about 5 GB) from the old service's folder."
  cp -a "$HOME/answerly/models/." "$base/models/"
fi
if [ ! -f "$ready" ]; then
  echo "Downloading the local speech and language models. This takes a few minutes."
  if compose "$rel" run --rm --no-deps -T $svc python -c \
    "import setup_models as m, setup_policy, setup_sense; m.install_asr(); m.install_whisper(); m.install_tts(); setup_policy.install(); setup_sense.install()"; then
    touch "$ready"
  else
    echo "The models were not installed. The phone service starts without them."
  fi
fi

compose "$rel" up -d --force-recreate $svc
if ! healthy "$rel"; then
  echo "$svc did not become healthy. Last log lines:"
  compose "$rel" logs --tail 30 $svc || true
  if [ -n "$previous" ] && [ -d "$previous" ]; then
    echo "Starting the previous release again: $previous"
    compose "$previous" up -d --build --force-recreate $svc
  else
    compose "$rel" down
  fi
  rm -rf "$rel"
  exit 1
fi
ln -sfn "$rel" "$base/current"
ls -1d "$base"/releases/* | head -n -3 | xargs -r rm -rf   # keep the three newest releases

if [ -f "$HOME/project/config/nginx/conf.d/$conf" ]; then
  # The container has a new address; nginx looks it up per request, so no reload is needed.
  code() { curl -s -o /dev/null -w '%{http_code}' --max-time 10 --retry 5 --retry-delay 2 --retry-all-errors \
    --resolve "$1:443:127.0.0.1" "https://$1$2" || true; }
  echo "https://$tel/phone/stream answers $(code $tel /phone/stream) through nginx (426 is correct)."
  echo "https://$pages/api/options answers $(code $pages /api/options) through nginx (200 is correct)."
else
  echo "nginx is not connected yet. Run scripts\Setup-Callharu-HTTPS.cmd once."
fi
setup=$(docker exec "$(compose "$rel" ps -q $svc)" python -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8017/policy-auth/status',timeout=5))['setup'])" 2>/dev/null || true)
if [ "$setup" = True ]; then
  echo "$svc is running. No administrator yet: run scripts\Open-Callharu-Admin.cmd to register one."
else
  echo "$svc is running."
fi
