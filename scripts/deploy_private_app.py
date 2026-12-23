"""Install the private development app only. Uses the shared Answerly DB."""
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
test -s "$HOME/answerly/secrets/env"
docker inspect mariadb >/dev/null
docker image inspect answerly-private-app:dev >/dev/null
mkdir app
cd app
mkdir -p .home data/development
tar xzf -
sed -n 's/^CG_DB_PASSWORD=//p' "$HOME/answerly/secrets/env" >.home/answerly.key
sed -n 's/^ANSWERLY_BOOKING_KEY=//p' "$HOME/answerly/secrets/env" >.home/booking-sqlite.key
test -s .home/answerly.key && test -s .home/booking-sqlite.key || exit 1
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
        for name in ('.home/shared_portal.py','.home/local-kat.key','tests/verify_local_routes.py','tests/verify_shared_dev.py','tests/verify_private_voice.py'):
            tar.add(ROOT/name,arcname=name)
    return stream.getvalue()


if __name__=='__main__':
    subprocess.run(SSH+[SERVER,setup],input=package(),check=True)
