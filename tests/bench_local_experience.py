"""Use only the isolated development worker and temporary shop files."""
import sys,json,tempfile,base64
from pathlib import Path
from bench_local_shop import root,SECTORS
home=root/'.home'
mode=sys.argv[1]
if mode=='before':
    sys.path.insert(0,str(home/'stage9'))
    import local_dialogue,local_graph,local_learning,local_semantic
from bench_local_semantic import extra,run,Router,model_link
link=model_link.link

def suite(shops,results):
    extra(shops,results)
    old={x[2] for x in results}
    for line in Path(__file__).with_name('local_repeat_cases.txt').read_text('utf8').splitlines():
        sector,label,q=line.split('|')
        assert q not in old
        i=list(SECTORS).index(sector)
        shop=shops[i]
        expected=[] if label=='?' else [shop.data['inbox'][0]['answer'] if label=='@' else shop.options[label]]
        results.append((i,'',q,expected,label=='?'))
    assert len(results)==562


def seed(shops,db):
    # Use only the earlier 530 cases. No new question or real account is approved.
    old=json.loads((home/'stage10-before.json').read_text('utf8'))['rows']
    n=0
    for j,r in enumerate(old[:530]):
        if not r['source'].startswith('언어 모델 분류') or not r['ok']:
            continue
        if j<304:
            i=j//38
        elif j>=482:
            sector=Path(__file__).with_name('local_semantic_cases.txt').read_text('utf8').splitlines()[j-482].split('|')[0]
            i=list(SECTORS).index(sector)
        else:
            continue
        shop=shops[i]
        topic=r['source'].split(' · ')[-1]
        if topic not in shop.options:
            assert r['answer'] in [x['answer'] for x in shop.matches.values()]
            topic=''
        else:
            assert r['answer']==shop.options[topic]
        shop.propose(r['question'],dict(source=r['source'],answer=r['answer'],topic=topic,review=False))
        row=shop.review()['rows'][0]
        assert row['question']==r['question']
        shop.edit(dict(id=row['id'],version=row['version'],topic=topic,answer=r['answer'],action='learn',expand=True))
        n+=1
    for shop in shops[:8]:
        db.attach(shop)
    print('Synthetic approvals',n,flush=True)


if mode=='approved':
    suite.seed=seed

if __name__=='__main__':
    try:
        link.connect()
        assert link.ready()
        if mode=='before':
            utterances=['몇 시에 문을 여세요?','주차 가능한가요?','포장이랑 배달 되나요?',
                        '댕댕이랑 같이 밥 먹으러 가도 되겠어요?', '화요일 오후 네 시에 영업하나요?',
                        '주차는 한 시간 무료인가요?', '몇 시에 문을 여세요?', '주차 가능한가요?']
            for i,q in enumerate(utterances):
                file=home/f'voice10-{i}.wav'
                if not file.exists():
                    file.write_bytes(base64.b64decode(link.audio(q,'M1' if i%2 else 'F2',1.0)))
            for v in ('F1','F2','M1'):
                (home/f'wait10-{v}.wav').write_bytes(base64.b64decode(link.audio('잠시만요.',v,1.05)))
            print('audio ready',flush=True)
        with tempfile.TemporaryDirectory() as d:
            report=run(True,d,extra=suite,router=Router(link))
        (home/f'stage10-{mode}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        print(report['stats'],flush=True)
    finally:
        link.close()
