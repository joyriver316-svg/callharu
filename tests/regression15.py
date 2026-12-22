"""Compare old and new answer paths on the frozen 14th-stage questions without network."""
import json,sys,subprocess,csv
from pathlib import Path
root=Path(__file__).resolve().parents[1]
dest=root/'outputs/sector15'
dest.mkdir(exist_ok=True,parents=True)
def read(name):
    return [r for r in json.loads((root/'.home/run15'/name).read_text('utf8'))['rows'] if not r['rep']]
def changes(a,b,filename):
    assert len(a)==len(b)==4096
    changed=[]
    for x,y in zip(a,b):
        assert all(x[k]==y[k] for k in ('sector','question','expected','history','missing'))
        if x['grade']=='정확' and y['grade']!='정확':
            changed.append([x['sector'],x['question'],x['answer'],y['grade'],y['answer']])
    with (dest/filename).open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows([['업종','질문','기존 정답','새 판정','새 답변']]+changed)
    print('Correct before/after',*[sum(x['grade']=='정확' for x in rows) for rows in (a,b)],'regressions',len(changed),'wrong',sum(r[3]=='오답' for r in changed))
    return changed
if __name__=='__main__':
    if '--prior' in sys.argv:
        for v in ('before','after'):
            subprocess.run([sys.executable,'-B','-X','utf8',str(root/'tests/bench15.py'),v,'--prior'],check=True)
        changed=changes(read('before-prior.json'),read('after-prior.json'),'regression14.csv')
    else:
        changed=changes(read('before.json'),read('after.json'),'regression15.csv')
    if changed and '--strict' in sys.argv:
        sys.exit(1)
