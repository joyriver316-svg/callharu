"""Local-only speech recognition. Each utterance owns its own decoder state."""
import re,threading,time
from pathlib import Path
from functools import lru_cache
import numpy as np
ROOT=Path(__file__).resolve().parents[3]/'.models'
HINTS={
'음식점':'유아 의자/아기 의자/와이파이/주차/예약/휠체어/영업시간/배달/포장/분실물/화장실/충전/우산',
'미용실':'커트/앞머리/염색/디자이너/샴푸/헤어/펌/시술/기장/보호자/예약',
'학원':'수업/결석/보강/교재/체험/학부모/상담/셔틀/통학/수강/입학/등록',
'여행사':'수하물/일정표/출발/집결지/독실/여행/버스/좌석/싱글룸/위약금/계약금',
'숙박업':'객실/드라이기/입실/퇴실/체크인/체크아웃/조식/세탁실/이불/주차/짐/숙박',
'주차장':'정산기/정산/차단기/할인/등록/출차/입차/차량/전기차/영수증/출구/주차',
'CS 콜센터':'운송장/택배/제품/구매/교환/반품/배송/환불/로그인/비밀번호/영수증/접수/주문',
'병원':'초진/진단서/접수/진료비/진료/예약/영수증/보호자/주차/휠체어/발급/서류'
}
guard=threading.Lock()

@lru_cache(maxsize=1)
def alternative():
    import sherpa_onnx as so
    d=ROOT/'sensevoice-ko'
    return so.OfflineRecognizer.from_sense_voice(model=str(d/'model.int8.onnx'),tokens=str(d/'tokens.txt'),num_threads=2,language='ko',use_itn=True)

def suppress_floor(audio):
    """Soft spectral subtraction on the final utterance only, preserving quiet rooms."""
    if len(audio)<8000:
        return audio
    size,hop=512,256
    padded=np.pad(audio,(size,size+(-len(audio))%hop))
    frames=np.lib.stride_tricks.sliding_window_view(padded,size)[::hop]
    levels=np.sqrt(np.mean(frames[2:-2]**2,axis=1))
    floor,peak=np.percentile(levels,[12,90])
    if floor<0.001 or peak<floor*2 or floor<peak*.022:
        return audio
    window=np.sqrt(np.hanning(size+1)[:-1])
    freq=np.fft.rfft(frames*window)
    power=np.abs(freq)**2
    quiet=power[2:-2][levels<=np.percentile(levels,18)]
    noise=np.mean(quiet,axis=0)
    gain=np.sqrt(np.clip(1-1.35*noise/(power+1e-10),.07,1))
    gain[1:-1]=.25*gain[:-2]+.5*gain[1:-1]+.25*gain[2:]
    clean=np.fft.irfft(freq*gain)*window
    out=np.zeros_like(padded)
    for offset,frame in enumerate(clean):
        out[offset*hop:offset*hop+size]+=frame
    return np.clip(out[size:size+len(audio)],-1,1)


