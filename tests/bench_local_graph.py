"""Run python -B tests/bench_local_graph.py compare. All writes use synthetic shops."""
import json, statistics, subprocess, sys, tempfile
from time import perf_counter, process_time
import psutil
from bench_local_shop import root, fixture, SECTORS, Shop, Path
from scripts.start.local import local_dialogue as dialogue, local_graph as graph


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


def run(enabled, folder):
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
    build = (perf_counter()-start)*1000
    start_cpu = process_time()
    rows = []
    for run_id in range(2):
        for j,(i,context,q,expected,review) in enumerate(results):
            shop=shops[i]
            token=dialogue.ask(shop,context,i)['context'] if context else ''
            tick=perf_counter()
            result=dialogue.ask(shop,q,i,token)
            elapsed=(perf_counter()-tick)*1000
            if not run_id:
                ok = result['review']==review and (all(x in result['answer'] for x in expected)
                        if i==8 else review or result['answer']==expected[0])
                rows.append(dict(question=q,context=context,expected=expected,review=review,ok=ok,
                                 answer=result['answer'],source=result['source'],ms=elapsed))
            else:
                rows[j]['repeat']=elapsed
    stats=dict(index_ms=sum(first),init_ms=setup,build_ms=build,build_cpu= start_cpu-cpu,
               search_cpu=process_time()-start_cpu,peak_mb=proc.memory_info().peak_wset/2**20,
               rss_mb=proc.memory_info().rss/2**20)
    for label,subset in [('base',rows[:304]),('complex',rows[304:]),('total',rows)]:
        stats[label+'_correct']=sum(r['ok'] for r in subset)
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
            runs[key].append(json.loads((output/f'graph-{key}.json').read_text('utf8')))
        for key,group in runs.items():
            print(key,{k:round(statistics.median(r['stats'][k] for r in group),4) for k in group[0]['stats']})
        (output/'graph-comparison.json').write_text(json.dumps(runs,ensure_ascii=False),encoding='utf8')
    else:
        with tempfile.TemporaryDirectory() as folder:
            report=run(mode=='on',folder)
            print(mode,report['stats']['total_correct'],len(report['rows']),flush=True)
            (output/f'graph-{mode}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
