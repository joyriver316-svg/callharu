"""Extract a compact, source-linked vocabulary from the registered policy."""
from copy import copy
from dataclasses import asdict, dataclass
import re


# Reusable Korean language mappings. A mapping becomes active only if its
# canonical term appears in the current document.
ALIASES = {
    "잔금": ("남은 여행비", "여행 잔금", "나머지 여행요금"),
    "계약금": ("여행 계약금",),
    "여행요금": ("여행비", "여행 경비"),
    "여행출발 전일": ("출발 전날", "여행 출발 전날"),
    "계약해제": ("여행 취소", "계약 해제"),
    "환급": ("환불", "돌려받기"),
    "손해배상": ("손해 배상",),
    "천재지변": ("자연재해",),
    "일정변경": ("일정 변경", "스케줄 변경"),
    "팩시밀리": ("팩스",),
}
NARROWER_TERMS = {"천재지변": ("폭설", "태풍")}
DOMAIN_TERMS = (
    "최저행사인원", "숙박여행", "당일여행", "소비자분쟁해결기준", "여행자보험",
    "계좌이체", "무통장입금", "서면동의", "위약금",
)
ASR_HIGH_VALUE = frozenset(("잔금", "계약금", "계좌이체", "무통장입금", "서면동의", "팩시밀리"))


def key(text):
    return re.sub(r"[^가-힣a-z0-9]", "", text.lower())


@dataclass(frozen=True)
class Concept:
    term: str
    aliases: tuple
    chunk_ids: tuple


@dataclass(frozen=True)
class Relation:
    subject: str
    predicate: str
    object: str
    chunk_id: int
    page: int | None
    quote: str


