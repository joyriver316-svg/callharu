"""Monthly service metering and indicative pricing. Does not collect payments."""
import base64
from datetime import datetime
import io
import json
import wave
from fastapi import HTTPException, Request
from app.reports import studio_performance as perf

SCHEMA="""
CREATE TABLE IF NOT EXISTS billing_usage(
 uid INTEGER,period TEXT,calls INTEGER,voice_ms INTEGER,decisions INTEGER,
 PRIMARY KEY(uid,period));
CREATE TABLE IF NOT EXISTS billing_rates(
 period TEXT PRIMARY KEY,config TEXT,revision INTEGER);
CREATE TABLE IF NOT EXISTS billing_account(
 uid INTEGER,period TEXT,tier INTEGER,revenue INTEGER,cost INTEGER,revision INTEGER,
 PRIMARY KEY(uid,period));
"""
NAMES=['무료 체험','베이직','프로','기업형']
# Monthly base, included sessions / minutes / AI responses, then unit overages.
DEFAULT=dict(plans=[[0,30,15,100,0,0,0],[29000,300,200,1200,100,75,12],
                    [79000,1200,800,5000,65,50,8],[199000,4000,3000,18000,40,35,5]],
             unit=[3,12,2])


def months(now):
    return [datetime.fromtimestamp(b['start'],perf.KST).strftime('%Y-%m')
            for b in reversed(perf.buckets(now,'month'))]


def meter(db,uid,now,first,pcm,audio,consulted):
    # Input PCM is mono signed 16-bit at 16 kHz. Output WAV has its own rate.
    ms=round(len(base64.b64decode(pcm))/32) if pcm else 0
    if audio:
        with wave.open(io.BytesIO(base64.b64decode(audio)),'rb') as wav:
            ms+=round(wav.getnframes()*1000/wav.getframerate())
    month=datetime.fromtimestamp(now,perf.KST).strftime('%Y-%m')
    db.execute("""INSERT INTO billing_usage VALUES(?,?,?,?,?)
        ON CONFLICT(uid,period) DO UPDATE SET calls=calls+excluded.calls,
        voice_ms=voice_ms+excluded.voice_ms,decisions=decisions+excluded.decisions""",
        (uid,month,int(first),ms,int(consulted)))


def tariff(db,period):
    row=db.execute('SELECT config,revision FROM billing_rates WHERE period=?',(period,)).fetchone()
    return (json.loads(row[0]),row[1]) if row else (DEFAULT,0)


def tier(db,uid,period):
    row=db.execute('SELECT tier FROM billing_account WHERE uid=? AND period<=? ORDER BY period DESC LIMIT 1',
                   (uid,period)).fetchone()
    return row[0] if row else 0


def quote(plans,usage,current):
    prices=[]
    for i,plan in enumerate(plans):
        excess=[max(0,u-v) for u,v in zip(usage,plan[1:4])]
        prices.append(None if i==0 and any(excess) else plan[0]+sum(a*b for a,b in zip(excess,plan[4:])))
    best=min((i for i,p in enumerate(prices) if p is not None),key=lambda i:(prices[i],i!=current,i))
    return dict(prices=prices,best=best,tier=current)


