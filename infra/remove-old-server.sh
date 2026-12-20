#!/bin/bash
# Run as administrator on the old shared server 1.234.5.214 (scripts\Remove-Old-Server.cmd).
# Removes Answerly and Pickin for good: containers, images, files, nginx blocks, deploy key,
# and both names from the shared certificate. answerly.dplab.co.kr now points at another
# server, so a certificate that still lists it could never renew, for any site here.
set -Eeuo pipefail
test "$(id -u)" = 0
exec 9>/run/lock/remove-answerly-pickin.lock
flock -n 9
gone=(answerly.dplab.co.kr pickin.dplab.co.kr)
conf=/opt/dp-platform/deploy/public-sites.conf
cert=/opt/dp-platform/letsencrypt/live/dp-platform-sites/fullchain.pem
keys=/home/dplab/.ssh/authorized_keys
stamp=$(date +%Y%m%d-%H%M%S)
nginx() { docker compose -f /opt/dp-platform/compose.server.yaml --project-directory /opt/dp-platform exec -T nginx nginx "$@"; }

cat <<TEXT
This removes Answerly and Pickin from this server for good:
  - containers and images: answerly-phone, pickin-api, pickin-phone
  - /opt/answerly and /opt/pickin (releases, keys, access code, policy DB, call history, recordings)
  - /opt/dp-platform/web/pickin, /home/dplab/pickin-deploy, /home/dplab/answerly-deploy
  - the GitHub deploy key in authorized_keys
  - their nginx blocks, and both names from the shared certificate (it is issued again)
Other sites keep their blocks. It cannot be undone from this server.
TEXT
# A pasted sudo password often carries an extra line break; drop it and ignore empty answers.
while read -r -t 0.5 -n 1000 _; do :; done
answer=
while [ -z "$answer" ]; do
  read -rp "Type remove to continue (or no to stop): " answer || { echo; echo "No input. Nothing changed."; exit 1; }
  answer=$(printf %s "$answer" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]')
done
[ "$answer" = remove ] || { echo "You typed something else. Nothing changed."; exit 1; }

# 1. Certificate first, while nothing else has changed: issue it again without the two names.
mapfile -t all < <(openssl x509 -in "$cert" -noout -ext subjectAltName | tr ',' '\n' | sed -n 's/^ *DNS://p')
keep=(); args=()
for name in "${all[@]}"; do
  case " ${gone[*]} " in *" $name "*) ;; *) keep+=("$name"); args+=(-d "$name") ;; esac
done
[ "${#keep[@]}" -ge 1 ]
if [ "${#keep[@]}" -ne "${#all[@]}" ]; then
  tar -C /opt/dp-platform -czf "/var/backups/letsencrypt-before-removal.$stamp.tgz" letsencrypt
  echo "Requesting one certificate for: ${keep[*]}"
  if ! docker run --rm -v /opt/dp-platform/letsencrypt:/etc/letsencrypt \
      -v /opt/dp-platform/acme:/var/www/certbot certbot/certbot:v5.8.0 \
      certonly --non-interactive --agree-tos --webroot -w /var/www/certbot \
      --cert-name dp-platform-sites --renew-with-new-domains "${args[@]}"; then
    echo "The certificate could not be issued again. Nothing was removed."
    echo "The certificate from before is unchanged; a copy is in /var/backups/letsencrypt-before-removal.$stamp.tgz"
    exit 1
  fi
  for name in "${keep[@]}"; do
    openssl x509 -in "$cert" -noout -checkhost "$name" | grep -q 'does match'
  done
  echo "Certificate now covers: ${keep[*]}"
fi

# 2. nginx: drop the four blocks. Write with `cat >` to keep the bind-mounted file's inode.
nginx -t
backup=/var/backups/public-sites.conf.$stamp
cp -a "$conf" "$backup"
echo "Original config saved to $backup"
python3 - "$conf" "$backup.new" <<'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
for name in ("answerly.dplab.co.kr", "pickin.dplab.co.kr"):
    block = re.compile(r"\n?# BEGIN %s\n.*?# END %s\n" % (re.escape(name), re.escape(name)), re.S)
    for found in block.findall(text):
        if found.count("server_name %s;" % name) != found.count("server_name"):
            sys.exit("A %s block is not the one the setup scripts wrote. Nothing changed." % name)
    text = block.sub("\n", text)
if "pickin" in text or "answerly" in text:
    sys.exit("Something outside the marked blocks mentions Pickin or Answerly. Nothing changed.")
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(text.rstrip("\n") + "\n")
PY
cat "$backup.new" > "$conf"
rm -f "$backup.new"
if ! nginx -t; then
  echo "nginx rejected the change. Restoring the original config. No file was removed."
  cat "$backup" > "$conf"
  nginx -t
  exit 1
fi
nginx -s reload
echo "nginx no longer serves Answerly or Pickin, and uses the new certificate."

# 3. Containers and images.
for project in answerly pickin; do
  left=$(docker ps -aq --filter label=com.docker.compose.project=$project)
  [ -z "$left" ] || docker rm -f $left
done
docker image rm -f answerly-phone:server pickin-api:server pickin-phone:server 2>/dev/null || true
docker builder prune -f >/dev/null 2>&1 || true

# 4. Files and the deploy key.
rm -rf /opt/answerly /opt/pickin /opt/dp-platform/web/pickin /home/dplab/pickin-deploy /home/dplab/answerly-deploy
if grep -q 'pickin-github-deploy' "$keys"; then
  before=$(wc -l < "$keys")
  grep -v 'pickin-github-deploy' "$keys" > "$keys.without-pickin" || true
  if [ -s "$keys.without-pickin" ] && [ "$(wc -l < "$keys.without-pickin")" -eq $((before - 1)) ]; then
    cat "$keys.without-pickin" > "$keys"   # same file, same owner
    echo "Deploy key removed."
  else
    echo "WARNING: authorized_keys was not what was expected. The deploy key is still there."
  fi
  rm -f "$keys.without-pickin"
fi
rm -f /home/dplab/.ssh/authorized_keys.before-pickin-deploy

# 5. Checks.
for name in "${keep[@]}"; do
  curl -sS -o /dev/null --max-time 10 --retry 4 --retry-delay 2 --resolve "$name:443:127.0.0.1" "https://$name/" \
    && echo "https://$name/ answers" \
    || echo "WARNING: https://$name/ did not respond. Original nginx config: $backup"
done
docker ps --format '{{.Names}}' | grep -iE 'pickin|answerly' && echo "WARNING: a container is still running." || echo "No Answerly or Pickin container is running."
free -m | sed -n '1,2p'
df -h / | tail -1
echo "Removed. Kept: backups in /var/backups."
