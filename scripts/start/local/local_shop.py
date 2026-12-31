"""Authenticated shop operations shared by the server and standalone benchmark fixtures."""
import threading
import time
import base64
if __package__:
    from . import (local_experience, local_voice, local_materials, local_asr, local_candidates,
                   local_learning, local_dialogue, local_graph, local_semantic, local_stream)
else:
    import local_experience, local_voice, local_materials, local_asr, local_candidates
    import local_learning, local_dialogue, local_graph, local_semantic, local_stream
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

lock = threading.Lock()


def install(p, home):
    import model_link
    router = local_semantic.Router(model_link.link)

    def synthesize(text,voice):
        link=model_link.link
        for attempt in range(2):
            if not link.ready() and not model_link.api.KEY.is_file():
                link.connect()
            if not link.ready():
                raise HTTPException(503,'음성 서버에 연결하지 못했습니다. 잠시 후 다시 눌러 주세요.')
            try:
                with p.engine():
                    return p.speech.audio(text,voice,1.0)
            except HTTPException as exc:
                if attempt or exc.status_code!=503 or link.ready() or model_link.api.KEY.is_file():
                    raise

    def prepare_audio(text,voice):
        for _ in range(150):
            if model_link.link.state!='connecting':
                break
            time.sleep(.2)
        if not model_link.link.ready():
            raise RuntimeError('offline')
        return synthesize(text,voice)

    bank=local_voice.VoiceBank(home,prepare_audio)

    install_routes(p, lambda uid: local_learning.get(home/f'shop-{int(uid)}.json'),
                   router, synthesize, home, bank)


