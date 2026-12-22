"""Offline regression replay of previous text baseline using isolated accounts."""
from pathlib import Path
import subprocess,sys,json
root=Path(__file__).resolve().parents[1]
if len(sys.argv)==1:
    for version in ['before','after']:
        subprocess.run([sys.executable,'-B','-X','utf8',__file__,version],check=True)
    def read(v):return json.loads((root/'.home/run17'/('prev_'+v+'.json')).read_text('utf8'))['rows']
    a,b=read('before'),read('after')
    assert len(a)==len(b)==4096
    assert all(x['question']==y['question'] and x['expected']==y['expected'] for x,y in zip(a,b))
    print('Changed answers',sum(x['answer']!=y['answer'] for x,y in zip(a,b)))
    print('Changed grades',sum(x['grade']!=y['grade'] for x,y in zip(a,b)))
    print('Previously correct, now incorrect',sum(x['grade']=='정확' and y['grade']!='정확' for x,y in zip(a,b)))
    sys.exit()
src=(root/'tests/bench16.py').read_text('utf8').replace("base16","voicebase17").replace("run16","run17")
src=src.replace("for rep in range(2):","for rep in range(1):").replace('records=[]',"out=folder/('prev_'+sys.argv[1]+'.json')\nrecords=[]")
exec(compile(src,'bench16.py','exec'))
