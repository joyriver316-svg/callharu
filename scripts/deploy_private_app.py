"""First install only, using existing isolated DB, admin and voice services."""
import io
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dev_maria import SSH, SERVER

setup = """
set -eu
umask 077
cd "$HOME/callharu-dev-db"
test "$(docker inspect -f '{{.Id}}' callharu-dev-mariadb | cut -c1-12)" = deaf0ef3b947
test "$(docker inspect -f '{{.State.Running}}' callharu-dev-mariadb)" = true
test -S manager/ipc/admin.sock
test -S app/.home/private-voice/api.sock
test -s app/.home/remote-dev.key
test -s app/.home/dev-booking.key
docker image inspect callharu-private-app:dev >/dev/null
mkdir dev8030
cd dev8030
mkdir -p .home/private-voice data/development
tar xzf -
cp ../app/.home/remote-dev.key ../app/.home/dev-booking.key .home/
docker run --rm --network host --read-only --tmpfs /tmp:rw,nosuid,nodev,size=256m --cap-drop ALL --security-opt no-new-privileges --user 1000:1000 --memory 1g --cpus 2 --init -e HOME=/tmp -e TZ=Asia/Seoul -e CALLHARU_PRIVATE_APP=1 -v "$PWD:/app:ro" -v "$PWD/.home:/app/.home" -v "$PWD/data/development:/app/data/development" -v "$HOME/callharu-dev-db/manager/ipc:/run/manager:ro" -v "$HOME/callharu-dev-db/app/.home/private-voice:/app/.home/private-voice:ro" -w /app --entrypoint python callharu-private-app:dev -I -B scripts/local_portal.py --check-db
docker run -d --name callharu-dev-8030 --network host --read-only --tmpfs /tmp:rw,nosuid,nodev,size=256m --cap-drop ALL --security-opt no-new-privileges --user 1000:1000 --memory 1g --cpus 2 --init --restart unless-stopped -e HOME=/tmp -e TZ=Asia/Seoul -e CALLHARU_PRIVATE_APP=1 -v "$PWD:/app:ro" -v "$PWD/.home:/app/.home" -v "$PWD/data/development:/app/data/development" -v "$HOME/callharu-dev-db/manager/ipc:/run/manager:ro" -v "$HOME/callharu-dev-db/app/.home/private-voice:/app/.home/private-voice:ro" -w /app --entrypoint python callharu-private-app:dev -I -B scripts/local_portal.py
"""


def package():
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as tar:
        for folder in ('portal','shared','admin','phone','service','labs','home','web/fonts','scripts'):
            for f in (ROOT/folder).iterdir():
                if f.is_file() and not f.is_symlink() and f.suffix in ('.py','.js','.css','.html','.woff2','.txt'):
                    tar.add(f,arcname=f.relative_to(ROOT).as_posix())
        tar.add(ROOT/'scripts/local_samples',arcname='scripts/local_samples')
        for name in ('tests/verify_dev_admin.py','tests/verify_local_routes.py','tests/verify_shared_dev.py','tests/verify_private_voice.py'):
            tar.add(ROOT/name,arcname=name)
    return stream.getvalue()


if __name__=='__main__':
    subprocess.run(SSH+[SERVER,setup],input=package(),check=True)
