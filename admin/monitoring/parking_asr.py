"""Korean speech recognition for the local parking simulator.
Optional SenseVoice-Small, FunAudioLLM / Alibaba (FunASR model license).
ONNX conversion by csukuangfj / sherpa-onnx. See setup_sense.py.
"""
from functools import lru_cache
import logging
import re
import threading
import numpy as np
from shared.setup_sense import TARGET

LOCK=threading.Lock()
# Suppress very low engine rumble and prevent aliasing at the 24 -> 16 kHz conversion.
n=np.arange(-48,49)
def lowpass(freq):
    w=np.sinc(2*freq*n/24000)*np.hamming(len(n))
    return w/w.sum()
FILTER=lowpass(7300)-lowpass(130)

@lru_cache(maxsize=1)
def secondary():
    if not (TARGET/"model.int8.onnx").is_file():
        return None
    try:
        import sherpa_onnx as on
        return on.OfflineRecognizer.from_sense_voice(model=str(TARGET/"model.int8.onnx"),
            tokens=str(TARGET/"tokens.txt"),num_threads=4,language="ko",use_itn=False)
    except Exception:
        logging.exception("SenseVoice unavailable, retaining streaming ASR")
        return None

def clean(pcm):
    raw=np.frombuffer(pcm,dtype="<i2").astype("f")/32768
    if len(raw)<480:
        return np.array([],dtype="f")
    signal=np.convolve(raw,FILTER,mode="same")
    peak=np.quantile(abs(signal),.98)
    if peak<.001:
        return np.array([],dtype="f")
    signal=np.clip(signal*np.clip(.20/peak,.4,6),-1,1)
    return np.interp(np.arange(0,len(raw),1.5),np.arange(len(raw)),signal).astype("f")

def decode_extra(pcm):
    model=secondary()
    if model is None:
        return ""
    samples=clean(pcm)
    if not len(samples):
        return ""
    with LOCK:
        stream=model.create_stream()
        stream.accept_waveform(16000,samples)
        model.decode_stream(stream)
        return re.sub("[^가-힣0-9]","",stream.result.text)

# Use complete hypotheses, never concatenate words from conflicting transcripts.
KEYS=re.compile("주차|주말|요일|새벽|밤|아침|운영|영업|시간|공휴일|몇시|출차|입차|출구|차단기|고장|못나가|못빼|안열|올라가|영수증|구매|매장|첨부|어디|사진|제출|할인|환불|돈|결제|요금|인증|검토|청구|돌려|충전|전기차|정기권|분실|연락처|장애인")
def select_text(streaming,offline):
    def score(s):
        return 3*len(set(KEYS.findall(s)))+min(len(s),24)*.09 + bool(re.search("나요$|까요$|있어요$|습니까$|싶어요$|주세요$",s))
    if not offline or streaming and score(streaming)>score(offline)+.6:
        return streaming,"Zipformer"
    return offline,"SenseVoice"

