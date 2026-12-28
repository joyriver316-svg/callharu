"""Which address opens which pages (docs/callharu-domain/stage3-host-split.md).

The server names one address per role: CG_HOST_HOME (the public page), CG_HOST_APP (the shop's
pages), CG_HOST_ADMIN (the management pages) and CG_HOST_TEL (phone calls only). A request that
arrives on one of them for a path of another role is not served: a page is sent on to its own
address, anything else is answered 404. Requests on any other address (a developer's PC, the SSH
tunnel, the program calling itself) are not looked at, and without these settings nothing changes.

Signing in still decides who may use what. This only keeps each address to its own pages.
"""
import os
import re

HOME, APP, ADMIN, TEL = 'home', 'app', 'admin', 'tel'
ENV = {HOME: 'CG_HOST_HOME', APP: 'CG_HOST_APP', ADMIN: 'CG_HOST_ADMIN', TEL: 'CG_HOST_TEL'}
PAGES = frozenset((HOME, APP, ADMIN))

# The first rule that matches a path decides. (pattern, the roles that serve it, whether it is a
# page a browser opens: only those are sent on to their own address.)
# tests/test_host_split.py fails when the program serves a path that no rule names.
RULES = [(re.compile(pattern), frozenset(roles), page) for pattern, roles, page in [
    # Phone calls from KAT Cloud.
    (r'/phone/stream', (TEL,), False),
    # Files every page loads: the font, the logo and the shared styles and scripts.
    (r'/portal/[^/]+|/PretendardVariable\.woff2', PAGES, False),
    # The public page and its earlier addresses.
    (r'/|/features|/demo|/faq|/portal|/registration', (HOME,), True),
    (r'/site\.js|/haru-audio/[^/]+', (HOME,), False),
    # Its styles and pictures, which the sign-in page (app/login.html) wears too.
    (r'/haru\.css|/haru\.png|/haru-logo\.png', (HOME, APP), False),
    # What the public page asks for: its texts, the application form, an applicant's meeting link
    # and whether a shop is signed in (never, on this address).
    (r'/api/(options|haru-options|apply|appointment|me)', (HOME, APP), False),
    # The shop's pages, the applicants desk (/leads) and everything they call.
    (r'/app|/login|/leads|/api-test|/store-feedback', (APP,), True),
    (r'/store-feedback\.js|/api/.+', (APP,), False),
    # The management pages.
    (r'/admin|/admin/(policies|engines|local)|/calls|/operations|/pending|/monitor|/diagnosis'
     r'|/quality|/stream|/recordings|/training', (ADMIN,), True),
    (r'/admin/.+|/policy-auth/.+|/project-[a-z-]+(/.*)?|/cases/.+|/local-policy|/sample|/status'
     r'|/recordings/.+|/training/.+|/operator/.+|/phone/admin/.+', (ADMIN,), False),
    (r'/(analysis|cases|cost|diagnosis|feature-help|mic|policy-designer|policy-mic|quality|replay'
     r'|sidebar|system-panel)\.js', (ADMIN,), False),
]]
# What an address shows when only its name is typed.
FRONT = {APP: '/app', ADMIN: '/admin'}


def hosts():
    """{address: role} as the server's settings name them. Empty: addresses are not told apart."""
    return {name: role for role, key in ENV.items() if (name := (os.getenv(key) or '').strip().lower())}


def address(role, otherwise=''):
    """The address of a role, or the one given when the server does not name it."""
    return (os.getenv(ENV[role]) or '').strip().lower() or otherwise


def rule(path):
    """(roles, page) of the first rule for this path, or None when no rule names it."""
    for pattern, roles, page in RULES:
        if pattern.fullmatch(path):
            return roles, page
    return None


def decide(role, method, path, names):
    """None to serve the request, else (status, location) to answer in its place."""
    if role in FRONT and path == '/' and method in ('GET', 'HEAD'):
        return 307, FRONT[role]
    roles, page = rule(path) or (frozenset((ADMIN,)), False)   # an unnamed path: the most guarded address only
    if role in roles:
        return None
    if page and role != TEL and method in ('GET', 'HEAD'):
        owner = next((name for name, r in names.items() if r in roles), None)
        if owner:
            return 307, 'https://' + owner + path
    return 404, None


class Gate:
    """ASGI middleware around the whole program: service/main.py adds it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        names = hosts() if scope['type'] in ('http', 'websocket') else None
        if names:
            host = next((v.decode('latin-1') for k, v in scope['headers'] if k == b'host'), '').lower()
            role = names.get(host.removesuffix(':443'))
            verdict = role and decide(role, scope.get('method', 'GET'), scope['path'], names)
            if verdict:
                status, location = verdict
                if scope['type'] == 'websocket':
                    await receive()   # websocket.connect
                    await send({'type': 'websocket.close', 'code': 1008})
                    return
                if location and scope.get('query_string'):
                    location += '?' + scope['query_string'].decode('latin-1')
                body = b'' if location else b'{"detail":"Not Found"}'
                headers = [(b'content-length', str(len(body)).encode()), (b'cache-control', b'no-store'),
                           (b'x-content-type-options', b'nosniff')]
                headers.append((b'location', location.encode('latin-1')) if location
                               else (b'content-type', b'application/json'))
                await send({'type': 'http.response.start', 'status': status, 'headers': headers})
                await send({'type': 'http.response.body', 'body': body})
                return
        await self.app(scope, receive, send)
