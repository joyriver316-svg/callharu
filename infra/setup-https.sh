#!/bin/bash
# Run once as administrator (Setup-Answerly-HTTPS.cmd), after Setup-Answerly-Server.cmd.
# Adds answerly to the shared certificate and appends one marked nginx block that forwards
# only the phone line. Other sites' blocks are not touched.
# Do not replace a bind-mounted config inode: always write with `cat >`.
set -Eeuo pipefail
test "$(id -u)" = 0
cd /opt/dp-platform
exec 9>/run/lock/answerly-https.lock
flock -n 9
domain=answerly.dplab.co.kr
conf=deploy/public-sites.conf
cert=/opt/dp-platform/letsencrypt/live/dp-platform-sites/fullchain.pem
probe=/opt/dp-platform/acme/.well-known/acme-challenge/answerly-preflight
stamp=$(date +%Y%m%d-%H%M%S)
nginx() { docker compose -f compose.server.yaml --project-directory /opt/dp-platform exec -T nginx nginx "$@"; }
reload() { nginx -t && nginx -s reload; }
# nginx reload takes a second or two, so every check retries.
fetch() { curl -sS -o /dev/null --max-time 10 --retry 8 --retry-delay 2 --retry-all-errors "$@"; }
names() { openssl x509 -in "$cert" -noout -ext subjectAltName | tr ',' '\n' | sed -n 's/^ *DNS://p'; }

nginx -t
if grep -Fq "server_name $domain;" "$conf"; then
  echo "Answerly already configured. Check the live site before making changes."
  exit 1
fi
backup=/var/backups/public-sites.conf.$stamp
cp -a "$conf" "$backup"
echo "Original config saved to $backup"
rollback() {
  trap - ERR
  echo "HTTPS setup failed. Removing only the new Answerly blocks."
  rm -f "$probe"
  sed '/^# BEGIN answerly\.dplab\.co\.kr$/,/^# END answerly\.dplab\.co\.kr$/d' "$conf" > "$backup.rollback"
  cat "$backup.rollback" > "$conf"
  reload
  exit 1
}
trap rollback ERR

# 1. The port 80 block must exist before Let's Encrypt can verify the domain.
cat >> "$conf" <<'HTTP'

# BEGIN answerly.dplab.co.kr
server {
    listen 80;
    server_name answerly.dplab.co.kr;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://answerly.dplab.co.kr$request_uri; }
}
# END answerly.dplab.co.kr
HTTP
reload
install -d -m 755 "$(dirname "$probe")"
echo ok > "$probe"
fetch -f --resolve "$domain:80:127.0.0.1" "http://$domain/.well-known/acme-challenge/answerly-preflight"
rm -f "$probe"

# 2. Expand the shared certificate. Every existing domain must be passed again,
#    otherwise that site loses HTTPS.
mapfile -t current < <(names)
test "${#current[@]}" -gt 0
if ! printf '%s\n' "${current[@]}" | grep -Fxq "$domain"; then
  tar -czf "/var/backups/letsencrypt-before-answerly.$stamp.tgz" -C /opt/dp-platform letsencrypt
  echo "Certificates saved to /var/backups/letsencrypt-before-answerly.$stamp.tgz"
  args=()
  for name in "${current[@]}" "$domain"; do args+=(-d "$name"); done
  echo "Requesting one certificate for: ${current[*]} $domain"
  docker run --rm -v /opt/dp-platform/letsencrypt:/etc/letsencrypt \
    -v /opt/dp-platform/acme:/var/www/certbot certbot/certbot:v5.8.0 \
    certonly --non-interactive --agree-tos --webroot -w /var/www/certbot \
    --cert-name dp-platform-sites --expand "${args[@]}"
fi
for name in "${current[@]}" "$domain"; do
  openssl x509 -in "$cert" -noout -checkhost "$name" | grep -q 'does match'
done

# 3. The 443 block goes in only after the certificate covers the domain.
cat >> "$conf" <<'HTTPS'
# BEGIN answerly.dplab.co.kr
server {
    listen 443 ssl;
    server_name answerly.dplab.co.kr;
    ssl_certificate /etc/letsencrypt/live/dp-platform-sites/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/dp-platform-sites/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header X-Content-Type-Options nosniff always;
    # answerly-phone is looked up per request, so nginx starts even when it is not running.
    resolver 127.0.0.11 valid=30s;
    # Phone calls: KAT Cloud opens one signed WebSocket per call.
    location /phone/ {
        set $answerly_phone http://answerly-phone:8017;
        proxy_pass $answerly_phone;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
    }
    # Management pages. The app requires sign-in and accepts them only on this host name.
    location / {
        set $answerly_admin http://answerly-phone:8017;
        proxy_pass $answerly_admin;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        client_max_body_size 16m;
    }
}
# END answerly.dplab.co.kr
HTTPS
reload
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 10 --resolve "$domain:443:127.0.0.1" "https://$domain$1" || true; }
# TLS and the new block work when the front page answers over a verified handshake
# (307 with the service running, 502 without it; 000 means the handshake failed).
for _ in $(seq 8); do
  [ "$(code /)" != 000 ] && break
  sleep 2
done
test "$(code /)" != 000
trap - ERR
# Other sites must still complete a verified TLS handshake with the new certificate.
# Removing the Answerly blocks would not repair them, so report instead of rolling back.
for name in "${current[@]}"; do
  fetch --resolve "$name:443:127.0.0.1" "https://$name/" ||
    echo "WARNING: https://$name/ did not respond. Check it now; certificates from before this run are in /var/backups."
done
phone=$(code /phone/stream)
if [ "$phone" = 426 ]; then
  echo "HTTPS configured. In the KAT console, send the number's calls to: wss://$domain/phone/stream"
else
  echo "HTTPS configured, but /phone/stream answered $phone instead of 426. Run Setup-Answerly-Server.cmd."
fi
