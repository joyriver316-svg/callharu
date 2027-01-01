"""S05 voices use Windows Credential Manager or a dedicated read-only dev secret."""
from contextlib import closing
from functools import lru_cache
from http.client import HTTPSConnection
import io
import json
from pathlib import Path
from urllib.parse import urlencode
import wave

from fastapi import HTTPException
import numpy as np
from quality import store
from quality.environment import HOSTED, MODEL_ROOT

MODEL = MODEL_ROOT / 'supertonic-3'
PREFIX = 'Callharu/S05/'
PROFILES = {'own':'Supertonic 3 · F1 · 1.05x', 'api':'CLOVA · nara', 'llm':'gpt-4o-mini-tts · coral'}
DEV_PROFILES={'api':'개발 서버 · CLOVA','llm':'개발 서버 · OpenAI','own':PROFILES['own']}
FIELDS = {'api':{'clientId','secret'}, 'llm':{'key'}}
PROVIDERS = Path('/run/secrets/providers.json')


def credentials(engine, update=None):
    if HOSTED:
        if update is not None:
            raise HTTPException(403,'개발 서버에서는 브라우저로 API 키를 등록할 수 없습니다.')
        if engine not in FIELDS or not PROVIDERS.is_file():
            return None
        values = json.loads(PROVIDERS.read_text('utf8')).get(engine)
        if isinstance(values,dict) and all(isinstance(values.get(k),str) and values[k] for k in FIELDS[engine]):
            return {k:values[k] for k in FIELDS[engine]}
        return None
    import win32cred as wc, pywintypes
    target = PREFIX + engine
    try:
        if update is None:
            record = wc.CredRead(target, wc.CRED_TYPE_GENERIC)
            return json.loads(record['CredentialBlob'].decode('utf-16-le'))
        if not update:
            wc.CredDelete(target, wc.CRED_TYPE_GENERIC)
        else:
            wc.CredWrite(dict(Type=wc.CRED_TYPE_GENERIC, TargetName=target,
                              UserName='Callharu S05', Persist=wc.CRED_PERSIST_LOCAL_MACHINE,
                              CredentialBlob=json.dumps(update)), 0)
    except pywintypes.error as exc:
        if exc.winerror != 1168:
            raise


def state():
    available = {'own':False}
    try:
        import supertonic, soxr
        available['own'] = all((MODEL/name).is_file() for name in (
            'voice_styles/F1.json','onnx/tts.json','onnx/unicode_indexer.json',
            'onnx/duration_predictor.onnx','onnx/text_encoder.onnx',
            'onnx/vector_estimator.onnx','onnx/vocoder.onnx'))
    except ImportError:
        pass
    for engine in FIELDS:
        try:
            available[engine] = bool(credentials(engine))
        except Exception:
            available[engine] = False
    return dict(available=available, profiles=PROFILES, development=DEV_PROFILES)


def install(app):
    app.get('/quality/direct')(state)
    if HOSTED:
        return

    @app.post('/quality/direct')
    def register(data:dict):
        engine = data.get('engine')
        if not isinstance(engine,str) or engine not in FIELDS:
            raise HTTPException(422,'제공자를 확인하세요.')
        if data.get('remove') is True:
            values = {}
        else:
            values = data.get('values')
            if not isinstance(values,dict) or set(values)!=FIELDS[engine] or not all(
                isinstance(v,str) and 1<=len(v)<=1024 and v.isascii() and v.isprintable()
                and not any(c.isspace() for c in v) for v in values.values()):
                raise HTTPException(422,'공백 없이 모든 인증 정보를 입력하세요.')
        if len(json.dumps(values).encode('utf-16-le'))>2560:
            raise HTTPException(422,'인증 정보 길이를 확인하세요.')
        try:
            credentials(engine,values)
        except Exception:
            raise HTTPException(503,'Windows 자격 증명 관리자와 설치 환경을 확인하세요.') from None
        return state()


@lru_cache(maxsize=1)
def local_model():
    from supertonic import TTS
    return TTS(model_dir=MODEL,auto_download=False,intra_op_num_threads=4)


class VoiceError(Exception):
    pass


def remote(engine,text,auth):
    if engine=='api':
        host,path='naveropenapi.apigw.ntruss.com','/tts-premium/v1/tts'
        body=urlencode(dict(speaker='nara',format='wav',speed=0,text=text)).encode()
        headers={'Content-Type':'application/x-www-form-urlencoded',
                 'X-NCP-APIGW-API-KEY-ID':auth['clientId'],'X-NCP-APIGW-API-KEY':auth['secret']}
    else:
        host,path='api.openai.com','/v1/audio/speech'
        body=json.dumps(dict(model='gpt-4o-mini-tts',voice='coral',input=text,response_format='wav')).encode()
        headers={'Content-Type':'application/json','Authorization':'Bearer '+auth['key']}
    with closing(HTTPSConnection(host,timeout=35)) as conn:
        conn.request('POST',path,body,headers)
        res=conn.getresponse()
        if res.status in (401,403):
            raise VoiceError('API 키와 음성 서비스 이용 권한을 확인하세요.')
        if res.status==429:
            raise VoiceError('호출 한도 또는 잔액을 확인하세요.')
        if res.status!=200:
            raise VoiceError('음성 요청 실패 (HTTP %d)' % res.status)
        raw=res.read(12_000_000)
    with wave.open(io.BytesIO(raw),'rb') as wav:
        if wav.getsampwidth()!=2 or wav.getnchannels() not in (1,2):
            raise VoiceError('지원하지 않는 음성 형식입니다.')
        samples=np.frombuffer(wav.readframes(wav.getnframes()),dtype='<i2')
        return samples.reshape(-1,wav.getnchannels()).mean(axis=1)/32768, wav.getframerate()


def synthesize(engine,text):
    import soxr
    if engine=='own':
        tts=local_model()
        samples,_=tts.synthesize(text,voice_style=tts.get_voice_style('F1'),lang='ko',speed=1.05,total_steps=5)
        samples,rate=samples.flatten(),tts.sample_rate
    else:
        auth=credentials(engine)
        if not auth:
            raise VoiceError('먼저 API 키를 등록하세요.')
        samples,rate=remote(engine,text,auth)
    if not .5<=len(samples)/rate<=60:
        raise VoiceError('음성이 0.5~60초 범위를 벗어났습니다. 문장 길이를 조절하세요.')
    mono=soxr.resample(samples,rate,8000)
    return np.clip(np.rint(mono*32768),-32768,32767).astype('<i2').tobytes()


def cached(text,keys,mode,profiles):
    # Reuse only clips from the same synthesis path with identical voice settings.
    with closing(store.database()) as db:
        rows=db.execute("""SELECT s.engine,s.pcm,r.id,r.data FROM quality_synthesis s
            JOIN quality_runs r ON r.id=s.run_id WHERE JSON_VALUE(r.data,'$.mode')=%s
            AND JSON_VALUE(r.data,'$.text')=%s ORDER BY r.id DESC""",(mode,text))
        found={}
        for key,pcm,ident,data in rows:
            if key in keys and key not in found and any(
                x['engine']==key and x.get('profile')==profiles[key] for x in json.loads(data)['rows']):
                found[key]=(ident,pcm)
                if len(found)==len(keys):
                    break
        return found
