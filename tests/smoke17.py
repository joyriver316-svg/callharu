"""Exercise local-only audio transport using temporary shop, no stored customer data."""
import sys,base64,tempfile,asyncio,contextlib,json,wave,io
from pathlib import Path
from types import SimpleNamespace
from fastapi import FastAPI,Request
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'scripts/start/local'),str(root)]
import local_shop,local_learning,local_graph,local_voice
from unittest.mock import patch
import atexit
with tempfile.TemporaryDirectory() as tmp:
    uid=101
    path=Path(tmp)
    obj=local_learning.get(path/f'shop-{uid}.json')
    obj.save(dict(sector='음식점',shop='테스트',first='안녕하세요',last='감사합니다',voice='F1'),[],1)
    profile=SimpleNamespace(app=FastAPI(),database=contextlib.nullcontext,current=lambda db,r:(uid,{}),
        digest=lambda t:'test',COOKIE='cookie',field=lambda d,k,*a,**kw:d[k],engine=contextlib.nullcontext)
    content=(root/'.home/run17/q0.wav').read_bytes()
    profile.speech=SimpleNamespace(audio=lambda *args:base64.b64encode(content).decode())
    req=Request(dict(type='http',headers=[(b'x-callharu',b'1')]))
    local_shop.install(profile,path)
    listen,shop=[r.endpoint for r in profile.app.routes[-2:]]
    pcm=(root/'.home/run17/input-0.pcm').read_bytes()
    data=dict(account=uid,revision=1,stream='a'*32)
    i=-1
    for i,pos in enumerate(range(0,len(pcm),8192)):
        r=listen(req,dict(data,seq=i,chunk=base64.b64encode(pcm[pos:pos+8192]).decode()))
        assert 'partial' in r
    result=listen(req,dict(data,seq=i+1,chunk='',end=True))
    assert result['text'] and result['candidate']
    print('stream OK',i+1)
    async def playback():
        with patch.object(local_shop.model_link.link,'ready',return_value=True),patch.object(local_graph,'sync'):
            r=shop(req,dict(data,action='voice',text='안녕하세요. 다음 문장입니다.',voice='F1',sequence=True))
            parts=[]
            async for packet in r.body_iterator:
                decoded=json.loads(packet)
                assert base64.b64decode(decoded['audio'])==content
                parts.append(decoded['index'])
            assert parts==[0,1],parts
            print('audio OK')
    asyncio.run(playback())
