"""Local-only, owner-approved answers. Access under the local shop lock."""
import json
from collections import OrderedDict
import re
import secrets
from functools import lru_cache
from time import time

from fastapi import HTTPException
if __package__:
    from . import dev_maria
    from . import local_intents, local_materials, local_experience as experience
    from . import local_knowledge as knowledge, local_vectors
else:
    import dev_maria
    import local_intents, local_materials, local_experience as experience
    import local_knowledge as knowledge, local_vectors


def question_key(text):
    # Retain numbers and negations. Only collapse equivalent polite endings.
    q = re.sub(r'[\s?？!。]+', '', text.lower()).rstrip('.')
    for pattern, replacement in (
        ('(?:가능한가요|가능합니까|가능해요|가능하나요|가능할까요)$', '가능'),
        ('(?:있나요|있어요|있습니까|있을까요)$', '있다'),
        ('(?:되나요|됩니까|돼요|될까요)$', '되다'),
        ('(?:인가요|이에요|예요|입니까)$', '이다'),
    ):
        q = re.sub(pattern, replacement, q)
    return q


def restricted(saved, question):
    if __package__:
        from .local_understanding import ORDER
    else:
        from local_understanding import ORDER
    return knowledge.restricted(saved['values']['sector'], question) or bool(ORDER.search(knowledge.key(question)))


def choices(saved):
    options = {t:a for t,a,_ in saved.get('rules', [])}
    for topic, sample in [('영업 시작','몇 시에 여세요?'), ('영업 종료','언제 닫나요?')]:
        r = knowledge.answer(saved, sample)
        if r['topic'] == topic and not r['review']:
            options[topic] = r['answer']
    return options


def signature(path):
    if dev_maria.shop_db(path):
        return dev_maria.load_shop(path)[1]
    try:
        s = path.stat()
        return s.st_mtime_ns, s.st_size, s.st_ino
    except FileNotFoundError:
        return None