def pause_boundaries(text,pcm):
    """A quiet interval can confirm a polite clause ending, never split by time alone."""
    if len(text)>150 or len(pcm)<48000 or re.search('아니라|말고|정정|취소|하지마',text):
        return text
    samples=np.frombuffer(pcm,dtype='<i2').astype(np.float32)
    frames=samples[:len(samples)//320*320].reshape(-1,320)
    rms=np.sqrt(np.mean(frames**2,axis=1))
    low,peak=np.percentile(rms,[10,92])
    if peak<4*low or peak<40:return text
    voiced=np.flatnonzero(rms>max(1.6*low,.09*peak))
    if len(voiced)<12:return text
    idx=np.flatnonzero(np.diff(voiced)>8)
    pauses=[((voiced[k]+voiced[k+1])*.5-voiced[0])/(voiced[-1]-voiced[0]) for k in idx]
    if not pauses:return text
    count=lambda t:len(re.findall('[가-힣a-zA-Z0-9]',t))
    n=count(text)
    offsets=[]
    for m in re.finditer(r'(?:[가-힣]요|죠|니다|니까)(?=\s*[가-힣])',text):
        if re.match(r'\s*(?:그리고|또|그\s*다음|하지만|그런데)',text[m.end():]):continue
        j=count(text[:m.end()])
        if j<5 or n-j<5:continue
        p=min(pauses,key=lambda p:abs(j/n-p),default=-1)
        if abs(j/n-p)<.10:
            pauses.remove(p)
            offsets.append(m.end())
    for pos in reversed(offsets[:4]):
        text=text[:pos]+'? '+text[pos:]
    return text


def second(pcm):
    audio=np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768
    audio=suppress_floor(audio)
    m=alternative()
    s=m.create_stream()
    s.accept_waveform(16000,audio)
    m.decode_stream(s)
    return re.sub(r'<\|[^|]*\|>','',s.result.text).strip()

@lru_cache(maxsize=1)
def streaming():
    import sherpa_onnx as so
    d=ROOT/'zipformer-ko'
    return so.OnlineRecognizer.from_transducer(tokens=str(d/'tokens.txt'),encoder=str(d/'encoder-epoch-99-avg-1.int8.onnx'),
        decoder=str(d/'decoder-epoch-99-avg-1.onnx'),joiner=str(d/'joiner-epoch-99-avg-1.int8.onnx'),
        num_threads=2,decoding_method='modified_beam_search',max_active_paths=4,modeling_unit='bpe',bpe_vocab=str(d/'bpe.vocab'))

class Session:
    def __init__(self,sector,terms_extra=(),*,keywords=None):
        self.model=streaming()
        terms=HINTS.get(sector,'') if keywords is None else '/'.join(keywords)
        hints=[x+' :1.6' for x in terms.split('/') if x]
        hints.extend(x+' :1.2' for x in terms_extra if x not in terms.split('/') and re.fullmatch('[가-힣]{3,10}',x))
        self.stream=self.model.create_stream('/'.join(hints)) if hints else self.model.create_stream()
        self.audio=bytearray()
        self.ended=False
    def feed(self,chunk,end=False):
        if self.ended or len(chunk)%2 or len(chunk)+len(self.audio)>384000:
            raise ValueError('invalid PCM')
        self.audio.extend(chunk)
        if chunk:self.stream.accept_waveform(16000,np.frombuffer(chunk,dtype='<i2').astype(np.float32)/32768)
        if end:
            self.ended=True
            self.stream.accept_waveform(16000,np.zeros(8000,dtype=np.float32))
            self.stream.input_finished()
        with guard:
            while self.model.is_ready(self.stream):
                self.model.decode_stream(self.stream)
        return self.model.get_result(self.stream).strip()

class Streams:
    """Bounded microphone streams. PCM never enters the shop files."""
    def __init__(self):
        self.items={}
        self.lock=threading.Lock()

        self.reaping=False

    def _schedule(self):
        self.reaping=True
        timer=threading.Timer(15,self._reap)
        timer.daemon=True
        timer.start()

    def _reap(self):
        with self.lock:
            now=time.monotonic()
            self.items={k:v for k,v in self.items.items() if now-v[0]<25}
            self.reaping=False
            if self.items:
                self._schedule()

    def accept(self,key,sector,sequence,pcm,end,terms=()):
        now=time.monotonic()
        with self.lock:
            self.items={k:v for k,v in self.items.items() if now-v[0]<25}
            if sequence==0:
                if len(self.items)>=8 or key in self.items:
                    raise ValueError('busy')
                session=Session(sector,terms)
            else:
                pair=self.items.pop(key,None)
                if not pair or sequence!=pair[1]:
                    raise ValueError('stale')
                session=pair[2]
        text=session.feed(pcm,end)
        if end:
            if len(session.audio)<6400:
                raise ValueError('short')
            alt=pause_boundaries(second(session.audio),session.audio)
            if not alt or max(len(text),len(alt))>160:
                raise ValueError('retry')
            return dict(text=text or alt,candidate=alt,streamed=True)
        with self.lock:
            self.items[key]=(time.monotonic(),sequence+1,session)
            if not self.reaping:
                self._schedule()
        return dict(partial=text[:160])
