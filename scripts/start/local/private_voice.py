"""Offline development inference, reachable only over a private Unix socket."""
import json
import os
from pathlib import Path
import socketserver
import sys

sys.path.insert(0,str(Path.cwd()))
from model_api import handler
from model_worker import run


def serve(complete,audio):
    from fastapi import HTTPException
    from app import callharu_portal as portal
    from labs.policy import Embedder
    from shared.db import sqlstore

    def blocked(*args,**kwargs):
        raise RuntimeError('No storage in model worker')
    sqlstore.connect=sqlstore.reader=sqlstore.settings=blocked
    portal.database=blocked
    portal.speech._complete=complete
    portal.speech.audio=audio
    encoder=Embedder(Path('.models/policy-embed'))

    def embed(req):
        texts=req['texts']
        if not isinstance(texts,list) or not 1<=len(texts)<=32 or not all(isinstance(t,str) for t in texts):
            raise ValueError()
        return json.dumps(encoder(texts).tolist())

    def public(fn):
        def call(req):
            if req.get('personal') is not False:
                raise ValueError()
            try:
                return json.dumps(fn(req),ensure_ascii=False)
            except HTTPException as exc:
                if exc.status_code==422:
                    raise ValueError() from exc
                raise
        return call

    folder=Path('/run/private-voice')
    key=(folder/'access.key').read_bytes()
    if len(key)!=32:
        raise RuntimeError('Invalid key')
    path=folder/'api.sock'
    if path.is_socket():
        path.unlink()
    os.umask(0o077)
    extra=dict(embed=embed,listen=public(portal.recognize),
               demo=public(lambda data:portal.speak(None,data)))
    with socketserver.UnixStreamServer(str(path),handler(key,complete,audio,extra)) as server:
        print('Private development models ready',file=sys.stderr,flush=True)
        server.serve_forever()


if __name__=='__main__':
    run(serve)
