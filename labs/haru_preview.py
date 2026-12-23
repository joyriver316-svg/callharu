"""Build the offline CallHaru demo with the same audio and captions as the site."""
import ast
import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'campaign'
VOICES = json.loads((SITE / 'voices.json').read_text(encoding='utf8'))
CLIPS = {item['file'] for item in VOICES}


def uri(path, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(path.read_bytes()).decode()


def with_voice(examples, offline=False):
    # A changed price or rule must never trigger the old recording.
    lookup = {(v['sector'], v['question'], v['original']): v for v in VOICES}
    result = {}
    for sector, (shop, rows) in examples.items():
        answers = []
        for title, question, original in rows:
            voice = lookup.get((sector, question, original))
            if not voice:
                if offline:
                    raise ValueError(f'No matching recording for {sector}: {question}')
                answers.append([title, question, original])
                continue
            filename = voice['file']
            src = uri(SITE / 'audio' / filename, 'audio/mpeg') if offline else '/haru-audio/' + filename
            answers.append([title, question, voice['reply'], src])
        result[sector] = [shop, answers]
    return result


def build():
    # Read only the public data literals, without initializing the portal or database.
    source = (ROOT / 'portal' / 'answerly_portal.py').read_text(encoding='utf8')
    data = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(source).body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', None) in ('EXAMPLES', 'NEEDS', 'VOLUME')}
    config = dict(examples=with_voice(data['EXAMPLES'], offline=True), needs=data['NEEDS'],
                  volumes=data['VOLUME'], receipts=[], site=dict(live=False, company='콜하루', contact=''))
    css = (SITE / 'haru.css').read_text(encoding='utf8').replace(
        '/portal/font.woff2', uri(ROOT / 'web/fonts/PretendardVariable.woff2', 'font/woff2'))
    js = (SITE / 'site.js').read_text(encoding='utf8')
    settings = json.dumps(config, ensure_ascii=False).replace('<', r'\u003c')
    js = js.replace("api('options').then", "Promise.resolve(" + settings + ").then")
    js = js.replace('/haru.png', uri(SITE / 'haru.png', 'image/png'))
    html = (SITE / 'index.html').read_text(encoding='utf8')
    html = html.replace('<link rel="stylesheet" href="/haru.css">', '<style>' + css + '</style>')
    html = html.replace('<script src="/site.js" defer></script>', '')
    html = html.replace('<script src="/portal/appointment.js" defer></script>', '')
    html = html.replace('/haru-symbol.svg', uri(SITE / 'haru-symbol.svg', 'image/svg+xml'))
    target = ROOT / 'outputs/callharu/CallHaru.html'
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(html.replace('</body>', '<script>' + js + '</script></body>'), encoding='utf8')


if __name__ == '__main__':
    build()
