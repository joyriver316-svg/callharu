"""Compare file, direct and trial voices at 8 kHz."""
import asyncio
import base64
from contextlib import closing
from http.client import HTTPException as TransportError
import io
import json
from pathlib import Path
import re
from uuid import UUID
import wave

from fastapi import HTTPException
from fastapi.responses import Response
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException
from quality import store
from quality import direct

NOTICE='이 체험 통화는 녹음됩니다. '
BUSY=asyncio.Lock()
AXES=('natural','pronunciation','rhythm')


def greetings():
    path=Path(__file__).resolve().parents[2]/'docs/callback/콜하루_업종별_프롬프트.md'
    text=path.read_text('utf8')
    return {sector:NOTICE+line.strip() for sector,line in re.findall(
        r'^### 3\.\d+ (.+?) \(`[a-z]+`\).*?^\[첫 인사말\]\n([^\n]+)',text,re.M|re.S)
        if sector in store.SECTORS}


async def receive(ws):
    # The upstream sends one PCM frame every 20 ms and no end marker.
    # Its next silence prompt is 12 seconds later. Never send microphone input.
    pcm=bytearray()
    while True:
        try:
            raw=await asyncio.wait_for(ws.recv(),2 if pcm else 35)
        except asyncio.TimeoutError:
            if pcm:
                return bytes(pcm)
            raise
        msg=json.loads(raw)
        if msg.get('event')!='media':
            continue
        frame=base64.b64decode(msg['media']['payload'],validate=True)
        if len(frame)!=320 or len(pcm)+len(frame)>320000:
            raise ValueError()
        pcm.extend(frame)


async def greeting(callback,host,sector,model,engine,*,secure=False):
    started=await asyncio.to_thread(callback,start=True,sector=sector,model=model,engine=engine)
    token=started['id']
    if not re.fullmatch(r'[A-Za-z0-9_-]{32}',token):
        raise ValueError()
    url=('wss://' if secure else 'ws://')+host+'/phone/talk/'+token
    origin=('https://' if secure else 'http://')+host
    async with connect(url,origin=origin,
                       proxy=None,open_timeout=8,close_timeout=2) as ws:
        pcm=await asyncio.wait_for(receive(ws),60)
        meta=await asyncio.to_thread(callback,token)
        if meta['sector']!=sector or len(meta['turns'])!=1:
            raise ValueError()
        return NOTICE+meta['turns'][0]['text'],pcm


def check_pcm(pcm,seconds=20):
    if not 8000<=len(pcm)<=seconds*16000 or len(pcm)%2:
        raise ValueError()
    if not any(abs(n)>80 for n in memoryview(pcm).cast('h')):
        raise ValueError()


def save(ref,item,clips):
    with closing(store.database()) as db, db:
        cur=db.execute('INSERT INTO quality_runs(ref,data) VALUES(%s,%s)',(ref,json.dumps(item)))
        db.executemany('INSERT INTO quality_synthesis(run_id,engine,pcm) VALUES(%s,%s,%s)',
                       [(cur.lastrowid,key,pcm) for key,pcm in clips.items()])
        return dict(id=cur.lastrowid)


