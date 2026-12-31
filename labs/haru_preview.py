"""Build the offline CallHaru demo with the same audio and captions as the site."""
import ast
import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'home'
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


def build(target=None, registration=False):
    # Read only the public data literals, without initializing the portal or database.
    source = (ROOT / 'app' / 'callharu_portal.py').read_text(encoding='utf8')
    data = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(source).body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', None) in ('EXAMPLES', 'NEEDS', 'VOLUME')}
    config = dict(examples=with_voice(data['EXAMPLES'], offline=True), needs=data['NEEDS'],
                  volumes=data['VOLUME'], receipts=[], site=dict(live=False, company='콜하루', contact=''))
    css = (SITE / 'haru.css').read_text(encoding='utf8').replace(
        '/portal/font.woff2', uri(ROOT / 'shared/assets/fonts/PretendardVariable.woff2', 'font/woff2'))
    js = (SITE / 'site.js').read_text(encoding='utf8')
    settings = json.dumps(config, ensure_ascii=False).replace('<', r'\u003c')
    if registration:
        # Fetch the live switch and public contact details from the existing portal.
        # Keep audio tied to the matching offline examples, even if settings are unavailable.
        loader = '''async function registrationOptions() {
 const local = SETTINGS
 try {
  const {site} = await api('options')
  if(site && site.domain===location.host && site.company && site.contact){
   local.site={company:site.company, contact:site.contact, live:Boolean(site.live)}
  }
 } catch { toast('현재 접수 상태를 확인할 수 없어 미리보기만 제공합니다.') }
 return local
}
registrationOptions().then'''.replace('SETTINGS', settings)
        js = js.replace("api('options').then", loader)
        js = js.replace("data.channel=(", "data.channel=('콜하루 · '+(").replace("||'직접 방문').slice", "||'직접 방문')).slice")
        appointment = (ROOT/'app/bookings/appointment.js').read_text(encoding='utf8')
        js += '\n;\n' + appointment.replace("['/','/features','/demo','/faq']", "['/','/features','/demo','/faq','/portal','/registration']")
    else:
        js = js.replace("api('options').then", "Promise.resolve(" + settings + ").then")
    js = js.replace('/haru.png', uri(ROOT / 'shared/assets/logos/haru.png', 'image/png'))
    html = (SITE / 'index.html').read_text(encoding='utf8')
    html = html.replace('<link rel="stylesheet" href="/haru.css">', '<style>' + css + '</style>')
    html = html.replace('<script src="/site.js" defer></script>', '')
    html = html.replace('<script src="/portal/appointment.js" defer></script>', '')
    html = html.replace('/haru-logo.png', uri(ROOT / 'shared/assets/logos/haru-logo.png', 'image/png'))
    target = target or ROOT / 'outputs/callharu/CallHaru.html'
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(html.replace('</body>', '<script>' + js + '</script></body>'), encoding='utf8')


if __name__ == '__main__':
    build()
