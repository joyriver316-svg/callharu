"""Local offline Korean CER / exact keyword recall. See PARKING_NOISE.md."""
from pathlib import Path
import numpy as np, wave,av,re,sys,time
from voice.stt.voice import make_zipformer
root=Path(__file__).resolve().parents[1]/'parking_noise_samples'
def noise(file):
 with av.open(str(root/file)) as a:
    rs=av.AudioResampler(format='flt',layout='mono',rate=24000)
    return np.concatenate([y.to_ndarray().ravel() for f in a.decode(audio=0) for y in rs.resample(f)])
def question(i):
 with wave.open(str(root/f"query{i}.wav")) as w:
    return np.frombuffer(w.readframes(w.getnframes()),'<i2')/32768.
def mix(i,bg=None,snr=10):
 x=question(i)
 rms=lambda a:np.sqrt(np.mean(a*a))
 x=np.pad(.065*x/rms(x),(14400,14400))
 if bg is not None:
    j=(i*157837)% (len(bg)-len(x))
    y=bg[j:j+len(x)]
    x+=y*.065*10**(-snr/20)/rms(y)
 return x
def run(m,x):
 s=m.create_stream()
 x=np.interp(np.arange(0,len(x),1.5),np.arange(len(x)),x)
 s.accept_waveform(16000,x.astype('f'))
 s.input_finished()
 while m.is_ready(s):m.decode_stream(s)
 return re.sub('[^가-힣0-9]','',m.get_result(s))

from admin.monitoring.parking_asr import decode_extra, select_text
import json
from admin.monitoring.parking_asr import secondary
REF=['일요일새벽세시에도들어갈수있을까요','차단기가올라가질않아서차를못빼고있어요','구매영수증사진은어디에보내면되나요','전기차충전기는몇층에있습니까','주차비가너무많이나왔는데돌려받고싶어요']
NEED=[['일요일','새벽','세시'],['차단기','올라가','못빼'],['구매','영수증','어디'],['전기차','충전기','몇층'],['주차비','많이','돌려받']]
def distance(a,b):
    d=list(range(len(b)+1))
    for i,c in enumerate(a):
        z=[i+1]
        for j,v in enumerate(b):
            z.append(min(z[-1]+1,d[j+1]+1,d[j]+(v!=c)))
        d=z
    return d[-1]
def metrics(i,t):
    t=t.replace('3시','세시')
    return [distance(REF[i%5],t),sum(w in t for w in NEED[i%5])]
def summarize(rows):
    for cond in ['quiet','garage','roof','all']:
        sub=[r for r in rows if r['condition']==cond or cond=='all']
        for key in ['before','after']:
            a=np.array([metrics(r['i'],r[key]) for r in sub])
            print(cond,key,len(sub),'CER',round(100*a[:,0].sum()/sum(len(REF[r['i']%5]) for r in sub),1),'keywords',round(a[:,1].mean()/3*100,1),flush=True)
if __name__=='__main__':
    if secondary() is None: raise SystemExit('Install SenseVoice with setup_sense.py first')
    m=make_zipformer()
    out=[]
    for cond,bg in [('garage',noise('garage.mp3')),('roof',noise('roof.mp3')),('quiet',None)]:
        for i in range(20):
            x=mix(i,bg)
            p=x[9600:-10560]
            pcm=(np.clip(p,-1,1)*32767).astype('<i2').tobytes()
            old=run(m,np.pad(p,(0,12000)))
            new=decode_extra(pcm)
            best,engine=select_text(old,new)
            out.append(dict(i=i,condition=cond,before=old,after=best,extra=new,engine=engine))
            if i in [0,1,2,3,4,9,14,19]:print(cond,i,old,best,flush=True)
            if cond!='quiet' and '--wav' in sys.argv:
                with wave.open(str(root/f'{cond}{i}.wav'),'wb') as w:
                    w.setparams((1,2,24000,0,'NONE',''))
                    w.writeframes((np.clip(x,-1,1)*32767).astype('<i2').tobytes())
        (root/'noise.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    summarize(out)
