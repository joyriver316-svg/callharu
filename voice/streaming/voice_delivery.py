"""Ephemeral, per-call delivery cues. Never identify a speaker or change policy facts."""
import re
import numpy as np



def level_pcm(pcm,rate=24000):
    """One bounded gain per synthesized sentence. Preserve intonation and silences."""
    x=np.frombuffer(pcm,dtype="<i2").astype(np.float32)
    n=int(rate*.02)
    if len(x)<n*5:return pcm
    rms=np.sqrt(np.mean(x[:len(x)//n*n].reshape(-1,n)**2,axis=1))
    active=rms[rms>max(100,float(np.percentile(rms,90))*.08)]
    if len(active)<4:return pcm
    gain=np.clip(32768*10**(-21/20)/np.sqrt(np.mean(active**2)),.67,1.5)
    gain=min(gain,30800/max(1,float(abs(x).max())))
    return np.rint(x*gain).astype('<i2').tobytes()

def acoustic(pcm,rate=24000):
    if not pcm or len(pcm)<rate*.6:return None
    # 40 ms frames, 20 ms hop. Average adjacent samples before decimation.
    x=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
    step=max(1,rate//8000)
    x=x[:len(x)//step*step].reshape(-1,step).mean(1)
    hz=rate/step
    n=int(hz*.04)
    frames=np.lib.stride_tricks.sliding_window_view(x,n)[::n//2]
    frames=frames-frames.mean(axis=1,keepdims=True)
    db=10*np.log10(np.mean(frames**2,axis=1)+1e-12)
    active=db>max(-56,float(np.percentile(db,90))-24)
    idx=np.flatnonzero(active)
    if len(idx)<10:return None
    gaps=np.diff(idx)-1
    pause=int(gaps[gaps>=9].sum()*20)
    trailing=int((len(active)-1-idx[-1])*20)
    y=frames[active]
    # Normalize by the energy of the two overlapping windows at each lag.
    size=2*n
    ac=np.fft.irfft(np.abs(np.fft.rfft(y,n=size))**2,n=size)[:,:n]
    energy=np.pad(np.cumsum(y*y,axis=1),((0,0),(1,0)))
    lags=np.arange(int(hz/410),int(hz/72)+1)
    corr=2*ac[:,lags]/(energy[:,n-lags]+energy[:,-1:]-energy[:,lags]+1e-10)
    peaks=(corr[:,1:-1]>corr[:,:-2])&(corr[:,1:-1]>=corr[:,2:])
    strength=np.where(peaks,corr[:,1:-1],0)
    top=strength.max(axis=1)
    valid=top>.65
    if valid.sum()<max(8,.28*len(y)):return None
    k=(strength[valid]>=.91*top[valid,None]).argmax(axis=1)+1
    pitch=hz/lags[k]
    mid=float(np.median(pitch))
    st=12*np.log2(pitch/mid)
    span=float(np.percentile(st,85)-np.percentile(st,15))
    w=max(3,len(st)//5)
    slope=float(np.median(st[-w:])-np.median(st[:w]))
    return dict(hz=round(mid),dbfs=round(float(np.median(db[active])),1),
                span_st=round(span,1),end_st=round(slope,1),
                contour="상승" if slope>2 else "하강" if slope< -2 else "평탄",
                pause_ms=pause,tail_ms=trailing)


def interpret(a,base,pace,text):
    mood=pace["mood"]
    q=re.sub(r"\s","",text)
    if re.search("걱정(하지않|안|없)|불안하지않|화(가)?안나|급하지않",q):
        mood="중립"
    if mood in ("긴급 표현","걱정 표현","불만 표현"):return mood
    if not a:return "중립"
    if base:
        rise=12*np.log2(a["hz"]/base["hz"])
        gain=a["dbfs"]-base["dbfs"]
        if gain>=4 and rise>=2 and (a["span_st"]>5 or pace["cps"]>7):
            return "강한 강조"
        if gain<=-4 and a["pause_ms"]>=300 and (rise< -1 or a["end_st"]>2):
            return "망설임 가능"
    if a["pause_ms"]>=450 and a["end_st"]>2:return "망설임 가능"
    if mood=="조심스러운 표현":return mood
    return "중립"


def analyze(call,text,pcm,rate=24000):
    from voice.streaming.turn_pacing import pacing
    p=pacing(text,pcm,rate)
    if not p:return None
    a=acoustic(pcm,rate)
    ref=getattr(call,"_speaker_ref",None)
    cue=interpret(a,ref,p,text)
    if a and len(re.findall("[가-힣0-9]",text))>=3:
        call._speaker_ref={key:.7*ref[key]+.3*a[key] if ref else a[key] for key in ("hz","dbfs")}
    p.update(cue=cue,acoustic=a,mood=cue)
    if cue=="망설임 가능":p["target_ms"]=min(850,p["target_ms"]+90)
    if cue=="강한 강조":p["target_ms"]=min(410,p["target_ms"])
    p["label"]=" · ".join([p["level"],p["tone"],cue])
    return p


def deliver(call,pace,line,speed):
    from core.policies import answer_design
    if not pace or not line:return line,speed
    cue=pace["cue"]
    style,factor,formal,casual={
        "불만 표현":("차분하게",.91,"답답하셨겠습니다.","답답하셨겠어요."),
        "걱정 표현":("안심시키며",.92,"걱정이 크시겠습니다.","걱정되셨겠어요."),
        "망설임 가능":("천천히",.93,"차근차근 안내드리겠습니다.","차근차근 안내해 드릴게요."),
        "조심스러운 표현":("부드럽게",.96,"네, 안내드리겠습니다.","네, 안내해 드릴게요."),
        "긴급 표현":("핵심부터",1.03,"바로 안내드리겠습니다.","바로 안내해 드릴게요."),
        "강한 강조":("차분하게",.94,"네, 말씀 잘 들었습니다.","네, 말씀 잘 들었어요.")
    }.get(cue,("기본",1.0,"",""))
    design=call.p.get("design") or {}
    prefix=formal if call.p["profile"]["tone"]=="격식체" else casual
    from admin.operations.coach_learning import SAFE
    tags=getattr(getattr(call,"refs",None),"patterns",())
    tag={"불만 표현":"불편 공감","걱정 표현":"걱정 공감"}.get(cue)
    if tag in tags and formal:prefix=SAFE[tag]
    a=pace["acoustic"]
    if a and cue!="중립":
        # Smoothly reduce speed for lengthy internal pauses and wide pitch excursions.
        factor-=min(.035,a["pause_ms"]/20000+max(0,a["span_st"]-6)*.003)
    if "숫자" in call.plan or getattr(call.numbers,"pending",None):
        prefix=""
        style,factor="숫자 확인",.94
    speed=round(max(.8,min(1.4,speed*factor)),2)
    added=""
    if (prefix and design.get("empathy") and prefix!=getattr(call,"_last_ack",None)
            and not answer_design.blocked(design,prefix)):
        old=next((x for x in ("문의해 주셔서 감사합니다.","많이 걱정되셨겠어요.") if x in line),None)
        if old:
            candidate=line.replace(old,prefix,1)
        elif design.get("style")=="공감 우선" and len(line)<200 and not call.confirming:
            candidate=prefix+" "+line
        else:candidate=line
        if candidate!=line and not answer_design.blocked(design,candidate):
            line=candidate
            added=prefix
            call._last_ack=prefix
    pace.update(style=style,speed=speed,ack=added)
    pace["label"]+=f" · {style} {speed:g}배"
    if a:pace["summary"]=f"{a['hz']} Hz · {a['dbfs']} dBFS · 끝음 {a['contour']} · 중간 쉼 {a['pause_ms']} ms"
    return line,speed
