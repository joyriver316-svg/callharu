"""Package code only. Database records and authentication stay on the development server."""
from pathlib import Path
import io
import tarfile
ROOT = Path(__file__).resolve().parents[2]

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
                public_asset |= f.parent == ROOT / 'talk/pwa' and f.suffix in ('.png', '.json')
                if public_asset or catalog or f.suffix in ('.py', '.js', '.css', '.html', '.woff2', '.txt'):
                    add(f.relative_to(ROOT).as_posix(), f.read_bytes())
        local = ROOT / 'scripts/start/local'
        for f in (*local.glob('*.py'), *(local / 'local_samples').glob('*')):
            if f.is_file() and not f.is_symlink() and f.suffix in ('.py', '.xlsx', '.json'):
                add(f.relative_to(ROOT).as_posix(), f.read_bytes())
    return stream.getvalue()

if __name__ == '__main__':
    data = package()
    print('Local validation only. Package bytes:',len(data))
