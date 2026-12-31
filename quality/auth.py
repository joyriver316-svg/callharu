"""Independent local center sessions. No password or upstream token is written to disk."""
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPSConnection, HTTPException as TransportError
from http.cookies import SimpleCookie, CookieError
import json
import re
import secrets
import threading
import time

from fastapi import HTTPException, Request, Response
from quality.environment import HOSTED

DEV='dev.callharu.kr'
LOCAL='127.0.0.1:8030'
COOKIE='__Host-callharu_quality' if HOSTED else 'callharu_center'
COOKIE_OPTIONS=dict(path='/' if HOSTED else '/quality',secure=HOSTED,httponly=True,samesite='strict')
LIFETIME=28800
_sessions={}
_lock=threading.Lock()


@dataclass(frozen=True)
class Session:
    host: str
    cookie: str
    value: str = field(repr=False)


def connection(host,timeout):
    if host==DEV:
        return HTTPSConnection(host,timeout=timeout),'https://'+host
    if not HOSTED and host==LOCAL:
        return HTTPConnection(host,timeout=timeout),'http://'+host
    raise HTTPException(422,'로그인 서버를 확인하세요.')


def exchange(host, data=None, token=None):
    conn,origin=connection(host,8)
    error='개발 서버 로그인 연결을 확인하세요.' if host==DEV else '8030 앱이 실행 중인지 확인하거나 개발 서버를 선택하세요.'
    try:
        headers={'Content-Type':'application/json','Origin':origin,'X-Callharu':'1'}
        if token:
            headers['Cookie']=token.cookie+'='+token.value
        conn.request('POST','/api/logout' if token else '/api/login',json.dumps(data or {}),headers)
        reply=conn.getresponse()
        if reply.status==429:
            raise HTTPException(429,'시도 횟수를 초과했습니다. 잠시 후 다시 시도하세요.')
        if reply.status in (401,422):
            raise HTTPException(401,'아이디와 비밀번호를 확인하세요.')
        if reply.status!=200:
            raise HTTPException(503,error)
        if token:
            return
        jar=SimpleCookie()
        for key,value in reply.getheaders():
            if key.lower()=='set-cookie':
                jar.load(value)
        name='callharu_dev_8030' if host==LOCAL and 'callharu_dev_8030' in jar else 'callharu_beta'
        cookie=jar[name]
        if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',cookie.value):
            raise ValueError()
        ttl=min(int(cookie['max-age'] or LIFETIME),LIFETIME)
        if ttl<=0:
            raise ValueError()
        return Session(host,name,cookie.value),ttl
    except (OSError,TransportError,CookieError,KeyError,ValueError):
        raise HTTPException(503,error) from None
    finally:
        conn.close()


def current(request):
    key=request.cookies.get(COOKIE)
    with _lock:
        now=time.monotonic()
        for old in [k for k,v in _sessions.items() if v[2]<=now]:
            del _sessions[old]
        if key not in _sessions:
            raise HTTPException(401,'센터 로그인이 필요합니다.')
        return _sessions[key][:2]


def remove(request):
    with _lock:
        return _sessions.pop(request.cookies.get(COOKIE),None)


def revoke(token):
    try:
        exchange(token.host,token=token)
        return True
    except HTTPException:
        return False


def install(app,availability):
    @app.post('/quality/login')
    def login(request:Request,response:Response,data:dict):
        target=data.get('target','dev' if HOSTED else 'local')
        if target not in ('dev','local') or (HOSTED and target!='dev'):
            raise HTTPException(422,'로그인 대상을 선택하세요.')
        host=DEV if target=='dev' else LOCAL
        name=data.get('login')
        password=data.get('password')
        if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9_.@-]{4,50}',name.strip()) or not isinstance(password,str) or not 8<=len(password)<=128:
            raise HTTPException(422,'아이디는 4~50자, 비밀번호는 8~128자로 입력하세요.')
        name=name.strip().lower()
        token,ttl=exchange(host,dict(login=name,password=password))
        try:
            info=availability(token)
        except HTTPException as exc:
            revoke(token)
            if exc.status_code in (401,403,404):
                raise HTTPException(403,'테스트 권한이 없는 계정입니다. 지정된 매장 테스트 계정을 사용하세요.') from None
            raise
        key=secrets.token_urlsafe(32)
        old=remove(request)
        with _lock:
            _sessions[key]=(name,token,time.monotonic()+ttl)
        response.set_cookie(COOKIE,key,max_age=ttl,**COOKIE_OPTIONS)
        if old:
            revoke(old[1])
        return dict(login=name,target=target,**info)

    @app.post('/quality/logout')
    def logout(request:Request,response:Response):
        old=remove(request)
        response.delete_cookie(COOKIE,**COOKIE_OPTIONS)
        return dict(revoked=not old or revoke(old[1]))

    @app.get('/quality/live-status')
    def status(request:Request):
        name,token=current(request)
        try:
            return dict(login=name,target='dev' if token.host==DEV else 'local',**availability(token))
        except HTTPException as exc:
            if exc.status_code in (401,403,404):
                remove(request)
            raise
