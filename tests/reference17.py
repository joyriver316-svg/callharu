"""Offline measurement of the existing portal ASR recipe on the same CPU."""
from listen17 import *
from app import callharu_portal as p
recognize=p.recognize
import local_portal as lp
import sherpa_onnx as so,tempfile
from fastapi import HTTPException
z=root/'.models/zipformer-ko'
class Reference:
    def __init__(self):
        self.models={}
    def listen(self,pcm,kind):
        key=kind if kind in ('미용실','여행사') else '*'
        if key not in self.models:
            lines=[]
            if key=='미용실':
                lines=[w+' :2' for w in '커트,남자 커트,여자 커트,남성 커트,여성 커트,전체 염색,뿌리 염색,기장 추가금,다운펌,일반펌,재시술,디자이너,구분이'.split(',')]
            elif key=='여행사':
                lines=(root/'voice/stt/travel_hotwords.txt').read_text('utf8').splitlines()
                base={v.split(' :')[0] for v in lines}
                lines.extend(w+' :1.5' for w in '여행 계약금,계약금은,위약금은,계약금 관련,위약금 관련,여행 요금의,주차 요금,조식,조식은,예약이 필수,예약이,이용료,이용료가'.split(',') if w not in base)
                lines+=['위약금과 계약금 :3','계약금과 위약금 :3','여행 약관 :3','여행자 보험료 :3','보험료가 :3','보험료와 :3','납부 기한은 :4','잔금 납부 :3','취소 수수료 :3']
            hot=folder/'reference.txt'
            hot.write_text('\n'.join(lines),encoding='utf8')
            self.models[key]=so.OnlineRecognizer.from_transducer(tokens=str(z/'tokens.txt'),encoder=str(z/'encoder-epoch-99-avg-1.int8.onnx'),decoder=str(z/'decoder-epoch-99-avg-1.onnx'),joiner=str(z/'joiner-epoch-99-avg-1.int8.onnx'),num_threads=2,decoding_method='modified_beam_search',max_active_paths={'미용실':7,'여행사':9}.get(key,4),modeling_unit='bpe',bpe_vocab=str(z/'bpe.vocab'),hotwords_file=str(hot) if lines else '')
        m=self.models[key]
        if key=='여행사' and np.any(np.abs(np.frombuffer(pcm[:3200],dtype='<i2').astype('i4'))>650):pcm=bytes(5120)+pcm
        a=np.frombuffer(pcm,dtype='<i2').astype('f')/32768
        peak=np.quantile(abs(a),.98)
        if 0<peak<.1:a=np.clip(a*min(3,.15/peak),-1,1)
        st=m.create_stream()
        st.accept_waveform(16000,np.pad(a,(0,8000)))
        st.input_finished()
        while m.is_ready(st):m.decode_stream(st)
        return m.get_result(st).strip()
def run():
    p.speech=Reference()
    lp.remote=lambda path,payload:recognize(payload)
    proc=psutil.Process()
    for sector,rows in data.items():
        for x in rows:
            dest=folder/('ref-%d.json'%x['index'])
            if dest.exists():continue
            u=dict(sector=sector,pcm=base64.b64encode(pcm(x)).decode(),verify=True,dictating=True)
            start=time.perf_counter()
            cpu=time.process_time()
            try:r=lp.recognize(u)
            except HTTPException as e:
                if e.status_code!=422:raise
                r=dict(text='',reason='음성 확인 필요')
            r.update(ms=(time.perf_counter()-start)*1000,cpu=(time.process_time()-cpu)*1000,peak=proc.memory_info().peak_wset/1048576)
            dest.write_text(json.dumps(r,ensure_ascii=False),encoding='utf8')
        print(sector,flush=True)
if __name__=='__main__':run()
