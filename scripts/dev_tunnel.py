"""Private SSH tunnel with a verified development endpoint, no fallback."""
import hashlib
import http.client
import os
from pathlib import Path
import socket
import socketserver
import select
import subprocess
import sys
import threading
import time
import webbrowser

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'scripts'))
from package_private_dev import package
home = root / '.home'
log = home / 'dev-session.log'
flag = home / 'dev-stop.flag'
url = 'http://127.0.0.1:8030'
marker = b'Answerly private dev | server SQLite'


def report(line):
    print(line, flush=True)
    with log.open('a', encoding='utf8') as out:
        print(line, file=out)


def check(port, path='/__home'):
    client = http.client.HTTPConnection('127.0.0.1', port, timeout=6)
    try:
        client.request('GET',path,headers={'Host':'127.0.0.1:8030'})
        response=client.getresponse()
        if response.status != 200:
            raise RuntimeError('Unexpected response: '+str(response.status))
        return response.read()
    finally:
        client.close()


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.create_connection(('127.0.0.1', self.server.port), 5) as upstream:
                upstream.settimeout(120)
                while self.server.ssh.poll() is None:
                    ready = select.select([upstream,self.request],[],[],2)[0]
                    for stream in ready:
                        data = stream.recv(65536)
                        if not data:
                            return
                        (upstream if stream is self.request else self.request).sendall(data)
        except OSError:
            return


def activate(port, ssh):
    if check(port) != marker or '개발 DB' not in check(port,'/app').decode():
        raise RuntimeError('Development portal validation failed')
    report('DEV-VERIFIED')
    try:
        active=check(8030)
    except ConnectionRefusedError:
        active=None
    if active is not None:
        if active not in (b'Answerly home - Shared HTTPS | answerly.dplab.co.kr | server-only', b'Answerly local development | MariaDB 175.126.146.186 | remote speech'):
            raise RuntimeError('Unexpected service on 8030')
        subprocess.run([sys.executable,'-I','-B',str(home/'control.py'),'stop'], check=True)
    flag.unlink(missing_ok=True)
    with socketserver.ThreadingTCPServer(('127.0.0.1',8030), Relay) as server:
        server.daemon_threads=True
        server.port=port
        server.ssh=ssh
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            if check(8030) != marker or '개발 DB' not in check(8030,'/app').decode():
                raise RuntimeError('8030 verification failed')
            (home/'dev-active').write_text('server-only')
            report('DEV-8030-OK. Keep this window open.')
            webbrowser.open(url+'/app')
            while ssh.poll() is None and not flag.exists():
                time.sleep(.5)
        finally:
            server.shutdown()


def main():
    if '--stop' in sys.argv:
        flag.touch()
        return
    log.write_text('', encoding='utf8')
    report('PREPARING')
    data=package()
    cmd=(root/'scripts/install_private_dev.sh').read_text(encoding='utf8')
    cmd=cmd.replace('ARCHIVE_SHA',hashlib.sha256(data).hexdigest()).replace('ARCHIVE_SIZE',str(len(data)))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    args=['ssh.exe','-E',str(home/'dev-ssh.log'),'-o','LogLevel=VERBOSE','-T','-i',str(Path.home()/'.ssh/id_rsa'),
          '-o','UserKnownHostsFile=.home/answerly_known_hosts','-o','StrictHostKeyChecking=yes',
          '-o','HostKeyAlgorithms=ssh-ed25519','-o','IdentitiesOnly=yes','-o','ExitOnForwardFailure=yes',
          '-o','ConnectTimeout=12','-o','ServerAliveInterval=20','-o','ServerAliveCountMax=3',
          '-L',f'127.0.0.1:{port}:/home/knowlearn/answerly-portal-dev/run/portal.sock',
          'knowlearn@175.126.146.186',cmd]
    report('READY-FOR-ENTER')
    import msvcrt
    print('지금은 Enter 키만 누르세요. 다음 줄에 password: 가 표시되면 서버 비밀번호를 입력하세요.', flush=True)
    while msvcrt.getwch() != '\r':
        pass
    print('SSH 접속 중입니다. 비밀번호 입력 시 글자가 표시되지 않습니다.', flush=True)
    (home/'dev-ssh.log').write_text('', encoding='utf8')
    report('CONNECTING')
    waiting_for_snapshot = False
    with subprocess.Popen(args,cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as ssh:
        try:
            for raw in ssh.stdout:
                line=raw.decode(errors='replace').strip()
                if line in ('AUTHENTICATED','SEND-SNAPSHOT','DEV-SNAPSHOT-VERIFIED','DEV-READY','EXISTING-DEV-NEEDS-REVIEW','DEV-START-FAILED'):
                    report(line)
                if line=='SEND-SNAPSHOT':
                    waiting_for_snapshot = True
                    ssh.stdin.write(data)
                    ssh.stdin.flush()
                if line=='DEV-SNAPSHOT-VERIFIED':
                    waiting_for_snapshot = False
                if line=='DEV-READY':
                    if waiting_for_snapshot:
                        raise RuntimeError('Missing snapshot verification')
                    activate(port,ssh)
                    return
            code=ssh.wait()
            if code==255:
                for msg in (home/'dev-ssh.log').read_text(errors='replace').splitlines():
                    if any(term in msg.lower() for term in ('denied', 'timed out','closed','reset','refused','failure','failed','bad local','not supported','not permitted')):
                        report(msg[:180])
            raise RuntimeError('SSH or deployment stopped: '+str(code))
        finally:
            if ssh.poll() is None:
                ssh.terminate()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        report('FAILED: '+str(exc))
        raise
