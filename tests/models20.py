"""Select a recognizer on prior-stage data, separate from the 512 fresh cases."""
from pathlib import Path
import sys,csv,json,time,re,statistics
import numpy as np
from faster_whisper import WhisperModel
root=Path(__file__).resolve().parents[1]
out=root/'outputs/sector20/voice'
out.mkdir(exist_ok=True,parents=True)
old=root/'.home/fresh19'
model=WhisperModel(sys.argv[1],device='cpu',compute_type='int8',cpu_threads=2,local_files_only=True)
data=[x for g in json.loads((root/'tests/fresh19.json').read_text('utf8')).values() for x in g]
def norm(t):return re.sub('[^가-힣0-9a-z]','',t.lower())
def edits(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(row[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=row
    return prev[-1]

rr=[]
for k in range(8):
 for j in range(4):
    i=64*k+4*((k*5+j*3)%15)+j
    ref=data[i]['question']
    prev=json.loads((old/f'asr_after-{i}.json').read_text('utf8'))
    a=np.frombuffer((old/f'input-{i}.pcm').read_bytes(),dtype='<i2').astype('f')/32768
    start=time.perf_counter()
    segs,_=model.transcribe(a,language='ko',beam_size=1,condition_on_previous_text=False,temperature=0)
    text=''.join(p.text for p in segs)
    ms=1000*(time.perf_counter()-start)
    rr.append([i,ref,prev['text'],prev['alt'],text,len(norm(ref)),*[edits(norm(ref),norm(s)) for s in [prev['text'],prev['alt'],text]],ms])
 print(k,flush=True)
with (out/'models.csv').open('w',encoding='utf-8-sig',newline='') as f:
 csv.writer(f).writerows([['19단계 번호','기준','Zipformer','SenseVoice','Whisper Small','글자 수','Zip 오류','Sense 오류','Whisper 오류','Whisper ms']]+rr)
print([round(100-100*sum(x[i] for x in rr)/sum(x[5] for x in rr),2) for i in (6,7,8)],statistics.median(x[-1] for x in rr))
