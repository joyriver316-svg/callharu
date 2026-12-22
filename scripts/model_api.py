"""Authenticated, stateless inference. No portal/DB imports."""
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import socket
import socketserver
import threading
import time

PREFIX = '/ai-dev/v1/'
VERSION = 'answerly-models-v1'


def signature(key, stamp, nonce, path, raw):
    frame = ('\n'.join((stamp, nonce, path))+'\n').encode('ascii') + raw
    return hmac.new(key, frame, hashlib.sha256).hexdigest()


def handler(key, complete, audio, extra=None):
    extra = extra or {}
    busy = threading.Lock()
    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, code, obj):
            raw = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(raw)))
            if code == 200:
                self.send_header('X-Answerly-Proof', signature(key,'reply',self.nonce,self.path,raw))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            self.connection.settimeout(10)
            if self.path not in [PREFIX+s for s in ('health','complete','audio',*extra)]:
                return self.send_json(404,{})
            try:
                size = int(self.headers.get('Content-Length','0'))
                limit=550000 if self.path==PREFIX+'listen' and 'listen' in extra else 131072
                if self.headers.get('Transfer-Encoding') or not 0 < size <= limit:
                    return self.send_json(413,{})
                stamp = self.headers['X-Answerly-Time']
                self.nonce = self.headers['X-Answerly-Nonce']
                if abs(time.time()-int(stamp)) > 120 or len(self.nonce)!=32:
                    raise ValueError()
                raw = self.rfile.read(size)
                expected = signature(key,stamp,self.nonce,self.path,raw)
                if len(raw)!=size or not hmac.compare_digest(expected,self.headers['X-Answerly-Sign']):
                    raise ValueError()
            except (ValueError,TypeError,OverflowError):
                return self.send_json(401,{})
            if not busy.acquire(False):
                return self.send_json(429,{})
            try:
                now = time.time()
                for n in list(seen):
                    if seen[n] < now:
                        del seen[n]
                if self.nonce in seen or len(seen)>=2048:
                    return self.send_json(409,{})
                seen[self.nonce] = now+245
                req=json.loads(raw)
                op=self.path[len(PREFIX):]
                if op in extra:
                    value=extra[op](req)
                elif self.path==PREFIX+'health' and req=={}:
                    value=VERSION
                elif self.path==PREFIX+'complete' and set(req)=={'payload'}:
                    value=complete(req['payload'])
                elif self.path==PREFIX+'audio' and set(req)=={'text','voice','speed'}:
                    value=audio(req['text'],req['voice'],req['speed'])
                else:
                    raise ValueError()
            except (ValueError,TypeError,KeyError):
                return self.send_json(422,{})
            except Exception:
                return self.send_json(503,{})
            finally:
                busy.release()
            self.send_json(200,dict(value=value))
    return Handler


def serve(complete, audio):
    class UnixServer(socketserver.UnixStreamServer):
        def handle_error(self,*args):
            pass
    key=Path('/opt/inference/access.key').read_bytes()
    if len(key)!=32:
        raise RuntimeError('Invalid key')
    path=Path('/run/model/api.sock')
    if path.is_socket():
        path.unlink()
    with UnixServer(str(path),handler(key,complete,audio)) as server:
        os.chmod(path,0o666)  # nginx worker has a different uid; all requests require HMAC
        server.serve_forever()


if __name__=='__main__':
    from model_worker import run
    run(serve)
