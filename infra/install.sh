#!/bin/bash
# Run as administrator whenever the code or its keys change (Setup-Answerly-Server.cmd).
# Builds and starts the answerly-phone container. Touches only /opt/answerly.
set -Eeuo pipefail
test "$(id -u)" = 0
exec 9>/run/lock/answerly.lock
flock -n 9
src=/home/dplab/answerly-deploy/src
base=/opt/answerly
secrets=$base/secrets
rel=$base/releases/$(date +%Y%m%d-%H%M%S)
uid=10002  # the container user; not Pickin's, so neither service can read the other's secrets
pickin=/opt/pickin/secrets

install -d -m 755 "$base" "$base/releases" "$rel"
install -d -m 700 -o $uid -g $uid "$secrets" "$base/data"
# Tests, documents and the 21 MB sample call are not needed to answer the phone.
tar -C "$src" --exclude='./test_*' --exclude='./*.pdf' --exclude='./*.md' --exclude='./*.cmd' \
  --exclude='./parking-four.json' -cf - . | tar -C "$rel" -xf -
cp "$rel/infra/compose.yaml" "$rel/compose.yaml"

# Secrets are typed or copied here, on the server, and never shown.
ask() { read -rp "$1 [Y/n] " a; case $a in n|N) return 1 ;; *) return 0 ;; esac; }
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

if [ ! -s "$secrets/kat-secret" ]; then
  if [ -s "$pickin/kat-secret" ] && ask "Use the KAT signing secret already stored for Pickin (same KAT account)?"; then
    install -m 400 "$pickin/kat-secret" "$secrets/kat-secret"
  else
    read -rsp "KAT webhook signing secret (whsec_...): " value; echo
    value=$(printf %s "$value" | tr -d '[:space:]')
    case $value in whsec_*) ;; *) echo "That does not start with whsec_. Nothing changed."; exit 1 ;; esac
    (umask 077; printf '%s\n' "$value" > "$secrets/kat-secret")
    unset value
  fi
  echo "Signing secret stored."
fi
chown $uid:$uid "$secrets/kat-secret"
chmod 400 "$secrets/kat-secret"

if ! has NAVER_CLOVA_CLIENT_ID || ! has NAVER_CLOVA_CLIENT_SECRET; then
  field() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8-sig")).get(sys.argv[2], ""))' "$pickin/config.json" "$1" 2>/dev/null || true; }
  if [ -n "$(field naverTtsApiKeyId)" ] && ask "Use the Naver voice keys already stored for Pickin?"; then
    field naverTtsApiKeyId | setenv NAVER_CLOVA_CLIENT_ID
    field naverTtsApiKey | setenv NAVER_CLOVA_CLIENT_SECRET
  else
    read -rsp "Naver API key ID (X-NCP-APIGW-API-KEY-ID): " value; echo
    printf %s "$value" | setenv NAVER_CLOVA_CLIENT_ID
    read -rsp "Naver API key (X-NCP-APIGW-API-KEY): " value; echo
    printf %s "$value" | setenv NAVER_CLOVA_CLIENT_SECRET
    unset value
  fi
  echo "Naver voice keys stored."
fi
if ! has CG_KAT_PROJECT; then
  read -rp "Number of the project that answers calls [1]: " value
  case ${value:=1} in *[!0-9]*) echo "Not a number. Nothing changed."; exit 1 ;; esac
  printf %s "$value" | setenv CG_KAT_PROJECT
fi
chown root:root "$secrets/env"
chmod 600 "$secrets/env"

previous=$(readlink -f "$base/current" 2>/dev/null || true)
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

compose "$rel" up -d --build --force-recreate answerly-phone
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
# Keep the three newest releases; the disk is small.
ls -1d "$base"/releases/* | head -n -3 | xargs -r rm -rf

if grep -Fq 'answerly-phone:8017' /opt/dp-platform/deploy/public-sites.conf; then
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 --retry 5 --retry-delay 2 --retry-all-errors \
    --resolve answerly.dplab.co.kr:443:127.0.0.1 https://answerly.dplab.co.kr/phone/stream || true)
  echo "https://answerly.dplab.co.kr/phone/stream answers $code through nginx (426 is correct)."
else
  echo "nginx is not connected yet. Run Setup-Answerly-HTTPS.cmd once."
fi
free -m | sed -n '1,2p'
echo "answerly-phone is running. Next: Open-Answerly-Admin.cmd to create the administrator and the project."
