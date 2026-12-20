#!/bin/bash
# Run as knowlearn on 175.126.146.186 (scripts\Setup-Answerly-HTTPS.cmd). Installs the dplab.co.kr certificate
# from ~/answerly-cert (asks for the sudo password once: the nginx ssl folder belongs to root) and adds
# conf.d/answerly.conf. No other site's file is touched.
set -Eeuo pipefail
domain=answerly.dplab.co.kr
ngx=$HOME/project/config/nginx
conf=$ngx/conf.d/answerly.conf
crt=$ngx/ssl/dplab.co.kr.crt
key=$ngx/ssl/dplab.co.kr.key
inbox=$HOME/answerly-cert
nginx() { docker exec nginx-proxy nginx "$@"; }
covers() { openssl x509 -in "$1" -noout -checkhost $domain 2>/dev/null | grep -q 'does match'; }

if [ ! -s "$crt" ]; then
  leaf=; chain=(); pk=
  for f in "$inbox"/*; do
    [ -f "$f" ] || continue
    if grep -q 'PRIVATE KEY-----' "$f"; then pk=$f
    elif grep -q 'BEGIN CERTIFICATE-----' "$f"; then
      if [ -z "$leaf" ] && covers "$f"; then leaf=$f; else chain+=("$f"); fi
    fi
  done
  if [ -z "$leaf" ] || [ -z "$pk" ]; then
    echo "Put the certificate (PEM, covering $domain) and its private key in $inbox first."
    echo "A .pfx file must be converted to PEM before uploading. Nothing changed."
    exit 1
  fi
  if grep -q 'ENCRYPTED' "$pk"; then echo "The private key has a passphrase; nginx cannot load it. Nothing changed."; exit 1; fi
  a=$(openssl x509 -in "$leaf" -noout -pubkey | openssl sha256)
  b=$(openssl pkey -in "$pk" -pubout 2>/dev/null | openssl sha256)
  [ "$a" = "$b" ] || { echo "The private key does not belong to the certificate. Nothing changed."; exit 1; }
  openssl x509 -in "$leaf" -noout -checkend 86400 >/dev/null || { echo "The certificate expires within a day. Nothing changed."; exit 1; }
  tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
  # Leaf first, then the chain files: each must end with a newline.
  for f in "$leaf" "${chain[@]}"; do sed -e '$a\' "$f"; done > "$tmp"
  echo "Certificate: $(openssl x509 -in "$leaf" -noout -subject -enddate | tr '\n' ' ')"
  echo "Installing it into $ngx/ssl needs the sudo password."
  sudo install -m 644 -o root -g root "$tmp" "$crt"
  sudo install -m 600 -o root -g root "$pk" "$key"
  rm -rf "$inbox"
  echo "Certificate installed; $inbox removed."
fi
covers "$crt" || { echo "$crt does not cover $domain. Nothing changed."; exit 1; }

nginx -t
[ -f "$conf" ] && cp -p "$conf" "$conf.bak.$(date +%Y%m%d_%H%M%S)"
cat > "$conf.new" <<'CONF'
# Answerly: phone calls (KAT Cloud media stream) and the management pages.
# Upstream: container answerly-phone:8017 (project_net-common), looked up per request so that
# nginx starts without it and needs no reload when it is recreated.
server {
    listen 80;
    server_name answerly.dplab.co.kr;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name answerly.dplab.co.kr;
    client_max_body_size 16m;

    ssl_certificate /etc/nginx/ssl/dplab.co.kr.crt;
    ssl_certificate_key /etc/nginx/ssl/dplab.co.kr.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header X-Content-Type-Options nosniff always;
    resolver 127.0.0.11 valid=30s;
    set $answerly http://answerly-phone:8017;

    # KAT Cloud opens one signed WebSocket per call.
    location /phone/ {
        proxy_pass $answerly;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
    }
    # Development: these calls go to a developer's PC that connected through SSH
    # (scripts\Open-Answerly-DevPhone.cmd), by way of the relay container. 502/503 while no PC is connected.
    location /phone-dev/ {
        set $answerly_dev http://answerly-dev:8017;
        rewrite ^/phone-dev/(.*)$ /phone/$1 break;
        proxy_pass $answerly_dev;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
    }
    # Management pages. The app requires sign-in and accepts them only on this host name.
    location / {
        proxy_pass $answerly;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
    }
}

# The customer portal. Upstream: container answerly-portal:8020, looked up per request.
server {
    listen 80;
    server_name answerlyapp.dplab.co.kr;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name answerlyapp.dplab.co.kr;
    client_max_body_size 18m;   # a document for the studio is at most 17 MB

    ssl_certificate /etc/nginx/ssl/dplab.co.kr.crt;
    ssl_certificate_key /etc/nginx/ssl/dplab.co.kr.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header Strict-Transport-Security "max-age=31536000" always;
    resolver 127.0.0.11 valid=30s;
    set $answerly_portal http://answerly-portal:8020;

    location / {
        proxy_pass $answerly_portal;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        # The portal limits requests by visitor and marks its cookies by scheme: say both, and
        # replace whatever the visitor sent under these names.
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 120s;
    }
}
CONF
mv "$conf.new" "$conf"
if ! nginx -t; then
  echo "nginx rejected answerly.conf. Removing it; nothing else changed."
  rm -f "$conf"
  nginx -t
  exit 1
fi
nginx -s reload
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 10 --retry 4 --retry-delay 2 --resolve "$1:443:127.0.0.1" "https://$1$2" || true; }
echo "https://$domain/ answers $(code $domain /) (307 expected), /phone/stream $(code $domain /phone/stream) (426 expected)"
echo "https://answerlyapp.dplab.co.kr/ answers $(code answerlyapp.dplab.co.kr /api/options) (200 expected; 502 until the portal is deployed)"
echo "https://map.knowlearn.kr/ still answers $(code map.knowlearn.kr /)"
echo "In the KAT console, send the number's calls to: wss://$domain/phone/stream"
echo "To answer on a developer's PC instead: wss://$domain/phone-dev/stream (scripts\Open-Answerly-DevPhone.cmd)"
