"""Reconstruct baseline spoken question processing for the saved audio transcripts."""
import sys
from pathlib import Path
sys.argv.append('before')
__file__=str(Path(__file__).with_name('bench16.py'))
src=Path(__file__).read_text('utf8').split('with tempfile.TemporaryDirectory()')[0]
exec(compile(src,__file__,'exec'))
import local_experience,local_clauses,local_learning
rows=json.loads((folder/'before.json').read_text('utf8'))['audio']
with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)
    local_shop.install(p,path)
    endpoint=p.app.routes[-1].endpoint
    for i,sector in enumerate(data):
        uid=910+i
        call,bank,all_answers,frequent=setup(sector,uid)
        shop=local_learning.get(path/f'shop-{uid}.json')
        for r in rows[i*4:i*4+4]:
            assert sector==r['sector']
            text=local_experience.transcript(r['raw'],sector)
            r['effective']=local_clauses.transcript(shop,text,bool(r['warning']))
    if local_graph._graph:
        atexit.unregister(local_graph._graph.close)
        local_graph._graph.close()
(folder/'heard-before.json').write_text(json.dumps([x['effective'] for x in rows],ensure_ascii=False),encoding='utf8')
