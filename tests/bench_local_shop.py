"""Run with python -B tests/bench_local_shop.py before|after. Synthetic data only."""
import json, sys, statistics, tempfile
from time import perf_counter
from pathlib import Path
from local_shop_cases import COMMON, SECTORS
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'scripts/start/local')]
from scripts.start.local.local_learning import Shop

def fixture(i,sector):
    values=dict(shop='가상매장',sector=sector,first='안녕하세요',last='감사합니다',open='10:00',close='21:00')
    rules={}
    rows=[]
    for t,a,qs in COMMON+SECTORS[sector]:
        if t.startswith('@'):
            approved=dict(id='test',question=t[1:],state='learned',version=1,topic='',answer=a,aliases=[])
        elif t not in ('?','영업 시작','영업 종료'):
            rules[t]=[t,a,t+'에 대해 알려주세요']
        for q in ([qs.split('|')[i]] if (t,a,qs) in COMMON else qs.split('|')):
            rows.append((q,t,a))
    from local_shop_validation import EXTRA
    targets={t:a for _,t,a in rows}
    for t,q in EXTRA[sector]:
        rows.append((q,t,approved['answer'] if t=='@' else targets[t]))
    return values,list(rules.values()),approved,rows

def main(mode):
    assert mode in ('before','guards','after')
    report=[]
    builds=[]
    times=[[],[]]
    with tempfile.TemporaryDirectory() as d:
        for i,sector in enumerate(SECTORS):
            values,rules,approved,rows=fixture(i,sector)
            path=Path(d)/f'{i}.json'
            path.write_text(json.dumps(dict(values=values,rules=rules,inbox=[approved],revision=1)),encoding='utf8')
            start=perf_counter()
            shop=Shop(path,mode)
            assert (getattr(shop,"vector_index",None) is not None and shop.vector_index.matrix is not None) == (mode=="after")
            builds.append(round((perf_counter()-start)*1000,3))
            for run in range(2):
                for j,(q,t,a) in enumerate(rows):
                    start=perf_counter()
                    r=shop.responses(q)
                    ms=(perf_counter()-start)*1000
                    times[run].append(ms)
                    if run:continue
                    ok=r['review'] if t=='?' else not r['review'] and r['answer']==a
                    report.append(dict(sector=sector,group="dev" if j<28 else "validation",q=q,target=t,expected=a,answer=r['answer'],review=r['review'],
                                       source=r['source'],ok=ok,ms=round(ms,5)))
    def stats(samples):
        return [round(x,5) for x in (statistics.mean(samples),statistics.median(samples),sorted(samples)[int(len(samples)*.95)])]
    summary=dict(n=len(report),correct=sum(r['ok'] for r in report),wrong=sum(not r['ok'] and not r['review'] for r in report),
                 false_accept=sum(r['target']=='?' and not r['review'] for r in report),review=sum(r['review'] for r in report),
                 first=stats(times[0]),repeat=stats(times[1]),builds=builds)
    print(summary,flush=True)
    (root/'.home'/f'bench-{mode}.json').write_text(json.dumps(dict(summary=summary,rows=report),ensure_ascii=False,indent=2),encoding='utf8')

    return dict(summary=summary,rows=report)

if __name__=='__main__':
    if sys.argv[1]=='compare':
        by_mode={k:[] for k in ['before','guards','after']}
        for order in (['before','guards','after'],['after','before','guards'],['guards','after','before']):
            for mode in order:
                by_mode[mode].append(main(mode))
        for mode, runs in by_mode.items():
            assert all([r['answer'] for r in run['rows']]==[r['answer'] for r in runs[0]['rows']] for run in runs)
        (root/'.home'/'search-results.json').write_text(json.dumps(by_mode,ensure_ascii=False),encoding='utf8')
    else:
        main(sys.argv[1])

