"""Use the existing noise test transcripts without changing the production dictionary."""
from admin.operations.asr_learning import Dictionary, norm
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,json
from labs.benchmark_parking_noise import REF,distance

def evaluate():
    samples=json.loads((Path(__file__).resolve().parents[1]/'parking_noise_samples/noise.json').read_text(encoding='utf8'))
    with TemporaryDirectory() as td:
        d=Dictionary(Path(td)/'evaluation.json')
        train=[];held=[]
        for entry in samples:
            n=entry['i']
            if entry['condition']=='quiet':
                held.append(entry)
            else:
                train.append(dict(id=hashlib.sha256((entry['condition']+str(n)).encode()).hexdigest(),
                                  lines=[[entry['after'],REF[n%5]]]))
        info=d.update("learn",dict(samples=train))
        count=raw=corrected=0
        for s in held:
            text=s['after']
            fix=d.fix(text)
            ref=REF[s['i']%5]
            count+=len(ref)
            raw+=distance(ref,text)
            corrected+=distance(ref,fix)
            if fix!=text: print(text,'->',fix)
        print(len(train),len(held),'active',sum(x['status']=='active' for x in info['rules']))
        print(count,raw,corrected,raw/count,corrected/count)
if __name__=='__main__': evaluate()
