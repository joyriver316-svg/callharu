"""Account-scoped tools installed only by the loopback development portal."""
import json
import re
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, Request

KST = timezone(timedelta(hours=9))
TONES = {'기본':'', '친절':'문의해 주셔서 감사합니다. ', '정중':'문의하신 내용에 대해 안내드리겠습니다. ', '간결':''}


def style_reply(answer, settings):
    prefix = TONES.get(settings.get('tone'), '')
    if prefix and not answer.startswith(prefix):
        answer = prefix + answer
    return answer


def install(p, link):
    def check_answer(db, uid, profile, question):
        docs = p.studio_knowledge.sources(db, uid)
        revision = p.studio_learning.version(profile, docs)
        learned = p.studio_learning.read(db, uid, revision)
        expected = p.studio_learning.route(question, p.studio_questions.load(db, uid), learned)
        return p.consult(profile, docs, expected, question)

    @p.app.post('/api/dev-improve')
    def improve(request: Request, data: dict):
        trial = data.get('id')
        if type(trial) is not int:
            raise HTTPException(422)
        action = p.field(data,'action',12,choices=('preview','save','recheck'))
        with p.database(True) as db:
            uid, profile = p.current(db, request)
            recent = db.execute('SELECT id,question,review,done FROM trials WHERE uid=? AND created>? ORDER BY id DESC LIMIT 100',
                              (uid,p.now()-2592000)).fetchall()
            rows=[r for r in recent if r['review'] and not r['done']]
            q = next((r['question'] for r in rows if r['id']==trial),None)
            if not q:
                raise HTTPException(409,'이미 확인했거나 기간이 지난 질문입니다. 새로고침해 주세요.')
            if p.studio_questions.blocked(profile['sector'],q):
                raise HTTPException(422,'직원이 확인해야 하는 요청입니다. 모의 업무에서 담당자에게 넘겨 주세요.')
            if action!='recheck':
                topic=p.field(data,'topic',32)
                answer=p.field(data,'answer',160)
                if re.search(r'\d{7,}|@',re.sub(r'[\s.-]','',topic+answer)):
                    raise HTTPException(422,'공개 규정에는 개인 연락처와 이메일을 넣지 마세요.')
                rules=profile['rules']
                if data.get('base')!=rules:
                    raise HTTPException(409,'규정이 변경됐습니다. 새로고침 후 다시 시도하세요.')
                if any(k==topic for k,v in rules):
                    raise HTTPException(409,'같은 이름의 규정이 있습니다. 기존 규정을 수정하거나 다른 이름을 입력하세요.')
                if len(rules)>=10:
                    raise HTTPException(422,'안내 규정이 10개입니다. 기존 규정을 정리한 후 다시 시도하세요.')
                proposed=rules+[[topic,answer]]
                # Avoid creating ambiguous matches for previously answered questions.
                for old in {r['question'] for r in recent if not r['review']}:
                    previous=p.matched_rule(profile['sector'],rules,old)
                    if previous and previous!=p.matched_rule(profile['sector'],proposed,old):
                        raise HTTPException(409,'기존 질문의 규정 연결이 달라집니다. 더 구체적인 이름을 사용하세요. 예시 질문 · '+old)
                profile['rules']=proposed
            result=check_answer(db,uid,profile,q)
            passed=not result['review'] and (action=='recheck' or
                    (result['answer']==answer and result['source']=='상담 규정 · '+topic))
            if action=='preview' or not passed:
                return dict(passed=passed,answer=result['answer'],source=result['source'],count=0)
            if action=='save':
                db.execute('UPDATE businesses SET profile=? WHERE id=?',(json.dumps(profile),uid))
                p.studio_conversion.mark(db,uid,'policy',p.now())
            # Only resolve variants whose consultation actually succeeds.
            key=lambda text: re.sub(r'[\s?!.？。！]+$','',text.strip())
            passed_ids=[]
            for variant in {r['question'] for r in rows if key(r['question'])==key(q)}:
                hit=result if variant==q else check_answer(db,uid,profile,variant)
                if not hit['review'] and hit['answer']==result['answer']:
                    passed_ids.extend((r['id'],uid) for r in rows if r['question']==variant)
            db.executemany('UPDATE trials SET done=1 WHERE id=? AND uid=?',passed_ids)
            return dict(passed=True,answer=result['answer'],source=result['source'],count=len(passed_ids))

    @p.app.post('/api/dev-style')
    def style(request: Request, data: dict):
        action=p.field(data,'action',12,choices=('listen','save'))
        voice=p.field(data,'voice',2,choices=('F1','F2','M1'))
        speed=data.get('speed')
        if type(speed) not in (float,int) or speed not in (.9,1,1.1):
            raise HTTPException(422,'속도를 확인해 주세요.')
        settings=dict(tone=p.field(data,'tone',8,choices=TONES),
                      greeting=p.field(data,'greeting',120,optional=True))
        with p.database(action=='save') as db:
            uid,profile=p.current(db,request)
            if action=='save':
                if data.get('before')!=[profile['voice'],profile['speed'],profile.get('devStyle')]:
                    raise HTTPException(409,'다른 창에서 설정이 바뀌었습니다. 새로고침해 주세요.')
                profile.update(voice=voice,speed=speed,devStyle=settings)
                db.execute('UPDATE businesses SET profile=? WHERE id=?',(json.dumps(profile),uid))
                return {'ok':True}
        if not link.ready():
            raise HTTPException(503,'음성 서버가 연결되지 않았습니다.')
        text=settings['greeting'] or '안녕하세요. '+profile['shop']+'입니다. 무엇을 도와드릴까요?'
        return dict(audio=p.speech.audio(text,voice,speed))

    @p.app.post('/api/dev-tasks')
    def tasks(request: Request, data: dict):
        action=p.field(data,'action',12,choices=('list','add','approve','move','cancel','finish'))
        with p.database(True) as db:
            uid,profile=p.current(db,request)
            db.execute("""CREATE TABLE IF NOT EXISTS dev_tasks(
                id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER NOT NULL,kind TEXT NOT NULL,
                label TEXT NOT NULL,note TEXT NOT NULL,slot TEXT NOT NULL,minutes INTEGER NOT NULL,
                state TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL)""")
            db.execute('CREATE INDEX IF NOT EXISTS dev_tasks_owner ON dev_tasks(uid,id)')
            now=datetime.now(KST)
            if action!='list':
                if action=='add':
                    kind=p.field(data,'kind',10,choices=('예약','다시 전화','직원 확인'))
                    label=p.field(data,'label',32)
                    note=p.field(data,'note',160)
                    if re.search(r'\d{7,}|@',re.sub(r'[\s.-]','',label+note)):
                        raise HTTPException(422,'테스트용 별칭을 쓰고 연락처와 이메일은 넣지 마세요.')
                    state='대기'
                else:
                    if type(data.get('id')) is not int:
                        raise HTTPException(422)
                    row=db.execute('SELECT * FROM dev_tasks WHERE uid=? AND id=?',(uid,data['id'])).fetchone()
                    if not row:
                        raise HTTPException(404,'업무를 찾지 못했습니다.')
                    kind,state,slot,minutes=(row[k] for k in ('kind','state','slot','minutes'))
                    if row['revision']!=data.get('revision') or state in ('취소','완료'):
                        raise HTTPException(409,'업무가 변경됐습니다. 목록을 새로고침해 주세요.')
                    if action=='approve' and state!='대기' or action=='finish' and state!='승인':
                        raise HTTPException(409,'처리 단계를 확인해 주세요.')
                    if action=='move' and kind=='직원 확인':
                        raise HTTPException(422)
                    state={'approve':'승인','cancel':'취소','move':'대기','finish':'완료'}[action]
                if action in ('add','move'):
                    slot,minutes='',0
                    if kind!='직원 확인':
                        slot=p.field(data,'slot',16)
                        minutes=data.get('minutes')
                        if type(minutes) is not int or minutes not in (15,30,60,90):
                            raise HTTPException(422,'소요 시간을 선택해 주세요.')
                if slot and state in ('대기','승인'):
                    try:
                        start=datetime.strptime(slot,'%Y-%m-%dT%H:%M').replace(tzinfo=KST)
                    except ValueError:
                        raise HTTPException(422,'날짜와 시간을 확인해 주세요.')
                    if start<=now:
                        raise HTTPException(422,'현재보다 늦은 시간을 선택해 주세요.')
                    slot=start.isoformat(timespec='minutes')[:16]
                    end=(start+timedelta(minutes=minutes)).isoformat(timespec='minutes')[:16]
                    other=db.execute("""SELECT id FROM dev_tasks WHERE uid=? AND id<>? AND state IN ('승인','대기')
                      AND slot<>'' AND slot<? AND datetime(slot,'+'||minutes||' minutes')>datetime(?)""",
                      (uid,-1 if action=='add' else row['id'],end,slot)).fetchone()
                    if other:
                        raise HTTPException(409,'대기 또는 승인된 모의 일정과 겹칩니다. 다른 시간을 선택해 주세요.')
                if action=='add':
                    db.execute('INSERT INTO dev_tasks(uid,kind,label,note,slot,minutes,state,created) VALUES(?,?,?,?,?,?,?,?)',
                               (uid,kind,label,note,slot,minutes,state,p.now()))
                else:
                    db.execute('UPDATE dev_tasks SET slot=?,minutes=?,state=?,revision=revision+1 WHERE uid=? AND id=?',
                               (slot,minutes,state,uid,row['id']))
            rows=db.execute("""SELECT id,kind,label,note,slot,minutes,state,revision,created FROM dev_tasks WHERE uid=?
              ORDER BY state IN ('완료','취소'),slot='',slot,id DESC""",(uid,))
            return dict(items=[dict(r) for r in rows],today=now.date().isoformat())
