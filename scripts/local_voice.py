"""Speech for registered local answers only. Never persist customer recordings."""
import base64
from collections import OrderedDict
from concurrent.futures import Future
import hashlib
import json
from pathlib import Path
import re
import threading
import time

if __package__:
    from .local_speech import spoken
    from .local_understanding import speak
else:
    from local_speech import spoken
    from local_understanding import speak


def lead(text):
    # Split only at a natural pause; never cut a price, date or identifier.
    if len(text)<25:
        return [text]
    for mark in re.finditer(r'(?<=[,，])\s+|(?<=며)\s+|(?<=고요)\s+|(?<=는데요)\s+|(?<=드립니다만)\s+|(?<=되며)\s+|(?<=하시고)\s+|(?<=있으며)\s+|(?<=주세요,)\s+',text):
        if 11<=mark.start()<=44 and len(text)-mark.end()>=9 and not text[mark.start()-2].isdigit():
            return [text[:mark.start()],text[mark.end():]]
    return [text]


def sentences(text):
    parts=re.split(r'(?<=[.!?。！？])\s+(?=\S)',text.strip(),maxsplit=7)
    parts=lead(parts[0])+parts[1:]
    return parts if len(parts)<=8 else parts[:7]+[' '.join(parts[7:])]


def catalog(shop):
    values=shop.data['values']
    voice=values.get('voice') or 'F1'
    if voice not in ('F1','F2','M1'):
        return {}
    lines=[values.get('first',''),values.get('last','')]
    for topic in ('영업 시작','영업 종료','영업시간','주차','위치','예약 방법','휴무일','브레이크타임',
                  '포장','배달','반려동물','대표 메뉴','가게 이름'):
        if topic not in shop.options:
            continue
        text=shop.options[topic]
        if topic=='영업시간':
            lines.append(text)
            regular=shop.responses('영업시간')
            if not regular['review'] and regular['topic']==topic:
                text=regular['answer']
        lines.append(speak(dict(answer=text,topic=topic)))
    # Bound background synthesis to one opening sentence per recent document.
    prepared=set()
    for item in shop.data.get('materials',[]):
        if item.get('paused') or not item.get('entries') or item['kind'] in prepared:
            continue
        first=sentences(item['entries'][0]['answer'])[0]
        if 0<len(first)<=160:
            lines.append(first)
            prepared.add(item['kind'])
        if len(prepared)>=3:
            break
    return {key(voice,part):(voice,part) for line in lines for part in sentences(line) if part}


def key(voice,text):
    # Version the synthesis settings and key by the actual spoken form.
    return hashlib.sha256(('v1|1.0|'+voice+'|'+spoken(text.strip())).encode()).hexdigest()


