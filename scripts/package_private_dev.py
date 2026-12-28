"""Package the portal and a filtered SQLite snapshot for a new private server."""
from pathlib import Path
import io
import tarfile
import hashlib
from prepare_dev_portal import ROOT, snapshot

def package():
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w:gz') as tar:
        def add(name, data):
            item = tarfile.TarInfo(name)
            item.size = len(data)
            item.mode = 0o600
            tar.addfile(item, io.BytesIO(data))
        for folder in ('portal', 'shared', 'admin', 'phone', 'service', 'labs', 'home', 'web/fonts'):
            for f in (ROOT / folder).iterdir():
                if f.is_file() and f.suffix in ('.py', '.js', '.css', '.html', '.woff2', '.txt') and not f.is_symlink():
                    add(f.relative_to(ROOT).as_posix(), f.read_bytes())
        add('scripts/dev_portal_server.py', (ROOT / 'scripts/dev_portal_server.py').read_bytes())
        db = snapshot()
        payload = db.serialize()
        add('data/callharu-beta.sqlite', payload)
        add('seed.sha256', (hashlib.sha256(payload).hexdigest() + '  data/callharu-beta.sqlite\n').encode())
        db.close()
    return stream.getvalue()

if __name__ == '__main__':
    data = package()
    print('Local validation only. Package bytes:',len(data))
