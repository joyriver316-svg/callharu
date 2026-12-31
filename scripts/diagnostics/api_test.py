"""Runs the API catalog (app/api_catalog) against a development server, like the /api-test page.

    python scripts/diagnostics/api_test.py                      every group
    python scripts/diagnostics/api_test.py 20-shop 30-          only the files whose name starts like this
    python scripts/diagnostics/api_test.py --report out.json    also write every result to a file

Sends the same requests the screens send. Accounts come from .home/dev-accounts.txt (never shown).
Refuses any address that is not a development one.

The development server keeps each of its public addresses to its own pages (shared/config/hosts.py), so
no one of them answers every group. Open the tunnel first (scripts\start\Open-Callharu-Admin.cmd): its
address, the default here, is not held to a role.
"""
import argparse
import datetime
import http.cookiejar
import json
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app import api_test   # noqa: E402

ACCOUNTS = ROOT / '.home/dev-accounts.txt'
COOKIES = ROOT / '.home/api-test-cookies.txt'
WHOLE = re.compile(r'\{\{(\w+)\}\}')


def builtins():
    day = datetime.date.today()
    return dict(stamp=int(time.time()), today=day.isoformat(), tomorrow=(day + datetime.timedelta(1)).isoformat(),
                nextweek=(day + datetime.timedelta(7)).isoformat(), uniq=secrets.token_hex(3))


class Missing(Exception):
    pass


def fill(value, known):
    """Put saved values in. A string that is only {{name}} keeps the value's own type."""
    if isinstance(value, dict):
        return {k: fill(v, known) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, known) for v in value]
    if not isinstance(value, str):
        return value
    whole = WHOLE.fullmatch(value)
    if whole:
        if whole[1] not in known:
            raise Missing(whole[1])
        return known[whole[1]]

    def one(match):
        if match[1] not in known:
            raise Missing(match[1])
        return str(known[match[1]])
    return WHOLE.sub(one, value)


def dig(data, path):
    """items.0.id -> data['items'][0]['id']; raises LookupError when it is not there."""
    for part in path.split('.'):
        if isinstance(data, list):
            data = data[int(part)]
        elif isinstance(data, dict):
            data = data[part]
        else:
            raise KeyError(part)
    return data


def multipart(form):
    boundary = uuid.uuid4().hex
    out = []
    for name, value in form.items():
        if isinstance(value, dict):
            head = f'Content-Disposition: form-data; name="{name}"; filename="{value["file"]}"\r\nContent-Type: {value.get("type", "application/octet-stream")}'
            body = value.get('text', '').encode()
        else:
            head, body = f'Content-Disposition: form-data; name="{name}"', str(value).encode()
        out.append(f'--{boundary}\r\n{head}\r\n\r\n'.encode() + body + b'\r\n')
    return b''.join(out) + f'--{boundary}--\r\n'.encode(), 'multipart/form-data; boundary=' + boundary


