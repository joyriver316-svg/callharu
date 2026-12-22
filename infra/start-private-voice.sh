#!/bin/sh
set -eu
umask 077
cd "$HOME/answerly-dev-db"
test -d app/scripts
test -d "$HOME/answerly/models/policy-embed"
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -ge 6291456
mkdir -p app/.home/private-voice
if [ ! -e app/.home/private-voice/access.key ]; then
    openssl rand 32 > app/.home/private-voice/access.key
fi
docker run -d --name answerly-private-voice --restart unless-stopped --pull=never \
    --network none --init --read-only --tmpfs /tmp:rw,nosuid,nodev,size=384m \
    --cap-drop ALL --security-opt no-new-privileges --pids-limit 160 --memory 5g --cpus 2 \
    --user "$(id -u):$(id -g)" -e HOME=/tmp -e ANSWERLY_MODEL_ONLY=1 -e HF_HUB_OFFLINE=1 \
    -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=1 \
    -v "$HOME/answerly/models:/srv/answerly/.models:ro" \
    -v "$PWD/app/.home/private-voice:/run/private-voice:rw" \
    -v "$PWD/app/scripts:/srv/answerly/scripts:ro" \
    -v "$PWD/app/admin:/srv/answerly/admin:ro" \
    -v "$PWD/app/portal:/srv/answerly/portal:ro" \
    -v "$PWD/app/shared:/srv/answerly/shared:ro" \
    -v "$PWD/app/labs:/srv/answerly/labs:ro" \
    -w /srv/answerly --entrypoint python answerly-private-voice:dev -B -u scripts/private_voice.py
