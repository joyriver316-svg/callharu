"""Regenerate the 24 sample clips from a running local Callharu portal."""
from pathlib import Path
from urllib.request import urlopen,Request
import json,base64
root=Path(__file__).resolve().parents[1]/"data"/"callharu-public"
root.mkdir(exist_ok=True)
origin="http://127.0.0.1:8020"
config=json.load(urlopen(origin+'/api/options'))
config.pop("stages")
for i,(name,rows) in enumerate(config['examples'].values()):
 for j,(_,q,a) in enumerate(rows):
  p=root/f'{i}-{j}.wav'
  # Regenerate when industry rules or voices change.
  data=json.dumps(dict(sector=list(config["examples"])[i],question=q)).encode()
  out=json.load(urlopen(Request(origin+'/api/speak',data,{'Origin':origin,'Content-Type':'application/json','X-Callharu':'1'}),timeout=90))
  assert out["answer"]==a
  p.write_bytes(base64.b64decode(out['audio']))
 print(i+1,flush=True)