def report(db,uid,now,period='',admin=False):
    keys=months(now)
    period=period or keys[0]
    if period not in keys:raise HTTPException(422,'조회할 월을 확인하세요.')
    cfg,revision=tariff(db,period)
    data=dict(months=keys,period=period,names=NAMES,plans=cfg['plans'],example=not revision)
    query="""SELECT b.id,b.profile,u.calls,u.voice_ms,u.decisions,a.revenue,a.cost,a.revision,
        (SELECT tier FROM billing_account h WHERE h.uid=b.id AND h.period<=? ORDER BY period DESC LIMIT 1)
        FROM businesses b LEFT JOIN billing_usage u ON b.id=u.uid AND u.period=?
        LEFT JOIN billing_account a ON b.id=a.uid AND a.period=?"""
    rows=[]
    for id_,profile,calls,ms,decisions,revenue,cost,rev,current in db.execute(
            query+(' ORDER BY b.id' if admin else ' WHERE b.id=?'),(period,period,period) if admin else (period,period,period,uid)):
        usage=[calls or 0,((ms or 0)+59999)//60000,decisions or 0]
        item=dict(usage=usage,ms=ms or 0,**quote(cfg['plans'],usage,current or 0))
        if not admin:return dict(**data,**item)
        p=json.loads(profile)
        estimated=0 if not current else item['prices'][current]
        direct=sum(v*unit for v,unit in zip(usage,cfg['unit']))
        sales=estimated if revenue is None else revenue
        expense=direct if cost is None else cost
        rows.append(dict(**item,uid=id_,shop=p['shop'],sector=p['sector'],revision=rev or 0,
                         revenue=revenue,cost=cost,sales=sales,expense=expense,profit=sales-expense))
    if not admin:raise HTTPException(404)
    return dict(**data,rows=rows,unit=cfg['unit'],revision=revision)


def valid(v):
    return type(v)==int and 0<=v<=999999999


def check_rates(data):
    plans,unit=data.get('plans'),data.get('unit')
    if (not isinstance(plans,list) or len(plans)!=4 or not isinstance(unit,list) or len(unit)!=3
            or not all(valid(x) for x in unit)
            or not all(isinstance(r,list) and len(r)==7 and all(valid(x) for x in r) for r in plans)
            or plans[0][0] or any(plans[0][4:])):
        raise HTTPException(422,'요금표와 단가는 0 이상의 9자리 이내 정수로 입력하세요.')
    return dict(plans=plans,unit=unit)


def install(portal):
    @portal.app.get('/api/usage')
    def usage(request:Request,period:str=''):
        with portal.database() as db:
            db.execute('BEGIN')
            uid,_=portal.current(db,request)
            return report(db,uid,portal.now(),period)

    @portal.app.get('/api/billing')
    def dashboard(request:Request,period:str=''):
        portal.admin(request)
        with portal.database() as db:
            db.execute('BEGIN')
            return report(db,None,portal.now(),period,True)

    @portal.app.post('/api/billing')
    def save(request:Request,data:dict):
        portal.admin(request)
        period=data.get('period')
        if period not in months(portal.now()):raise HTTPException(422,'조회할 월을 확인하세요.')
        def require_revision(value):
            if type(data.get('revision'))!=int or data['revision']!=value:
                raise HTTPException(409,'변경된 자료가 있습니다. 새로고침하세요.')
        with portal.database(True) as db:
            if data.get('action')=='rates':
                config=check_rates(data)
                rev=tariff(db,period)[1]
                require_revision(rev)
                db.execute('REPLACE INTO billing_rates VALUES(?,?,?)',(period,json.dumps(config),rev+1))
            elif data.get('action')=='account':
                uid,plan=data.get('uid'),data.get('tier')
                if type(uid)!=int or not 0<uid<2**63 or not db.execute('SELECT id FROM businesses WHERE id=?',(uid,)).fetchone():
                    raise HTTPException(404,'사업자를 확인하세요.')
                if not valid(plan) or plan>=len(NAMES):raise HTTPException(422,'요금제를 확인하세요.')
                amounts=[data.get(k) for k in ('revenue','cost')]
                if any(v is not None and (type(v)!=int or not 0<=v<10**12) for v in amounts):
                    raise HTTPException(422,'금액은 0 이상의 12자리 이내 정수로 입력하세요.')
                row=db.execute('SELECT revision FROM billing_account WHERE uid=? AND period=?',(uid,period)).fetchone()
                rev=row[0] if row else 0
                require_revision(rev)
                if plan:
                    from app.reports.studio_conversion import mark
                    mark(db,uid,'paid',portal.now())
                db.execute('REPLACE INTO billing_account VALUES(?,?,?,?,?,?)',(uid,period,plan,*amounts,rev+1))
            else:raise HTTPException(422,'변경할 항목을 확인하세요.')
        return dict(ok=True)
