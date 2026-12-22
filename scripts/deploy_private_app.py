"""Install the private development app only. Requires the dedicated DB and dev image."""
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
cd "$HOME/answerly-dev-db"
test -f app.key
test "$(docker inspect -f '{{.Id}}' answerly-dev-mariadb | cut -c1-12)" = 25662051cc49
docker image inspect answerly-private-app:dev >/dev/null
mkdir app
cd app
mkdir -p .home data/development
tar xzf -
cp ../app.key .home/remote-dev.key
docker run -d --name answerly-private-app --network host --restart unless-stopped --read-only \\
 --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=192m \\
 --cpus 1 --memory 1g --user "$(id -u):$(id -g)" \\
 -v "$PWD:/app:ro" -v "$PWD/.home:/app/.home:rw" -v "$PWD/data/development:/app/data/development:rw" \\
 answerly-private-app:dev
"""


def package():
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as tar:
        for folder in ('portal','shared','admin','labs','web/fonts','scripts'):
            for f in (ROOT/folder).iterdir():
                if f.is_file() and not f.is_symlink() and f.suffix in ('.py','.js','.css','.html','.woff2','.txt'):
                    tar.add(f,arcname=f.relative_to(ROOT).as_posix())
        tar.add(ROOT/'scripts/local_samples',arcname='scripts/local_samples')
        for name in ('.home/shared_portal.py','.home/booking-sqlite.key','.home/local-kat.key','tests/verify_local_routes.py','tests/verify_shared_dev.py','tests/verify_private_voice.py'):
            tar.add(ROOT/name,arcname=name)
    return stream.getvalue()


if __name__=='__main__':
    subprocess.run(SSH+[SERVER,setup],input=package(),check=True)
