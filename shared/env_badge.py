"""Says on every page which environment it is: "개발 서버" on the development server, "localhost"
on a developer's own machine, nothing in production.

The environment is the server's own setting, CALLHARU_ENV (dev or local). Production leaves it
unset, and then nothing here is installed at all: no page is touched and the script address
does not exist.
"""
import json
import os

LABELS = {'dev': '개발 서버', 'local': 'localhost'}
ADDRESS = '/env-badge.js'
TAG = f'<script src="{ADDRESS}" defer></script>'.encode()

# Beside the logo where the page has one, else beside its title, else in the bottom-left corner
# (the top corners hold the pages' own links). A page that already
# carries its own badge (class atEnv) only gets its words set. Styled from the script because the
# pages' security header allows scripts from this server but not inline ones.
SCRIPT = '''(()=>{
const label=%s
const own=document.querySelector('.atEnv')
if(own){own.textContent=label;return}
const badge=document.createElement('span')
badge.textContent=label
badge.dataset.env=''
Object.assign(badge.style,{font:'700 12px/1.6 sans-serif',color:'#8a5a00',background:'#fff3d6',borderRadius:'99px',
 padding:'2px 10px',marginLeft:'8px',whiteSpace:'nowrap',verticalAlign:'middle',letterSpacing:'0',textTransform:'none'})
const seen=node=>node&&node.getClientRects().length
const home=[document.querySelector('.brand'),...document.querySelectorAll('h1')].find(seen)
if(home)home.append(badge)
else{Object.assign(badge.style,{position:'fixed',bottom:'8px',left:'8px',zIndex:'99999',marginLeft:'0'});document.body.append(badge)}
})()
'''


def label(default=None):
    return LABELS.get((os.getenv('CALLHARU_ENV') or default or '').strip().lower())


class Badge:
    """Adds the script to every HTML page on its way out, and serves the script."""

    def __init__(self, app, words):
        self.app, self.script = app, (SCRIPT % json.dumps(words, ensure_ascii=False)).encode()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] != 'GET':
            return await self.app(scope, receive, send)
        if scope['path'] == ADDRESS:
            await send({'type': 'http.response.start', 'status': 200, 'headers': [
                (b'content-type', b'text/javascript; charset=utf-8'), (b'cache-control', b'no-store'),
                (b'content-length', str(len(self.script)).encode())]})
            return await send({'type': 'http.response.body', 'body': self.script})
        held, parts = None, []

        async def relay(message):
            nonlocal held
            if message['type'] == 'http.response.start':
                headers = {k.lower(): v for k, v in message.get('headers', [])}
                page = (message['status'] == 200 and headers.get(b'content-type', b'').startswith(b'text/html')
                        and b'content-encoding' not in headers)
                if page:
                    held = message
                    return
            elif held is not None and message['type'] == 'http.response.body':
                parts.append(message.get('body', b''))
                if message.get('more_body'):
                    return
                body = b''.join(parts)
                at = body.rfind(b'</body>')
                body = body + TAG if at < 0 else body[:at] + TAG + body[at:]
                # The page is no longer the file the validators describe.
                drop = (b'content-length', b'etag', b'last-modified')
                headers = [(k, v) for k, v in held.get('headers', []) if k.lower() not in drop]
                headers.append((b'content-length', str(len(body)).encode()))
                await send({**held, 'headers': headers})
                return await send({'type': 'http.response.body', 'body': body})
            await send(message)

        await self.app(scope, receive, relay)


def install(app, default=None):
    words = label(default)
    if words:
        app.add_middleware(Badge, words=words)
    return bool(words)


def wrap(app, default=None):
    """The same for an app that is a plain ASGI function: gives back the app to serve."""
    words = label(default)
    return Badge(app, words) if words else app
