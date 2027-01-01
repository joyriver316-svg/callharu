"""Package the current working tree and deploy only to the production account."""
from pathlib import Path
import subprocess
import sys
import io
import re
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SSH = ['ssh', '-T', '-i', str(Path.home()/'.ssh/callharu_prod'), '-o', 'IdentitiesOnly=yes',
       '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', 'callharu@175.126.123.181']
FILES = {'Dockerfile', 'requirements-server.txt', 'infra/compose.prod.yaml', 'infra/install.sh',
         'infra/install-prod.sh', 'infra/backup-prod.sh', 'scripts/start/local/local_samples/sectors.json', 'labs/haru_preview.py', 'labs/policy.py', 'labs/booking.py',
         'quality/web/diagnosis/voice_diagnosis.js', 'quality/web/diagnosis/voice_diagnosis.css'}


def sources():
    names = subprocess.check_output(['git','ls-files','-z','--cached','--others','--exclude-standard'],
                                    cwd=ROOT).decode().split('\0')
    paths = set(FILES)
    for name in names:
        p = ROOT/name
        if name.startswith(('talk/stores/', 'talk/bookings/', 'talk/chat/', 'talk/voice/', 'talk/calls/', 'talk/search/')) or name.startswith('talk/pwa/') and '-dev' in name:
            continue
        if name.startswith('scripts/start/local/local_samples/') and name.endswith('.xlsx') and not p.name.startswith('~'):
            paths.add(name)
        if name.startswith(('admin/', 'app/', 'core/', 'home/', 'phone/', 'service/', 'shared/', 'talk/', 'voice/')):
            if p.suffix in {'.py','.js','.html','.css','.json','.svg','.png','.woff2','.txt','.proto'} or name.startswith('home/audio/haru-') and p.suffix=='.mp3':
                paths.add(name)
        elif name.startswith('scripts/start/local/') and p.suffix == '.py' and p.name != 'local_portal.py':
            if p.name.startswith('local_') or p.name in ('dev_desk.py','dev_outbound.py','dev_maria.py'):
                paths.add(name)
        elif name.startswith('docs/callback/') and p.suffix=='.md':
            paths.add(name)
    for name in sorted(paths):
        p = ROOT/name
        if not p.is_file() or p.resolve() != p or any(part.startswith('.') for part in Path(name).parts):
            raise ValueError(name)
        yield name


def main():
    with tempfile.TemporaryFile() as stream:
        with tarfile.open(fileobj=stream,mode='w:gz') as archive:
            for name in sources():
                if name == 'talk/index.html':
                    html = (ROOT/name).read_text(encoding='utf8')
                    html = re.sub(r'  <script defer src="(?:stores|bookings|chat|voice|calls|search)/[^"]+"></script>\n', '', html)
                    html = html.replace('</head>', '  <link rel="stylesheet" href="assets/live.css">\n</head>')
                    html = html.replace('  <script defer src="main.js">', '  <script defer src="assets/live.js"></script>\n  <script defer src="main.js">')
                    data = html.encode()
                    entry = tarfile.TarInfo(name)
                    entry.size = len(data)
                    archive.addfile(entry,io.BytesIO(data))
                else:
                    archive.add(ROOT/name,arcname=name,recursive=False)
        print('Package bytes:', stream.tell(), flush=True)
        stream.seek(0)
        if sys.argv[1:]==['--check']:
            return
        if sys.argv[1:]!=['--prod']:
            raise SystemExit('Use --check or --prod')
        command = ('set -eu; umask 077; test "$(id -un)" = callharu; '
                   'mkdir -p callharu-prod/releases; cd callharu-prod/releases; '
                   'dir=$(mktemp -d release-$(date +%Y%m%d-%H%M%S)-XXXXXXXX); cd "$dir"; '
                   'tar xzf - --no-same-owner; chmod -R a+rX .; chmod 700 .; '
                   'bash infra/install.sh prod')
        subprocess.run(SSH+[command],stdin=stream,check=True)


if __name__=='__main__':
    main()
