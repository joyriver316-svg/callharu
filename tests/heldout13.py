"""Second corpus, sealed after implementation. No model connection in this check."""
from pathlib import Path
import csv,json,sys,re
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'scripts/start/local'))
import local_materials as m
lines=Path(__file__).with_name('holdout13.txt').read_text('utf8').splitlines()
norm=lambda s:re.sub('[^가-힣0-9]','',s)
old={norm(x['질문']) for x in csv.DictReader((root/'outputs/sector12/questions.csv').open(encoding='utf-8-sig'))}
old.update(norm(x['question']) for rows in json.loads(Path(__file__).with_name('calls13.json').read_text('utf8')).values() for x in rows)
data={}
for j in range(0,len(lines),4):
    sector=lines[j]
    a,b,z=[line.split('|') for line in lines[j+1:j+4]]
    assert len(a)==len(b)==8 and len(z)==4
    f=m.sample(m.TYPES[1],sector)
    products=[r['product'] for r in m.preview(dict(name=f['filename'],content=f['content']))['entries'][:3]]
    rows=data[sector]=[]
    def add(kind,q,ids,missing=False):
        assert norm(q) not in old,(sector,q)
        old.add(norm(q))
        rows.append(dict(question=q+'?',sector=sector,ids=ids,kind=kind,history=[],missing=missing))
    for i in range(8):
        add('단일',a[i],[i])
        add('다른 표현',b[i],[i])
        for d in (1,3,5):
            k=(i+d)%8
            add('복합',a[i]+{1:'? 그리고 ',3:'? ',5:'? 또 하나, '}[d]+b[k],[i,k])
        n=i%3
        add('가격과 안내',products[n]+' 가격 좀 알려 주세요. '+b[i],[9+n,i])
        add('혼합',b[i]+'? 그리고 '+z[i%4],[i],True)
    for i in range(4):
        add('미등록',z[i],[],True)
        add('세 가지',a[i]+'? '+b[i+2]+'? 그리고 '+a[i+4],[i,i+2,i+4])
    assert len(rows)==64
Path(__file__).with_name('holdout13.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