def install_routes(p, get_shop, router, synthesize, home=None, bank=None):
    # The server uses database snapshots and on-demand audio. File caches and
    # graph introspection are only available to offline benchmark fixtures.
    server = home is None
    audio_cache = local_experience.AudioCache()
    streams=local_stream.Streams()

    @p.app.post('/api/shop-listen' if server else '/api/local-listen')
    def listen(request: Request,data: dict):
        import re
        if request.headers.get('x-callharu')!='1':
            raise HTTPException(403)
        with p.database() as db:
            uid,profile=p.current(db,request)
        with lock:
            store=get_shop(uid)
            saved=store.data
            if type(data.get('account')) is not int or data.get('account')!=uid or data.get('revision')!=saved.get('revision'):
                raise HTTPException(409,'가게 정보를 다시 확인해 주세요.')
            if not saved:
                raise HTTPException(409, '가게 정보를 먼저 저장해 주세요.')
            sector=saved['values']['sector']
            terms=store.library.vocabulary if data.get('seq')==0 else ()
            key=(uid,p.digest(request.cookies.get(p.COOKIE,'')),store.generation,data.get('stream'))
        n=data.get('seq')
        raw=data.get('chunk')
        if not (isinstance(n,int) and 0<=n<=64 and isinstance(raw,str) and len(raw)<=22000
                and isinstance(key[-1],str) and re.fullmatch('[a-f0-9-]{32,36}',key[-1])):
            raise HTTPException(422)
        try:
            return streams.accept(key,sector,n,base64.b64decode(raw,validate=True),data.get('end') is True,terms)
        except (ValueError,RuntimeError,ImportError,OSError) as err:
            raise HTTPException(422,'전체 녹음으로 다시 확인합니다.') from err

    @p.app.post('/api/shop' if server else '/api/local-shop')
    def shop(request: Request, data: dict):
        if request.headers.get('x-callharu') != '1':
            raise HTTPException(403)
        with p.database() as db:
            uid, profile = p.current(db, request)
            linked_reply = None
            if server and data.get('action')=='ask':
                from core.stores.store_guidance import bind, shop_reply
                linked_profile = bind(db,uid,profile)
                linked_reply = lambda question: shop_reply(p,linked_profile,question)
        action = p.field(data, 'action', 12, choices=('materials','publish','remove','sample','preview','load', 'warm', 'wait', 'graph', 'save', 'ask', 'voice', 'report', 'learn', 'review', 'ignore', 'undo'))
        with lock:
            if server and action in ('graph','warm','wait'):
                raise HTTPException(404)
            store = get_shop(uid)
            saved = store.data
            revision = saved.get('revision', 0)
            if not server: local_graph.sync(store)
            def phone_status():
                check=getattr(p,'local_line_status',None)
                return check(p,uid,profile,store.data) if check else '미연결'
            if action == 'load':
                if bank and saved:
                    bank.prepare(uid,store)
                return JSONResponse(dict(values=saved.get('values'), revision=revision, account=uid, phoneStatus=phone_status(),
                                         library=local_materials.config(saved.get('values',{}).get('sector') or profile.get('sector')),
                                         rules=saved.get('rules', []),
                                         pending=sum(x['state']=='pending' for x in saved.get('inbox', []))),
                                    headers={'Cache-Control': 'no-store'})
            if type(data.get('account')) is not int or data.get('account') != uid or data.get('revision') != revision:
                raise HTTPException(409, '계정이나 저장 내용이 바뀌었습니다. 새로고침해 주세요.')
            if action == 'materials':
                return dict(materials=saved.get('materials', []))
            if action in ('publish','remove'):
                result=local_materials.update(store,data)
                if not server: local_graph.sync(store)
                if bank and uid in bank.plans:
                    bank.prepare(uid,store)
                return result
            if action == 'sample':
                name=p.field(data,'name',30,choices=('가게 안내서','메뉴 및 가격표','자주 묻는 질문','상담 시나리오'))
                return local_materials.sample(name,saved.get('values',{}).get('sector') or profile.get('sector'))
            if action == 'preview':
                return local_materials.preview(data)
            if action == 'warm':
                return JSONResponse(bank.status(uid),headers={'Cache-Control':'no-store'})
            if action == 'wait':
                voice=p.field(data,'voice',2,choices=('F1','F2','M1'))
                clip=home/f'wait10-{voice}.wav'
                if clip.is_file():
                    return dict(audio=base64.b64encode(clip.read_bytes()).decode('ascii'))
                return dict(audio='')
            if action == 'graph':
                return JSONResponse(local_graph.read(store), headers={'Cache-Control':'no-store'})
            if action == 'save':
                values = data.get('values')
                if not isinstance(values, dict) or len(values) > 100:
                    raise HTTPException(422, '가게 정보를 확인해 주세요.')
                for key in values:
                    if len(key) > 50:
                        raise HTTPException(422)
                    p.field(values, key, 300, optional=True)
                p.field(values, 'shop', 60)
                p.sector(values)
                if server:
                    p.field(values, 'voice', 2, choices=('F1','F2','M1'))
                p.field(values, 'first', 120)
                p.field(values, 'last', 120)
                rows = data.get('rules')
                if not isinstance(rows, list) or len(rows) > 50 or not all(isinstance(r, dict) for r in rows):
                    raise HTTPException(422, '등록 항목을 확인해 주세요.')
                rules = [[p.field(r, 'topic', 40), p.field(r, 'answer', 350),
                          p.field(r, 'question', 100)] for r in rows]
                store.save(values, rules, revision+1)
                if not server: local_graph.sync(store)
                if bank: bank.prepare(uid,store)
                return dict(revision=revision+1,phoneStatus=phone_status())

            if action == 'report':
                return store.report(p.field(data,'ticket',60))
            if action == 'review':
                return JSONResponse(store.review(), headers={'Cache-Control':'no-store'})
            if action != 'voice':
                if not saved:
                    raise HTTPException(409, '먼저 가게 정보를 저장해 주세요.')
                if action == 'ask':
                    scope = (uid, p.digest(request.cookies.get(p.COOKIE, '')), revision, store.generation)
                    def wait(resolve):
                        # Let unrelated accounts search while the model processes a clause.
                        lock.release()
                        try:
                            value = resolve()
                        finally:
                            lock.acquire()
                        if get_shop(uid) is not store or store.generation != scope[-1]:
                            raise HTTPException(409, '가게 정보가 바뀌었습니다. 다시 질문해 주세요.')
                        return value
                    question=p.field(data,'question',160)
                    if data.get('spoken') is True:
                        if data.get('streamed') is True:
                            preview=question
                            question,prompt=local_candidates.choose(store,preview,data.get('candidate'))
                            if prompt:
                                prompt=local_candidates.partial_prompt(store,preview,data.get('candidate'),prompt)
                                store.record_unclear(question,prompt)
                                return dict(topic='질문 확인',source='음성 재확인',answer=prompt,recognized=question,
                                            review=False,context=data.get('context',''),clarify=True)
                        question,check=local_asr.question(store,question,data.get('uncertain') is True,
                                                         data.get('alternate'),data.get('warning'))
                        clarify=local_experience.clarification(question) or check
                        if clarify and (check or data.get('uncertain') is True or not data.get('context') or '요일' in clarify):
                            store.record_unclear(question,clarify)
                            return dict(topic='질문 확인',source='음성 재확인',answer=clarify,recognized=question,
                                        review=False,context=data.get('context',''),clarify=True)
                    if not isinstance(data.get('context',''),str):
                        raise HTTPException(422)
                    result=local_dialogue.ask(store,question,scope,data.get('context',''),router=router,wait=wait,linked_reply=linked_reply)
                    if server and not result.get('review') and not result.get('clarify'):
                        from .dev_desk import style_reply
                        result = dict(result, answer=style_reply(result['answer'],profile.get('devStyle',{})))
                    store.remember_reply(question,result)
                    if data.get('spoken') is True:
                        original=data.get('candidate') if data.get('streamed') is True else data.get('question')
                        result['recognized']=local_asr.display_text(original,question)
                        if bank: bank.observe(uid,store,result)
                    return result
                result = store.edit(data)
                if not server: local_graph.sync(store)
                return result

        if action == 'voice':
            voice = p.field(data, 'voice', 2, choices=('F1','F2','M1'))
            text = p.field(data, 'text', 1200)
            if data.get('sequence') is True:
                from fastapi.responses import StreamingResponse
                import json
                def packets():
                    for index,part in enumerate(local_voice.sentences(text)):
                        try:
                            clip=shop(request,dict(data,sequence=False,text=part))
                        except HTTPException:
                            break
                        yield json.dumps(dict(index=index,audio=clip['audio']))+'\n'
                return StreamingResponse(packets(),media_type='application/x-ndjson',headers={'Cache-Control':'no-store'})
            key=(uid,revision,store.generation,voice,profile.get("speed"),text)
            audio=audio_cache.get(key)
            if audio:
                return dict(audio=audio,cached=True)

            if server:
                audio=synthesize(text,voice,profile['speed'])
                audio_cache.put(key,audio)
                return dict(audio=audio,cached=False)
            audio=bank.read(uid,voice,text)
            if audio:
                audio_cache.put(key,audio)
                return dict(audio=audio,cached=True,persistent=True)
            with bank.guard:
                bank.foreground+=1
            try:
                audio=bank.render(uid,text,voice,synthesize)
                audio_cache.put(key,audio)
                bank.store(uid,voice,text,audio)
                return dict(audio=audio,cached=False)
            finally:
                with bank.guard:
                    bank.foreground-=1
