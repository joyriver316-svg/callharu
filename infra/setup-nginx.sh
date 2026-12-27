#!/bin/bash
# Run as knowlearn on 175.126.146.186 (scripts\Setup-Callharu-HTTPS.cmd). Installs the callharu.kr
# certificate from ~/callharu-cert into conf.d/callharu-ssl (this account's own folder: the nginx
# ssl folder belongs to root, so no sudo is needed this way) and adds one file of its own to
# conf.d. No other site's file is touched, and nothing of the old service (answerly.conf, the
# dplab.co.kr certificate).
#   setup-nginx.sh dev    the four development addresses -> container callharu-dev-phone
set -Eeuo pipefail
mode=${1:-}
case $mode in
  dev) hosts="dev.callharu.kr app-dev.callharu.kr admin-dev.callharu.kr tel-dev.callharu.kr"
       upstream=callharu-dev-phone; name=callharu-dev ;;
  *) echo "Usage: setup-nginx.sh dev. Nothing changed."; exit 1 ;;
esac
ngx=$HOME/project/config/nginx
conf=$ngx/conf.d/$name.conf
crt=$ngx/conf.d/callharu-ssl/callharu.kr.crt
key=$ngx/conf.d/callharu-ssl/callharu.kr.key
inbox=$HOME/callharu-cert
nginx() { docker exec nginx-proxy nginx "$@"; }
covers() {
  for host in $hosts; do
    openssl x509 -in "$1" -noout -checkhost "$host" 2>/dev/null | grep -q 'does match' || return 1
  done
}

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
    echo "Put the certificate (PEM, covering $hosts) and its private key in $inbox first."
    echo "A .pfx file must be converted to PEM before uploading. Nothing changed."
    exit 1
  fi
  if grep -q 'ENCRYPTED' "$pk"; then echo "The private key has a passphrase; nginx cannot load it. Nothing changed."; exit 1; fi
  a=$(openssl x509 -in "$leaf" -noout -pubkey | openssl sha256)
  b=$(openssl pkey -in "$pk" -pubout 2>/dev/null | openssl sha256)
  [ "$a" = "$b" ] || { echo "The private key does not belong to the certificate. Nothing changed."; exit 1; }
  openssl x509 -in "$leaf" -noout -checkend 86400 >/dev/null || { echo "The certificate expires within a day. Nothing changed."; exit 1; }
  echo "Certificate: $(openssl x509 -in "$leaf" -noout -subject -enddate | tr '\n' ' ')"
  (umask 077; mkdir -p "${crt%/*}")
  # Leaf first, then the chain files: each must end with a newline. Only this account reads the key.
  for f in "$leaf" "${chain[@]}"; do sed -e '$a\' "$f"; done > "$crt"
  install -m 600 "$pk" "$key"
  chmod 644 "$crt"
  rm -rf "$inbox"
  echo "Certificate installed; $inbox removed."
fi
covers "$crt" || { echo "$crt does not cover $hosts. Nothing changed."; exit 1; }

nginx -t
[ -f "$conf" ] && cp -p "$conf" "$conf.bak.$(date +%Y%m%d_%H%M%S)"
sed -e "s/@HOSTS@/$hosts/" -e "s/@UPSTREAM@/$upstream/" > "$conf.new" <<'CONF'
# Callharu development: dev (home), app-dev (customer), admin-dev (admin), tel-dev (KAT phone).
# Upstream: container @UPSTREAM@:8017 (project_net-common), looked up per request so that
# nginx starts without it and needs no reload when it is created. 502 until that container exists.
# Certificate: conf.d/callharu-ssl (the ssl folder is root-owned; move there with sudo if wanted).
server {
    listen 80;
    server_name @HOSTS@;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name @HOSTS@;
    client_max_body_size 18m;

    ssl_certificate /etc/nginx/conf.d/callharu-ssl/callharu.kr.crt;
    ssl_certificate_key /etc/nginx/conf.d/callharu-ssl/callharu.kr.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header X-Content-Type-Options nosniff always;
    resolver 127.0.0.11 valid=30s;
    set $callharu_dev http://@UPSTREAM@:8017;

    # KAT Cloud opens one signed WebSocket per call.
    location /phone/ {
        proxy_pass $callharu_dev;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
    }
    location / {
        proxy_pass $callharu_dev;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_read_timeout 120s;
    }
}
CONF
mv "$conf.new" "$conf"
if ! nginx -t; then
  echo "nginx rejected $name.conf. Removing it; nothing else changed."
  rm -f "$conf"
  nginx -t
  exit 1
fi
nginx -s reload
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 10 --retry 4 --retry-delay 2 --resolve "$1:443:127.0.0.1" "https://$1$2" || true; }
for host in $hosts; do echo "https://$host/ answers $(code $host /) (307 expected; 502 until $upstream runs)"; done
echo "The old address still answers: https://answerly.dplab.co.kr/ $(code answerly.dplab.co.kr /)"
echo "Another site still answers: https://map.knowlearn.kr/ $(code map.knowlearn.kr /)"
