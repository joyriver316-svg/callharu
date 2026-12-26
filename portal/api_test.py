"""API reference and test page for development. docs/callharu-api-test/design.md

Nothing here calls an API on someone's behalf: the page sends the same requests the screens
send, to the same addresses. This module only hands out the page and the catalog, and only when
the server is a development one (CALLHARU_API_TEST=1) and the test account is signed in.
"""
import json
import os
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse

FOLDER = Path(__file__).with_name('api_catalog')
METHODS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'WS')


def enabled():
    return os.getenv('CALLHARU_API_TEST') == '1'


def allowed(db, uid):
    """True for the one account that may change its own shop's data by pressing "test all"."""
    if not enabled():
        return False
    row = db.execute('SELECT login FROM businesses WHERE id=?', (uid,)).fetchone()
    return bool(row) and row[0] == (os.getenv('CALLHARU_API_TEST_LOGIN') or 'admin')


def catalog(folder=FOLDER):
    """The groups in file-name order. Each file is one group: see api_catalog/README.md."""
    return [json.loads(path.read_text('utf-8')) for path in sorted(folder.glob('*.json'))]


def route(item):
    """The address as the server registers it: 'route' when the path carries a value."""
    return item['method'], item.get('route') or item['path']


def problems(groups):
    """What is wrong with the catalog itself, as readable lines. Empty when it is sound."""
    found, seen = [], set()
    for group in groups:
        name = group.get('group')
        if not name or group.get('auth') not in ('store', 'admin', 'none') or not isinstance(group.get('items'), list):
            found.append(f'{name}: group, auth (store, admin, none) and items are required')
            continue
        for item in group['items']:
            ident = item.get('id')
            if not ident or ident in seen:
                found.append(f'{name}: id missing or repeated: {ident}')
            seen.add(ident)
            if not all(isinstance(item.get(k), str) and item[k] for k in ('name', 'desc', 'path')):
                found.append(f'{ident}: name, desc and path are required')
            if item.get('method') not in METHODS:
                found.append(f'{ident}: method must be one of {", ".join(METHODS)}')
            if item.get('mode', 'auto') not in ('auto', 'manual'):
                found.append(f'{ident}: mode must be auto or manual')
            if item.get('mode') == 'manual' and not item.get('why'):
                found.append(f'{ident}: a manual item says why')
            if '{{' in route(item)[1]:
                found.append(f'{ident}: the path carries a value, so "route" must give the registered address')
            status = item.get('expect', {}).get('status', [200])
            if not isinstance(status, list) or not all(isinstance(s, int) for s in status):
                found.append(f'{ident}: expect.status is a list of numbers')
    return found


def install(portal):
    @portal.app.get('/api-test')
    def page():
        if not enabled():
            raise HTTPException(404)
        return FileResponse(portal.WEB / 'api_test.html', headers={'X-Robots-Tag': 'noindex', 'Cache-Control': 'no-store'})

    @portal.app.get('/api/api-test/catalog')
    def groups(request: Request):
        with portal.database() as db:
            uid, _ = portal.current(db, request)
            if not allowed(db, uid):
                raise HTTPException(404)
        return dict(groups=catalog(), login=os.getenv('CALLHARU_API_TEST_LOGIN') or 'admin')
