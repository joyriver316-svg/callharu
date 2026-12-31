"""Local comparison using frozen .home/stage7 modules and isolated copies of phone fixtures."""
import json, statistics, subprocess, sys, tempfile
from time import perf_counter, process_time
import psutil
from local_call_grading import score
from bench_local_shop import root, fixture, SECTORS, Shop, Path
sys.path.insert(0,str(root/'.home/stage7' if sys.argv[1]=='off' else root/'scripts/start/local'))
import local_dialogue as dialogue, local_graph as graph
from local_learning import Shop
import local_vectors
local_vectors.ROOT = root/'.models/policy-embed'


def complex_cases():
    for day in ('월요일','화요일','토요일'):
        for time, outcome in [('오전 9시','영업하지 않습니다'),('오전 10시','영업합니다'),
                              ('오후 3시','브레이크타임'),('16:30','브레이크타임'),
                              ('오후 5시','영업합니다'),('오후 9시','영업하지 않습니다')]:
            yield '',f'{day} {time}에 영업하나요?', ['정기 휴무' if day=='월요일' else outcome],False
    for time, price in [('30분','무료입니다'),('1시간','무료입니다'),('1시간 반','1,500원'),
                        ('두 시간','3,000원'),('90분','1,500원'),('70분','500원')]:
        yield '',time+' 주차하면 얼마인가요?',[price],False
        yield '주차 되나요?', '그럼 '+time+'은요?', [price],False
    for day, answer in [('월요일','정기 휴무'),('수요일','브레이크타임')]:
        yield '',day+' 오후 4시에 영업하나요? 그리고 두 시간 주차 요금은요?', [answer,'3,000원'],False
        yield day+'에 영업하나요?', '그날 오후 4시에 영업하나요?', [answer],False
    yield '','주차 65분 요금은요?', ['확인'],True
    yield '','공휴일 오후 4시 영업하나요?', ['확인'],True
    yield '','화요일 4시에 영업하나요?', ['확인'],True
    yield '','토요일 오후 4시에 영업하나요? 그리고 와이파이 있나요?', ['브레이크타임','확인'],True
    yield '','영업시간이랑 포장 가능한가요?', ['21:00','포장 가능'],False
    yield '','몇 시에 열고 주차도 되나요?', ['오전 10시','1시간 무료'],False


