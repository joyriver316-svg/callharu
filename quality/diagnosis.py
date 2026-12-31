"""Read-only local view for S01. The existing 8030 SSH tunnel provides authentication."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit
import json

ROOT = Path(__file__).resolve().parents[1]

from quality import store as quality_store
from app.assets import FILES as portal_files
APP = ROOT / 'app/tools'
REMOTE = 'http://127.0.0.1:8030'
ASSETS = {'api_test.css','api_test.js','voice_diagnosis.js','voice_frames.js','haru_playback.js','voice_diagnosis.css'}
CSP = "default-src 'self'; frame-ancestors 'none'; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'"

class LocalView(BaseHTTPRequestHandler):
    def reply(self, code, data, kind):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        # Only the bundled public sample may be submitted from this local page.
        if (self.headers.get('Host')!='127.0.0.1:8032' or self.path!='/sample/save' or
                self.headers.get('Origin')!='http://127.0.0.1:8032' or
                self.headers.get('Content-Type')!='application/json'):
            return self.send_error(403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<16384:
                return self.send_error(413)
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict) or data.get('source')!='sample':
                return self.send_error(422)
            result=quality_store.save(data)
        except (ValueError,quality_store.HTTPException):
            return self.send_error(422)
        except OSError:
            return self.send_error(500)
        self.reply(200,json.dumps(result).encode(),'application/json')

    def do_GET(self):
        if self.headers.get('Host') != '127.0.0.1:8032':
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path in ('/','/api-test'):
            html = (APP/'api_test.html').read_text('utf8')
            html = html.replace('<body>', '<body data-local-sample="1">')
            html = html.replace('개발 서버</span>', '로컬 예시 · 자동 저장</span>')
            html = html.replace('<span id="adminState"', '<span hidden id="adminState"')
            html = html.replace('href="/app"', 'href="'+REMOTE+'/app"')
            html = html.replace('<div class="atTools">','<a href="'+REMOTE+'/api-test">기존 API 실행 화면 열기 ↗</a><div class="atTools">')
            return self.reply(200, html.encode(), 'text/html; charset=utf-8')
        if path.startswith('/portal/') and path[8:] in ASSETS:
            name = path[8:]
            kind = 'text/css' if name.endswith('.css') else 'text/javascript'
            data = portal_files[name].read_bytes()
            if name=='api_test.css':
                data+=b'\n.atTools,#items button,#items input,#items textarea{display:none!important}'
            if name=='api_test.js':
                data=data.decode().replace('href="/app?id">매장 아이디로 로그인하기',
                    'target="_blank" href="'+REMOTE+'/app?id">매장 아이디로 로그인 후 이 탭을 새로고침하세요').encode()
            return self.reply(200, data, kind+'; charset=utf-8')
        if path=='/portal/font.woff2':
            return self.reply(200,(ROOT/'shared/assets/fonts/PretendardVariable.woff2').read_bytes(),'font/woff2')
        if path=='/portal/haru-logo.png':
            return self.reply(200,(ROOT/'shared/assets/logos/haru-logo.png').read_bytes(),'image/png')
        if path=='/sample/voice.json':
            voices=json.loads((ROOT/'home/voices.json').read_text('utf8'))
            sample=next(v for v in voices if v['file']=='haru-00.mp3')
            return self.reply(200,json.dumps(sample).encode(),'application/json')
        if path=='/haru-audio/haru-00.mp3':
            return self.reply(200,(ROOT/'home/audio/haru-00.mp3').read_bytes(),'audio/mpeg')
        if path not in ('/api/api-test/catalog','/policy-auth/status'):
            return self.send_error(404)
        conn = HTTPConnection('127.0.0.1',8030,timeout=12)
        try:
            headers={'Cookie':self.headers.get('Cookie','')} if path in ('/api/api-test/catalog','/policy-auth/status') else {}
            conn.request('GET',path,headers=headers)
            r=conn.getresponse()
            self.reply(r.status,r.read(),r.getheader('Content-Type','application/octet-stream'))
        except OSError:
            self.send_error(502,'Check the Callharu tunnel at port 8030')
        finally:
            conn.close()

if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',8032),LocalView).serve_forever()
