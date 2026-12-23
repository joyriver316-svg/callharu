"""Manage the local development portal."""
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

home = Path(__file__).resolve().parent
url = 'http://127.0.0.1:8030'
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
shared = b'Answerly home - Shared HTTPS | answerly.dplab.co.kr'


def status():
    try:
        with opener.open(url + '/__home', timeout=2) as response:
            message = response.read(256).strip()
    except urllib.error.HTTPError as exc:
        raise SystemExit('Port 8030 is occupied.') from exc
    except OSError:
        return None
    if message == shared + b' | server-only':
        return 'shared'
    if message == b'Answerly local development | SQLite | remote speech':
        return 'legacy'
    if message == b'Answerly local development | MariaDB 175.126.146.186 | remote speech':
        return 'legacy'
    if message == b'Answerly local development | MariaDB answerly | remote speech':
        return 'legacy'
    if message == b'Answerly local development | MariaDB answerly_dev | remote speech':
        return 'client'
    raise SystemExit('Port 8030 is not the Answerly HTTPS portal. Stop the other service first.')


def main(action):
    if action not in ('start', 'stop', 'check'):
        raise SystemExit('Only server HTTPS is supported.')
    current = status()
    if action == 'stop':
        if current:
            (home / 'stop.flag').touch()
            for _ in range(60):
                time.sleep(.5)
                if status() is None:
                    return
            raise SystemExit('Shutdown pending. Check .home/server.log.')
        return
    if current in ('shared','legacy'):
        main('stop')
        current = None
    if not current:
        with (home / 'server.log').open('ab') as log:
            proc = subprocess.Popen(
                [sys.executable, '-I', '-B', '-u', str(home.parent / 'scripts/local_portal.py')],
                cwd=home.parent, creationflags=subprocess.CREATE_NO_WINDOW,
                stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        for _ in range(60):
            time.sleep(.5)
            if status() == 'client':
                break
            if proc.poll() is not None:
                raise SystemExit('Startup failed. Check .home/server.log.')
        else:
            raise SystemExit('Startup timeout. Check .home/server.log.')
    if action == 'start':
        webbrowser.open(url + '/app')
    print('Answerly development portal ready at ' + url + '/app')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) == 2 else '')
