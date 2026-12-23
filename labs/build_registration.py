"""Build the public /registration page. No portal credentials or customer data."""
import base64
import hashlib
import sys
from pathlib import Path

from labs.haru_preview import build, ROOT


def registration(target):
    build(target=target, registration=True)
    html = target.read_text(encoding='utf8')
    script = html.split('<script>', 1)[1].split('</script>', 1)[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    policy = (f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
              "font-src data:; img-src data:; media-src data: 'self'; connect-src 'self'; "
              "form-action 'none'; base-uri 'none'")
    html = html.replace('<head>', '<head>\n<meta http-equiv="Content-Security-Policy" content="' + policy + '">')
    target.write_text(html, encoding='utf8', newline='\n')


if __name__ == '__main__':
    registration(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'data/registration/index.html')
