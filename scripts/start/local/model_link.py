"""SSH stdio transport. Trigger an SSH session only from the local launcher."""
import atexit
import base64
import json
from pathlib import Path
import shlex
import os
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts/start/local')]
import model_client as api
HOME=ROOT/'.home'
REQUEST=HOME/'models-connect.flag'
STATE=HOME/'models-state.txt'
LOG=HOME/'models-ssh.log'


def command():
    worker=(ROOT/'scripts/start/local/model_worker.py').read_text('utf-8-sig')
    remote = """set -eu
test "$(id -un)" = knowlearn
test -d "$HOME/callharu/models"
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -ge 4194304
exec docker run --name callharu-dev-models-8030 --pull=never --log-driver=none --rm --init -i --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,size=384m --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 3g --cpus 1.5 --user "$(id -u):$(id -g)" -e HOME=/tmp -e CALLHARU_MODEL_ONLY=1 -e HF_HUB_OFFLINE=1 -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=1 --mount "type=bind,src=$HOME/callharu/models,dst=/srv/callharu/.models,readonly" -w /srv/callharu --entrypoint python callharu-phone:server -B -u -c """
    ssh=Path(os.environ['SystemRoot'])/'System32/OpenSSH/ssh.exe'
    return [str(ssh),'-T','-E',str(LOG),'-i',str(Path.home()/'.ssh/id_rsa'),
            '-o','UserKnownHostsFile=.home/callharu_known_hosts','-o','StrictHostKeyChecking=yes',
            '-o','HostKeyAlgorithms=ssh-ed25519','-o','IdentitiesOnly=yes','-o','ConnectTimeout=12',
            '-o','BatchMode=yes','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3',
            'knowlearn@175.126.146.186', remote+shlex.quote(worker)]


class ModelLink:
    def __init__(self):
        self.proc=None
        self.lock=threading.Lock()
        self.state='offline'

    def set_state(self, state):
        self.state=state
        STATE.write_text(state, encoding='ascii')

    def ready(self):
        if self.state in ('https','private'):
            return api.KEY.is_file()
        return self.state=='ready' and self.proc is not None and self.proc.poll() is None

    def close(self, state='offline'):
        proc,self.proc=self.proc,None
        if proc is not None and proc.poll() is None:
            proc.terminate()
        self.set_state(state)

    def read(self,timeout):
        proc=self.proc
        timer=threading.Timer(timeout,proc.kill)
        timer.daemon=True
        timer.start()
        try:
            line=proc.stdout.readline(24*1024*1024)
            if not line.endswith(b'\n'):
                raise OSError('SSH stream closed')
            return json.loads(line)
        finally:
            timer.cancel()

    def connect(self):
        with self.lock:
            if api.PRIVATE:
                REQUEST.touch()
                return
            if self.ready():
                self.set_state(self.state)
                return
            self.set_state('connecting')
            try:
                LOG.write_text('',encoding='utf8')
                self.proc=subprocess.Popen(command(),cwd=ROOT,stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                if self.read(260) != {'ready':'callharu-models-v1'}:
                    raise ValueError('Unexpected worker')
                self.set_state('ready')
            except (OSError,ValueError):
                self.close('failed')

    def call(self, request):
        if not self.ready():
            raise RuntimeError('Private models offline')
        with self.lock:
            if not self.ready():
                raise RuntimeError('Private models offline')
            if self.state in ('https','private'):
                data=request.copy()
                op=data.pop('op')
                try:
                    return api.request(op,data)
                except api.InvalidSpeech:
                    raise
                except RuntimeError:
                    REQUEST.touch()
                    self.set_state('failed')
                    raise
            raw=json.dumps(request,ensure_ascii=False).encode('utf8')
            if len(raw)>131072:
                raise RuntimeError('Model input too long')
            try:
                self.proc.stdin.write(raw+b'\n')
                self.proc.stdin.flush()
                reply=self.read(120)
            except (OSError,ValueError) as exc:
                self.close('failed')
                raise RuntimeError('SSH transport interrupted') from exc
            if not isinstance(reply,dict) or not isinstance(reply.get('value'),str):
                raise RuntimeError('Inference failed')
            return reply['value']

    def complete(self,payload):
        return self.call({'op':'complete','payload':payload})

    def audio(self,text,voice,speed):
        encoded=self.call({'op':'audio','text':text,'voice':voice,'speed':speed})
        try:
            wav=base64.b64decode(encoded,validate=True)
        except ValueError as exc:
            raise RuntimeError('Invalid speech encoding') from exc
        if len(wav)<45 or wav[:4]!=b'RIFF' or wav[8:12]!=b'WAVE':
            raise RuntimeError('Invalid speech audio')
        return encoded

    def watch(self):
        self.set_state('offline')
        atexit.register(self.close)
        next_check=0
        next_key=0
        while True:
            if api.PRIVATE or api.KEY.is_file():
                if REQUEST.exists() or time.monotonic()>=next_check:
                    REQUEST.unlink(missing_ok=True)
                    if api.PRIVATE and not api.SERVER_SOCKET:
                        # A developer's PC: borrow the development server's models over SSH.
                        # The key is copied when missing and, at most once a minute, after a failure
                        # (the server makes a new one when its folder is new).
                        try:
                            import dev_maria
                            dev_maria.voice_tunnel()
                            if not api.KEY.is_file() or (self.state=='failed' and time.monotonic()>=next_key):
                                next_key=time.monotonic()+60
                                dev_maria.voice_key(api.KEY)
                        except (OSError,subprocess.SubprocessError):
                            pass
                    with self.lock:
                        if self.proc is not None:
                            self.close()
                        try:
                            ok=api.request('health',{})==api.VERSION
                        except RuntimeError:
                            ok=False
                        self.set_state(('private' if api.PRIVATE else 'https') if ok else 'failed')
                        next_check=time.monotonic()+(60 if ok else 10)
                time.sleep(.5)
                continue
            if self.state in ('https','private'):
                self.set_state('offline')
                next_check=0
            if REQUEST.exists():
                REQUEST.unlink(missing_ok=True)
                self.connect()
            if self.state=='ready' and not self.ready():
                self.close('failed')
            time.sleep(.5)


link=ModelLink()

if __name__=='__main__':
    import urllib.request
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open('http://127.0.0.1:8030/__home',timeout=3) as r:
        if r.read(200)!=b'Callharu local development | MariaDB callharu | remote speech':
            sys.exit('Start the 8030 local development portal first.')
    if not api.KEY.exists() and not (HOME/'callharu_known_hosts').is_file():
        sys.exit('Missing pinned SSH host key.')
    STATE.write_text('requested',encoding='ascii')
    REQUEST.touch()
    print('Checking HTTPS API.' if api.KEY.exists() else 'Connecting to the server via SSH.',flush=True)
    for _ in range(280):
        time.sleep(1)
        state=STATE.read_text(encoding='ascii')
        if state in ('ready','https'):
            print('Qwen and Supertonic ready. Refresh 8030.')
            break
        if state=='failed':
            sys.exit('Model connection failed. Local data is unchanged. Check .home/models-ssh.log.')
    else:
        sys.exit('Connection timeout.')
