from pathlib import Path
import json,sys,tempfile,time,collections,subprocess,psutil,base64,atexit
from types import SimpleNamespace
from contextlib import nullcontext
from fastapi import FastAPI,Request
root=Path(__file__).resolve().parents[1]
run=root/'.home/fresh20'
data=json.loads((root/'tests/fresh20.json').read_text('utf8'))
proc=psutil.Process()
now=lambda: time.perf_counter_ns()/1e6
def write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False),'utf8')
    tmp.replace(path)
sys.path.insert(0,str(root/'scripts/start/local'))
import model_link as ml
ml.STATE=run/'confirmation.state'
ml.LOG=run/'confirmation.log'
link=ml.link
command=ml.command
ml.command=lambda:[arg.replace('callharu-dev-models-8030','callharu-confirm20-'+str(proc.pid)) for arg in command()]
link.connect()
assert link.ready(),link.state
atexit.register(link.close)
print('models ready',flush=True)
def launch(args):
    return subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf8')
player=launch(['node','tests/play13.cjs'])
assert player.stdout.readline().strip()=='ready'
workers=[launch([sys.executable,'-X','utf8','-B','tests/recheck20.py',v]) for v in ['final']]
try:
    for i in range(512):
        for _ in range(3600):
            if all((run/f'asr_{v}-{i}.json').exists() for v in ('before','after')):break
            time.sleep(1)
        else:raise TimeoutError(i)
        for w in workers[::(-1 if i%2 else 1)]:
            w.stdin.write('start\n')
            w.stdin.flush()
            while True:
                msg=w.stdout.readline()
                assert msg,('child stopped',i)
                if msg.strip()=='done':break
                req=json.loads(msg)
                if req.get('op')=='play':
                    player.stdin.write(req['audio']+'\n')
                    player.stdin.flush()
                    res=float(player.stdout.readline())
                else:
                    res=link.call(req)
                w.stdin.write(json.dumps(res)+'\n')
                w.stdin.flush()
        if i%16==15:print('paired',i+1,flush=True)
finally:
    for w in workers+[player]:
        w.stdin.close()
        w.wait(30)
