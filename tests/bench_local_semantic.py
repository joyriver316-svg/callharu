"""Compare in isolated stores. Run with initialized Answerly model transport."""
import json
import sys
import tempfile
from pathlib import Path
from bench_local_calls import run, root, SECTORS
from local_semantic import Router
import model_link


def extra(shops,results):
    known={q.strip() for _,_,q,_,_ in results}
    for line in Path(__file__).with_name('local_semantic_cases.txt').read_text('utf8').splitlines():
        sector,labels,q=line.split('|')
        assert q not in known
        known.add(q)
        i=list(SECTORS).index(sector)
        shop=shops[i]
        expected=[]
        for label in labels.split('+'):
            if label=='?':
                continue
            expected.append(shop.data['inbox'][0]['answer'] if label=='@' else shop.options[label])
        results.append((i,'',q,expected,labels=='?'))


def measure(enabled,stage):
    router=Router(model_link.link) if enabled else None
    with tempfile.TemporaryDirectory() as folder:
        report=run(True,folder,extra=extra,router=router)
    print(stage,report['stats'],flush=True)
    (root/'.home'/f'semantic-{stage}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    if sys.argv[1]=='before':
        measure(False,'before')
    else:
        try:
            model_link.link.connect()
            assert model_link.link.ready(), 'Close the other local preview worker before benchmarking'
            measure(True,sys.argv[1])
        finally:
            model_link.link.close()
