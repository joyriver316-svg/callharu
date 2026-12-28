"""Signed HTTPS or private development socket. Never pass cookies, credentials or requests to the portal API."""
import hmac
import os
import socket
import http.client
import json
import secrets
import time
from pathlib import Path
from model_api import PREFIX, VERSION, signature

HOME=Path(__file__).resolve().parents[1]/'.home'
SERVER_SOCKET=os.getenv('CALLHARU_PRIVATE_APP')=='1'
PRIVATE=SERVER_SOCKET or os.getenv('CALLHARU_DEV_VOICE')=='1'
KEY=HOME/('private-voice/access.key' if PRIVATE else 'model-api.key')


class PrivateConnection(http.client.HTTPConnection):
    def connect(self):
        if not SERVER_SOCKET:
            from dev_maria import VOICE_PORT
            self.sock=socket.create_connection(('127.0.0.1',VOICE_PORT),self.timeout)
            return
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(HOME/'private-voice/api.sock'))


class InvalidSpeech(RuntimeError):
    pass

# The HTTPS model API has no Callharu address yet: name one here to use it. Development goes
# through the private socket above.
HOST=os.getenv('CALLHARU_MODEL_HOST','')


def request(op, data):
    if op not in ('complete','audio','health') and not (PRIVATE and op in ('demo','listen','embed')):
        raise RuntimeError('Invalid operation')
    path=PREFIX+op
    raw=json.dumps(data,ensure_ascii=False).encode()
    if len(raw)>(550000 if op=='listen' else 131072):
        raise RuntimeError('Input too long')
    stamp=str(int(time.time()))
    nonce=secrets.token_hex(16)
    if not PRIVATE and not HOST:
        raise RuntimeError('Model API unavailable')
    conn=(PrivateConnection('localhost',timeout=130) if PRIVATE else
          http.client.HTTPSConnection(HOST,timeout=8 if op=='health' else 125))
    try:
        key=KEY.read_bytes()
        if len(key)!=32:
            raise RuntimeError('Bad key')
        headers={'Content-Type':'application/json','X-Callharu-Nonce':nonce,
                 'X-Callharu-Time':stamp,'X-Callharu-Sign':signature(key,stamp,nonce,path,raw)}
        conn.request('POST',path,body=raw,headers=headers)
        response=conn.getresponse()
        if PRIVATE and response.status==422:
            raise InvalidSpeech('Invalid model input')
        if response.status!=200:
            raise RuntimeError('Model HTTP '+str(response.status))
        body=response.read(24*1024*1024+1)
        if len(body)>24*1024*1024 or not hmac.compare_digest(
                signature(key,'reply',nonce,path,body),response.getheader('X-Callharu-Proof','')):
            raise RuntimeError('Unverified response')
        value=json.loads(body)['value']
        if not isinstance(value,str) or not value:
            raise RuntimeError('Missing result')
        return value
    except (OSError,http.client.HTTPException,ValueError,TypeError,KeyError) as exc:
        raise RuntimeError('Model API unavailable') from exc
    finally:
        conn.close()
