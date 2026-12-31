#!/bin/sh
set -eu
umask 077
cd "$HOME/callharu-dev-db"
test -d app/scripts
test -d "$HOME/callharu/models/policy-embed"
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -ge 6291456
mkdir -p app/.home/private-voice
if [ ! -e app/.home/private-voice/access.key ]; then
    openssl rand 32 > app/.home/private-voice/access.key
fi
docker run -d --name callharu-private-voice --restart unless-stopped --pull=never \
    --network none --init --read-only --tmpfs /tmp:rw,nosuid,nodev,size=384m \
    --cap-drop ALL --security-opt no-new-privileges --pids-limit 160 --memory 5g --cpus 2 \
    --user "$(id -u):$(id -g)" -e HOME=/tmp -e CALLHARU_MODEL_ONLY=1 -e HF_HUB_OFFLINE=1 \
    -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=1 \
    -v "$HOME/callharu/models:/srv/callharu/.models:ro" \
    -v "$PWD/app/.home/private-voice:/run/private-voice:rw" \
    -v "$PWD/app/scripts:/srv/callharu/scripts:ro" \
    -v "$PWD/app/admin:/srv/callharu/admin:ro" \
    -v "$PWD/app/app:/srv/callharu/app:ro" \
    -v "$PWD/app/core:/srv/callharu/core:ro" \
    -v "$PWD/app/voice:/srv/callharu/voice:ro" \
    -v "$PWD/app/phone:/srv/callharu/phone:ro" \
    -v "$PWD/app/shared:/srv/callharu/shared:ro" \
    -v "$PWD/app/labs:/srv/callharu/labs:ro" \
    -w /srv/callharu --entrypoint python callharu-private-voice:dev -B -u scripts/start/local/private_voice.py
