#!/bin/bash
# Run as knowlearn on 175.126.146.186 whenever the code or its keys change (scripts\Setup-Answerly-Server.cmd).
# Builds and starts the answerly-phone container. Touches only ~/answerly; no sudo.
set -Eeuo pipefail
base=$HOME/answerly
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
cp "$rel/infra/compose.yaml" "$rel/compose.yaml"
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
sent=$base/deploy/naver.env   # written by scripts\Setup-Answerly-Server.cmd from the PC's own key file
trap 'rm -f "$sent"' EXIT

if [ ! -s "$secrets/kat-secret" ]; then
  read -rsp "KAT webhook signing secret (whsec_...): " value; echo
  value=$(printf %s "$value" | tr -d '[:space:]')
  case $value in whsec_*) ;; *) echo "That does not start with whsec_. Nothing changed."; rm -rf "$rel"; exit 1 ;; esac
  printf '%s\n' "$value" > "$secrets/kat-secret"
  unset value
  echo "Signing secret stored."
fi
chmod 400 "$secrets/kat-secret"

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
  read -rsp "MariaDB password of the answerly account: " value; echo
  printf %s "$value" | setenv CG_DB_PASSWORD
  unset value
  echo "Database password stored."
fi
if ! has CG_KAT_PROJECT; then
  read -rp "Number of the project that answers calls [1]: " value
  case ${value:=1} in *[!0-9]*) echo "Not a number. Nothing changed."; rm -rf "$rel"; exit 1 ;; esac
  printf %s "$value" | setenv CG_KAT_PROJECT
fi
chmod 600 "$secrets/env"

previous=$(readlink -f "$base/current" 2>/dev/null || true)
export ANSWERLY_HOME=$base ANSWERLY_USER="$(id -u):$(id -g)"
compose() { docker compose -f "$1/compose.yaml" --project-directory "$1" "${@:2}"; }
healthy() {
  for _ in $(seq 40); do
    id=$(compose "$1" ps -q answerly-phone)
    [ -n "$id" ] && [ "$(docker inspect -f '{{.State.Health.Status}}' "$id")" = healthy ] && return 0
    sleep 3
  done
  return 1
}
if [ -z "$previous" ] && ss -ltnH 'sport = :8017' | grep -q .; then
  echo "Port 8017 is already in use on this server. Nothing started."
  rm -rf "$rel"
  exit 1
fi

compose "$rel" build answerly-phone
# The model files (about 5 GB) are downloaded once into ~/answerly/models. The phone lines do
# not need them, so a failed download does not stop the release: run this script again later.
# Raise the number when the list of models changes; files already there are not fetched again.
ready=$base/models/.ready-2
if [ ! -f "$ready" ]; then
  echo "Downloading the local speech and language models. This takes a few minutes."
  if compose "$rel" run --rm --no-deps -T answerly-phone python -c \
    "import setup_models as m, setup_policy, setup_sense; m.install_asr(); m.install_whisper(); m.install_tts(); setup_policy.install(); setup_sense.install()"; then
    touch "$ready"
  else
    echo "The models were not installed. The phone service starts without them."
  fi
fi

compose "$rel" up -d --force-recreate answerly-phone
if ! healthy "$rel"; then
  echo "answerly-phone did not become healthy. Last log lines:"
  compose "$rel" logs --tail 30 answerly-phone || true
  if [ -n "$previous" ] && [ -d "$previous" ]; then
    echo "Starting the previous release again: $previous"
    compose "$previous" up -d --build --force-recreate answerly-phone
  else
    compose "$rel" down
  fi
  rm -rf "$rel"
  exit 1
fi
ln -sfn "$rel" "$base/current"
# The relay for calls sent to /phone-dev/stream (scripts\Open-Answerly-DevPhone.cmd). Not needed to answer the phone.
compose "$rel" up -d --force-recreate answerly-dev || echo "The development relay did not start. The phone service is not affected."
# The customer portal. The phone lines and the management pages do not depend on it.
if compose "$rel" up -d --force-recreate answerly-portal; then
  state=starting
  for _ in $(seq 30); do
    state=$(docker inspect -f '{{.State.Health.Status}}' "$(compose "$rel" ps -q answerly-portal)" 2>/dev/null || true)
    [ "$state" = healthy ] && break
    sleep 3
  done
  [ "$state" = healthy ] || { echo "answerly-portal is $state. Last log lines:"; compose "$rel" logs --tail 20 answerly-portal || true; }
else
  echo "The portal did not start. The phone service is not affected."
fi
ls -1d "$base"/releases/* | head -n -3 | xargs -r rm -rf   # keep the three newest releases

if [ -f "$HOME/project/config/nginx/conf.d/answerly.conf" ]; then
  # The container has a new address; nginx looks it up per request, so no reload is needed.
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 --retry 5 --retry-delay 2 --retry-all-errors \
    --resolve answerly.dplab.co.kr:443:127.0.0.1 https://answerly.dplab.co.kr/phone/stream || true)
  echo "https://answerly.dplab.co.kr/phone/stream answers $code through nginx (426 is correct)."
  if grep -q answerlyapp "$HOME/project/config/nginx/conf.d/answerly.conf"; then
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 --retry 5 --retry-delay 2 --retry-all-errors \
      --resolve answerlyapp.dplab.co.kr:443:127.0.0.1 https://answerlyapp.dplab.co.kr/api/options || true)
    echo "https://answerlyapp.dplab.co.kr/ answers $code through nginx (200 is correct)."
  else
    echo "The portal is not connected to nginx yet. Run scripts\Setup-Answerly-HTTPS.cmd once."
  fi
else
  echo "nginx is not connected yet. Run scripts\Setup-Answerly-HTTPS.cmd once."
fi
setup=$(docker exec "$(compose "$rel" ps -q answerly-phone)" python -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8017/policy-auth/status',timeout=5))['setup'])" 2>/dev/null || true)
if [ "$setup" = True ]; then
  echo "answerly-phone is running. No administrator yet: run scripts\Open-Answerly-Admin.cmd to register one."
else
  echo "answerly-phone is running. Sign in at https://answerly.dplab.co.kr/"
fi