class Runner:
    def __init__(self, base):
        host = urllib.parse.urlsplit(base).hostname or ''
        if not (host in ('localhost', '127.0.0.1') or re.search(r'(^|[.-])dev\.', host)):
            sys.exit('Only a development address is tested: ' + base)
        self.base = base.rstrip('/')
        self.jar = http.cookiejar.MozillaCookieJar(str(COOKIES))
        if COOKIES.exists():
            self.jar.load(ignore_discard=True, ignore_expires=True)
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.anonymous = urllib.request.build_opener()   # auth "none": no cookies, as a visitor
        self.known = builtins()

    def send(self, method, path, auth='store', query=None, body=None, form=None, headers=None, timeout=60):
        url = self.base + path + ('?' + urllib.parse.urlencode(query) if query else '')
        head = {'Origin': self.base}
        # The management pages send the first, the shop and sales pages the second. Some sales
        # addresses take the administrator's sign-in but sit behind the shop pages' check.
        if auth == 'admin' and method != 'GET':
            head['x-cg-policy'] = '1'
        if method == 'POST':
            head['X-Callharu'] = '1'
        data = None
        if form is not None:
            data, head['Content-Type'] = multipart(form)
        elif body is not None:
            data, head['Content-Type'] = json.dumps(body).encode(), 'application/json'
        head.update(headers or {})
        request = urllib.request.Request(url, data, head, method=method)
        started = time.monotonic()
        try:
            with (self.anonymous if auth == 'none' else self.http).open(request, timeout=timeout) as response:
                status, kind, raw = response.status, response.headers.get('content-type', ''), response.read()
        except urllib.error.HTTPError as error:
            status, kind, raw = error.code, error.headers.get('content-type', ''), error.read()
        return status, kind, raw, int((time.monotonic() - started) * 1000)

    def account(self, wanted):
        for line in ACCOUNTS.read_text('utf-8').splitlines():
            parts = line.split('\t')
            if len(parts) == 3 and parts[1] == wanted:
                return parts[1], parts[2]
        sys.exit(f'No account "{wanted}" in {ACCOUNTS}')

    def sign_in(self, store='admin', admin='joy'):
        """Sign in only when the kept cookies no longer work, so the sign-in limits are not used up."""
        if self.send('GET', '/api/me')[0] != 200:
            login, password = self.account(store)
            status = self.send('POST', '/api/login', body=dict(login=login, password=password))[0]
            if status != 200:
                sys.exit(f'Store sign-in failed: HTTP {status}')
        status, _, raw, _ = self.send('GET', '/policy-auth/status', auth='admin')
        if status != 200 or not json.loads(raw).get('user'):
            login, password = self.account(admin)
            status = self.send('POST', '/policy-auth/login', auth='admin', body=dict(login=login, password=password))[0]
            if status != 200:
                sys.exit(f'Administrator sign-in failed: HTTP {status}')
        COOKIES.parent.mkdir(exist_ok=True)
        self.jar.save(ignore_discard=True, ignore_expires=True)

    def run(self, group, item):
        """One catalog item -> dict(state=pass|fail|skip|manual, ...)."""
        result = dict(id=item['id'], name=item['name'], method=item['method'], path=item['path'], label=item.get('label', ''))
        if item.get('mode') == 'manual' or item['method'] == 'WS':
            return dict(result, state='manual', reason=item.get('why', '실시간 연결'))
        try:
            path = fill(item['path'], self.known)
            query, body, form, extra = (fill(item.get(k), self.known) for k in ('query', 'body', 'form', 'headers'))
        except Missing as missing:
            return dict(result, state='skip', reason=f'앞 단계의 값이 없음: {missing}')
        time.sleep(item.get('wait', 0))
        result['at'] = round(time.time(), 2)   # when it was sent, to set beside the server's own records
        try:
            for wait in (21, 21, 21, 0):
                status, kind, raw, took = self.send(item['method'], path, item.get('auth', group['auth']), query, body, form,
                                                    extra, item.get('timeout', 60))
                # The server allows each address only so many calls a minute. That is not the API failing.
                if status != 429 or 429 in item.get('expect', {}).get('status', []) or not wait:
                    break
                time.sleep(wait)
        except OSError as error:
            return dict(result, state='fail', reason=f'연결 실패: {error}')
        expect = item.get('expect', {})
        result.update(status=status, ms=took, sent=body if body is not None else query)
        data = None
        if 'json' in kind:
            try:
                data = json.loads(raw)
            except ValueError:
                pass
        result['received'] = data if data is not None else f'{kind} · {len(raw)} bytes'
        if status not in expect.get('status', [200]):
            detail = data.get('detail') if isinstance(data, dict) else None
            return dict(result, state='fail', reason=f'상태 코드 {status} (기대 {expect.get("status", [200])})' + (f' · {detail}' if detail else ''))
        if expect.get('type') and expect['type'] not in kind:
            return dict(result, state='fail', reason=f'응답 종류 {kind or "없음"} (기대 {expect["type"]})')
        for key in expect.get('has', []):
            try:
                dig(data, key)
            except (LookupError, ValueError, TypeError):
                return dict(result, state='fail', reason=f'응답에 {key} 없음')
        for name, key in item.get('save', {}).items():
            try:
                self.known[name] = dig(data, key)
            except (LookupError, ValueError, TypeError):
                return dict(result, state='fail', reason=f'응답에서 {key} 값을 꺼낼 수 없음')
        return dict(result, state='pass')