class VoiceBank:
    def __init__(self,home,generate):
        self.root=Path(home)/'voice-bank'
        self.generate=generate
        self.guard=threading.Lock()
        self.plans={}
        self.todo=OrderedDict()
        self.running=False
        self.foreground=0
        self.freq={}
        self.hot={}
        self.pending={}

    def render(self,uid,text,voice,produce):
        """Join an identical in-flight synthesis, including background warmups."""
        token=(uid,voice,text)
        with self.guard:
            active=self.pending.get(token)
            if active is None:
                self.pending[token]=job=Future()
        if active is not None:
            return active.result(timeout=125)
        try:
            audio=produce(text,voice)
            job.set_result(audio)
            return audio
        except Exception as error:
            job.set_exception(error)
            raise
        finally:
            with self.guard:
                self.pending.pop(token,None)


    def observe(self,uid,shop,result):
        """Count approved response openings only. Never persist transcripts or requests."""
        if result.get('review') or result.get('clarify'):
            return
        first=sentences(result.get('answer',''))[0]
        if not first or (first not in shop.library.openings and not any(lead(t)[0]==first for t in shop.library.openings)):
            return
        voice=shop.data['values'].get('voice') or 'F1'
        k=key(voice,first)
        with self.guard:
            counts=self._counts(uid)
            counts[k]=min(10000,counts.get(k,0)+1)
            if len(counts)>96:
                del counts[min(counts,key=counts.get)]
            if counts.get(k) in (1,2,3,5,8,13,21,34,55,89):
                try:
                    path=self.root/str(int(uid))/'frequency.json'
                    path.parent.mkdir(parents=True,exist_ok=True)
                    tmp=path.with_suffix('.tmp')
                    tmp.write_text(json.dumps(counts),encoding='ascii')
                    tmp.replace(path)
                except OSError:
                    pass
            # Remember a frequent reply on the next normal synthesis too.
            plan=self.plans.get(uid)
            if plan and counts.get(k,0)>=2 and k not in plan['items']:
                self.hot.setdefault(uid,OrderedDict())[k]=True
                if len(self.hot[uid])>3:
                    self.hot[uid].popitem(last=False)

    def _counts(self,uid):
        if uid not in self.freq:
            try:
                path=self.root/str(int(uid))/'frequency.json'
                raw=json.loads(path.read_text('ascii'))
                self.freq[uid]={k:n for k,n in raw.items() if isinstance(n,int) and n>0 and re.fullmatch('[a-f0-9]{64}',k)}
            except (OSError,ValueError,AttributeError):
                self.freq[uid]={}
        return self.freq[uid]

    def path(self,uid,k):
        return self.root/str(int(uid))/(k+'.wav')

    def prepare(self,uid,shop):
        items=catalog(shop)
        with self.guard:
            counts=self._counts(uid)
            if counts and getattr(shop,'library',None):
                v=shop.data['values'].get('voice') or 'F1'
                active={key(v,t):(v,t) for raw in shop.library.openings for t in [lead(raw)[0]] if 0<len(t)<=160}
                top=[k for k in sorted(counts,key=lambda k:(-counts[k],k))
                     if counts[k]>=2 and k in active and k not in items][:3]
                items={**{k:active[k] for k in top},**items}
                # At most two costly openings outside the hot set, only on active shops.
                if top:
                    cold=sorted((k for k in active if k not in items and len(active[k][1])>=18),
                                key=lambda k:(-len(active[k][1]),k))
                    items.update((k,active[k]) for k in cold[:2])
                    retry='말씀이 정확히 들리지 않았어요.'
                    items[key(v,retry)]=(v,retry)
            self.hot.pop(uid,None)
            plan=self.plans.get(uid)
            if plan and plan['items']==items and not plan['failed'] and not plan['done']:
                return
            try:
                folder=self.root/str(int(uid))
                folder.mkdir(parents=True,exist_ok=True)
                for f in folder.glob('*.wav'):
                    if re.fullmatch('[a-f0-9]{64}',f.stem) and f.stem not in items:
                        f.unlink()
            except OSError:
                pass
            plan=dict(items=items,done=False,failed=False)
            self.plans[uid]=plan
            self.todo[uid]=plan
            if not self.running:
                self.running=True
                threading.Thread(target=self._worker,name='registered-voice',daemon=True).start()

    def read(self,uid,voice,text):
        k=key(voice,text)
        try:
            raw=self.path(uid,k).read_bytes()
            if len(raw)>44 and raw[:4]==b'RIFF' and raw[8:12]==b'WAVE':
                return base64.b64encode(raw).decode('ascii')
        except OSError:
            pass
        return None

    def store(self,uid,voice,text,audio):
        k=key(voice,text)
        with self.guard:
            if k not in self.plans.get(uid,{}).get('items',{}) and k not in self.hot.get(uid,{}):
                return
            raw=base64.b64decode(audio,validate=True)
            if len(raw)<=44 or raw[:4]!=b'RIFF' or raw[8:12]!=b'WAVE':
                return
            path=self.path(uid,k)
            tmp=path.with_suffix('.tmp')
            try:
                tmp.write_bytes(raw)
                tmp.replace(path)
            except OSError:
                pass

    def status(self,uid):
        with self.guard:
            p=self.plans.get(uid)
            if not p:
                return dict(ready=0,total=0,done=True)
            count=sum(self.path(uid,k).is_file() for k in p['items'])
            return dict(ready=count,total=len(p['items']),done=p['done'])

    def _worker(self):
        while True:
            with self.guard:
                if not self.todo:
                    self.running=False
                    return
                uid,p=self.todo.popitem(last=False)
            try:
                for v,text in p['items'].values():
                    if self.read(uid,v,text):
                        continue
                    # Let live requests go first between synthesis jobs.
                    time.sleep(.15)
                    while self.foreground:
                        time.sleep(.1)
                    with self.guard:
                        if self.plans.get(uid) is not p:
                            break
                    if self.read(uid,v,text):
                        continue
                    audio=self.render(uid,text,v,self.generate)
                    self.store(uid,v,text,audio)
            except Exception:
                # A failed cache fill must not prevent a save or live playback.
                p['failed']=True
            finally:
                p['done']=True