def development_status(request):
    try:
        cfg=request()
        models=[key for key in store.MODELS if cfg['models'].get(key) is True]
        if cfg['mic'] is True and models:
            return models[0],{key for key in ('api','llm') if cfg['engines'].get(key) is True}
    except (OSError,TransportError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return None,set()


def install(app,callback,status,host,dev_callback,dev_host):
    direct.install(app)

    @app.get('/quality/voices')
    def options():
        return greetings()

    @app.post('/quality/voices')
    async def compare(data:dict):
        try:
            ref=str(UUID(data['ref']))
            sector,keys,mode=data['sector'],data['engines'],data['mode']
            if direct.HOSTED and mode=='trial':
                raise ValueError()
            if sector not in store.SECTORS or mode not in ('trial','file','direct','dev'):
                raise ValueError()
            if not isinstance(keys,list) or not (1 if mode=='direct' else 2)<=len(keys)<=3 or len(set(keys))!=len(keys) or not set(keys)<=set(store.ENGINES):
                raise ValueError()
            if mode=='trial' and data.get('consent') is not True:
                raise ValueError()
            line=greetings()[sector] if mode in ('trial','dev') else data['text'].strip()
            if mode=='dev' and data.get('text')!=line:
                raise ValueError()
            if not 1<=len(line)<=240:
                raise ValueError()
        except (KeyError,ValueError,TypeError,AttributeError):
            raise HTTPException(422,'업종, 엔진, 비교할 문장과 동의 여부를 확인하세요.')
        if BUSY.locked():
            raise HTTPException(409,'다른 음성을 준비하고 있습니다.')
        async with BUSY:
            with closing(store.database()) as db:
                existing=db.execute('SELECT id FROM quality_runs WHERE ref=%s',(ref,)).fetchone()
                if existing:
                    return dict(id=existing[0])
            rows=[]
            clips={}
            if mode=='trial':
                cfg=await asyncio.to_thread(status)
                if not cfg['ready'] or not cfg['models'] or not set(keys)<=set(cfg['engines']):
                    raise HTTPException(503,'8030 연결과 선택한 음성 엔진의 사용 가능 여부를 확인하세요.')
            reuse={}
            profiles=direct.DEV_PROFILES if mode=='dev' else direct.PROFILES
            if mode in ('direct','dev'):
                if data.get('fresh') is not True:
                    reuse=direct.cached(line,keys,mode,profiles)
                external=set(keys)-{'own'}-reuse.keys()
                if external and data.get('consent') is not True:
                    raise HTTPException(422,'외부 전송과 API 비용 동의가 필요합니다.')
                if mode=='dev' and external:
                    model,available=await asyncio.to_thread(development_status,dev_callback)
            limited=False
            for key in keys:
                row=dict(engine=key)
                rows.append(row)
                if mode in ('direct','dev'):
                    row['profile']=profiles[key]
                try:
                    if key in reuse:
                        row['reused'],pcm=reuse[key]
                    elif mode=='direct' or (mode=='dev' and key=='own'):
                        try:
                            pcm=await asyncio.to_thread(direct.synthesize,key,line)
                        except direct.VoiceError as exc:
                            row['error']=str(exc)
                            continue
                        except Exception:
                            row['error']='자체 모델 설치와 문장을 확인하세요.' if key=='own' else '합성 실패 · 연결과 인증 정보, 문장을 확인하세요.'
                            continue
                    elif mode in ('trial','dev'):
                        if limited:
                            row['error']='호출 한도로 요청을 건너뛰었습니다.'
                            continue
                        if mode=='dev':
                            if key not in available:
                                row['error']='개발 서버 연결 또는 음성 엔진 상태를 확인하세요.'
                                continue
                            actual,pcm=await greeting(dev_callback,dev_host,sector,model,key,secure=True)
                        else:
                            actual,pcm=await greeting(callback,host,sector,cfg['models'][0],key)
                        if actual!=line:
                            row['error']='인사말이 달라 비교에서 제외했습니다.'
                            continue
                        # A full greeting includes the recording notice. Reject short fragments.
                        if len(pcm)<32000:
                            row['error']='인사말이 너무 짧아 잘림이 의심됩니다.'
                            continue
                    else:
                        pcm=base64.b64decode(data['clips'][key],validate=True)
                    check_pcm(pcm,60 if mode=='direct' or (mode=='dev' and key=='own') else 20)
                    clips[key]=pcm
                    row['duration']=round(len(pcm)/16000,2)
                except asyncio.TimeoutError:
                    row['error']='음성 수신 시간이 초과됐습니다.'
                except (OSError,TransportError,WebSocketException,ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
                    if mode=='file':
                        raise HTTPException(422,'파일 길이와 무음 여부를 확인하세요.') from None
                    limited=str(exc)=='429' or getattr(getattr(exc,'response',None),'status_code',None)==429
                    row['error']='호출 한도 초과 · 잠시 후 다시 시도하세요.' if limited else '음성을 받지 못했습니다. 엔진과 체험 연결을 확인하세요.'
            item=dict(scenario='S05',source='tts',rule='listen-1',mode=mode,sector=sector,
                      text=line,rows=rows,result='보류',rate=8000)
            return save(ref,item,clips)

    @app.get('/quality/voices/{run_id}/{engine}')
    def audio(run_id:int,engine:str):
        with closing(store.database()) as db:
            found=db.execute('SELECT pcm FROM quality_synthesis WHERE run_id=%s AND engine=%s',(run_id,engine)).fetchone()
        if not found:
            raise HTTPException(404)
        out=io.BytesIO()
        with wave.open(out,'wb') as wav:
            wav.setparams((1,2,8000,0,'NONE','NONE'))
            wav.writeframes(found[0])
        return Response(out.getvalue(),media_type='audio/wav',headers={'Cross-Origin-Resource-Policy':'same-origin'})

    @app.post('/quality/ratings')
    def rate(data:dict):
        ident=data.get('run')
        with closing(store.database()) as db, db:
            db.lock_write()
            row=db.execute('SELECT data FROM quality_runs WHERE id=%s',(ident,)).fetchone() if type(ident) is int else None
            if not row:
                raise HTTPException(404)
            item=json.loads(row[0])
            if item['scenario']!='S05':
                raise HTTPException(422)
            scores=data.get('scores')
            valid=[x for x in item['rows'] if 'duration' in x]
            if len(valid)<2 or not isinstance(scores,dict) or set(scores)!={x['engine'] for x in valid}:
                raise HTTPException(422)
            for sample in valid:
                values=scores[sample['engine']]
                if not isinstance(values,dict) or set(values)!=set(AXES) or not all(type(v) is int and 1<=v<=5 for v in values.values()):
                    raise HTTPException(422)
                sample.update(scores=values,mean=round(sum(values.values())/3,2))
            item['result']='보류' if len(valid)<len(item['rows']) else ('통과' if all(x['mean']>=4 for x in valid) else '실패')
            db.execute('UPDATE quality_runs SET data=%s WHERE id=%s',(json.dumps(item),ident))
            return dict(ok=True)
