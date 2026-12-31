"""Short-lived, opaque turn references, scoped to a session and document revision."""
import re
import time
import threading
from collections import OrderedDict
from admin.policies.policy_ontology import key

_turns=OrderedDict()
_lock=threading.Lock()
_FOLLOW=re.compile(r'(?:(?:그럼|그러면|그리고|혹시|근데|거기|그거|그것|그건|그곳|이건|그쪽|그걸|해당서비스)(?:은|는|도|의|에서|에)?)*(?:(?:가격|요금|시간|위치|비용|금액|소요시간|장소|신청방법|예약방법|주말|평일|[월화수목금토일]요일)(?:은|는|이|가|도|에)?(?:요|어떻게되나요|알려주세요)?|(?:얼마|언제|어디|몇시|몇분|얼마나걸|어떻게신청|어떻게예약).{0,10})')


def expand(question, topic):
    if not topic or len(topic)>48 or not _FOLLOW.fullmatch(key(question)):
        return question
    return topic+' '+question


def previous(scope, token):
    if not isinstance(token,str) or not 1<=len(token)<=80:
        return ''
    with _lock:
        row=_turns.get(token)
        if row and row[0]==scope and time.monotonic()<row[1]:
            return row[2]
    return ''


def remember(scope,token,hit):
    if token and hit and not hit['review'] and hit.get('source'):
        with _lock:
            now=time.monotonic()
            while _turns and (len(_turns)>=1024 or next(iter(_turns.values()))[1]<=now):
                _turns.popitem(last=False)
            _turns[token]=(scope,now+600,hit['topic'].split(' · ')[0])
