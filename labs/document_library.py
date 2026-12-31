"""Persistent, local PDF library with immutable per-call index snapshots."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
from threading import RLock
from uuid import uuid4

from labs.policy import DOCUMENT, FILENAME, PolicyIndex
from admin.policies.policy_ontology import Concept, Relation, key

MAX_PDF_BYTES = 20 * 1024 * 1024


class DocumentLibrary:
    def __init__(self, root, embed=None, default=None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.embed = embed
        self.lock = RLock()
        self.indexes = {}
        self.default = default
        self.seed = {"id": "nol", "name": FILENAME, "path": DOCUMENT} if default else None

    def list(self):
        rows = [{"id": "nol", "name": FILENAME, "builtin": True}] if self.seed else []
        for path in self.root.glob("*.document.json"):
            entry = json.loads(path.read_text(encoding="utf-8"))
            rows.append({"id": entry["id"], "name": entry["name"], "builtin": False})
        return sorted(rows, key=lambda row: (not row["builtin"], row["name"].casefold(), row["id"]))

    def document(self, doc_id):
        if doc_id == "nol" and self.seed:
            return self.seed
        if not re.fullmatch(r"[a-f0-9]{64}", doc_id):
            raise KeyError(doc_id)
        manifest = self.root / f"{doc_id}.document.json"
        if not manifest.is_file():
            raise KeyError(doc_id)
        return {**json.loads(manifest.read_text(encoding="utf-8")), "path": self.root / f"{doc_id}.pdf"}

    @staticmethod
    def write(path, data):
        temp = path.with_name(f".{uuid4().hex}.tmp")
        try:
            temp.write_bytes(data)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

    def add(self, name, data):
        name = name.strip()
        if not re.fullmatch(r"[^/\\\x00-\x1f]{1,180}\.pdf", name, re.I):
            raise ValueError("PDF 파일 이름을 확인해 주세요.")
        if not data.startswith(b"%PDF-") or len(data) > MAX_PDF_BYTES:
            raise ValueError("20MB 이하의 PDF 파일을 등록해 주세요.")
        doc_id = sha256(data).hexdigest()
        with self.lock:
            if self.seed and sha256(DOCUMENT.read_bytes()).hexdigest() == doc_id:
                return {"id": "nol", "name": FILENAME, "builtin": True}
            try:
                existing = self.document(doc_id)
            except KeyError:
                existing = None
            if existing:
                return {"id": doc_id, "name": existing["name"], "builtin": False}
            pdf = self.root / f"{doc_id}.pdf"
            self.write(pdf, data)
            try:
                index = PolicyIndex(pdf, self.embed, title=Path(name).stem, is_nol=False)
                record = {"id": doc_id, "name": name}
                self.write(self.root / f"{doc_id}.document.json", json.dumps(record, ensure_ascii=False).encode())
            except Exception:
                pdf.unlink(missing_ok=True)
                raise
            self.indexes[doc_id] = index
            return {**record, "builtin": False}

    def index(self, doc_id):
        with self.lock:
            entry = self.document(doc_id)
            if doc_id not in self.indexes:
                if doc_id == "nol":
                    index = self.default
                else:
                    index = PolicyIndex(entry["path"], self.embed, title=Path(entry["name"]).stem, is_nol=False)
                edits = self.root / f"{doc_id}.dictionary.json"
                if edits.exists():
                    index = index.with_ontology(json.loads(edits.read_text(encoding="utf-8")))
                self.indexes[doc_id] = index
            return self.indexes[doc_id]

    def dictionary(self, doc_id):
        index = self.index(doc_id)
        return self.dictionary_data(index)

    @staticmethod
    def dictionary_data(index):
        graph = index.ontology.data()
        graph["revision"] = sha256(json.dumps(graph, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return graph

    def save(self, doc_id, payload):
        with self.lock:
            index = self.index(doc_id)
            if self.dictionary_data(index)["revision"] != payload["revision"]:
                raise RuntimeError("다른 화면에서 사전을 수정했어요. 문서를 다시 열고 변경 내용을 적용해 주세요.")
            previous = index.ontology
            if not previous:
                raise ValueError("사전을 사용할 수 없습니다.")
            source_concepts = {key(c.term): c for c in previous.concepts.values()}
            source_relations = {(r.subject, r.predicate, r.object, r.page): r for r in previous.relations}
            concepts = []
            seen = set()
            for item in payload["concepts"]:
                term = item["term"].strip()
                identity = key(term)
                if not identity or identity in seen:
                    raise ValueError("개념 이름은 비워 두거나 중복해서 저장할 수 없습니다.")
                seen.add(identity)
                source = source_concepts.get(identity)
                if any(len(alias) > 180 for alias in item["aliases"]):
                    raise ValueError("동의어는 180자까지 입력할 수 있습니다.")
                aliases = tuple(dict.fromkeys(alias.strip() for alias in item["aliases"] if key(alias) and key(alias) != identity))
                concepts.append(Concept(term, aliases, source.chunk_ids if source else ()))
            relations = []
            vocabulary = {concept.term for concept in concepts}
            for item in payload["relations"]:
                subject, predicate, target = (item[field].strip() for field in ("subject", "predicate", "object"))
                page = item.get("page")
                if not all((subject, predicate, target)):
                    raise ValueError("관계의 주어, 관계 이름, 대상을 입력해 주세요.")
                source = source_relations.get((subject, predicate, target, page))
                if source:
                    relations.append(source)
                else:
                    if subject not in vocabulary:
                        raise ValueError("새 관계의 주어를 개념 사전에 먼저 추가해 주세요.")
                    if page is not None and page not in {chunk.page for chunk in index.chunks}:
                        raise ValueError("문서에 있는 페이지 번호를 입력해 주세요.")
                    relations.append(Relation(subject, predicate, target, 0, page, ""))
            if not any(concepts):
                raise ValueError("개념을 한 개 이상 입력해 주세요.")
            data = {"concepts": [asdict(c) for c in concepts], "relations": [asdict(r) for r in relations]}
            updated = index.with_ontology(data)
            self.write(self.root / f"{doc_id}.dictionary.json", json.dumps(data, ensure_ascii=False).encode())
            self.indexes[doc_id] = updated
            return self.dictionary_data(updated)
