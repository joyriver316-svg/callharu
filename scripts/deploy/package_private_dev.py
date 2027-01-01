"""Package the portal and a filtered SQLite snapshot for a new private server."""
from pathlib import Path
import io
import tarfile
import hashlib
if __package__:
    from .prepare_dev_portal import ROOT, snapshot
else:
    from prepare_dev_portal import ROOT, snapshot

def package():
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w:gz') as tar:
        def add(name, data):
            item = tarfile.TarInfo(name)
            item.size = len(data)
            item.mode = 0o600
            tar.addfile(item, io.BytesIO(data))
        for folder in ('app', 'shared', 'admin', 'phone', 'core','voice','quality/web/diagnosis','service', 'labs', 'home', 'talk'):
            for f in (ROOT / folder).rglob('*'):
                if folder == 'labs' and f.parent != ROOT / 'labs':
                    continue  # Browser experiments and sample registration data stay local.
                if f.is_symlink() or not f.is_file():
                    continue
                public_asset = f.parent in (ROOT / 'shared/assets/logos', ROOT / 'shared/assets/icons') and f.suffix in ('.png', '.svg')
                catalog = f.parent == ROOT / 'app/api_catalog' and f.suffix == '.json'
                if public_asset or catalog or f.suffix in ('.py', '.js', '.css', '.html', '.woff2', '.txt'):
                    add(f.relative_to(ROOT).as_posix(), f.read_bytes())
        local = ROOT / 'scripts/start/local'
        for f in (*local.glob('*.py'), *(local / 'local_samples').glob('*')):
            if f.is_file() and not f.is_symlink() and f.suffix in ('.py', '.xlsx', '.json'):
                add(f.relative_to(ROOT).as_posix(), f.read_bytes())
        db = snapshot()
        payload = db.serialize()
        add('data/callharu-beta.sqlite', payload)
        add('seed.sha256', (hashlib.sha256(payload).hexdigest() + '  data/callharu-beta.sqlite\n').encode())
        db.close()
    return stream.getvalue()

if __name__ == '__main__':
    data = package()
    print('Local validation only. Package bytes:',len(data))
