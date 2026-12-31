"""Private SSH tunnel with a verified development endpoint, no fallback."""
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

root = Path(__file__).resolve().parents[3]
sys.path[:0]=[str(root),str(root/'scripts/start/local')]
home = root / '.home'
log = home / 'dev-session.log'
flag = home / 'dev-stop.flag'
url = 'http://127.0.0.1:8030'
marker = b'Callharu local development | MariaDB callharu_dev | remote speech'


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
    if check(port) != marker or b'/admin/console.js' not in check(port,'/admin'):
        raise RuntimeError('Development portal validation failed')
    report('DEV-VERIFIED')
    try:
        active=check(8030)
    except ConnectionRefusedError:
        active=None
    if active is not None:
        if active != marker:
            raise RuntimeError('Unexpected service on 8030')
        subprocess.run([sys.executable,'-I','-B',str(home/'control.py'),'stop'], check=True)
    flag.unlink(missing_ok=True)
    with socketserver.ThreadingTCPServer(('127.0.0.1',8030), Relay) as server:
        server.daemon_threads=True
        server.port=port
        server.ssh=ssh
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            if check(8030) != marker or b'/admin/console.js' not in check(8030,'/admin'):
                raise RuntimeError('8030 verification failed')
            (home/'dev-active').write_text('server-only')
            report('DEV-8030-OK. Keep this window open.')
            webbrowser.open(url+'/app')
            while ssh.poll() is None and not flag.exists():
                time.sleep(.5)
        finally:
            server.shutdown()
            (home/'dev-active').unlink(missing_ok=True)


def main():
    if '--stop' in sys.argv:
        flag.touch()
        return
    log.write_text('', encoding='utf8')
    from dev_maria import SSH, SERVER
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    args=SSH+['-N','-o','ExitOnForwardFailure=yes','-L',f'127.0.0.1:{port}:127.0.0.1:8030',SERVER]
    with subprocess.Popen(args,cwd=root,stdin=subprocess.DEVNULL) as ssh:
        try:
            for _ in range(40):
                if ssh.poll() is not None:
                    raise RuntimeError('Development tunnel failed')
                try:
                    if check(port) != marker:
                        raise RuntimeError('Unexpected development database')
                    break
                except OSError:
                    time.sleep(.3)
            else:
                raise RuntimeError('Development server timeout')
            activate(port,ssh)
        finally:
            if ssh.poll() is None:
                ssh.terminate()


if __name__=='__main__':
    main()
