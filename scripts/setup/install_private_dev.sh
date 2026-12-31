set -eu
umask 077
test "$(id -un)" = knowlearn
test "$HOME" = /home/knowlearn
echo AUTHENTICATED
base="$HOME/callharu-portal-dev"
name=callharu-portal-dev
if [ -e "$base" ] || [ -L "$base" ]; then
  test ! -L "$base" && test -f "$base/app/data/.dev-only" && test -S "$base/run/portal.sock" || { echo EXISTING-DEV-NEEDS-REVIEW; exit 2; }
  test "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$name")" = none
else
  services=$(docker ps -a --format '{{.Names}}')
  if printf '%s\n' "$services" | grep -Ei 'callharu.*(dev|stage|test)' | grep -Ev '^callharu-dev(-[0-9]+)?$'; then
    echo EXISTING-DEV-NEEDS-REVIEW; exit 2
  fi
  for path in "$HOME"/callharu-dev* "$HOME"/callharu-test* "$HOME"/callharu/dev/*.sqlite* "$HOME"/callharu/dev/*.db; do
    if test -e "$path"; then echo EXISTING-DEV-NEEDS-REVIEW; exit 2; fi
  done
  docker image inspect callharu-phone:server >/dev/null
  test -d "$HOME/callharu/models"
  command -v curl >/dev/null
  echo SEND-SNAPSHOT
  stage=$(mktemp -d "$HOME/.callharu-dev.XXXXXX")
  mkdir "$stage/app" "$stage/run"
  head -c ARCHIVE_SIZE > "$stage/seed.tgz"
  echo "ARCHIVE_SHA  $stage/seed.tgz" | sha256sum -c --status
  tar xzf "$stage/seed.tgz" -C "$stage/app" --no-same-owner
  unlink "$stage/seed.tgz"
  test -s "$stage/app/data/callharu-beta.sqlite"
  (cd "$stage/app" && sha256sum -c --status seed.sha256)
  echo DEV-SNAPSHOT-VERIFIED
  touch "$stage/app/data/.dev-only"
  mv -T -n "$stage" "$base"
  test ! -e "$stage"
docker run -d --name callharu-portal-dev --restart unless-stopped --init \
  --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" --cpus 1 --memory 3g --tmpfs /tmp \
  -e CALLHARU_PRIVATE_DEV=1 -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
  -v "$base/app:/srv/callharu:ro" -v "$base/app/data:/srv/callharu/data:rw" \
  -v "$base/run:/run/dev:rw" -v "$HOME/callharu/models:/srv/callharu/.models:ro" \
  -w /srv/callharu --entrypoint python callharu-phone:server -B -m scripts.start.local.dev_portal_server
fi
for n in $(seq 1 35); do
  if [ -S "$base/run/portal.sock" ]; then
    status=$(curl --max-time 3 -fsS --unix-socket "$base/run/portal.sock" http://127.0.0.1:8030/__home || true)
    if [ "$status" = 'Callharu private dev | server SQLite' ]; then
      echo DEV-READY
      read -r unused || true
      exit 0
    fi
  fi
  sleep 1
done
echo DEV-START-FAILED
exit 1
