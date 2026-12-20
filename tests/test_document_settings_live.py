"""Exercise two uploaded PDFs against a running, disposable local demo."""
import argparse
import asyncio
import io
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import wave
from urllib.error import URLError
from time import monotonic, sleep

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from websockets.asyncio.client import connect


def fixture_pdf(lines):
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    name = NameObject
    page[name("/Resources")] = DictionaryObject({
        name("/Font"): DictionaryObject({
            name("/F1"): DictionaryObject({name("/Type"): name("/Font"), name("/Subtype"): name("/Type1"),
                                           name("/BaseFont"): name("/Helvetica")}),
        }),
    })
    stream = DecodedStreamObject()
    body = "BT /F1 14 Tf 45 740 Td"
    for line in lines:
        body += f" ({line}) Tj 0 -22 Td"
    stream.set_data((body + " ET").encode("ascii"))
    page[name("/Contents")] = writer._add_object(stream)
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


def get(url):
    with urlopen(url, timeout=60) as response:
        return response.read()


def request(url, data, method, content):
    with urlopen(Request(url, data=data, method=method, headers={"Content-Type": content}), timeout=60) as response:
        return json.load(response)


async def receive_reply(ws):
    async with asyncio.timeout(65):
        while True:
            event = json.loads(await ws.recv())
            if event["type"] == "error":
                raise RuntimeError(event["text"])
            if event["type"] == "reply":
                return event


async def ask(ws, question, expected, forbidden, doc_id):
    await ws.send(question)
    event = await receive_reply(ws)
    assert expected in event["text"] and forbidden not in event["text"], event
    assert event["sources"] and all(source["url"] == f"/api/documents/{doc_id}/pdf" for source in event["sources"]), event
    assert all(source["page"] == 1 and forbidden not in source["quote"] for source in event["sources"]), event
    print(json.dumps({"text": event["text"], "sources": event["sources"]}, ensure_ascii=False), flush=True)


async def verify(port):
    base = f"http://127.0.0.1:{port}"
    deadline = monotonic() + 120
    while True:
        try:
            assert json.loads(get(base + "/api/status"))["voice_ready"], "Voice model unavailable"
            break
        except URLError:
            if monotonic() >= deadline:
                raise
            sleep(1)
    fixtures = [
        ("설정 검증 A.pdf", "Blue Cedar Hall", fixture_pdf(["Visitor meeting room: Blue Cedar Hall."])),
        ("설정 검증 B.pdf", "Amber Maple Hall", fixture_pdf(["Visitor meeting room: Amber Maple Hall."])),
    ]
    docs = [request(base + "/api/documents?" + urlencode({"name": name}), blob, "POST", "application/pdf")
            for name, _, blob in fixtures]
    listing = json.loads(get(base + "/api/documents"))
    assert {doc["name"] for doc in docs} <= {doc["name"] for doc in listing}, listing
    assert docs[0]["id"] != docs[1]["id"]
    for doc, (_, label, blob) in zip(docs, fixtures):
        assert get(base + "/api/documents/" + doc["id"] + "/pdf") == blob
        graph = json.loads(get(base + "/api/documents/" + doc["id"] + "/dictionary"))
        assert any(concept["term"] == "Visitor meeting room" for concept in graph["concepts"]), graph
        assert any(label in relation["object"] for relation in graph["relations"]), graph

    def socket(doc):
        return connect(f"ws://127.0.0.1:{port}/ws?mode=text&topic=travel&document={doc['id']}")

    question = "Visitor meeting room은 어디인가요?"
    async with socket(docs[0]) as first:
        await receive_reply(first)
        await ask(first, question, fixtures[0][1], fixtures[1][1], docs[0]["id"])
        async with socket(docs[1]) as second:
            await receive_reply(second)
            await ask(second, question, fixtures[1][1], fixtures[0][1], docs[1]["id"])
        await ask(first, question, fixtures[0][1], fixtures[1][1], docs[0]["id"])

    path_a = base + "/api/documents/" + docs[0]["id"] + "/dictionary"
    path_b = base + "/api/documents/" + docs[1]["id"] + "/dictionary"
    dictionary = json.loads(get(path_a))
    meeting = next(c for c in dictionary["concepts"] if c["term"] == "Visitor meeting room")
    if "방문 미팅 장소" not in meeting["aliases"]:
        meeting["aliases"].append("방문 미팅 장소")
    if not any(c["term"] == "방문객" for c in dictionary["concepts"]):
        dictionary["concepts"].append({"term": "방문객", "aliases": ["손님"]})
    if not any(r["predicate"] == "확인 장소" for r in dictionary["relations"]):
        dictionary["relations"].append({"subject": "방문객", "predicate": "확인 장소", "object": "Visitor meeting room", "page": 1})
    saved = request(path_a, json.dumps(dictionary).encode(), "PUT", "application/json")
    assert any("방문 미팅 장소" in c["aliases"] for c in saved["concepts"]), saved
    assert any(r["predicate"] == "확인 장소" and not r["quote"] for r in saved["relations"])
    assert "방문 미팅 장소" not in get(path_b).decode()
    async with socket(docs[0]) as edited:
        await receive_reply(edited)
        await ask(edited, "방문 미팅 장소는 어디인가요?", fixtures[0][1], fixtures[1][1], docs[0]["id"])

    def audio(profile, speed):
        wav = get(base + "/api/voice/preview?" + urlencode({"profile": profile, "speed": speed}))
        with wave.open(io.BytesIO(wav)) as stream:
            return stream.getnframes()

    slow = audio("F2", 0.8)
    fast = audio("F2", 1.4)
    male = audio("M1", 1.05)
    assert slow > fast > 0 and male > 0, (slow, fast, male)
    print(json.dumps({"uploaded": docs, "voice_frames": {"F2_0.8": slow, "F2_1.4": fast, "M1_1.05": male}}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True, type=int)
    asyncio.run(verify(parser.parse_args().port))
