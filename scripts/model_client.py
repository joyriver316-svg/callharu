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
PRIVATE=os.getenv('ANSWERLY_PRIVATE_APP')=='1'
KEY=HOME/('private-voice/access.key' if PRIVATE else 'model-api.key')


class PrivateConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(HOME/'private-voice/api.sock'))


class InvalidSpeech(RuntimeError):
    pass

HOST='answerly.dplab.co.kr'


def request(op, data):
    if op not in ('complete','audio','health') and not (PRIVATE and op in ('demo','listen','embed')):
        raise RuntimeError('Invalid operation')
    path=PREFIX+op
    raw=json.dumps(data,ensure_ascii=False).encode()
    if len(raw)>(550000 if op=='listen' else 131072):
        raise RuntimeError('Input too long')
    stamp=str(int(time.time()))
    nonce=secrets.token_hex(16)
    conn=(PrivateConnection('localhost',timeout=130) if PRIVATE else
          http.client.HTTPSConnection(HOST,timeout=8 if op=='health' else 125))
    try:
        key=KEY.read_bytes()
        if len(key)!=32:
            raise RuntimeError('Bad key')
        headers={'Content-Type':'application/json','X-Answerly-Nonce':nonce,
                 'X-Answerly-Time':stamp,'X-Answerly-Sign':signature(key,stamp,nonce,path,raw)}
        conn.request('POST',path,body=raw,headers=headers)
        response=conn.getresponse()
        if PRIVATE and response.status==422:
            raise InvalidSpeech('Invalid model input')
        if response.status!=200:
            raise RuntimeError('Model HTTP '+str(response.status))
        body=response.read(24*1024*1024+1)
        if len(body)>24*1024*1024 or not hmac.compare_digest(
                signature(key,'reply',nonce,path,body),response.getheader('X-Answerly-Proof','')):
            raise RuntimeError('Unverified response')
        value=json.loads(body)['value']
        if not isinstance(value,str) or not value:
            raise RuntimeError('Missing result')
        return value
    except (OSError,http.client.HTTPException,ValueError,TypeError,KeyError) as exc:
        raise RuntimeError('Model API unavailable') from exc
    finally:
        conn.close()
