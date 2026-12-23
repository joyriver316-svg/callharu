"""Render only synthetic evaluation questions using local Supertonic-3."""
import json,time,sys,wave,os
from pathlib import Path
import numpy as np
from supertonic import TTS
root=Path(__file__).resolve().parents[1]
folder=root/'.home/fresh20'
model=Path(sys.argv[1])
tts=TTS(model_dir=model,auto_download=False,intra_op_num_threads=2)
styles={v:tts.get_voice_style(v) for v in ('F1','F2','M1')}
data=json.loads((root/'tests/fresh20.json').read_text('utf8'))
for sector,rows in data.items():
    for x in rows:
        i=x['index']
        v=x['voice']
        f=folder/f'q{i}.wav'
        if v=='Heami' or f.exists():continue
        speed=(1.15 if x['kind']=='3항목' else 1+.05*x['rate'])
        pcm,_=tts.synthesize(x['question'],voice_style=styles[v],lang='ko',speed=speed,total_steps=5)
        a=np.clip(np.asarray(pcm).reshape(-1),-1,1)
        if len(a)>11.97*tts.sample_rate:
            # Fit the microphone limit without dropping any of the question.
            a=np.interp(np.linspace(0,len(a)-1,int(11.95*tts.sample_rate)),np.arange(len(a)),a)
            print('retimed',i,flush=True)
        assert np.max(np.abs(a))>.02
        tmp=f.with_suffix('.part')
        with wave.open(str(tmp),'wb') as w:
            w.setparams((1,2,tts.sample_rate,0,'NONE',''))
            w.writeframes((a*32767).astype('<i2').tobytes())
        tmp.replace(f)
    print(sector,flush=True)