def standing(service, groups, states):
    """How a service stands from its items' results, by the page's rule (api_test.js standing)."""
    items = [i for g in groups for i in g['items'] if service['id'] in i.get('uses', [])]
    auto = [i for i in items if i.get('mode') != 'manual' and i['method'] != 'WS']
    got = [states.get(i['id']) for i in items]
    count = f'자동 {len(auto)}개 중 통과 {sum(states.get(i["id"]) == "pass" for i in auto)}' + (f' · 수동 {len(items) - len(auto)}' if len(items) > len(auto) else '')
    if not items:
        return '바로 닿는 API 없음'
    if 'fail' in got or 'skip' in got:
        return f'실패     ({count} · 실패 {got.count("fail") + got.count("skip")})'
    if any(states.get(ident) == 'pass' for ident in service.get('unset', [])):
        return f'키 없음  ({count})'
    if not auto:
        return f'수동만   ({count})'
    return f'정상     ({count})' if all(states.get(i['id']) == 'pass' for i in auto) else f'일부     ({count})'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('files', nargs='*', help='start of catalog file names; all when empty')
    parser.add_argument('--base', default='http://127.0.0.1:8017')
    parser.add_argument('--report', help='write every result to this JSON file')
    parser.add_argument('--quiet', action='store_true', help='print only what did not pass')
    parser.add_argument('--uses', help='only the groups holding an item that reaches this service (model, speech-in, ...; '
                                       '"any" for every outside service). Whole groups run: their items need the steps around them')
    args = parser.parse_args()
    groups = []
    services = api_test.services()
    if args.uses and args.uses != 'any' and args.uses not in {s['id'] for s in services}:
        sys.exit('No such service. One of: any, ' + ', '.join(s['id'] for s in services))
    reaches = lambda item: bool(item.get('uses')) if args.uses == 'any' else args.uses in item.get('uses', [])
    for path in api_test.files():
        if not args.files or any(path.name.startswith(start) for start in args.files):
            group = json.loads(path.read_text('utf-8'))
            if not args.uses or any(map(reaches, group['items'])):
                groups.append(group)
    wrong = api_test.problems(api_test.catalog())
    if wrong:
        sys.exit('The catalog is not sound:\n' + '\n'.join(wrong))
    runner = Runner(args.base)
    runner.sign_in()
    marks = {'pass': 'PASS', 'fail': 'FAIL', 'skip': 'SKIP', 'manual': 'HAND'}
    report, totals, states = [], dict.fromkeys(marks, 0), {}
    for group in groups:
        print(f'\n== {group["group"]}')
        rows = []
        for item in group['items']:
            row = runner.run(group, item)
            rows.append(dict(row, uses=item.get('uses', [])))
            states[item['id']] = row['state']
            totals[row['state']] += 1
            if not args.quiet or row['state'] in ('fail', 'skip'):
                tail = f'{row.get("status", "")} {row.get("ms", "")}ms' if 'status' in row else ''
                print(f'{marks[row["state"]]} {row["id"]:<34} {row["method"]:<5}{row["path"]} {row["label"]} {tail} {row.get("reason", "")}'.rstrip())
        report.append(dict(group=group['group'], rows=rows))
    print('\n' + ' · '.join(f'{marks[k]} {v}' for k, v in totals.items()))
    print('\n== 외부 서비스 상태')
    for service in services:
        print(f'{service["name"]}: {standing(service, groups, states)}')
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), 'utf-8')
    sys.exit(1 if totals['fail'] or totals['skip'] else 0)


if __name__ == '__main__':
    main()
