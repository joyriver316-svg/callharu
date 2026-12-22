"""Private development portal. Run only in the dedicated offline container."""
import os
import sqlite3
from pathlib import Path

if __name__ == '__main__':
    import uvicorn
    from fastapi.responses import PlainTextResponse, HTMLResponse
    from portal import answerly_portal as portal
    from shared import sqlstore

    root = Path('/srv/answerly')
    db = root / 'data/answerly-beta.sqlite'
    if (os.environ.get('ANSWERLY_PRIVATE_DEV') != '1' or portal.DB != db
            or not db.is_file() or sqlstore.target(db) or portal.HOST
            or (root / '.env').exists() or not (root / 'data/.dev-only').is_file()):
        raise SystemExit('Refusing non-development storage')
    with sqlite3.connect(db) as con:
        con.executescript(portal.SCHEMA + portal.lead_alerts.SCHEMA)
        portal.studio_history.migrate(con)
        portal.lead_alerts.lead_receipts.migrate(con)
        if con.execute("SELECT count(*) FROM businesses WHERE login IN ('joy1','joy2')").fetchone()[0] != 2:
            raise SystemExit('Seed accounts missing')
    portal.MONTHLY_OFFLINE = True
    portal.COOKIE = 'answerly_dev_8030'

    @portal.app.middleware('http')
    async def isolate(request, call_next):
        request.scope['client'] = ('127.0.0.1', 0)
        if request.headers.get('host') != '127.0.0.1:8030':
            return PlainTextResponse('Invalid host', 403)
        if request.url.path == '/__home':
            return PlainTextResponse('Answerly private dev | server SQLite', headers={'Cache-Control':'no-store'})
        if request.headers.get('x-answerly-mode') == 'shared':
            return PlainTextResponse('Refresh the development tab', 409)
        if request.method == 'GET' and request.url.path in ('/', '/app', '/portal'):
            html = (portal.WEB/'index.html').read_text('utf8')
            html = html.replace('<title>', '<title>[개발 DB] ').replace('</svg>Answerly','</svg>Answerly · 개발 DB')
            return HTMLResponse(html, headers={'Cache-Control':'no-store','X-Robots-Tag':'noindex',
                'Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; media-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'"})
        return await call_next(request)

    # No lead notifications, scheduled jobs, phone integrations or production credentials.
    uvicorn.run(portal.app, uds='/run/dev/portal.sock', lifespan='off',
                proxy_headers=False, access_log=False)
