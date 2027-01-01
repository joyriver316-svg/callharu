"""First install only, using existing isolated DB, admin and voice services."""
import io
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts/start/local')]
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
docker run --rm --network host --read-only --tmpfs /tmp:rw,nosuid,nodev,size=256m --cap-drop ALL --security-opt no-new-privileges --user 1000:1000 --memory 1g --cpus 2 --init -e HOME=/tmp -e TZ=Asia/Seoul -e CALLHARU_PRIVATE_APP=1 -v "$PWD:/app:ro" -v "$PWD/.home:/app/.home" -v "$PWD/data/development:/app/data/development" -v "$HOME/callharu-dev-db/manager/ipc:/run/manager:ro" -v "$HOME/callharu-dev-db/app/.home/private-voice:/app/.home/private-voice:ro" -w /app --entrypoint python callharu-private-app:dev -I -B scripts/start/local/local_portal.py --check-db
docker run -d --name callharu-dev-8030 --network host --read-only --tmpfs /tmp:rw,nosuid,nodev,size=256m --cap-drop ALL --security-opt no-new-privileges --user 1000:1000 --memory 1g --cpus 2 --init --restart unless-stopped -e HOME=/tmp -e TZ=Asia/Seoul -e CALLHARU_PRIVATE_APP=1 -v "$PWD:/app:ro" -v "$PWD/.home:/app/.home" -v "$PWD/data/development:/app/data/development" -v "$HOME/callharu-dev-db/manager/ipc:/run/manager:ro" -v "$HOME/callharu-dev-db/app/.home/private-voice:/app/.home/private-voice:ro" -w /app --entrypoint python callharu-private-app:dev -I -B scripts/start/local/local_portal.py
"""


def package():
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as tar:
        for folder in ('app','shared','admin','phone','core','voice','quality/web/diagnosis','service','labs','home','talk','scripts/start/local'):
            directory = ROOT / folder
            files = directory.iterdir() if folder == 'scripts/start/local' else directory.rglob('*')
            for f in files:
                if folder == 'labs' and f.parent != ROOT / 'labs':
                    continue  # Browser experiments and sample registration data stay local.
                if f.is_symlink() or not f.is_file():
                    continue
                public_asset = f.parent in (ROOT / 'shared/assets/logos', ROOT / 'shared/assets/icons') and f.suffix in ('.png', '.svg')
                catalog = f.parent == ROOT / 'app/api_catalog' and f.suffix == '.json'
                public_asset |= f.parent == ROOT / 'talk/pwa' and f.suffix in ('.png', '.json')
                if public_asset or catalog or f.suffix in ('.py', '.js', '.css', '.html', '.woff2', '.txt'):
                    tar.add(f,arcname=f.relative_to(ROOT).as_posix())
        tar.add(ROOT/'scripts/start/local/local_samples',arcname='scripts/start/local/local_samples')
        for name in ('tests/verify_dev_admin.py','tests/verify_local_routes.py','tests/verify_shared_dev.py','tests/verify_private_voice.py'):
            tar.add(ROOT/name,arcname=name)
    return stream.getvalue()


if __name__=='__main__':
    subprocess.run(SSH+[SERVER,setup],input=package(),check=True)
