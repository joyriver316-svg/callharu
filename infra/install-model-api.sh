#!/bin/bash
set -euo pipefail
umask 077
test "$(id -un)" = knowlearn
test "$HOME" = /home/knowlearn
base="$HOME/callharu-model-api"
conf="$HOME/project/config/nginx/conf.d/callharu.conf"
sockdir="${conf%/*}/callharu-models"
name=callharu-dev-model-api
nginx() { docker exec nginx-proxy nginx "$@"; }
test -f "$conf" && test ! -L "$conf" || exit 2
test ! -e "$base" && test ! -e "$sockdir" || { echo "Existing deployment requires review"; exit 3; }
test -r "$HOME/callharu/models/qwen3-1.7b/Qwen3-1.7B-Q4_K_M.gguf"
test -x "$HOME/callharu/models/llama/llama-server"
test -d "$HOME/callharu/models/supertonic-3"
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -ge 4194304 || { echo "Insufficient free memory"; exit 4; }
docker image inspect callharu-phone:server >/dev/null
nginx -t
mkdir "$base"
mkdir -m 711 "$sockdir"
mkdir -m 711 "$sockdir/run"
cd "$base"
started=0
changed=0
rollback() {
    trap - ERR
    if [ "$changed" = 1 ]; then
        cp -p original.conf "$conf"
        nginx -t && nginx -s reload
    fi
    if [ "$started" = 1 ]; then docker rm -f "$name" >/dev/null; fi
    mv "$sockdir" "$base/socket-failed"
    mv "$base" "$base.failed.$(date +%s)"
}
trap rollback ERR
tar -xf - model_api.py model_worker.py access.key route.inc
test "$(wc -c < access.key)" = 32
cp -p "$conf" original.conf
python3 - <<'PY'
from pathlib import Path
text=Path('original.conf').read_text()
anchor='    location /phone/ {'
include='    include /etc/nginx/conf.d/callharu-models/*.inc;'
if text.count(anchor)!=1 or '/ai-dev/' in text or 'server_name answerly.dplab.co.kr;' not in text or 'listen 443 ssl' not in text:
    raise SystemExit('Unexpected proxy configuration')
if include not in text:
    text=text.replace(anchor,include+'\n'+anchor)
Path('candidate.conf').write_text(text)
PY
docker run -d --pull=never --name "$name" --restart unless-stopped --init --network none --read-only \
  --log-driver none --tmpfs /tmp:rw,nosuid,nodev,size=384m --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 128 --memory 3g --cpus 1.5 --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -e CALLHARU_MODEL_ONLY=1 -e HF_HUB_OFFLINE=1 -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=1 \
  -e PYTHONPATH=/srv/callharu -v "$HOME/callharu/models:/srv/callharu/.models:ro" \
  -v "$base/model_api.py:/opt/inference/model_api.py:ro" -v "$base/model_worker.py:/opt/inference/model_worker.py:ro" \
  -v "$base/access.key:/opt/inference/access.key:ro" -v "$sockdir/run:/run/model:rw" \
  --entrypoint python callharu-phone:server -B -u /opt/inference/model_api.py
started=1
for i in $(seq 1 120); do
    if test -S "$sockdir/run/api.sock"; then break; fi
    test "$(docker inspect --format '{{.RestartCount}}' "$name")" = 0
    sleep 2
done
test -S "$sockdir/run/api.sock"
docker exec nginx-proxy test -S /etc/nginx/conf.d/callharu-models/run/api.sock
cmp "$conf" original.conf
install -m 644 route.inc "$sockdir/model.inc"
changed=1
cat candidate.conf > "$conf"
nginx -t
nginx -s reload
trap - ERR
echo MODEL_API_INSTALLED
