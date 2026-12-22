"""Development-only text simulations. No provider, dialer or outbound requests."""
import json
import re
from fastapi import HTTPException, Request

MODELS = ['Qwen3 1.7B', 'Qwen3 4B', '외부 실시간 모델']
SCENARIOS = ['예약 확인','상담 회신','만족도 조사']
DEFAULTS = dict(model=0, rates=[10,30,60], calls=300, seconds=90, budget=30000)
EXITS = {
    'later':('나중에 전화해 주세요','네, 여기서 통화를 마치겠습니다.','재통화 요청','다시 전화'),
    'stop':('다시 전화하지 마세요','알겠습니다. 더 이상 진행하지 않겠습니다.','수신 거부',''),
    'wrong':('잘못 거셨어요','죄송합니다. 바로 통화를 마치겠습니다.','대상 불일치',''),
    'staff':('담당자와 이야기할게요','알겠습니다. 담당자 확인이 필요한 내용입니다.','담당자 요청','직원 확인'),
    'end':('통화 종료','통화를 종료했습니다.','중도 종료','')
}
FLOWS = {
    '예약 확인':{
        'keep':('예정대로 방문할게요','방문 예정으로 확인했습니다. 감사합니다.','방문 예정',''),
        'change':('예약을 변경하고 싶어요','변경 요청으로 정리하겠습니다. 기존 일정은 담당자 확인 전까지 유지됩니다.','변경 요청','직원 확인'),
        'cancel':('예약을 취소하고 싶어요','취소 요청으로 정리하겠습니다. 담당자가 확인하기 전까지 예약은 유지됩니다.','취소 요청','직원 확인')},
    '상담 회신':{
        'done':('궁금한 점이 해결됐어요','도움이 되어 기쁩니다. 감사합니다.','문의 해결',''),
        'more':('추가 상담을 원해요','추가 상담 요청으로 정리하겠습니다.','추가 상담','다시 전화')},
    '만족도 조사':{
        'good':('만족해요','좋은 평가 감사합니다.','만족',''),
        'normal':('보통이에요','의견 감사합니다. 더 나은 서비스를 준비하겠습니다.','보통',''),
        'bad':('불편한 점이 있었어요','불편을 드려 죄송합니다. 담당자 확인이 필요하다고 정리하겠습니다.','불만 접수','직원 확인')}
}


def check(condition, reason='입력 항목을 확인해 주세요.'):
    if not condition:
        raise HTTPException(422,reason)


def number(value,low,high):
    check(type(value) is int and low<=value<=high)
    return value


def settings(data):
    rates=data.get('rates')
    check(isinstance(rates,list) and len(rates)==len(MODELS))
    return dict(model=number(data.get('model'),0,len(MODELS)-1),
                rates=[number(v,0,100000) for v in rates],
                calls=number(data.get('calls'),1,1000000),
                seconds=number(data.get('seconds'),1,3600),
                budget=number(data.get('budget'),0,1000000000))


def simulation(profile,scenario,task,path):
    check(scenario in SCENARIOS and isinstance(path,list) and len(path)<=6)
    check(all(isinstance(k,str) for k in path))
    shop=profile['shop']
    style=profile.get('devStyle',{})
    hello=style.get('greeting') or '안녕하세요. '+shop+'입니다.'
    topic='예약하신 일정에 방문하실 수 있을까요?'
    if scenario=='예약 확인' and task:
        topic=task['slot'].replace('T',' ')+' 예약에 방문하실 수 있을까요?'
    if scenario=='만족도 조사':
        topic='최근 이용 경험은 어떠셨나요?'
    if scenario=='상담 회신':
        topic='요청하신 상담 건으로 연락드렸습니다. 무엇을 도와드릴까요?'
    options={'pick':'전화 받기','miss':'부재중','busy':'통화 중'}
    lines=[]
    result=follow=''
    for action in path:
        check(action in options,'상담 상태가 바뀌었습니다. 연습을 다시 시작하세요.')
        label=options[action]
        options={}
        if action=='pick':
            lines.append(['상담사',hello+' AI 상담사입니다. 지금 통화 괜찮으실까요?'])
            options={'yes':'네, 말씀하세요',**{k:v[0] for k,v in EXITS.items()}}
        elif action in ('miss','busy'):
            result=label
            follow='다시 전화'
        else:
            lines.append(['고객',label])
            if action=='yes' or action.startswith('rule-'):
                if action=='yes':
                    prefix={'친절':'시간 내주셔서 감사합니다. ','정중':'잠시 안내 말씀 드리겠습니다. '}.get(style.get('tone'),'')
                    lines.append(['상담사',prefix+topic])
                    choices={**FLOWS[scenario],**EXITS}
                    options={k:v[0] for k,v in choices.items()}
                    if scenario!='만족도 조사':
                        for index,(name,_) in enumerate(profile['rules']):
                            options['rule-'+str(index)]=name+'도 알려주세요'
                else:
                    name,answer=profile['rules'][int(action[5:])]
                    lines.append(['상담사',answer])
                    if scenario=='예약 확인':
                        lines.append(['상담사',topic])
                    options={k:v[0] for k,v in {**FLOWS[scenario],**EXITS}.items()}
            else:
                _,message,result,follow={**EXITS,**FLOWS[scenario]}[action]
                lines.append(['안내' if action=='end' else '상담사',message])
    return dict(options=options,lines=lines,result=result,follow=follow)