class PolicyOntology:
    def __init__(self, chunks, generic=False):
        self.generic = generic
        self.chunks = {chunk.id: chunk for chunk in chunks}
        normalized = {chunk.id: key(chunk.text) for chunk in chunks}
        headings = {match[1].strip() for chunk in chunks if (match := re.search(r"\(([^()]+)\)", chunk.label))}
        terms = sorted(set(ALIASES) | set(DOMAIN_TERMS) | headings)
        self.concepts = {}
        for term in terms:
            ids = tuple(chunk_id for chunk_id, body in normalized.items() if key(term) in body)
            ids = ids or tuple(chunk.id for chunk in chunks if f"({term})" in chunk.label)
            if ids:
                self.concepts[term] = Concept(term, ALIASES.get(term, ()), ids)
        for chunk in chunks:
            for match in re.finditer(r"([가-힣]{2,12})\s*\(이하\s*['‘’\"]?([가-힣]{2,12})['‘’\"]?\s*(?:이라|라)\s*(?:한다|합니다)\)", chunk.text):
                term, alias = match.groups()
                prior = self.concepts.get(term, Concept(term, (), ()))
                aliases = tuple(dict.fromkeys((*prior.aliases, alias)))
                ids = tuple(dict.fromkeys((*prior.chunk_ids, chunk.id)))
                self.concepts[term] = Concept(term, aliases, ids)
        self.relations = []
        if generic:
            for chunk in chunks:
                # Read explicit label/value fields without inferring their values.
                for clause in re.split(r"(?<=[.!?])\s+", chunk.text):
                    match = re.fullmatch(r"([가-힣A-Za-z][가-힣A-Za-z0-9 ]{2,44})\s*[:：]\s*([^:：]{2,100})", clause.strip())
                    if not match:
                        continue
                    term, value = (part.strip() for part in match.groups())
                    prior = self.concepts.get(term, Concept(term, (), ()))
                    pages = tuple(dict.fromkeys((*prior.chunk_ids, chunk.id)))
                    self.concepts[term] = Concept(term, prior.aliases, pages)
                    self.add(term, "문서 기재 값", value, chunk, clause)
            if not self.concepts and chunks:
                title = chunks[0].label
                if key(title):
                    self.concepts[title] = Concept(title, (), (chunks[0].id,))
        for concept in self.concepts.values():
            for chunk_id in concept.chunk_ids:
                chunk = self.chunks[chunk_id]
                self.add(concept.term, "언급 조항", chunk.label, chunk, "")
        for chunk in chunks:
            current = re.match(r"제\s*\d+\s*조", chunk.label)
            if current:
                for match in re.finditer(r"제\s*\d+\s*조(?:\s*의\s*\d+)?", chunk.text):
                    if key(match[0]) != key(current[0]):
                        self.add(chunk.label, "참조 조항", key(match[0]), chunk, match[0])
            if re.match(r"제\s*9\s*조\(", chunk.label):
                clauses = re.split(r"(?:^|\s)\d+\.\s+", chunk.text)
                for clause in clauses:
                    if "잔금을여행출발전일까지" in key(clause) and "지급하여야" in key(clause):
                        self.add("잔금", "납부 기한", "여행출발 전일", chunk, clause)
                    if all(term in key(clause) for term in ("계좌이체", "무통장입금", "카드", "약정")):
                        self.add("여행요금", "지급 방법", "당사자가 약정한 결제수단", chunk, clause)
                    if "계약체결시계약금" in key(clause) and "지급하여야" in key(clause):
                        self.add("계약금", "납부 기한", "계약 체결 시", chunk, clause)
            if re.match(r"제\s*10\s*조\(", chunk.label):
                clause = re.search(r"천재지변,.*?여행의 목적을 달성할 수 없는 경\s*우", chunk.text)
                if clause and "여행조건은" in key(chunk.text) and "변경될수있습니다" in key(chunk.text):
                    self.add("천재지변", "일정 변경 조건", "여행 목적 달성 불가", chunk, chunk.text[:clause.end()])

    def with_edits(self, data):
        updated = copy(self)
        updated.concepts = {item["term"]: Concept(item["term"], tuple(item["aliases"]), tuple(item["chunk_ids"]))
                            for item in data["concepts"]}
        updated.relations = [Relation(**entry) for entry in data["relations"]]
        updated.edited = True
        return updated

    def add(self, subject, predicate, target, chunk, quote):
        self.relations.append(Relation(subject, predicate, target, chunk.id, chunk.page, quote))

    def matches(self, question):
        words = key(question)
        return tuple(term for term, concept in self.concepts.items() if any(
            key(value) in words for value in (term, *concept.aliases, *NARROWER_TERMS.get(term, ()))
        ))

    def expand(self, question):
        matches = self.matches(question)
        added = [term for term in matches if key(term) not in key(question)]
        for edge in self.relations:
            if not edge.chunk_id and edge.subject in matches and key(edge.object) not in key(question):
                added.append(edge.object)
        return " ".join((question, *dict.fromkeys(added[:10])))

    def hotwords(self):
        words = set()
        for term, concept in self.concepts.items():
            words.update(NARROWER_TERMS.get(term, ()))
            if term in ASR_HIGH_VALUE:
                words.update((term, *concept.aliases))
        if self.generic or getattr(self, "edited", False):
            for concept in self.concepts.values():
                words.update((concept.term, *concept.aliases))
        for edge in self.relations:
            if edge.predicate == "납부 기한":
                words.add(f"{edge.subject} 납부")
                if edge.subject == "잔금":
                    words.update(("잔금 납부 기한", "납부 기간"))
        return tuple(sorted(word for word in words if re.fullmatch(r'[가-힣a-zA-Z0-9 ]{2,32}', word))[:80])

    def data(self):
        return {
            "concepts": [asdict(concept) for concept in self.concepts.values()],
            "relations": [asdict(edge) for edge in self.relations],
            "narrower_terms": {term: words for term, words in NARROWER_TERMS.items() if term in self.concepts},
            "zipformer_candidates": self.hotwords(),
        }