class Shop:
    def __init__(self, path, mode="after"):
        self.mode = mode
        self.path = path
        self.reload()

    @classmethod
    def from_snapshot(cls, data):
        """Read an approved phone version without touching the live shop file."""
        shop = cls.__new__(cls)
        shop.data = data
        shop.mode = "after"
        shop.index()
        return shop

    def reload(self):
        if dev_maria.shop_db(self.path):
            self.data,self.stamp=dev_maria.load_shop(self.path)
            self.index()
            return
        stamp = signature(self.path)
        self.data = json.loads(self.path.read_text('utf8')) if stamp else {}
        self.stamp = stamp
        self.index()

    def index(self):
        self.generation = secrets.token_hex(12)
        self.options = choices(self.data) if self.data else {}
        self.semantic_cache = OrderedDict()
        self.recent=OrderedDict()
        self.matches = {}
        self.approved = {}
        rows = [*self.data.get('inbox', []), *local_materials.indexed(self.data)]
        for row in rows:
            if row['state'] == 'learned':
                for q in [row['question'], *row['aliases']]:
                    self.matches[question_key(q)] = row
                    if row.get('expand'):
                        key=experience.meaning(q)
                        other=self.approved.setdefault(key,row)
                        if other is not row:
                            self.approved[key]=None
        self.library = local_intents.Library(self)
        if self.mode == 'after':
            self.vector_index = local_vectors.Index(dict(self.data,inbox=rows) if self.data else {}, self.options, getattr(self,'vector_index',None))
        self.responses = lru_cache(maxsize=256)(self.resolve)

    def write(self, data, invalidate=True):
        if dev_maria.shop_db(self.path):
            self.stamp=dev_maria.save_shop(self.path,data,self.stamp)
            self.data=data
            if invalidate:
                self.index()
            return
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
        tmp.replace(self.path)
        self.data = data
        self.stamp = signature(self.path)
        if invalidate:
            self.index()

    def save(self, values, rules, revision):
        data = dict(values=values, rules=rules, revision=revision,
                    facts=knowledge.triples(values, rules))
        changed = any(self.data.get('values', {}).get(k) != values[k] for k in ('shop','sector'))
        options = choices(data)
        rows = []
        for old in self.data.get('inbox', []):
            row = dict(old)
            if row['state'] == 'learned' and (changed or (row['topic'] and row['topic'] not in options)):
                row.update(state='pending', version=row['version']+1)
            rows.append(row)
        if 'materials' in self.data:
            data['materials'] = [dict(item,paused=True) if changed else item for item in self.data['materials']]
        data['inbox'] = rows
        self.write(data)

    def resolve(self, question):
        row = self.matches.get(question_key(question))
        if row and not restricted(self.data, question):
            topic = row['topic']
            return dict(topic=topic or '직접 작성', source=('상담 자료 · '+row['material']) if 'material' in row else '사장님 확인 · '+(topic or '직접 작성'),
                        answer=self.options[topic] if topic else row['answer'], review=False)
        similar = self.similar(question)
        if similar:
            return similar
        base = knowledge.answer(self.data, question)
        if self.mode == 'before' or restricted(self.data, question):
            return base
        hit = local_vectors.search(getattr(self,'vector_index',None),question,base)
        if self.library.unsafe(question,hit):
            return base if base['review'] else local_vectors.refusal()
        return hit

    def ask(self, question):
        result = dict(self.responses(question))
        return self.record(question, result)


    def remember_reply(self,question,result):
        if result.get('clarify') or result.get('review') or restricted(self.data,question):
            return
        ticket=secrets.token_urlsafe(16)
        self.recent[ticket]=(time(),question,result['answer'][:350],result.get('source','')[:120])
        if len(self.recent)>80:
            self.recent.popitem(last=False)
        result['ticket']=ticket

    def report(self,ticket):
        entry=self.recent.pop(ticket,None)
        if not entry or time()-entry[0]>1800:
            raise HTTPException(409,'상담 내용을 다시 확인한 후 신고해 주세요.')
        _,question,answer,source=entry
        key=question_key(question)
        rows=list(self.data.get('inbox',[]))
        owner=self.matches.get(key,{})
        i=next((i for i,r in enumerate(rows) if r['id']==owner.get('id') or question_key(r['question'])==key),None)
        if i is None:
            row=dict(id=secrets.token_hex(10),question=question,count=0,state='pending',
                     version=0,aliases=[],topic='',answer='',hint='')
        else:
            row=dict(rows.pop(i))
        if row['state']=='ignored':
            row['state']='pending'
        row.update(category='오답 신고',reported=True,last=int(time()),preview=answer,reportedSource=source,
                   count=row['count']+1,version=row['version']+1)
        self.write(dict(self.data,inbox=[row,*rows]),invalidate=False)
        return dict(id=row['id'],state=row['state'])

    def record_unclear(self,question,prompt):
        # Preserve approved/ignored rows and avoid keeping sensitive or unlabelled fragments.
        if (not isinstance(question,str) or not 4<=len(question)<=160 or
                re.search(r'[0-9@]|주소는|전화번호|주민번호|제이름|개인정보|인증번호',knowledge.key(question)) or
                '@' in question or restricted(self.data,question) or question_key(question) in self.matches):
            return None
        if not self.library.labels(knowledge.key(question)):
            return None
        note=dict(topic='질문 확인',review=True,category='음성 재확인',
                  answer=prompt,partial=bool(re.search('그리고|그다음|번째',question+prompt)))
        return self.record(question,note).get('pending')

    def record(self, question, result):
        if not result['review'] or not knowledge.key(question):
            return result
        rows = list(self.data.get('inbox', []))
        idx = next((i for i,row in enumerate(rows) if question_key(row['question']) == question_key(question)), None)
        if idx is None:
            row = dict(id=secrets.token_hex(10), question=question, count=0, state='pending',
                       version=0, aliases=[], topic='', answer='', hint=result['topic'])
        else:
            row = dict(rows.pop(idx))
            if row['state'] != 'pending':
                return result
        if row.get('reported'):
            row.update(count=row['count']+1,last=int(time()))
            self.write(dict(self.data,inbox=[row,*rows]),invalidate=False)
            result['pending']=row['id']
            return result
        row.update(count=row['count']+1, last=int(time()),
                   category=result.get('category','미답변'), partial=result.get('partial',False),
                   preview=result['answer'][:350])
        self.write(dict(self.data, inbox=[row, *rows]), invalidate=False)
        result['pending'] = row['id']
        return result

    def propose(self,question,result):
        # Suggestions are pending reviews, never part of the answer index.
        if not result['source'].startswith('언어 모델 분류') or restricted(self.data,question):
            return
        old=next((r for r in self.data.get('inbox',[]) if question_key(r['question'])==question_key(question)),None)
        if old and (old['state']!='pending' or old.get('category')!='학습 후보'):
            return
        if not old and sum(r.get('category')=='학습 후보' and r['state']=='pending' for r in self.data.get('inbox',[]))>=200:
            return
        self.record(question,dict(result,review=True,category='학습 후보'))

    def similar(self,question):
        row=self.approved.get(experience.meaning(question))
        if row and not restricted(self.data,question):
            topic=row['topic']
            return dict(topic=topic or '직접 작성',source='사장님 승인 · 유사 표현',
                        answer=self.options[topic] if topic else row['answer'],review=False)

    def review(self):
        rows = []
        for stored in self.data.get('inbox', []):
            row = dict(stored)
            row.setdefault('hint','')
            suggested = row['hint'] if row['hint'] in self.options else ''
            if not suggested:
                # Recommend only a unique match. The owner still has to select it.
                words = re.findall(r'[가-힣]{2,}', row['question'])
                hits = [t for t,a in self.options.items() if any(w in t or w in a for w in words)]
                if len(hits) == 1:
                    suggested = hits[0]
            if row.get('category')=='학습 후보':
                suggested=row['hint'] if row['hint'] in self.options else ''
            proposal = None
            if row['state']=='pending' and not restricted(self.data,row['question']):
                proposal=self.library.suggest(row['question'])
                if not proposal:
                    choices=self.library.alternatives(row)
                    proposal=choices[0] if choices else None
            match=self.matches.get(question_key(row['question']),{})
            if row.get('reported') and match.get('material'):
                row['document']=match['id'].rsplit('-',1)[0]
            rows.append(dict(row, proposal=proposal, variants=experience.variants(row['question']),suggested=suggested, protected=restricted(self.data, row['question'])))
        return dict(rows=rows, options=self.options)

    def edit(self, data):
        rows = list(self.data.get('inbox', []))
        i = next((i for i,x in enumerate(rows) if x['id'] == data.get('id')), None)
        if i is None or rows[i]['version'] != data.get('version'):
            raise HTTPException(409, '다른 창에서 변경했습니다. 새로고침해 주세요.')
        row = dict(rows[i], version=rows[i]['version']+1)
        action = data['action']
        if action in ('learn','restore'):
            if action == 'restore':
                if not row.get('previous'):
                    raise HTTPException(409, '이전 답변이 없습니다.')
                data = row['previous']
            if row['state']=='learned':
                row['previous'] = {k:row.get(k) for k in ('topic','answer','aliases','expand')}
            topic, answer, aliases = data.get('topic',''), data.get('answer',''), data.get('aliases',[])
            if not isinstance(topic,str) or (topic and topic not in self.options):
                raise HTTPException(422, '등록한 정보 중 하나를 선택해 주세요.')
            if not isinstance(answer,str) or (not topic and not 1 <= len(answer.strip()) <= 350):
                raise HTTPException(422, '답변을 350자 이내로 작성해 주세요.')
            if not isinstance(aliases,list) or len(aliases)>8 or any(
                    not isinstance(a,str) or not knowledge.key(a) or len(a)>160 for a in aliases):
                raise HTTPException(422, '다른 표현은 한 줄에 160자 이내, 최대 8개까지 입력해 주세요.')
            for q in [row['question'], *aliases]:
                if restricted(self.data,q):
                    raise HTTPException(422, '직접 확인이 필요한 질문은 자동 답변으로 등록할 수 없습니다.')
                other = self.matches.get(question_key(q))
                if other and other['id'] != row['id']:
                    raise HTTPException(409, '이미 다른 답변에 연결된 표현입니다.')
            # Reconcile separately reported questions explicitly included as variants.
            keys = {question_key(a) for a in aliases}
            for j, item in enumerate(rows):
                if j != i and item['state'] == 'pending' and question_key(item['question']) in keys:
                    rows[j] = dict(item, state='ignored', version=item['version']+1)
            if row.pop('reported',False):
                row['category']='검토 완료'
            row.update(state='learned', expand=data.get('expand',row.get('expand',False)) is True, topic=topic, answer='' if topic else answer.strip(),
                       aliases=list(dict.fromkeys(a.strip() for a in aliases)))
        else:
            row['state'] = 'ignored' if action == 'ignore' else 'pending'
        rows[i] = row
        self.write(dict(self.data, inbox=rows))
        return dict(ok=True)


@lru_cache(maxsize=32)
def _store(path):
    return Shop(path)


def get(path):
    shop = _store(path)
    if shop.stamp != signature(path):
        shop.reload()
    return shop

