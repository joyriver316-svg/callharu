"""Separate cross-voice check using earlier synthetic recordings, never pooled with the new 512."""
import sys,json,csv,re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'scripts/start/local'))
import local_stream
def norm(t):return re.sub('[^가-힣0-9a-z]','',t.lower())
def errors(a,b):
    a,b=norm(a),norm(b)
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        prev=row
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(prev[j]+1,row[-1]+1,prev[j-1]+(x!=y)))
    return row[-1]
folder=root/'.home/run16'
old=json.loads((folder/'after.json').read_text('utf8'))['audio']
out=root/'outputs/sector17'
out.mkdir(parents=True,exist_ok=True)
summary=[]
with (out/'crossvoice.csv').open('w',newline='',encoding='utf-8-sig') as stream:
    writer=csv.writer(stream)
    writer.writerow(['기존 업종','음성','질문','기존 원문','새 Zipformer','SenseVoice','기존 글자 오류','새 Zipformer 오류','SenseVoice 오류'])
    for idx,row in enumerate(old):
        i,j=divmod(idx,4)
        samples=(folder/f'input-{i}-{[0,1,2,24][j]}.pcm').read_bytes()
        speech=local_stream.Session(row['sector'])
        for off in range(0,len(samples),8192):speech.feed(samples[off:off+8192])
        candidates=[row['raw'],speech.feed(b'',True),local_stream.second(samples)]
        counts=[errors(row['question'],v) for v in candidates]
        writer.writerow([row['sector'],['F2','M1','F1','M1'][j],row['question'],*candidates,*counts])
        summary.append([len(norm(row['question'])),*counts])
assert len(summary)==32
print('CER',*[round(sum(r[k] for r in summary)/sum(r[0] for r in summary)*100,2) for k in (1,2,3)])
print('Exact',*[sum(r[k]==0 for r in summary) for k in (1,2,3)])