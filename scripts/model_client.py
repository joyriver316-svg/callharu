"""HTTPS only. Never pass cookies, credentials or requests to the portal API."""
import hmac
import http.client
import json
import secrets
import time
from pathlib import Path
from model_api import PREFIX, VERSION, signature

KEY=Path(__file__).resolve().parents[1]/'.home'/'model-api.key'
HOST='answerly.dplab.co.kr'


def request(op, data):
    if op not in ('complete','audio','health'):
        raise RuntimeError('Invalid operation')
    path=PREFIX+op
    raw=json.dumps(data,ensure_ascii=False).encode()
    if len(raw)>131072:
        raise RuntimeError('Input too long')
    stamp=str(int(time.time()))
    nonce=secrets.token_hex(16)
    conn=http.client.HTTPSConnection(HOST,timeout=8 if op=='health' else 125)
    try:
        key=KEY.read_bytes()
        if len(key)!=32:
            raise RuntimeError('Bad key')
        headers={'Content-Type':'application/json','X-Answerly-Nonce':nonce,
                 'X-Answerly-Time':stamp,'X-Answerly-Sign':signature(key,stamp,nonce,path,raw)}
        conn.request('POST',path,body=raw,headers=headers)
        response=conn.getresponse()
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
