"""First install only. SSH public-key authentication; never transmit portal files."""
import io
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import tarfile
import time
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/start/local'))
from model_client import KEY, VERSION, request


def package(key):
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w') as archive:
        for name,path in [('model_api.py','scripts/start/local/model_api.py'),('model_worker.py','scripts/start/local/model_worker.py'),
                          ('route.inc','infra/model-api.inc'),('access.key',None)]:
            data=(ROOT/path).read_text('utf-8-sig').encode() if path else key
            item=tarfile.TarInfo(name)
            item.size=len(data)
            item.mode=0o600
            archive.addfile(item,io.BytesIO(data))
    return stream.getvalue()


def main():
    pending=KEY.with_suffix('.pending.key')
    if not KEY.exists():
        if not pending.exists():
            with pending.open('xb') as out:
                out.write(secrets.token_bytes(32))
        key=pending.read_bytes()
        if len(key)!=32:
            raise SystemExit('Bad pending key')
        script=(ROOT/'infra/install-model-api.sh').read_text('utf-8-sig')
        ssh=Path(os.environ['SystemRoot'])/'System32/OpenSSH/ssh.exe'
        cmd=[str(ssh),'-T','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','ConnectTimeout=10',
             '-o','StrictHostKeyChecking=yes','-o','HostKeyAlgorithms=ssh-ed25519',
             '-o','UserKnownHostsFile=.home/callharu_known_hosts','-i',str(Path.home()/'.ssh/id_rsa'),
             'knowlearn@175.126.146.186','bash -c '+shlex.quote(script)]
        result=subprocess.run(cmd,cwd=ROOT,input=package(key),stdout=subprocess.PIPE,timeout=330)
        if result.returncode or b'MODEL_API_INSTALLED' not in result.stdout.splitlines():
            raise SystemExit('Install not verified. Check SSH, memory, model files and nginx mount.')
        pending.rename(KEY)
    for _ in range(6):
        time.sleep(2)
        try:
            if request('health',{})==VERSION:
                print('Model API verified. Refresh 8030 after 10 seconds.')
                return
        except RuntimeError:
            pass
    raise SystemExit('Model API failed signed HTTPS verification')


if __name__=='__main__':
    main()
