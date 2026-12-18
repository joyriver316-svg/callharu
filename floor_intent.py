"""Floor decisions use recognized speech only, never the simulator's private goal."""
import re

ACK = re.compile(r"(?:네|예|넵|아|어|음|응|맞아요|맞습니다|그렇군요|그렇구나|알겠어요|알겠습니다|그렇죠|듣고있어요|계속하세요|그래요|그렇네요|아하)+")
REPAIR = re.compile(r"아니|아뇨|정정|말고|틀렸|잘못|잠깐|잠시만|멈춰|그만|다시말|바꿀게|수정")
ASK = re.compile(r"다른방법|다른질문|새질문|그런데|근데|그럼|그러면|혹시|언제|얼마|어떻게|어디|무엇|왜|몇|가능|되나요|있나요|인가요|나요$|까요$|알려|환불|취소|분할|나눠|납부|계약금|잔금|예약|연장|담당자|상담원")
STOP = ("정정","새 질문","확인 답변","중단 요청")


def classify(text, final=False, confirming=False):
    q=re.sub(r"[^가-힣0-9%]","",text)
    if not q:
        return "미인식" if final else "듣는 중"
    if REPAIR.search(q):
        return "중단 요청" if re.search("잠깐|잠시만|멈춰|그만",q) else "정정"
    if ACK.fullmatch(q):
        if not final:return "듣는 중"
        return "확인 답변" if confirming else "맞장구"
    if ASK.search(q) or re.search(r"\d+(일|월|원|퍼센트)",q):
        return "새 질문"
    if final:
        return "새 질문" if len(q)>=3 or q in ("뭐요","다시","뭐","예외") else "미인식"
    return "듣는 중"


def corrected_request(text):
    # Discard only an explicitly negated topic, not dates, prices or number corrections.
    return re.sub(r"^\s*(?:아니(?:요|에요)?[,. ]*)?(?:잔금|계약금|납부일|여행\s*취소|환불|연장)(?:은|이|가|을|를)?\s*(?:말고|아니라|아니고)\s*(?=(?:잔금|계약금|납부일|여행|환불|취소|분할))","",text)


def detect_audio(model, samples, rate, interval=100):
    """Feed the same ordered prefixes as the mic, retaining the first decisive prefix."""
    import numpy as np
    pcm=np.interp(np.arange(0,len(samples),rate/16000),np.arange(len(samples)),samples).astype("float32")/32768
    stream=model.create_stream()
    stream.accept_waveform(16000,np.zeros(6400,dtype="float32"))
    step=interval*16
    for i in range(0,len(pcm),step):
        stream.accept_waveform(16000,pcm[i:i+step])
        while model.is_ready(stream):model.decode_stream(stream)
        partial=model.get_result(stream)
        decision=classify(partial)
        if decision in STOP:
            return dict(kind=decision,heard=partial,ms=round(min(i+step,len(pcm))/16),partial=True)
    stream.accept_waveform(16000,np.zeros(8000,dtype="float32"))
    stream.input_finished()
    while model.is_ready(stream):model.decode_stream(stream)
    text=model.get_result(stream)
    return dict(kind=classify(text,True),heard=text,ms=round(len(pcm)/16),partial=False)
