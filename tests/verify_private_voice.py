"""Exercise private speech and search without accounts, calls or external requests."""
import audioop
import base64
import io
import json
import os
import sys
import wave
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts/start/local'),str(ROOT)]
URL='http://127.0.0.1:8030'
opener=build_opener(ProxyHandler({}))


def api(path,data=None):
    req=Request(URL+path,json.dumps(data).encode() if data else None,
                {'Origin':URL,'X-Callharu':'1','Content-Type':'application/json'})
    with opener.open(req,timeout=150) as response:
        return json.load(response)


def pcm(encoded):
    with wave.open(io.BytesIO(base64.b64decode(encoded,validate=True))) as wav:
        assert wav.getnchannels()==1 and wav.getsampwidth()==2
        data=audioop.ratecv(wav.readframes(wav.getnframes()),2,1,wav.getframerate(),16000,None)[0]
        assert len(data)>10000 and audioop.rms(data,2)>100
        return data


def main():
    assert os.getenv('CALLHARU_PRIVATE_APP')=='1'
    assert api('/__models')['transport']=='private'
    import local_portal as dev
    from model_link import api as client,link
    assert client.PRIVATE and client.request('health',{})==client.VERSION
    link.state='private'
    question='커트 비용은 얼마인가요?'
    for voice in ('F1','F2','M1'):
        raw=pcm(link.audio(question,voice,1.0))
        print('TTS',voice,len(raw)//32,'ms')
        if voice=='F1':
            heard=api('/api/listen',dict(personal=False,sector='미용실',verify=True,
                       pcm=base64.b64encode(raw).decode()))
            print('ASR',heard)
            assert '커트' in heard['text']
    demo=api('/api/speak',dict(personal=False,sector='미용실',question=question))
    assert '이만 원' in demo['answer'] and pcm(demo['audio'])
    print('public demo',demo['answer'])
    answer='커트는 이만 원입니다.'
    result,audio,status=dev.p.speech.personal_reply(question,dict(answer=answer,review=False),'F1',1.0,True)
    print('personal reply',result,status)
    assert answer in result and not status['notice'] and pcm(audio)
    matrix=dev.local_vectors.encoder()([question,question,'예약 시간 변경'])
    assert matrix.shape[0]==3 and (matrix[0]@matrix[1])>(matrix[0]@matrix[2])
    print('semantic search',matrix.shape)
    assert api('/__models')['connected']


if __name__=='__main__':
    main()