def run(enabled, folder, *, extra=None, router=None):
    proc = psutil.Process()
    results, shops = [], []
    path = Path(folder)/'db'
    start,cpu = perf_counter(), process_time()
    db = graph.Graph(path) if enabled else None
    setup = (perf_counter()-start)*1000
    first = []
    for i,sector in enumerate([*SECTORS,'음식점']):
        values,rules,approved,items = fixture(i%8,sector)
        if i==8:
            for row in rules:
                if row[0]=='주차':
                    row[1]='1시간 무료 이후 10분당 500원'
            rules.append(['브레이크타임','브레이크타임은 15:00 ~ 17:00입니다.','쉬는 시간'])
        file = Path(folder)/f'shop-{i}.json'
        file.write_text(json.dumps(dict(values=values,rules=rules,inbox=[approved],revision=1)),encoding='utf8')
        shop = Shop(file)
        assert shop.vector_index.matrix is not None
        shops.append(shop)
        if db:
            tick=perf_counter()
            db.attach(shop)
            first.append((perf_counter()-tick)*1000)
            assert shop.graph.read(graph.SCHEDULE)['영업 시작']=='10:00'
        if i!=8:
            for q,t,a in items:
                results.append((i,'',q,[a],t=='?'))
        else:
            results.extend((i,*row) for row in complex_cases())
    for j,(group,q,t,*_) in enumerate(json.loads((root/'.home/calls-new.json').read_text('utf8'))):
        if group in SECTORS or group=='명진밥집':
            file=Path(folder)/f'call-{j}.json'
            if group=='명진밥집':
                file.write_bytes(next((root/'.home').glob('shop-*.json')).read_bytes())
            else:
                v,r,a,_=fixture(list(SECTORS).index(group),group)
                file.write_text(json.dumps(dict(values=v,rules=r,inbox=[a],revision=1)),encoding='utf8')
            shop=Shop(file)
            assert shop.vector_index.matrix is not None
            db.attach(shop)
            shops.append(shop)
        ctx,_,part=q.rpartition('>')
        results.append((len(shops)-1,ctx,part,[t],False))
    if extra:
        extra(shops,results)
        if getattr(extra,'seed',None):
            try:
                extra.seed(shops,db)
            except Exception:
                db.close()
                raise
    build = (perf_counter()-start)*1000
    start_cpu = process_time()
    rows = []
    fallback=[]
    for run_id in range(2):
        for j,(i,context,q,expected,review) in enumerate(results):
            shop=shops[i]
            token=''
            for turn in context.split('>') if context else []:
                token=dialogue.ask(shop,turn,i,token,**({'router':router} if router else {})).get('context','')
            tick=perf_counter()
            calls=router.calls if router else 0
            result=dialogue.ask(shop,q,i,token,**({'router':router} if router else {}))
            elapsed=(perf_counter()-tick)*1000
            if not run_id:
                ok = result['review']==review and (all(x in result['answer'] for x in expected)
                        if i==8 else review or result['answer']==expected[0])
                called=bool(router and router.calls>calls)
                if called:
                    fallback.append(elapsed)
                if j>=482:
                    ok=review==result['review'] and (review or all(x in result['answer'] for x in expected))
                rows.append(dict(called=called,question=q,context=context,expected=expected,review=result['review'],ok=ok if i<9 or j>=482 else score(expected[0],result),
                                 answer=result['answer'],source=result['source'],ms=elapsed))
            else:
                rows[j]['repeat']=elapsed
    stats=dict(index_ms=sum(first),init_ms=setup,build_ms=build,build_cpu= start_cpu-cpu,
               search_cpu=process_time()-start_cpu,peak_mb=proc.memory_info().peak_wset/2**20,
               rss_mb=proc.memory_info().rss/2**20)
    if extra:
        stats.update(model_calls=router.calls if router else 0,hits=router.hits if router else 0,
                     errors=router.errors if router else 0,model_ms=statistics.mean(fallback) if fallback else 0)
    for label,subset in [('base',rows[:304]),('complex',rows[304:344]),('calls',rows[344:482]),('total',rows)]+([('fresh',rows[482:]),('old',rows[:482])] if extra else []):
        stats[label+'_correct']=sum(bool(r['ok']) for r in subset)
        stats[label+'_mean']=statistics.mean(r['ms'] for r in subset)
        stats[label+'_p95']=sorted(r['ms'] for r in subset)[int(len(subset)*.95)]
        stats[label+'_repeat']=statistics.mean(r['repeat'] for r in subset)
    if db:
        db.close()
    stats['disk_mb']=sum(f.stat().st_size for f in path.rglob('*') if f.is_file())/2**20
    return dict(stats=stats,rows=rows)


if __name__=='__main__':
    output=root/'.home'
    mode=sys.argv[1]
    if mode=='compare':
        runs={'off':[],'on':[]}
        for key in ('off','on','on','off','off','on'):
            subprocess.run([sys.executable,'-B','-X','utf8',__file__,key],check=True)
            runs[key].append(json.loads((output/f'stage8-{key}.json').read_text('utf8')))
        for key,group in runs.items():
            print(key,{k:round(statistics.median(r['stats'][k] for r in group),4) for k in group[0]['stats'] if group[0]['stats'][k] is not None})
        (output/'stage8-comparison.json').write_text(json.dumps(runs,ensure_ascii=False),encoding='utf8')
    else:
        with tempfile.TemporaryDirectory() as folder:
            report=run(True,folder)
            print(mode,report['stats']['base_correct'],report['stats']['complex_correct'],len(report['rows']),flush=True)
            (output/f'stage8-{mode}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
