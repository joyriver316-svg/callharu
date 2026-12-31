from pathlib import Path
import json,sys,time,atexit
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'scripts/start/local'),str(root)]
import local_semantic,model_link
link=model_link.link
for _ in range(3):
    link.connect()
    if link.ready():break
    time.sleep(4)
assert link.ready()
atexit.register(link.close)
jobs=[('우리 집 댕댕이도 입장 돼요?','반려동물'),('수업 한 번 빠졌는데 보충해서 들을 수 있을까요?','결석 보강'),('차단봉이 올라가질 않네요','차단기 장애'),('엉뚱한 상품을 받았어요','오배송'),('몇 시에 닫나요?','반려동물'),('주차할 곳 있나요?','오배송')]
probes=[]
for n,(query,label) in enumerate(jobs):
    for before in ([True,False] if n%2==0 else [False,True]):
        p=local_semantic.payload(query,{'1':label})
        if before:p['max_tokens']=3
        start=time.perf_counter()
        value=link.complete(p)
        probes.append(dict(q=query,topic=label,before=before,ms=(time.perf_counter()-start)*1000,output=value))
        print(n,before,round(probes[-1]['ms']),value,flush=True)
(root/'.home/run13/probe.json').write_text(json.dumps(probes,ensure_ascii=False),encoding='utf8')