def install(p):
    @p.app.post('/api/dev-outbound')
    def outbound(request:Request,data:dict):
        action=p.field(data,'action',12,choices=('open','settings','simulate'))
        with p.database(True) as db:
            uid,profile=p.current(db,request)
            db.execute('CREATE TABLE IF NOT EXISTS dev_model_plan(uid INTEGER PRIMARY KEY,plan TEXT NOT NULL)')
            db.execute("""CREATE TABLE IF NOT EXISTS dev_outbound(
              id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, token TEXT NOT NULL,
              created INTEGER NOT NULL, detail TEXT NOT NULL, UNIQUE(uid,token))""")
            row=db.execute('SELECT plan FROM dev_model_plan WHERE uid=?',(uid,)).fetchone()
            plan=json.loads(row[0]) if row else DEFAULTS
            if action=='settings':
                plan=settings(data)
                db.execute('INSERT INTO dev_model_plan VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET plan=excluded.plan',
                           (uid,json.dumps(plan)))
            if action=='open' or action=='settings':
                tasks=[]
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dev_tasks'").fetchone():
                    tasks=[dict(t) for t in db.execute("""SELECT id,kind,label,slot,revision FROM dev_tasks
                        WHERE uid=? AND state='승인' AND kind IN ('예약','다시 전화') ORDER BY slot""",(uid,))]
                history=[dict(created=r[0],**json.loads(r[1])) for r in db.execute(
                    'SELECT created,detail FROM dev_outbound WHERE uid=? ORDER BY id DESC LIMIT 30',(uid,))]
                return dict(plan=plan,models=MODELS,scenarios=SCENARIOS,tasks=tasks,history=history)
            scenario=p.field(data,'scenario',12,choices=SCENARIOS)
            model=number(data.get('model'),0,len(MODELS)-1)
            token=p.field(data,'token',36)
            check(re.fullmatch('[a-f0-9-]{36}',token))
            task=None
            if data.get('task') is not None:
                ident=number(data['task'],1,2**53-1)
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dev_tasks'").fetchone():
                    task=db.execute("SELECT * FROM dev_tasks WHERE id=? AND uid=? AND state='승인'",(ident,uid)).fetchone()
                if not task or task['revision']!=data.get('revision') or task['kind']!={'예약 확인':'예약','상담 회신':'다시 전화'}.get(scenario):
                    raise HTTPException(409,'승인된 일정이 변경됐습니다. 목록을 새로고침하세요.')
            path=data.get('path')
            state=simulation(profile,scenario,task,path)
            if state['result']:
                # Time for reading the script, not elapsed browser time or provider usage.
                chars=sum(len(t) for role,t in state['lines'] if role!='안내')
                seconds=(chars+4)//5
                rate=plan['rates'][model]
                detail=dict(scenario=scenario,task=task['id'] if task else None,model=MODELS[model],
                            seconds=seconds,rate=rate,cost=(seconds*rate+59)//60,**state)
                db.execute('INSERT OR IGNORE INTO dev_outbound(uid,token,created,detail) VALUES(?,?,?,?)',
                           (uid,token,p.now(),json.dumps(detail,ensure_ascii=False)))
                saved=db.execute('SELECT detail FROM dev_outbound WHERE uid=? AND token=?',(uid,token)).fetchone()
                db.execute("""DELETE FROM dev_outbound WHERE uid=? AND id NOT IN
                    (SELECT id FROM dev_outbound WHERE uid=? ORDER BY id DESC LIMIT 30)""",(uid,uid))
                return json.loads(saved[0])
            return state
