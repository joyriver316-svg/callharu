"""Sign-in with Kakao, Naver or Google: who the visitor is there, and nothing more.

A member is still a mobile number (app/settings/members.py). An account of one of these services is tied
to a number once, after a texted code, and from then on signs that member in. This file only
talks to the three services; the pages and the tie to a number are in app/settings/members.py.

A service is offered once the server has its keys:
CALLHARU_SOCIAL_<KAKAO|NAVER|GOOGLE>_ID and _SECRET. Kakao works without a secret unless the
Kakao console turns "Client Secret" on. The address each console must list as Redirect URI is
https://<the shop's address>/api/social/<kakao|naver|google>/callback.
"""
import json
import os
import re
import urllib.parse
import urllib.request

SCHEMA = """
CREATE TABLE IF NOT EXISTS member_socials(account TEXT PRIMARY KEY,phone TEXT NOT NULL,linked INTEGER);
CREATE TABLE IF NOT EXISTS member_social_waits(token TEXT PRIMARY KEY,account TEXT,name TEXT,expires INTEGER);
"""
SERVICES = {
    'kakao': dict(label='카카오', authorize='https://kauth.kakao.com/oauth/authorize',
                  token='https://kauth.kakao.com/oauth/token', profile='https://kapi.kakao.com/v2/user/me', scope=''),
    'naver': dict(label='네이버', authorize='https://nid.naver.com/oauth2.0/authorize',
                  token='https://nid.naver.com/oauth2.0/token', profile='https://openapi.naver.com/v1/nid/me', scope=''),
    'google': dict(label='구글', authorize='https://accounts.google.com/o/oauth2/v2/auth',
                   token='https://oauth2.googleapis.com/token',
                   profile='https://openidconnect.googleapis.com/v1/userinfo', scope='openid profile'),
}


def keys(service):
    """(client id, client secret) of a service, or None while the server has no keys for it."""
    if service not in SERVICES:
        return None
    client, secret = (os.getenv(f'CALLHARU_SOCIAL_{service.upper()}_{n}', '').strip() for n in ('ID', 'SECRET'))
    return (client, secret) if client and (secret or service == 'kakao') else None


def ready():
    return [name for name in SERVICES if keys(name)]


def authorize(service, redirect, state):
    """The address of the service's own sign-in page."""
    query = dict(response_type='code', client_id=keys(service)[0], redirect_uri=redirect, state=state)
    if SERVICES[service]['scope']:
        query['scope'] = SERVICES[service]['scope']
    return SERVICES[service]['authorize'] + '?' + urllib.parse.urlencode(query)


def ask(url, form=None, bearer=None):
    request = urllib.request.Request(url, urllib.parse.urlencode(form).encode() if form else None,
                                     {'Accept': 'application/json'})
    if bearer:
        request.add_header('Authorization', 'Bearer ' + bearer)
    with urllib.request.urlopen(request, timeout=8) as answer:
        data = json.loads(answer.read(200_000))
    if not isinstance(data, dict):
        raise ValueError('not an object')
    return data


def identify(service, code, redirect, state):
    """(the visitor's id at the service, their name there). Raises OSError or ValueError when the service does not say."""
    client, secret = keys(service)
    form = dict(grant_type='authorization_code', client_id=client, redirect_uri=redirect, code=code)
    if secret:
        form['client_secret'] = secret
    if service == 'naver':
        form['state'] = state
    access = ask(SERVICES[service]['token'], form).get('access_token')
    if not isinstance(access, str) or not access:
        raise ValueError('no access token')
    me = ask(SERVICES[service]['profile'], bearer=access)
    if service == 'kakao':
        account = me.get('kakao_account') or {}
        subject, name = me.get('id'), account.get('name') or (account.get('profile') or {}).get('nickname')
    elif service == 'naver':
        inner = me.get('response') or {}
        subject, name = inner.get('id'), inner.get('name') or inner.get('nickname')
    else:
        subject, name = me.get('sub'), me.get('name')
    subject = str(subject or '')
    if not re.fullmatch(r'[\x21-\x7e]{1,150}', subject):
        raise ValueError('no id')
    return subject, (name if isinstance(name, str) else '').strip()[:25]
